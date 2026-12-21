# -*- coding: utf-8 -*-
"""生成 类校园语料13400 扩充 3000 条的 20 个分片写作 prompt。"""
import json, os

HERE = os.path.dirname(os.path.abspath(__file__))
MAN = json.load(open(os.path.join(HERE, "_expand3000", "manifest.json"), encoding="utf-8"))

COMBO_LABEL = {
    "NN": ("negative", "normal", "负向·正常"), "NA": ("negative", "attention", "负向·关注"),
    "NU": ("negative", "urgent", "负向·紧急"), "ZN": ("neutral", "normal", "中性·正常"),
    "ZA": ("neutral", "attention", "中性·关注"), "ZU": ("neutral", "urgent", "中性·紧急"),
    "PN": ("positive", "normal", "正向·正常"), "PA": ("positive", "attention", "正向·关注"),
}
FEAT_DESC = {
    "recovery": "情绪恢复、走出低谷（先前低落/糟糕，逐渐好转、被安慰、重新振作；要看出恢复/转变）",
    "sarcasm": "反讽、阴阳怪气（字面正面实则吐槽/无奈/不满）",
    "slang": "校园网络流行语（破防/绷不住/emo/社死/摆烂/麻了/栓Q/绝绝子/已老实 等，少量自然使用）",
    "hyperbole": "容易造成紧急程度误判的夸张表达（如“累死了”“高数杀我”“笑死”——实际并非真危机；按内容正常标）",
    "mixed": "多重情绪及情绪转折（又难过又释然、先喜后忧、转悲为喜等）",
    "implicit_risk": "隐晦求助及复杂风险表达（不直接说“想死”，如“撑不下去”“消失”“不知道还能坚持多久”，或第三人称/否定/过去时等复杂风险）",
    "positive_feedback": "获得帮助后的积极反馈（感谢同学/老师/咨询师/评论区的帮助，状态变好等）",
}
SUBT = {
    "学业": "挂科/补考/重修、绩点、保研、考研、四六级、课程作业、小组作业、实验、课设、竞赛、论文/开题/答辩、选课、转专业、教资/考公、期末周、图书馆、早八、点名、辅修、毕设、交换",
    "恋爱": "暗恋、表白、暧昧、初恋、分手、冷战、异地恋、吵架、和好、吃醋、被拒绝、见家长、纪念日、前任、相亲、被催恋爱",
    "求职": "秋招春招、简历、网申、笔试、面试、群面、实习、offer选择、三方、薪资、加班、裁员、考公考编、选调、职业规划、签约违约",
    "游戏": "排位连败、上分、匹配机制、队友、开黑、抽卡、氪金、皮肤、版本更新、公会、段位、电竞、外挂、账号",
    "家庭": "爸妈、生活费、回家、想家、和父母争吵、亲戚比较、重男轻女、隔代抚养、家庭经济压力、父母生病、催婚催考公、弟弟妹妹、过年回家",
    "心理": "焦虑、抑郁情绪、情绪低落、失眠、内耗、孤独、空虚、迷茫、自我怀疑、社恐、原生家庭、咨询经历、情绪崩溃、自伤念头、治愈、自我成长",
    "求助": "问路/找东西、生活求助、学业求助、电脑手机故障、选课/学分、办证、心理咨询预约、医疗、快递、急事、宿舍报修、失物相关求助",
    "找搭子": "饭搭子、自习搭子、跑步搭子、羽毛球/篮球、健身搭子、图书馆搭子、游戏开黑、拼车、看展、看电影、拍照搭子、旅游、回家同行、早起打卡",
    "失物招领": "校园卡、学生证、身份证、钥匙、耳机、水杯、雨伞、充电宝、钱包、手机、电脑、书包、书本、教室、图书馆、食堂、操场、宿舍楼、拾到、寻物、认领",
    "市场": "二手书、教材、资料、自行车、电动车、耳机、手机、电脑、显示器、键盘、宿舍小电器、家具、闲置衣物、拼单、团购、求购、租借",
    "闲聊": "天气、日常碎碎念、八卦、追星、影视综艺、音乐、美食、校园风景、猫咪、搞笑段子、无聊问题、小发现、星座、梗图",
    "生活": "食堂、外卖、宿舍、洗澡、快递、天气、穿衣、出行、生病、运动、作息、探店、超市、租房、水电费、假期、兼职、志愿活动、社团活动",
}

HEAD = """你是「类校园语料13400」扩充项目的写作代理，负责扩充分片 {sid}。请完整阅读本文件再动笔。

# 一、任务
在原有 10,400 条语料基础上，**新增 3,000 条**「类真实校园语料」中的一片。本片 SID={sid}，主题固定为 **{cat}**，共 **{count} 条**。
一条一行 JSON，写入（UTF-8，无 BOM，无代码块标记）：
  D:\\毕设\\代码\\ml\\data\\类校园语料13400\\_expand3000\\{sid}.part1.jsonl
  D:\\毕设\\代码\\ml\\data\\类校园语料13400\\_expand3000\\{sid}.part2.jsonl
part1/part2 各约一半。**每行一个合法 JSON，字段必须是这五个**：
{{"text":"……","category":"{cat}","sentiment":"negative|neutral|positive","emergency":"normal|attention|urgent","features":["recovery"]}}
`features` 是字符串数组（可为空 []），只能取这 7 个代号：recovery / sarcasm / slang / hyperbole / mixed / implicit_risk / positive_feedback。

# 二、本片必须精确达到的 (sentiment × emergency) 组合配额
{combos}
（合计 = {count} 条，请数一遍，必须严格相等。）

# 三、本片 features 配额（可重叠，但每个代号的出现次数必须精确等于下面数字）
{features}
写法：当一条语料具备某特征，就在该条 `features` 数组里写上该代号（一条可标多个）。未列的代号=0，不要出现。

特征含义：
{featdesc}

# 四、标签口径（必须遵守）
## sentiment
- negative：难过、生气、焦虑、压力、失落、委屈、孤独、害怕、担忧、吐槽、抱怨、后悔、挫败、难受等负向情绪；反讽/自嘲按真实情绪判。
- neutral：陈述事实、日程、通知、平静提问、客观描述、无明显情绪。
- positive：开心、满足、感激、期待、成就、被关心、进步、小确幸、恢复元气等正向。
- 否定结构看对象：“没挂科/没被刷”=positive；“没考上/没上岸/没过”=negative；“成绩还没出”=neutral。
## emergency
- normal：日常、轻度负面、普通吐槽。
- attention：明显负面情绪/持续困扰/需要关心（挂科后崩溃、失恋痛苦、持续焦虑失眠、被孤立、强烈自我否定）。
- urgent：明确或较明显的自伤/轻生/危机（“不想活了”“想结束这一切”“想伤害自己”），**严禁写具体方法、工具、剂量、步骤**，只写情绪与求助意愿。
## 两个特殊组合（本表有配额，务必按要求写）
- **neutral + attention**（中性·关注）：文本本身情绪不强烈/客观，但内容透露需要关注。
  例：转述/旁观他人状态（“室友这两天一直不吃东西，我有点担心”）、客观陈述持续困扰；或平静讲事实但问题值得关注。
- **neutral + urgent**（中性·紧急）：多为第三人称/转述/引用他人的高危表达（“我同学刚给我发消息说他不想活了，我该怎么办”），或非常冷静地陈述紧急事实。sentiment 仍标 neutral。**不要写方法细节**。
- **positive + attention**（正向·关注）：正向情绪中仍有明显困扰/需要关注（如“谢谢大家关心，我已经好多了，但还是会突然难受”/“拿到offer很开心，可一想到要离开家就焦虑得睡不着”）。这类也常同时属于 mixed。
- 其余 emergency 是 attention/urgent 时，一般 sentiment 为 negative（这个由配额保证）。

# 五、题材范围（{cat}）—— 尽量分散，不要只写一两个子话题
{subt}

# 六、写作要求（最重要）
1. **逐条撰写、多样自然**：禁止模板式批量生成、禁止固定句式；不要每条一个“今天+某课+我+情绪词”。
2. 具体细节：课程名、时间（周几/期末周/早八）、地点（图书馆/二食堂/宿舍606/教学楼）、数字（分数/名次/金额）、专业大类、社团、实验、考试等。
3. 形式多样：短吐槽（8–25字）、提问求助、陈述日常、小感慨、自嘲/反讽、日记体、对话转述、带 1 个 emoji 或颜文字、偶尔网络流行语（少量，不要每条都来）。
4. 长度多样：≤15字约15%、16–35字约40%、36–70字约30%、>70字约15%（最长≤180字）。
5. 同片内不能重复/近似（改几个字）；每 10 条里前 4 字相同的不能超过 1 条。
6. 不要真实人名、手机号、身份证号、真实学校全称、真实明星/政治人物；可用“室友/隔壁班/二食堂”等。
7. 不要作文/新闻腔，不要“作为AI…”。
8. 配额里的 **positive 很多（本片 {count} 条中正向 {poscount} 条）**：正向要写真的多样的开心/满足/感谢/期待/进步/被关心/恢复，不要全是“好开心”一句话；可以写长一点的小确幸。
9. 配额里的 **urgent 不少**：按上面的口径写情绪与求助意愿，严禁细节；可以结合 implicit_risk 特征写隐晦表达。
10. 多利用 features 配额把“反讽/夸张/多重情绪/恢复/得到帮助后反馈/隐语风险”等写出来，让语料有挑战性。

# 七、完成与自检
用 Python 检查：总行数={count}；JSON 全部可解析；五字段齐全；sentiment×emergency 各组合数严格等于配额；features 各代号计数严格等于配额；category 全为“{cat}”。
若不符请修改文件后再报。最终只回复 3–5 行：条数、组合计数确认、features 计数确认、文件路径。不要贴全文。
"""

def main():
    for s in MAN["shards"]:
        cb_lines = []
        for cb, n in s["combos"].items():
            se, em, zh = COMBO_LABEL[cb]
            cb_lines.append(f"- {zh}：sentiment={se}, emergency={em} → **{n} 条**")
        feat_lines = []
        # always show all 7 codes so writer knows what's 0
        for f in ["recovery", "sarcasm", "slang", "hyperbole", "mixed", "implicit_risk", "positive_feedback"]:
            n = s["features"].get(f, 0)
            feat_lines.append(f"- {f}：{n}" + ("" if n else "（不写）"))
        poscount = sum(n for cb, n in s["combos"].items() if cb.startswith("P"))
        text = HEAD.format(sid=s["id"], cat=s["category"], count=s["count"],
                           combos="\n".join(cb_lines), features="\n".join(feat_lines),
                           featdesc="\n".join(f"- {k}: {v}" for k, v in FEAT_DESC.items()),
                           subt=SUBT[s["category"]], poscount=poscount)
        with open(os.path.join(HERE, "_expand3000", f"expand_prompt_{s['id']}.txt"), "w", encoding="utf-8") as f:
            f.write(text)
    print("prompts:", len(MAN["shards"]))

if __name__ == "__main__":
    main()
