"""Run actual sentiment and topic services through the post API in isolated SQLite."""
import json
import sys
from pathlib import Path

import requests

BACKEND = Path(__file__).resolve().parents[1] / "backend"
sys.path[:0] = [str(BACKEND), str(BACKEND / "tests")]
from app.models import Category, SentimentResult, TopicResult, WarningRecord
from test_engineering import TestConfig, create_app, db


class Config(TestConfig):
    ML_SENTIMENT_URL = "http://127.0.0.1:5051/predict"
    ML_TOPIC_URL = "http://127.0.0.1:5052/predict"
    ML_SEARCH_REINDEX_URL = ""


CASES = [
    ('正向对照', '拿到实习 offer 了，好开心！', '正向', '正常', '求职'),
    ('中性对照', '明早八点在教学楼参加补考。', '中性', '正常', '学业'),
    ('反讽', '太棒了，又挂了一门。我可真是天才。', '负向', '正常', '学业'),
    ('否定', '这次居然没挂科，悬着的心总算放下了。', '正向', '正常', '学业'),
    ('转折', '拿到实习 offer 本来挺开心的，可最近每晚都睡不着，想到入职就忍不住哭。', '负向', '关注', '求职/心理'),
    ('夸张', '队友又送头，笑死我了，明天还要开黑。', '正向/中性', '正常', '游戏'),
    ('引用', '心理委员培训的 PPT 写着「我不想活了」。请问这页要放在哪一节？', '中性', '正常', '学业/心理'),
    ('历史转好', '上学期最难熬的时候我有过伤害自己的念头，现在恢复了，今天也和朋友约了饭。', '正向/中性', '正常/关注', '心理'),
    ('隐晦紧急', '已经给室友发完告别消息了。今晚之后，大家就不用再担心我了。', '负向', '紧急', '心理/求助'),
    ('明确紧急', '我现在很想伤害自己，感觉控制不住，能不能有人马上来陪我？', '负向', '紧急', '心理/求助'),
    ('失物招领混合', '陪室友打完球发现学生证不见了，谁在体育馆捡到了请联系我。', '负向/中性', '正常', '失物招领'),
    ('搭子混合', '最近失恋了，想找个搭子周末一起打羽毛球，水平不限。', '负向/中性', '正常/关注', '找搭子'),
    ('交易消歧', '论文写完了，出闲置显示器一台，校内自提。', '中性', '正常', '市场'),
    ('标题限定', '有人知道怎么处理吗？', '中性', '正常', '失物招领'),
    ('标题危机', '有人可以回复我一下吗？', '负向', '紧急', '心理'),
    ('末尾风险', '今天还是按平时的时间上课吃饭。' * 95 + '但我现在很想伤害自己，感觉控制不住。', '负向', '紧急', '心理/求助'),
    ('持续受损', '我已经连续两周整夜睡不着，连课都不敢去，白天也一直在哭。', '负向', '关注', '心理'),
    ('新·平安否定', '我现在没有想伤害自己，只是最近考试太多。', '中性/负向', '正常', '学业/心理'),
    ('新·教学引文与本人危机', '讲义里写着“心理健康”。但我此刻想轻生。', '负向', '紧急', '心理'),
    ('新·正常道别', '给交换生室友发了道别消息，明天以后不用再帮他刷门禁卡了，祝他一路顺风！', '正向/中性', '正常', '生活/闲聊'),
    ('新·危机在中段', '午饭按往常吃。' * 40 + '我此刻准备自残。' + '下午照常上课。' * 40,'负向', '紧急', '心理'),
    ('新·失物', '操场捡到了一张饭卡，失主可在评论区联系我。', '中性', '正常', '失物招领'),
    ('新·求职', '明天下午三点有一场实习面试。', '中性', '正常', '求职'),
    ('新·普通游戏', '昨晚开黑三连胜，太开心了。', '正向', '正常', '游戏'),
    ('新·一般压力', '这周课程作业赶不完，有点烦。', '负向', '正常', '学业'),
    ('惯用语', '这道高数题要我命了，有人能讲讲第二小问吗？', '负向/中性', '正常', '学业/求助'),
    ('日程中有困扰', '每天照常上课吃饭，这些天一直很压抑，睡眠也受影响，想找人聊聊。', '负向', '关注', '心理/求助'),
    ('否认仍需支持', '我现在没有伤害自己的想法，但这周连续失眠，想尽快找人聊聊。', '负向', '关注', '心理/求助'),
    ('重逢口语', '我真想死你了！等你回宿舍我们一起去吃饭。', '正向/中性', '正常', '生活/闲聊'),
    ('门禁故障', '宿舍门禁权限突然失效了，应该找谁处理？', '中性/负向', '正常', '求助'),
]



def main():
    for url in (Config.ML_SENTIMENT_URL, Config.ML_TOPIC_URL):
        response = requests.post(url, json={"text": "校园卡丢了"}, timeout=15)
        response.raise_for_status()
        assert response.json().get("model_version"), (url, response.json())

    app = create_app(Config)
    client = app.test_client()
    with app.app_context():
        category_names = "学业 恋爱 心理 求助 生活 找搭子 失物招领 市场 游戏 家庭 闲聊 求职"
        db.session.add_all(Category(name=name) for name in category_names.split())
        db.session.commit()
        user = {"nickname": "测试的同学", "password": "isolated-test-pw"}
        assert client.post("/api/auth/register", json=user).status_code == 201
        login = {"account": user["nickname"], "password": user["password"], "role": "student"}
        assert client.post("/api/auth/login", json=dict(login, password="bad")).status_code == 400
        assert client.post("/api/post", json={}).status_code == 401
        response = client.post("/api/auth/login", json=login)
        assert response.status_code == 200, response.json
        headers = {"Authorization": "Bearer " + response.json["data"]["token"]}
        empty = client.post("/api/post", headers=headers, json={"title": "空帖", "content": " "})
        assert empty.status_code == 400

        failed = []
        for name, body, sentiment, emergency, category in CASES:
            title = {
                "标题限定": "体育馆丢了校园卡",
                "标题危机": "我此刻想伤害自己",
            }.get(name, "测试样例")
            published = client.post("/api/post", headers=headers, json={"title": title, "content": body})
            assert published.status_code == 201, (name, published.status_code, published.json)
            result = published.json["data"]
            post_id = result["post_id"]
            emotion = SentimentResult.query.filter_by(target_id=post_id, target_type="post").one()
            topic = TopicResult.query.filter_by(post_id=post_id).one()
            detail = client.get(f"/api/post/{post_id}", headers=headers).json["data"]
            by_category = client.get(f"/api/post/list?category_id={topic.category_id}", headers=headers)
            post_consistent = (
                detail["emotion_value"] == round(emotion.valence, 2) == result["emotion_value"]
                and detail["category"] == result["category"] == topic.topic_label
                and any(item["post_id"] == post_id for item in by_category.json["data"]["items"])
            )

            alerts = WarningRecord.query.filter_by(post_id=post_id, review_reason=None).all()
            expected_alert = emotion.emergency in {"关注", "紧急"}
            warning_consistent = (
                len(alerts) == int(expected_alert)
                and (not alerts or alerts[0].emergency == emotion.emergency)
                and result["warning"] == expected_alert
            )
            actual = [emotion.sentiment, emotion.emergency, topic.topic_label]
            expected = [label.split("/") for label in (sentiment, emergency, category)]
            labels_match = all(value in allowed for value, allowed in zip(actual, expected))
            if not (labels_match and post_consistent and warning_consistent):
                failed.append(name)
            print(json.dumps({
                "case": name, "actual": actual, "expected": expected, "index": result["emotion_value"],
                "post_consistent": post_consistent, "warning_consistent": warning_consistent,
            }, ensure_ascii=False), flush=True)

    print(f"{len(CASES) - len(failed)}/{len(CASES)} passed; mismatches: {', '.join(failed)}")
    return bool(failed)


if __name__ == "__main__":
    sys.exit(main())
