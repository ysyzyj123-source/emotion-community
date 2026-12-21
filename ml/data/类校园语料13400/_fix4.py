import json,os
h=r"D:\毕设\代码\ml\data\类校园语料13400\_urgent_review"
new={
11:"休学那阵我真的以为活不下去，连遗书都写好了。复学去复诊后本来好多了，可昨晚那种想死的念头又回来了，手抖得厉害。我真的怕自己撑不过今晚。",
12:"谢谢辅导员一直陪着我，这周本来好些了，可今晚那些想死的念头又停不下来，我真的怕自己会做傻事，能不能马上来个人陪陪我？",
13:"谢谢朋友那晚来陪我，我以为自己挺过来了，可今晚想结束一切的念头又涌上来，比之前更强烈，我好害怕，能再陪我说说话吗？",
39:"谢谢她一直陪着我做咨询，本来这几天已经好多了，可刚才“不想活了”的念头又突然冲上来，我好怕自己会伤害自己，能陪陪我吗？",
}
for g in "ABC":
    p=os.path.join(h,f"replacement_out_{g}.jsonl"); lines=open(p,encoding="utf-8").read().splitlines(); changed=0
    for i,l in enumerate(lines):
        o=json.loads(l)
        if o["rid"] in new:
            o["text"]=new[o["rid"]]; lines[i]=json.dumps(o,ensure_ascii=False); changed+=1
    if changed: open(p,"w",encoding="utf-8").write("\n".join(lines)+"\n"); print(g,"changed",changed)
# build review input 4
spec={json.loads(l)["rid"]:json.loads(l) for l in open(os.path.join(h,"replacement_spec_expand.jsonl"),encoding="utf-8")}
with open(os.path.join(h,"replacement_review_input_fix.jsonl"),"w",encoding="utf-8") as f:
    for rid in new:
        s=spec[rid]; f.write(json.dumps({"rid":rid,"text":new[rid],"category":s["category"],"sentiment":s["sentiment"],"features":s["features"]},ensure_ascii=False)+"\n")
print("fix input written")
