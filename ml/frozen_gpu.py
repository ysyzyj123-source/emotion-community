"""Standalone Windows CUDA experiment for the cached text2vec-base-chinese snapshot.
No model downloads, no writes to the search index. Uses a simplified WordPiece tokenizer.
"""
import ctypes as c
import json
import math
import os
import re
import struct
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT/"data"
LIB = ROOT/".venv/Lib/site-packages/torch/lib"
P = c.c_void_p
ref = c.byref


def ok(status):
    if status:
        raise RuntimeError(f"CUDA library status {status}")


class Encoder:
    # Single process experiment. CUDA resources are released when the process exits.
    def __init__(self):
        self.path = os.add_dll_directory(str(LIB))
        self.rt = c.CDLL(str(LIB/"cudart64_12.dll"))
        self.blas = c.CDLL(str(LIB/"cublas64_12.dll"))
        self.handle = P()
        ok(self.blas.cublasCreate_v2(ref(self.handle)))
        self.driver = c.WinDLL("nvcuda.dll")
        self.builtins = c.CDLL(str(LIB/"nvrtc-builtins64_128.dll"))
        rtc = c.CDLL(str(LIB/"nvrtc64_120_0.dll"))
        prog = P()
        ok(rtc.nvrtcCreateProgram(ref(prog), (ROOT/"frozen.cu").read_bytes(), b"frozen.cu",0,None,None))
        opts = (c.c_char_p*1)(b"--gpu-architecture=compute_80")
        if rtc.nvrtcCompileProgram(prog,1,opts):
            size = c.c_size_t()
            rtc.nvrtcGetProgramLogSize(prog,ref(size))
            log = c.create_string_buffer(size.value)
            rtc.nvrtcGetProgramLog(prog,log)
            raise RuntimeError(log.value)
        size = c.c_size_t()
        ok(rtc.nvrtcGetPTXSize(prog,ref(size)))
        code = c.create_string_buffer(size.value)
        ok(rtc.nvrtcGetPTX(prog,code))
        ok(rtc.nvrtcDestroyProgram(ref(prog)))
        mod = P()
        ok(self.driver.cuModuleLoadData(ref(mod),code))
        self.module = mod
        self.ops = {}
        for name in ("embed","layernorm","attention","gelu","pool","cls","errors","step"):
            op = P()
            ok(self.driver.cuModuleGetFunction(ref(op),mod,name.encode()))
            self.ops[name] = op
        folder = next((DATA/"models/hf_cache/models--shibing624--text2vec-base-chinese/snapshots").glob("*/model.safetensors")).parent
        self.vocab = {v:i for i,v in enumerate((folder/"vocab.txt").read_text(encoding="utf8").split("\n"))}
        self.load(folder)

    def close(self):
        for ptr in [*self.weights.values(),self.ids,*self.work]:
            ok(self.rt.cudaFree(ptr))
        ok(self.blas.cublasDestroy_v2(self.handle))
        ok(self.driver.cuModuleUnload(self.module))
        self.path.close()

    def load(self,folder):
        self.weights = {}
        self.heads = {}
        with (folder/"model.safetensors").open("rb") as f:
            meta = json.loads(f.read(int.from_bytes(f.read(8),"little")))
            start = f.tell()
            for name,desc in meta.items():
                if "_head." in name:
                    lo,hi = desc["data_offsets"]
                    f.seek(start+lo)
                    self.heads[name] = struct.unpack(f"<{(hi-lo)//4}f",f.read(hi-lo))
                    continue
                if not name.startswith("bert.") or name.endswith("position_ids"):
                    continue
                if desc["dtype"]!="F32":
                    raise ValueError(name)
                lo,hi = desc["data_offsets"]
                f.seek(start+lo)
                buf = f.read(hi-lo)
                if len(buf)!=hi-lo:
                    raise IOError(name)
                self.weights[name[5:].replace(".beta",".bias").replace(".gamma",".weight")] = self.alloc(len(buf),buf)
        if hasattr(self,"ids"):
            return
        self.ids = self.alloc(4096*4)
        self.work = [self.alloc(4096*768*4*n) for n in (1,1,1,1,1,4)]

    def use_sentiment(self):
        folder = DATA/"models/multitask_bert_v3_multidomain"
        self.vocab = json.loads((folder/"tokenizer.json").read_text(encoding="utf8"))["model"]["vocab"]
        for ptr in self.weights.values():
            ok(self.rt.cudaFree(ptr))
        self.load(folder)
        bias = (c.c_float*768)()
        ok(self.rt.cudaMemcpy(bias,self.weights["pooler.dense.bias"],c.sizeof(bias),2))
        self.pool_bias = list(bias)

    def alloc(self,size,data=None):
        ptr = P()
        ok(self.rt.cudaMalloc(ref(ptr), c.c_size_t(size)))
        if data is not None:
            ok(self.rt.cudaMemcpy(ptr,data,size,1))
        return ptr

    def launch(self,name,blocks,threads,*args):
        vals = [c.c_int(v) if isinstance(v,int) else v for v in args]
        argv = (P*len(vals))(*(c.addressof(v) for v in vals))
        ok(self.driver.cuLaunchKernel(self.ops[name],blocks,1,1,threads,1,1,0,None,argv,None))

    def encode_ids(self,text):
        ids = [self.vocab["[CLS]"]]
        for part in re.findall(r"[a-z0-9]+|[^\s]",text.lower()):
            pos,group = 0,[]
            while pos<len(part):
                for end in range(len(part),pos,-1):
                    token = ("##" if pos else "")+part[pos:end]
                    if token in self.vocab:
                        group.append(self.vocab[token])
                        pos=end
                        break
                else:
                    group=[self.vocab["[UNK]"]]
                    break
            ids.extend(group)
        return ids[:126]+[self.vocab["[SEP]"]]

    def batch(self,rows):
        length = len(rows[0])
        n = len(rows)*length
        if n>4096 or any(len(r)!=length for r in rows):
            raise ValueError("invalid bucket")
        ids = (c.c_int*n)(*(i for row in rows for i in row))
        ok(self.rt.cudaMemcpy(self.ids,ids,n*4,1))
        x,q,k,v,att,wide = self.work
        w = self.weights
        run = self.launch
        e = "embeddings."
        run("embed",n,768,x,self.ids,w[e+"word_embeddings.weight"],w[e+"position_embeddings.weight"],w[e+"token_type_embeddings.weight"],length)
        run("layernorm",n,256,x,P(),P(),w[e+"LayerNorm.weight"],w[e+"LayerNorm.bias"])
        def project(dest,src,name,dim=768,inner=768):
            ok(self.blas.cublasSgemm_v2(self.handle,1,0,dim,n,inner,ref(c.c_float(1)),
               w[prefix+name+".weight"],inner,src,inner,ref(c.c_float(0)),dest,dim))
            return w[prefix+name+".bias"]
        for block in range(12):
            prefix = f"encoder.layer.{block}."
            biases = [project(dest,x,"attention.self."+s) for dest,s in zip((q,k,v),("query","key","value"))]
            run("attention",3*n,128,att,q,k,v,*biases,length)
            bias = project(q,att,"attention.output.dense")
            a = prefix+"attention.output.LayerNorm."
            run("layernorm",n,256,q,x,bias,w[a+"weight"],w[a+"bias"])
            bias = project(wide,q,"intermediate.dense",3072)
            run("gelu",12*n,256,wide,bias)
            bias = project(x,wide,"output.dense",768,3072)
            a = prefix+"output.LayerNorm."
            run("layernorm",n,256,x,q,bias,w[a+"weight"],w[a+"bias"])
        if self.heads:
            run("cls",len(rows),768,att,x,length)
            ok(self.blas.cublasSgemm_v2(self.handle,1,0,768,len(rows),768,ref(c.c_float(1)),
               w["pooler.dense.weight"],768,att,768,ref(c.c_float(0)),q,768))
        else:
            run("pool",len(rows),768,q,x,length)
        output = (c.c_float*(768*len(rows)))()
        ok(self.rt.cudaMemcpy(output,q,c.sizeof(output),2))
        for i in range(len(rows)):
            vec = output[768*i:768*(i+1)]
            if self.heads:
                yield [math.tanh(a+b) for a,b in zip(vec,self.pool_bias)]
                continue
            scale = math.hypot(*vec)
            if not math.isfinite(scale) or scale==0:
                raise ArithmeticError("invalid embedding")
            yield [x/scale for x in vec]

    def encode(self,texts):
        buckets = defaultdict(list)
        result = [None]*len(texts)
        for i,s in enumerate(texts):
            ids=self.encode_ids(s)
            buckets[len(ids)].append((i,ids))
        for length,items in buckets.items():
            size=4096//length
            for i in range(0,len(items),size):
                part=items[i:i+size]
                for (idx,_),vec in zip(part,self.batch([ids for _,ids in part])):
                    result[idx]=vec
        return result

    def train_head(self, vectors, labels, weights, epochs=160):
        n = len(labels)
        if not (n and n == len(vectors) == len(weights) and all(len(v)==768 for v in vectors)
                and set(labels)=={0,1,2}):
            raise ValueError("invalid training dimensions")
        x = self.alloc(n*768*4, (c.c_float*(n*768))(*(a for v in vectors for a in v)))
        y = self.alloc(n*4,(c.c_int*n)(*labels))
        weight = self.alloc(n*4,(c.c_float*n)(*weights))
        scores = self.alloc(n*3*4)
        size = 768*3*4
        w,grad,velocity = [self.alloc(size,bytes(size)) for _ in range(3)]
        one, zero = c.c_float(1), c.c_float(0)
        gemm = self.blas.cublasSgemm_v2
        for _ in range(epochs):
            ok(gemm(self.handle,1,0,3,n,768,ref(one),w,768,x,768,ref(zero),scores,3))
            self.launch("errors",(n+255)//256,256,scores,y,weight,n)
            ok(gemm(self.handle,0,1,768,3,n,ref(one),x,768,scores,3,ref(zero),grad,768))
            self.launch("step",9,256,w,grad,velocity)
        values = (c.c_float*(768*3))()
        ok(self.rt.cudaMemcpy(values,w,size,2))
        for ptr in (x,y,weight,scores,w,grad,velocity):
            ok(self.rt.cudaFree(ptr))
        if not all(map(math.isfinite,values)):
            raise ArithmeticError("invalid classifier")
        return [values[i*768:(i+1)*768] for i in range(3)]

    def verify(self):
        folder=DATA/"search"
        docs=json.loads((folder/"meta.json").read_text(encoding="utf8"))[:8]
        texts=[d["title"]+" "+d["content"] for d in docs]
        with (folder/"embeddings.npy").open("rb") as f:
            if f.read(8)!=b"\x93NUMPY\x01\x00":
                raise ValueError("expected numpy v1")
            header=f.read(int.from_bytes(f.read(2),"little"))
            if b"<f4" not in header or b"768" not in header or len(texts)!=8:
                raise ValueError("missing reference vectors")
            sims=[sum(a*b for a,b in zip(vec,struct.unpack("<768f",f.read(3072)))) for vec in self.encode(texts)]
        print("reference cosine",sims,flush=True)
        if min(sims)<.99:
            raise ValueError("reference mismatch")
        return sims


if __name__=="__main__":
    Encoder().verify()
