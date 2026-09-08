-- 当前 12 板块；可重复运行。账号通过 scripts/seed_accounts.py 创建。
USE emotion_community;

INSERT INTO category (name, description, sort, status, is_fallback) VALUES
('学业', '考试、考研与学业交流', 1, 1, 0),
('恋爱', '恋爱与情感交流', 2, 1, 0),
('求职', '实习与就业', 3, 1, 0),
('游戏', '游戏交流', 4, 1, 0),
('家庭', '家庭关系', 5, 1, 0),
('心理', '心理倾诉', 6, 1, 0),
('求助', '校园求助', 7, 1, 0),
('找搭子', '寻找同伴', 8, 1, 0),
('失物招领', '失物与招领', 9, 1, 0),
('市场', '闲置与拼单', 10, 1, 0),
('闲聊', '日常交流', 11, 1, 0),
('生活', '校园生活与默认板块', 12, 1, 1)
ON DUPLICATE KEY UPDATE name=VALUES(name);
