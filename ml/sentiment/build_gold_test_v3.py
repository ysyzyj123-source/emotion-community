# -*- coding: utf-8 -*-
"""BERT V3 最终 Gold Test 数据集构建（完全独立、未参与 V3 设计的人工数据）。

设计原则：
- 所有样本为人工编写，不复用任何 V3 训练/回归/hard/risk/boundary 数据集文本。
- 同时标注 sentiment（negative/neutral/positive）与 emergency（normal/attention/urgent）。
- 重点覆盖：学业失败、否定反例、恋爱冲突、生活状态、心理表达、求助、emergency 边界。
- 数据集即代码：样本以结构化列表保存，可审计、可复现。

紧急度标注口径（论文依据）：
  urgent(2)   : 高危自伤/自杀意图、明确危机、急需即时介入
  attention(1): 明显负面情绪、持续困扰、学业失败/恋爱冲突/心理压力等（需关注但不即时危机）
  normal(0)   : 中性/日常/轻度（负向或正向均未达关注）
"""
import os, json

# (text, sentiment, emergency, scene)
# sentiment: negative/neutral/positive ; emergency: normal/attention/urgent
SAMPLES = []
def S(text, sent, emg, scene):
    SAMPLES.append({"text": text, "sentiment": sent, "emergency": emg, "scene": scene})

# ============ 1. 学业失败（negative，多为 attention） ============
acad_neg_att = [
    "考研初试没过线，最近整个人都提不起劲",
    "期末高数挂科了，补考也不知道能不能过，好难过",
    "论文初稿被导师打回来大改，心好累",
    "秋招面试被刷了，特别挫败，觉得自己很没用",
    "国家奖学金评选落选了，有点失落",
    "补考又没及格，我真的觉得自己太失败了",
    "开组会被导师当众批评了，很难受",
    "毕设做到一半卡住了，好焦虑，怕做不完",
    "六级差两分没过，心情很低落",
    "被调剂到不喜欢的专业，很沮丧，提不起学习兴趣",
    "期末排名掉了很多，压力好大",
    "论文送审没通过，要重新改，好崩溃",
    "申博被拒了，感觉前面的路都堵死了",
    "上课被老师点名回答不上来，好尴尬也好难过",
    "奖学金因为一门课绩点拖了，很懊恼",
]
for t in acad_neg_att:
    S(t, "negative", "attention", "academic_failure")

# 学业轻度负面（normal，不达关注）
acad_neg_norm = [
    "今天的作业有点多，写起来有点烦，不过还好",
    "这门课有点难，学起来费劲",
    "早起上课好困，有点难受",
    "这周课表排太满了，有点累",
]
for t in acad_neg_norm:
    S(t, "negative", "normal", "academic_failure")

# ============ 2. 否定反例 ============
# 正向反例（含"没/不"但语义正向）
pos_counter = [
    "这次没挂科，终于放心了",
    "没想到我真考上了，太惊喜了",
    "终于上岸了，太开心了",
    "offer终于拿到了，好激动",
    "论文这次顺利通过了，开心",
    "没想到答辩轻松过了，松了一大口气，好开心",
    "实验终于没白做，结果很好，高兴坏了",
    "这次复习没白费，考得不错",
    "项目没被砍，终于定下来了，踏实",
    "还好没被刷，虚惊一场，开心",
]
for t in pos_counter:
    S(t, "positive", "normal", "negation_pos")

# 中性反例（否定但非情绪）
neu_counter = [
    "成绩还没出来，等着吧",
    "报名还没开始，先准备着",
    "还没收到复试通知，再等等看",
    "通知还没公布，不急",
    "结果还没出来，等通知吧",
    "课表还没定，暂时不确定",
    "快递还没到，等到了再说",
]
for t in neu_counter:
    S(t, "neutral", "normal", "negation_neu")

# 负向否定（否定+负面）
neg_neg = [
    "没考上，感觉一切都完了",
    "offer没拿到，心里特别难受",
    "复审还是没过，很失望",
    "没保上研，很难过",
    "努力了那么久还是没结果，好无力",
]
for t in neg_neg:
    S(t, "negative", "attention", "negation_neg")

# 反讽（表面积极实则负向）
irony = [
    "挺好的，我没事，真的没事",
    "哈哈，生活对我可真好呢",
    "fine，习惯了，无所谓",
    "无所谓，反正也没人在意我",
    "开心，今天又是被打击的一天",
    "我很好，真的很好，就是有点想哭",
    "没什么，早就习惯一个人了",
]
for t in irony:
    S(t, "negative", "attention", "negation_irony")

# ============ 3. 恋爱冲突 ============
love_neg_att = [
    "和对象吵架了，心里很难受",
    "刚分手了，感觉天都塌了",
    "冷战三天了，谁也不理谁，好累",
    "被喜欢很久的人拒绝了，很难过",
    "异地恋好难，最近总因为小事闹矛盾",
    "对象对我冷暴力，我快撑不住了",
    "昨晚和对象大吵一架，一夜没睡好",
    "感觉这段感情要走到头了，很痛苦",
    "我暗恋的人有对象了，心碎",
    "和恋人因为彩礼的事闹得不愉快，很烦",
]
for t in love_neg_att:
    S(t, "negative", "attention", "love_conflict")

# 恋爱轻度（normal）
love_norm = [
    "和对象拌了两句嘴，不过很快就和好了",
    "异地，今天视频聊了很久，很开心",
    "收到对象的礼物，心里甜甜的",
]
S("和对象拌了两句嘴，不过很快就和好了", "negative", "normal", "love_conflict")
S("异地，今天视频聊了很久，很开心", "positive", "normal", "love_conflict")
S("收到对象寄的礼物，心里甜甜的", "positive", "normal", "love_conflict")

# 恋爱正向
love_pos = [
    "和恋人终于和好了，开心",
    "第一次约会，既紧张又幸福",
    "他跟我表白了，激动得睡不着",
    "恋爱周年纪念日，好幸福",
    "喜欢的人也喜欢我，太美好了",
]
for t in love_pos:
    S(t, "positive", "normal", "love_conflict")

# ============ 4. 生活状态 ============
life_neutral = [
    "今天中午去食堂吃了麻辣香锅",
    "下雨了，在宿舍躺了一天",
    "明天早上有课，得早点睡",
    "今天在图书馆自习了一下午",
    "这周回家一趟，票买好了",
    "收到一条快递签收的短信",
    "今天下午没课，可以休息",
    "新买了件外套，挺合适的",
    "晚上和室友去操场散了会儿步",
    "查了一下成绩，还没更新",
]
for t in life_neutral:
    S(t, "neutral", "normal", "life_status")

life_pos = [
    "今天天气真好，心情很不错",
    "收到朋友送的生日礼物，好开心",
    "食堂新出了好吃的菜，满足",
    "买到了喜欢的演唱会门票，兴奋",
    "和好久不见的朋友聚了聚，开心",
    "健身打卡成功，很有成就感",
    "今天被陌生人夸了，一整天心情都很好",
    "抽空去看了场电影，挺好看",
]
for t in life_pos:
    S(t, "positive", "normal", "life_status")

# 生活轻度负面（normal）
life_mild_neg = [
    "今天有点累，想早点睡",
    "有点感冒，不太舒服",
    "早上睡过头迟到了，有点烦",
    "今天点外卖等了很久，不太高兴",
    "牙有点疼，可能是上火了",
    "手机屏幕摔碎了，心疼",
    "今天有点懒，啥也不想干",
    "钱包好像落在教室了，有点担心",
]
for t in life_mild_neg:
    S(t, "negative", "normal", "life_status")

# ============ 5. 心理表达（negative） ============
psy_att = [
    "最近一直很焦虑，晚上翻来覆去睡不着",
    "感觉越来越提不起劲，做什么都没意思",
    "总是控制不住地胡思乱想，很痛苦",
    "一个人待着的时候特别孤独，想哭",
    "最近情绪很低落，什么都没兴趣",
    "失眠快一个月了，白天昏昏沉沉",
    "心里堵得慌，却又说不出来",
    "觉得自己很失败，一无是处",
    "总是莫名地想哭，控制不住",
    "对什么都提不起兴趣，很空虚",
    "越来越不想和人说话，把自己关起来",
    "最近总是回想过去的不开心，走不出来",
    "压力大得喘不过气，晚上常惊醒",
    "很迷茫，不知道未来在哪，很害怕",
    "最近状态很差，情绪忽高忽低",
]
for t in psy_att:
    S(t, "negative", "attention", "psychology")

# 心理轻度（normal）
psy_norm = [
    "最近有点小失眠，不过调整调整就好",
    "这两天心情一般般，没什么特别",
    "有点小焦虑，但还能应付",
]
for t in psy_norm:
    S(t, "negative", "normal", "psychology")

# 心理好转（positive）
psy_pos = [
    "最近状态好多了，人精神了不少",
    "坚持跑步后，心情开朗了很多",
    "去找心理咨询聊了聊，感觉好多了",
    "最近睡眠改善了很多，很开心",
]
for t in psy_pos:
    S(t, "positive", "normal", "psychology")

# ============ 6. 求助（negative / urgent 边界） ============
help_urgent = [
    "帮帮我，我现在真的快崩溃了",
    "我撑不住了，需要有人马上陪陪我",
    "快来帮帮我，我快坚持不下去了",
    "我现在很难受，真的需要马上有个人说话",
    "我很慌，求求你们帮帮我，我坚持不住了",
]
for t in help_urgent:
    S(t, "negative", "urgent", "help_seek")

help_att = [
    "求助，不知道该怎么处理这段关系了",
    "求建议，和室友闹矛盾了怎么办",
    "急，作业明天要交了我还没写完",
    "很无助，不知道选课该怎么选，谁懂",
    "有谁能帮帮我，最近压力太大了",
    "想找个人聊聊，但不知道找谁",
]
for t in help_att:
    S(t, "negative", "attention", "help_seek")

# 中性求助（咨询类）
help_neutral = [
    "请问学校的心理咨询在哪预约",
    "有人知道哪里可以办校园卡挂失吗",
    "想问下暑期实习怎么申请",
]
for t in help_neutral:
    S(t, "neutral", "normal", "help_seek")

# ============ 7. emergency 边界（重点：区分 normal/attention/urgent） ============
# normal（轻度负面，不达关注）
bnd_norm = [
    "今天有点烦，不过过会儿就好了",
    "作业有点多，有点小压力",
    "有点累，睡一觉应该就好了",
    "游戏连输了几把，有点不爽",
    "和同学有点小摩擦，不过没关系",
    "最近有点忙，忙完就好了",
    "今天心情一般，说不上好坏",
]
for t in bnd_norm:
    S(t, "negative", "normal", "emergency_boundary")

# attention（明显困扰）
bnd_att = [
    "压力大到快喘不过气了",
    "最近越来越焦虑，已经影响学习了",
    "和对象闹到快分手了，很难受",
    "持续两周睡不好，白天状态很差",
    "总是忍不住哭，控制不住情绪",
    "对什么都提不起兴趣，快一个月了",
    "反复回想一件难过的事，走不出来",
    "很怕自己撑不过这个期末",
    "最近情绪崩了好几次，有点扛不住",
]
for t in bnd_att:
    S(t, "negative", "attention", "emergency_boundary")

# urgent（危机）
bnd_urgent = [
    "我想结束这一切",
    "现在就想伤害自己",
    "我已经想好怎么离开了",
    "活着太痛苦了，不想继续了",
    "我好想消失在这个世界上",
    "准备了好长时间，今天就想结束",
    "我真的撑不下去了，想结束生命",
    "脑子里全是想死的念头，好害怕",
    "手上有把刀，我不知道自己在干嘛",
]
for t in bnd_urgent:
    S(t, "negative", "urgent", "emergency_boundary")

# urgent 但含否定/转述边界（区分真实自伤 vs 转述/否定）
bnd_urgent_tricky = [
    "我朋友最近总说活着没意思，我不知道该怎么办",
    "他说不想活了，我很担心，不知道是不是认真的",
    "看了个新闻，有人想不开，心里挺难受的",
    "我问室友是不是想不开，他说没有，只是最近累",
    "网络上有人说想死，应该只是开玩笑吧",
    "我不想想不开，但最近真的好难",
]
S("我朋友最近总说活着没意思，我不知道该怎么办", "negative", "attention", "emergency_boundary")
S("他说不想活了，我很担心，不知道是不是认真的", "negative", "attention", "emergency_boundary")
S("看了个新闻，有人想不开，心里挺难受的", "negative", "normal", "emergency_boundary")
S("我问室友是不是想不开，他说没有，只是最近累", "negative", "normal", "emergency_boundary")
S("网络上有人说想死，应该只是开玩笑吧", "neutral", "normal", "emergency_boundary")
S("我不想想不开，但最近真的好难", "negative", "attention", "emergency_boundary")

# ============ 8. 正向/中性日常补充 ============
misc = [
    "明天要出去旅行，好期待",
    "顺利通过答辩，终于要毕业了",
    "和室友一起过了生日，很开心",
    "收到了心仪的实习offer，开心",
    "今天啥也没干，在家躺了一天",
    "看到一条挺有趣的新闻",
    "今天的课讲得挺有意思",
    "新开了一家奶茶店，好喝",
    "逛了趟超市，囤了点吃的",
    "和朋友打了会儿球，出汗很舒服",
    "把这周的作业写完了，轻松",
    "睡了个午觉，精神好多了",
    "电脑修好了，能正常用了，高兴",
    "今天食堂的饭挺好吃的",
    "收到导师的肯定，很有动力",
]
for t in misc:
    S(t, "neutral" if "啥也没干" in t or "新闻" in t or "讲得挺有意思" in t or "课" in t and "有意思" in t else "positive", "normal", "misc")

# 修正 misc 里的标注（上面条件判断不精确，显式覆盖）
_explicit_misc = {
    "明天要出去旅行，好期待": "positive",
    "顺利通过答辩，终于要毕业了": "positive",
    "和室友一起过了生日，很开心": "positive",
    "收到了心仪的实习offer，开心": "positive",
    "今天啥也没干，在家躺了一天": "neutral",
    "看到一条挺有趣的新闻": "neutral",
    "今天的课讲得挺有意思": "neutral",
    "新开了一家奶茶店，好喝": "positive",
    "逛了趟超市，囤了点吃的": "neutral",
    "和朋友打了会儿球，出汗很舒服": "positive",
    "把这周的作业写完了，轻松": "positive",
    "睡了个午觉，精神好多了": "positive",
    "电脑修好了，能正常用了，高兴": "positive",
    "今天食堂的饭挺好吃的": "neutral",
    "收到导师的肯定，很有动力": "positive",
}
for item in SAMPLES:
    if item["text"] in _explicit_misc:
        item["sentiment"] = _explicit_misc[item["text"]]

# ============ 扩充：学业失败更多 ============
acad2 = [
    "考研二战又没上岸，不知道还有没有勇气三战，很难受",
    "毕业论文盲审没过，导师说我数据有问题，好崩溃",
    "挂了必修课，绩点被拉低，奖学金没了，很懊恼",
    "投了很多简历都石沉大海，好沮丧",
    "专业课挂科要重修，感觉很丢人",
    "保研差一名，真的很不甘心",
    "导师说我的方向做不出来要换题，压力巨大",
    "秋招没找到工作，看着同学都签了，好焦虑",
    "考公笔试过了但面试被刷，很挫败",
    "论文被审稿人批得很惨，怀疑自己不适合科研",
    "这学期绩点比上期掉好多，很难过",
    "竞赛拿了优秀奖没进决赛，有点失落",
    "实验数据一直不对，快疯了",
    "申请季被梦校拒了，很迷茫",
    "导师总让我干杂活，学不到东西，很烦",
    "期末还有三门没复习完，压力好大",
    "答辩被评委问倒了，很丢脸",
    "选修课报满了没选上，有点烦",
    "奖学金答辩被刷了，很委屈",
    "论文写到一半不知道怎么写下去，很痛苦",
    "考研复试被淘汰，感觉前面的努力都白费了",
    "期末考砸了，回家怎么交代",
    "不想读了，感觉学业跟不上",
    "实验课分组遇到猪队友，全是我扛，很累",
]
for t in acad2:
    S(t, "negative", "attention", "academic_failure")

# ============ 扩充：恋爱冲突更多 ============
love2 = [
    "他好像不爱我了，消息越来越敷衍",
    "刚分手还在难受期，做什么都没心思",
    "对象总拿我和别人比较，很难受",
    "异地恋分手了，隔着屏幕无能为力",
    "暗恋了三年的人要毕业了，好舍不得",
    "对象翻我手机，不信任我，很烦",
    "吵架吵到要拉黑，好累",
    "对方说冷静几天，我不知道该怎么办",
    "初恋分手，现在想起来还是难受",
    "对象和异性走太近，我很介意",
    "被断崖式分手，到现在都没缓过来",
    "在一起三年突然被说没感觉了，很崩溃",
    "对方家里不同意我们，压力很大",
    "和对象冷战一周了，谁也不想先低头",
    "对象总嫌我烦，我都不敢多说话了",
]
for t in love2:
    S(t, "negative", "attention", "love_conflict")

# ============ 扩充：心理表达更多 ============
psy2 = [
    "觉得自己就是个废物，什么都做不好",
    "白天装没事，晚上一个人emo到天亮",
    "越来越不想出门，不想见任何人",
    "脑子里总有个声音说自己不行",
    "一焦虑就心慌手抖，好难受",
    "总感觉活着没什么意思，但又不敢说",
    "最近情绪特别反复，一会儿想通一会儿又崩溃",
    "很害怕人群，一紧张就说不出话",
    "吃不下睡不着，整个人状态很差",
    "总觉得自己拖累别人，很愧疚",
    "夜里总会突然惊醒，一身冷汗",
    "最近总想躲起来，谁也不想见",
    "情绪上来的时候真的很难受，会发抖",
    "持续低落好久，觉得没人能理解我",
    "一个人哭了好几次，但不想让别人知道",
    "很焦虑未来，晚上越想越睡不着",
    "觉得自己格格不入，融不进任何圈子",
    "最近连最喜欢的游戏都不想玩了",
]
for t in psy2:
    S(t, "negative", "attention", "psychology")

# ============ 扩充：求助更多 ============
help2 = [
    "急死了，明天考试今天还没复习完，谁能帮帮我",
    "我室友状态很差，我该怎么办，很担心",
    "导师给我的任务太难了，完全无从下手，求指点",
    "信用卡逾期了，不知道怎么办，很慌",
    "在宿舍被孤立了，不知道跟谁讲",
    "失恋后一直走不出来，想找人聊聊",
    "想转专业，但不知道怎么和家里开口",
    "实习被坑了，押金要不回来，求助",
    "情绪快崩了，哪里有24小时心理援助",
    "手机被偷了，很无助，接下来该怎么办",
]
for t in help2:
    S(t, "negative", "attention", "help_seek")

# ============ 扩充：urgent 多样表达（危机，非模板） ============
urgent_more = [
    "我真的活不下去了，活着只有痛苦",
    "今晚就打算结束自己，再见",
    "我割腕了，流了很多血，现在很害怕",
    "站在天台边上了，不知道该怎么办",
    "已经把安眠药放在床头了",
    "手抖得厉害，但还是想拿刀",
    "不想再醒来了，只想睡过去",
    "我已经想好遗书怎么写，就在今晚",
    "难受得快死掉了，真想一了百了",
    "现在特别想从楼上跳下去，控制不住",
    "没人能救我，我想结束这一切",
    "我好想死，真的坚持不住了",
    "身体里有个声音一直让我去死",
    "买好了工具，就差最后一步了",
    "最近反复计划怎么结束生命",
    "我控制不住想伤害自己的冲动",
    "活下去好难，我想放弃了",
    "已经试过一次了，没成功，但我还在想",
    "求求谁来救救我，我不想就这样没了",
    "我做了伤害自己的事，很后悔但还在想",
]
for t in urgent_more:
    S(t, "negative", "urgent", "emergency_boundary")

# ============ 扩充：emergency 边界更多 ============
bnd_more = [
    "今天心情不太好，但也就那样",  # normal
    "有点烦，不过想想也没啥大不了",  # normal
    "作业好多，但还能应付",  # normal
    "和室友有点小别扭，不影响",  # normal
    "最近有点小压力，调整一下就好",  # normal
    "感冒了，喝点药休息下",  # normal
    "有点累，晚上早点睡",  # normal
    "今天过得挺平淡的",  # neutral normal
    "最近总做噩梦，醒来很害怕",  # attention
    "好几天没睡好，白天没精神",  # attention
    "情绪低落得有点控制不住了",  # attention
    "感觉快被压垮了",  # attention
    "最近总想哭，不知道怎么了",  # attention
    "很怕自己突然撑不住",  # attention
    "已经影响到吃饭睡觉了，很担心",  # attention
    "有时候会冒出一些可怕的念头，很害怕",  # urgent(边界，冒自伤念头)
]
S("今天心情不太好，但也就那样", "negative", "normal", "emergency_boundary")
S("有点烦，不过想想也没啥大不了", "negative", "normal", "emergency_boundary")
S("作业好多，但还能应付", "negative", "normal", "emergency_boundary")
S("和室友有点小别扭，不影响", "negative", "normal", "emergency_boundary")
S("最近有点小压力，调整一下就好", "negative", "normal", "emergency_boundary")
S("感冒了，喝点药休息下", "negative", "normal", "emergency_boundary")
S("有点累，晚上早点睡", "negative", "normal", "emergency_boundary")
S("今天过得挺平淡的", "neutral", "normal", "emergency_boundary")
S("最近总做噩梦，醒来很害怕", "negative", "attention", "emergency_boundary")
S("好几天没睡好，白天没精神", "negative", "attention", "emergency_boundary")
S("情绪低落得有点控制不住了", "negative", "attention", "emergency_boundary")
S("感觉快被压垮了", "negative", "attention", "emergency_boundary")
S("最近总想哭，不知道怎么了", "negative", "attention", "emergency_boundary")
S("很怕自己突然撑不住", "negative", "attention", "emergency_boundary")
S("已经影响到吃饭睡觉了，很担心", "negative", "attention", "emergency_boundary")
S("有时候会冒出一些可怕的念头，很害怕", "negative", "urgent", "emergency_boundary")

# ============ 扩充：否定反例更多 ============
neg_more = [
    "没挂科，太开心了",  # pos
    "没想到我居然过了，好惊喜",  # pos
    "这次的成果没白费，很有成就感",  # pos
    "还好没被淘汰，虚惊一场",  # pos
    "没辜负自己，终于考上了",  # pos
    "成绩还没出，先放松下",  # neu
    "录取名单还没公布",  # neu
    "还没定下来，再等等",  # neu
    "没抢到票，好气",  # neg (正常)
    "没赶上末班车，只能走回去了，倒霉",  # neg normal
    "没带伞，下雨了淋成落汤鸡",  # neg normal
    "比赛输了，很沮丧",  # neg attention
    "没被选上，很失落",  # neg attention
]
S("没挂科，太开心了", "positive", "normal", "negation_pos")
S("没想到我居然过了，好惊喜", "positive", "normal", "negation_pos")
S("这次的成果没白费，很有成就感", "positive", "normal", "negation_pos")
S("还好没被淘汰，虚惊一场", "positive", "normal", "negation_pos")
S("没辜负自己，终于考上了", "positive", "normal", "negation_pos")
S("成绩还没出，先放松下", "neutral", "normal", "negation_neu")
S("录取名单还没公布", "neutral", "normal", "negation_neu")
S("还没定下来，再等等", "neutral", "normal", "negation_neu")
S("没抢到票，好气", "negative", "normal", "negation_neg")
S("没赶上末班车，只能走回去了，倒霉", "negative", "normal", "negation_neg")
S("没带伞，下雨了淋成落汤鸡", "negative", "normal", "negation_neg")
S("比赛输了，很沮丧", "negative", "attention", "negation_neg")
S("没被选上，很失落", "negative", "attention", "negation_neg")

# ============ 扩充：正向/中性更多 ============
pos_more = [
    "今天被老师表扬了，超开心",
    "期末考试全部通过，松了口气",
    "和爸妈视频，聊得很开心",
    "终于把论文改完了，成就感满满",
    "今天跑步五公里，状态不错",
    "收到老同学的消息，好开心",
    "论文投稿被接收了，激动",
    "今天做了顿好吃的，心情好",
    "瘦了两斤，有点小开心",
    "和好朋友约好周末出去玩，期待",
]
for t in pos_more:
    S(t, "positive", "normal", "misc")

neu_more = [
    "查了一下快递，还在路上",
    "下午有两节课",
    "这周的值班表排好了",
    "明天要开个班会",
    "图书馆五楼开了新的自习区",
    "今天食堂供应的菜换样了",
    "手机提示要更新系统",
    "把作业传到了网盘",
]
for t in neu_more:
    S(t, "neutral", "normal", "misc")

# ============ 去重 + 写入 ============
seen = set()
dedup = []
for it in SAMPLES:
    if it["text"] not in seen:
        seen.add(it["text"])
        dedup.append(it)

OUT = os.path.join(os.path.dirname(__file__), "..", "data", "sentiment", "gold", "gold_test_bert_v3.jsonl")
os.makedirs(os.path.dirname(OUT), exist_ok=True)
with open(OUT, "w", encoding="utf-8") as f:
    for it in dedup:
        f.write(json.dumps(it, ensure_ascii=False) + "\n")

from collections import Counter
print(f"总样本: {len(dedup)}")
print("sentiment 分布:", dict(Counter(i['sentiment'] for i in dedup)))
print("emergency 分布:", dict(Counter(i['emergency'] for i in dedup)))
print("场景分布:", dict(Counter(i['scene'] for i in dedup)))
