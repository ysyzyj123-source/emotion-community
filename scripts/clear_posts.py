# -*- coding: utf-8 -*-
"""清空所有帖子相关数据，保留用户/账号/板块。"""
import pymysql, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
conn = pymysql.connect(host='127.0.0.1', user='root', password='root', database='emotion_community', port=3306)
cur = conn.cursor()
# 清空帖子相关表（顺序：先子表）
for t in ['model_feedback', 'post_sentiment_state', 'topic_result', 'sentiment_result',
          'warning', 'reply', 'collect', 'report', 'point_record']:
    try:
        cur.execute(f"DELETE FROM {t}")
        print(f"已清空 {t}")
    except Exception as e:
        print(f"{t} 清空失败: {str(e)[:30]}")
# 清空 post（保留板块、用户）
cur.execute("DELETE FROM post")
conn.commit()
print("已清空 post 表")
# 确认
cur.execute("SELECT COUNT(*) FROM post")
print("post 剩余:", cur.fetchone()[0])
cur.execute("SELECT COUNT(*) FROM user")
print("user 数:", cur.fetchone()[0])
conn.close()
