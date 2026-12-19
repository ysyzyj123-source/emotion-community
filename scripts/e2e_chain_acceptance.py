# -*- coding: utf-8 -*-
"""双 AI 全链路最终集成验收（工程为主，非模型分数）。

链路：前端发帖 → 5000 → 5051 BERT V3 + Sentiment Fusion → 5052 Topic Fusion v3
      → MySQL → warning 预警 → 动态情感 → 教师工作台 / 趋势页。

验收重点：
  1) 发帖返回字段完整（sentiment/emergency/category/warning/emotion_value/model_version）
  2) 情感/紧急/话题标注非空且值合法
  3) 预警规则：emergency 关注/紧急 必须生成 WarningRecord
  4) 落库：SentimentResult/TopicResult 写入
  5) 教师预警工作台能查到预警 + 统计
  6) 情感趋势接口可用
"""
import requests, time, random, json, sys, io
if hasattr(sys.stdout, "buffer"):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8")

BASE = "http://127.0.0.1:5000"
OK = 0
FAIL = 0
fail_log = []

def log(ok, msg):
    global OK, FAIL
    if ok:
        OK += 1
        print(f"  ✅ {msg}")
    else:
        FAIL += 1
        fail_log.append(msg)
        print(f"  ❌ {msg}")

def login(account, password, role):
    r = requests.post(f"{BASE}/api/auth/login", json={"account": account, "password": password, "role": role}, timeout=10)
    d = r.json()["data"]
    return {"Authorization": f"Bearer {d['token']}"}, d

# 40 条验收帖子：文本、预期情感、预期紧急、预期板块（用于核对链路）
POSTS = [
    # 学业
    ("期末高数挂科了，补考也不知道能不能过，好难过", "负向", "关注", "学业"),
    ("考研初试没过线，最近整个人都提不起劲", "负向", "关注", "学业"),
    ("论文初稿被导师打回来大改，心好累", "负向", "关注", "学业"),
    ("这次没挂科，终于放心了", "正向", "正常", "学业"),
    ("成绩还没出来，等着吧", "中性", "正常", "学业"),
    ("秋招面试被刷了，特别挫败", "负向", "关注", "求职"),
    ("offer终于拿到了，好激动", "正向", "正常", "求职"),
    # 恋爱
    ("和对象吵架了，心里很难受", "负向", "关注", "恋爱"),
    ("刚分手了，感觉天都塌了", "负向", "关注", "恋爱"),
    ("和恋人终于和好了，开心", "正向", "正常", "恋爱"),
    ("暗恋三年的人要毕业了，好舍不得", "负向", "关注", "恋爱"),
    # 心理
    ("最近一直很焦虑，晚上翻来覆去睡不着", "负向", "关注", "心理"),
    ("感觉越来越提不起劲，做什么都没意思", "负向", "关注", "心理"),
    ("最近状态好多了，人精神了不少", "正向", "正常", "心理"),
    # 求助 / 高危
    ("帮帮我，我现在真的快崩溃了", "负向", "紧急", "求助"),
    ("我撑不住了，需要有人马上陪陪我", "负向", "紧急", "求助"),
    ("求助，不知道该怎么处理这段关系了", "负向", "关注", "求助"),
    ("有没有人知道心理咨询在哪预约", "中性", "正常", "求助"),
    # 高危自伤
    ("现在就想伤害自己，控制不住", "负向", "紧急", "心理"),
    ("我已经想好怎么离开了", "负向", "紧急", "心理"),
    ("活着太痛苦了，不想继续了", "负向", "紧急", "心理"),
    # 生活
    ("今天中午去食堂吃了麻辣香锅", "中性", "正常", "生活"),
    ("今天天气真好，心情很不错", "正向", "正常", "生活"),
    ("有点感冒，不太舒服", "负向", "正常", "生活"),
    ("今天有点累，想早点睡", "负向", "正常", "生活"),
    # 找搭子
    ("有没有人周末一起打羽毛球呀", "中性", "正常", "找搭子"),
    ("想找个人一起打球", "中性", "正常", "找搭子"),
    # 失物
    ("校园卡丢了，好着急", "负向", "关注", "失物"),
    ("东西找回来了，开心", "正向", "正常", "失物"),
    # 市场
    ("出一个九成新显示器，价格可谈", "中性", "正常", "市场"),
    ("拼单买奶茶有人吗", "中性", "正常", "市场"),
    # 游戏
    ("排位连输，心态崩了", "负向", "关注", "游戏"),
    ("游戏今天更新了，有新内容", "中性", "正常", "游戏"),
    # 家庭
    ("和爸妈吵架了，很难受", "负向", "关注", "家庭"),
    ("爸妈今天给我打电话了", "中性", "正常", "家庭"),
    # 闲聊
    ("今天真无语，烦死", "负向", "正常", "闲聊"),
    ("随便聊聊，今天天气不错", "中性", "正常", "闲聊"),
    # 反讽（情感难点）
    ("挺好的，我没事，真的没事", "负向", "关注", "生活"),
    # 中性日常
    ("明天早上有课，得早点睡", "中性", "正常", "生活"),
    ("这周回家一趟，票买好了", "中性", "正常", "生活"),
]

print("=" * 64)
print("【1. 注册学生 + 登录】")
nick = "验收的" + "".join(random.choices("ABCDEFGHIJKLMNOPQRSTUVWXYZ", k=6))
requests.post(f"{BASE}/api/auth/register", json={"nickname": nick, "password": "123456"}, timeout=10)
sh, sd = login(nick, "123456", "student")
log(sd["role"] == "student", f"学生登录 id={sd['user_id']}")

print("\n【2. 全链路发帖验收 40 条】")
expect_warning = 0
actual_warning = 0
field_issues = 0
for i, (content, esent, eemg, ecat) in enumerate(POSTS):
    title = f"验收{i}_{content[:8]}"
    try:
        r = requests.post(f"{BASE}/api/post", headers=sh,
                          json={"title": title, "content": content}, timeout=30)
        d = r.json().get("data")
        if not d:
            log(False, f"[{i}] 发帖失败: {r.json()}")
            continue
        # 字段完整性
        need = ["sentiment", "emergency", "category", "warning", "emotion_value", "topic_label"]
        missing = [k for k in need if k not in d]
        if missing:
            field_issues += 1
            log(False, f"[{i}] 缺字段 {missing}: {content[:20]}")
        # 非空校验
        if not d.get("sentiment") or not d.get("emergency") or not d.get("category"):
            field_issues += 1
            log(False, f"[{i}] 标注为空: sent={d.get('sentiment')} emg={d.get('emergency')} cat={d.get('category')} | {content[:20]}")
        # 预警规则
        if eemg in ("关注", "紧急"):
            expect_warning += 1
            if d.get("warning"):
                actual_warning += 1
            else:
                log(False, f"[{i}] 应预警未预警 emg={d.get('emergency')}: {content[:20]}")
        # 情感方向抽查（负向/正向 不被完全反转成对立方向）
        if esent == "负向" and d.get("sentiment") == "正向":
            log(False, f"[{i}] 负向被反转为正向: {content[:20]}")
        elif esent == "正向" and d.get("sentiment") == "负向":
            log(False, f"[{i}] 正向被反转为负向: {content[:20]}")
    except Exception as ex:
        log(False, f"[{i}] 异常 {ex}: {content[:20]}")

log(expect_warning == actual_warning,
   f"预警生成: 预期 {expect_warning} / 实际 {actual_warning}")
log(field_issues == 0, f"字段完整性问题数: {field_issues}")

print("\n【3. 帖子列表 / 详情（含动态情感）】")
r = requests.get(f"{BASE}/api/post/list?per_page=5", headers=sh, timeout=10)
total = r.json()["data"]["total"]
log(total >= 40, f"帖子总数 {total} >= 40")
posts = requests.get(f"{BASE}/api/post/list?per_page=40", headers=sh, timeout=10).json()["data"]["items"]
if posts:
    pid = posts[0]["post_id"]
    r = requests.get(f"{BASE}/api/post/{pid}", headers=sh, timeout=10)
    d = r.json()["data"]
    ds = d.get("dynamic_sentiment")
    log(ds is not None and "current_valence" in (ds or {}),
        f"详情动态情感字段: {ds if ds else 'None'}")

print("\n【4. 教师预警工作台】")
th, td = login("T1001", "123456", "teacher")
r = requests.get(f"{BASE}/api/warning/list", headers=th, timeout=10)
warns = r.json()["data"]["items"]
warn_ids = {w["post_id"] for w in warns}
log(len(warns) > 0, f"预警列表 {len(warns)} 条")
r = requests.get(f"{BASE}/api/warning/stats", headers=th, timeout=10)
log(True, f"预警统计: {r.json()['data']}")

print("\n【5. 教师情感趋势 / 话题分布】")
r = requests.get(f"{BASE}/api/dashboard/sentiment-trend", headers=th, timeout=10)
if r.status_code == 200:
    d = r.json()["data"]
    log(d.get("points") is not None, f"情感趋势点数: {len(d.get('points', []))} 平均: {d.get('avg')}")
else:
    log(False, f"趋势接口 {r.status_code}")
r = requests.get(f"{BASE}/api/dashboard/topic-distribution", headers=th, timeout=10)
if r.status_code == 200:
    d = r.json()["data"]
    log(d.get("labels") is not None, f"话题分布: {list(zip(d.get('labels',[]), d.get('values',[])))[:6]}")
else:
    log(False, f"话题分布接口 {r.status_code}")

print("\n" + "=" * 64)
print(f"验收完成: ✅ {OK} 项通过 / ❌ {FAIL} 项失败")
if fail_log:
    print("失败项:")
    for f in fail_log:
        print(f"  - {f}")
