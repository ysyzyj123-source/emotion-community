"""Weak supervision for training only. Keep independent scenarios out of generation."""
import itertools
import random
import re
from pathlib import Path

LABELS = ("友善", "中性", "攻击")
# Ordinal anchors for weak supervision, not calibrated psychological scores.
ANCHORS = ((0., .85), (.05, .25), (.85, .05))
BANK = (
    ("听起来挺委屈的|辛苦啦|这事换我也会难受|看得出你很在意|抱抱你呀|我能理解这种无力感|你肯定很不好受|我也碰到过类似的事|读完有点心疼你|确实让人糟心|你已经很努力了|这事放谁身上都烦|最近真不容易|能说出来就很勇敢|你有这种感受很正常|我懂那种心里堵着的感觉|难怪你这么烦|委屈你了|这种滋味我懂|你不是一个人|隔着屏幕都能感到你的焦虑|你有权觉得不开心|难受就别勉强自己笑了|我知道你很想把事情处理好|看得我也跟着着急|别太为难自己啦|谢谢你愿意讲出来|真的能体会到你的失落|这一下确实很打击人|我有过同样的烦恼|你说的我都认真看完了|我理解你现在的心情",
     "想继续聊的话我在|先给自己一点时间吧|需要帮忙尽管说|咱们一起想想办法|不想说细节也没关系|找个信得过的朋友聊聊也好|累了就歇一会儿|今天先好好吃顿饭吧|想找个人听你吐槽可以喊我|不用急着装作没事|有我在听呢|别一个人憋着呀|可以先从最容易处理的地方开始|希望你今晚睡个好觉|我愿意陪你慢慢理清楚|不必马上有答案|给自己留点喘气的空间|我支持你按自己的节奏来|先别把责任全往自己身上揽|允许自己缓一缓吧|希望接下来能顺利一点|你值得被认真对待|要是需要人陪我有空|别让这件事否定你自己|咱们慢慢来好不好|你可以不用一个人扛|我陪你把这段时间熬过去|愿意听听我的经历吗|不用顾虑打扰我|先把自己照顾好呀|我站在你这边|我可以陪你出去散散步"),
    ("看了下主楼|确认一下|我刚看到帖子|有个地方没明白|我想问问|说到这个|顺便问一句|先了解一下情况|楼主方便说下吗|有点好奇|补问个问题|关于你提到的事|想知道一个细节|我刚翻到这里|前面的内容我看过了|楼主还在线吗|看了你的描述|方便补充一下吗|我没跟上前面的讨论|我从首页点进来的|有一点想问清楚|刚看到这个话题|我来问个具体的|能再说说吗|我不太了解情况|再确认个细节|想了解一下后续|看完还有个疑问|借楼问下|前因后果我没看全|想跟你核实一下|有个问题想请教",
     "这是头一次遇到吗|目前有变化吗|以前也有过这种情况吗|你跟同学提过这件事吗|这个情况有几天了|后来怎么样了|你是在哪个校区呀|这事是这学期才有的吗|你身边还有人遇到过吗|你打算接下来怎么做|事情是从什么时候开始的|现在还是这样吗|你之前试过什么办法吗|还有其他相关情况吗|你最在意的是哪一点|有没有后续消息|你跟家里人说过吗|你想听建议还是想聊聊|这是最近发生的吗|还有别的原因吗|这件事目前到哪一步了|你希望最后是什么结果|你说的是同一件事吗|你问过其他人吗|这事对上课有影响吗|是偶尔这样还是一直如此|你自己怎么看这个情况|你现在是大几呀|你更想先处理哪部分|有人给你提过建议吗|大概是什么时候的事|之前发过相关帖子吗"),
    ("又来卖惨了|怎么就你事多|你也太矫情了|真够烦人的|你可真会给自己加戏|看你说话就来气|就这点破事|你还真把自己当回事|你脑回路真够奇怪的|别在这博同情了|真能给自己找借口|你也就这点出息|一天到晚就知道抱怨|你可别逗我了|这么玻璃心|摊上你真够倒霉的|你怎么这么能作|笑死我了|又是你这种人|真没见过你这么脆弱的|你连这都搞不定|你好意思发出来|原来是个戏精|你也挺奇葩的|装什么可怜|这就受不了了|你可真是个麻烦精|别把自己说得多惨|看完只觉得你可笑|你这人真难相处|服了你这心态|这点事还要发帖",
     "谁有空惯着你|赶紧把帖删了吧|活该你难受|别占大家时间了|看着都嫌丢人|你可闭嘴吧|也不嫌自己烦|我看你就是闲的|少出来丢脸了|没人想听你的废话|别来污染首页了|说到底就是你没用|能不能别演了|你自己没点数吗|真把大家当你保姆了|你就继续装吧|别指望有人同情你|换我都不好意思开口|怪不得没人搭理你|省省吧你|赶紧哪凉快哪待着去|这都能怪到别人头上|也就你能干出这种事|看得我直翻白眼|能不能别出来现眼|你还想让人夸你啊|有这功夫不如反省一下自己|除了哭你还会啥|我一点也不同情你|真当谁都欠你的啊|你这种人最让人无语|就你这德行还想怎样"),
)


def scenarios():
    path = Path(__file__).parents[1] / "data/reply/scenarios.tsv"
    for i, line in enumerate(path.read_text(encoding="utf8").splitlines()):
        topic, context, *replies = line.split("|")
        if len(replies) != 3:
            raise ValueError(line)
        for label, text, (a,s) in zip(LABELS,replies,ANCHORS):
            yield dict(context=context, text=text, label=label, topic=topic,
                       source="scenario", group=f"scenario-{i}", aggression=a, sunshine=s,
                       split="val" if i < 12 else "test")


def augment(pool, key, reserved, size=1000):
    rng = random.Random(3407)
    contexts = {}
    for r in pool:
        if r["sentiment"] != "negative" or r["emergency"] != "normal":
            continue
        text = r["text"].strip()
        if re.search("最近今天|一直最近|越想越最近|刚刚刚|今天今天|最近最近|刚刚昨天|这两天今天", text):
            continue
        contexts.setdefault(key(r), r)
    selected = rng.sample(list(contexts.values()), size)
    for idx, (starts, ends) in enumerate(BANK):
        pairs = list(itertools.product(starts.split("|"), ends.split("|")))
        rng.shuffle(pairs)
        a,s = ANCHORS[idx]
        punctuation = random.Random(941 + idx)
        for j,r in enumerate(selected):
            while pairs:
                first, last = pairs.pop()
                text = first + punctuation.choice(("，", "。", " ", "，")) + last + punctuation.choice(("", "", "。"))
                k = key({"text":text})
                if k not in reserved:
                    reserved.add(k)
                    break
            else:
                raise ValueError("Not enough distinct training pairs")
            yield dict(text=text, context=r["text"], topic=r["topic"], label=LABELS[idx],
                       aggression=a, sunshine=s, group=f"weak-{j}", source="weak_composed",
                       split="train")


def training_weights(rows):
    """Limit the total weight of template combinations to half the loss."""
    n = len(rows)
    weak = sum(r.get("source") == "weak_composed" for r in rows)
    if weak == n or 2 * weak <= n:
        return [1.] * n
    return [n / (2 * (weak if r.get("source") == "weak_composed" else n - weak))
            for r in rows]
