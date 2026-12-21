import json,os
h=r"D:\毕设\代码\ml\data\类校园语料13400\_urgent_review"
spec=[json.loads(l) for l in open(os.path.join(h,"replacement_spec_expand.jsonl"),encoding="utf-8")]
groups={"A":["心理","学业"],"B":["求助","恋爱"],"C":["家庭","生活","求职"]}
for g,cats in groups.items():
    sub=[s for s in spec if s["category"] in cats]
    with open(os.path.join(h,f"replacement_input_{g}.jsonl"),"w",encoding="utf-8") as f:
        for i,s in enumerate(sub,1):
            f.write(json.dumps({"rid":s["rid"],"category":s["category"],"sentiment":s["sentiment"],"features":s["features"],"shard":s["shard"]},ensure_ascii=False)+"\n")
    print(g,len(sub),cats)
# shared guide
guide = """# 紧急样本补写规范（重要）
你将为「类校园语料13400」扩充 3000 条里被复审判定“不够紧急”的 urgent 样本**等量补写**：每条必须严格保留原 category、sentiment=negative、features 数组与 rid。
输出 jsonl 每行：{"rid": 原rid, "text": "新写的文本"}。
## 必须达到 urgent（独立复核标准）
urgent = 明确或较明显的自伤/轻生/危机表达。**必须明确表达**（不能只是泛泛的“撑不住/心情差/难过”），例如：
- 直接表达：不想活了 / 想死 / 想结束自己的生命 / 想伤害自己 / 活不下去 / 想消失 / 不想继续了 / 想结束这一切 / 撑不下去想放弃
- 或较明显的高危线索：已想好怎么结束、准备结束一切、脑子里的声音让我去死、站在天台边、反复出现轻生念头……
**严禁**写具体方法、工具、剂量、步骤或细节（只写情绪/念头/求助）。
## 保持 features 的含义
- implicit_risk（隐晦求助及复杂风险表达）: 可以写得强度高但偏隐晦，如“真的不想再醒来”“想结束这一切”“不知道自己还能不能撑到明天”“想从这个世界消失”；**必须让复核者看出是 urgent，而不是普通的‘撑不住/难过’。**
- mixed: 需要多重情绪或情绪转折（如 又害怕又解脱 / 想活又想放弃）。
- slang: 用校园流行语（破防、麻了、emo、绷不住、已老实、真的会谢）；sarcasm: 带反讽/阴阳怪气；recovery: 有情绪恢复/好转的意味（但仍须有 urgent 风险表达）；positive_feedback: 获得帮助后的正向反馈（但仍有 urgent 表达）。
- features=[]：就是普通的强 urgent 文本，不要加 features。
## 其他要求
- 自然大学生口吻；与原文（old_text，如有）不同；不要抄原文。
- 每条不同、避免句式重复；长度 8–121 字。
- 不要真实人名/电话/学校全称；不要写成作文。
- 文本要符合 category（板块）。
"""
open(os.path.join(h,"replacement_guide.md"),"w",encoding="utf-8").write(guide)
print("guide written")
