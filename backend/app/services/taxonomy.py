"""Stable production labels. Experimental remapping is evaluation-only."""
EXPERIMENT_LABELS = {'学业':'学业压力','恋爱':'恋爱情感','失物招领':'人际关系','家庭':'家庭关系','市场':'成长困惑','求职':'就业与未来','心理':'情绪倾诉','生活':'温暖日常','游戏':'兴趣放松','找搭子':'寻找陪伴','求助':'互助求助','闲聊':'走出低谷'}
LABELS = {name:name for name in EXPERIMENT_LABELS}
DESCRIPTIONS = dict(zip(LABELS, ('考试、论文与学习交流','恋爱与亲密关系','遗失物品与寻物信息','家庭关系与思乡','二手物品交易','实习、求职与职业选择','情绪表达与心理困扰','校园日常与生活','游戏交流','寻找活动伙伴','求助与经验建议','日常聊天与交流')))

def display_label(name):
    return LABELS.get(name, name)

def route_topic(text, legacy, intent=None, emergency=None):
    # Mutually supportive intent and progress are independent of topic. The
    # original trained category must not be overridden by experimental rules.
    return legacy if legacy in LABELS else '生活'


RECOVERY_PHRASES = ('走出低谷','慢慢走出来','走出来了','重新振作','熬过来了','恢复过来','逐渐好起来','慢慢好起来','重新找回了自己')


def experimental_route_topic(text, legacy, intent=None, emergency=None):
    """Frozen failed candidate retained only for reproducible comparisons."""
    if emergency == '紧急':
        return '心理'
    if any(x in text for x in ('走出低谷','慢慢走出来','走出来了','走出了','重新振作','熬过来了','恢复过来','逐渐好起来','慢慢好起来')):
        return '闲聊'
    if any(x in text for x in ('室友矛盾','和室友吵','朋友绝交','被孤立','社交恐惧','人际关系','被排挤','友情破裂')):
        return '失物招领'
    if any(x in text for x in ('自我认同','自我价值','自卑','不知道自己是谁','成长困惑','自我怀疑','总是内耗')):
        return '市场'
    if legacy == '失物招领':
        return '求助'
    if legacy in ('市场','闲聊'):
        return '求助' if intent in ('advice','comfort') else '生活'
    return legacy if legacy in LABELS else '生活'
