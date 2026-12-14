// FP32, BERT-base with 12 heads. Buckets contain identical lengths, no padding.
extern "C" __global__ void embed(float* x,int* ids,float* word,float* pos,float* type,int len){
    int i=blockIdx.x, j=threadIdx.x;
    x[i*768+j]=word[ids[i]*768+j]+pos[(i%len)*768+j]+type[j];
}
extern "C" __global__ void layernorm(float* x,float* residual,float* bias,float* gamma,float* beta){
    __shared__ float tmp[256];
    int i=threadIdx.x, offset=blockIdx.x*768;
    float v[3],s=0;
    for(int a=0;a<3;a++){
        int j=i+a*256;
        v[a]=x[offset+j]+(bias?bias[j]+residual[offset+j]:0);
        s+=v[a];
    }
    tmp[i]=s;__syncthreads();
    for(int k=128;k;k/=2){if(i<k)tmp[i]+=tmp[i+k];__syncthreads();}
    float m=tmp[0]/768;__syncthreads();
    s=0;
    for(int a=0;a<3;a++){v[a]-=m;s+=v[a]*v[a];}
    tmp[i]=s;__syncthreads();
    for(int k=128;k;k/=2){if(i<k)tmp[i]+=tmp[i+k];__syncthreads();}
    float scale=rsqrtf(tmp[0]/768+1e-12f);
    for(int a=0;a<3;a++){
        int j=i+a*256;
        x[offset+j]=v[a]*scale*gamma[j]+beta[j];
    }
}
extern "C" __global__ void gelu(float* x,float* bias){
    int i=blockIdx.x*256+threadIdx.x;
    float v=x[i]+bias[i%3072];
    x[i]=v*.5f*(1+erff(v*.7071067811865475f));
}
extern "C" __global__ void attention(float* out,float* q,float* k,float* v,float* qb,float* kb,float* vb,int len){
    // One warp computes one token/head. Stable online softmax.
    int id=blockIdx.x*4+threadIdx.x/32, t=id/12, j=id%12*64+threadIdx.x%32;
    int i=t*768+j;
    float a=q[i]+qb[j],b=q[i+32]+qb[j+32];
    float maxval=-1e30f,sum=0,y=0,z=0;
    for(int h=0;h<len;h++){
        int r=(t/len*len+h)*768+j;
        float dot=a*(k[r]+kb[j])+b*(k[r+32]+kb[j+32]);
        for(int step=16;step;step/=2)dot+=__shfl_xor_sync(0xffffffff,dot,step);
        dot*=.125f;
        float m=fmaxf(maxval,dot),old=expf(maxval-m),p=expf(dot-m);
        y=y*old+p*(v[r]+vb[j]);z=z*old+p*(v[r+32]+vb[j+32]);
        sum=sum*old+p;maxval=m;
    }
    out[i]=y/sum;out[i+32]=z/sum;
}
extern "C" __global__ void pool(float* out,float* x,int len){
    int i=blockIdx.x,j=threadIdx.x;
    float s=0;
    for(int k=0;k<len;k++)s+=x[(i*len+k)*768+j];
    out[i*768+j]=s/len;
}

// Weighted 3-class linear probe on normalized sentence vectors.
extern "C" __global__ void errors(float* scores,int* labels,float* weights,int n){
    int i=blockIdx.x*256+threadIdx.x;
    if(i>=n)return;
    float* s=scores+3*i;
    float m=fmaxf(fmaxf(s[0],s[1]),s[2]),total=0;
    for(int j=0;j<3;j++){s[j]=expf(s[j]-m);total+=s[j];}
    for(int j=0;j<3;j++)s[j]=weights[i]*(s[j]/total-(labels[i]==j))/n;
}
extern "C" __global__ void step(float* w,float* grad,float* velocity){
    int i=blockIdx.x*256+threadIdx.x;
    velocity[i]=.9f*velocity[i]+grad[i]+.0003f*w[i];
    w[i]-=3.f*velocity[i];
}

extern "C" __global__ void cls(float* out,float* x,int len){
    out[blockIdx.x*768+threadIdx.x]=x[blockIdx.x*len*768+threadIdx.x];
}
