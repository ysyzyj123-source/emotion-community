-- 学生互动增量，适用于已有 user、post、reply、collect 的项目库。
-- 需已有 reply.adopted、reply.like_count 和 collect(user_id,post_id) 唯一约束。
-- 先备份，再在项目库执行。历史计数不重置，新增奖励记录自迁移起生效。
CREATE TABLE IF NOT EXISTS reply_like (
    user_id INTEGER NOT NULL,
    reply_id INTEGER NOT NULL,
    active BOOL NOT NULL DEFAULT TRUE,
    PRIMARY KEY (user_id, reply_id),
    FOREIGN KEY (user_id) REFERENCES `user` (id),
    FOREIGN KEY (reply_id) REFERENCES reply (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS inbox (
    id INTEGER NOT NULL AUTO_INCREMENT,
    user_id INTEGER NOT NULL,
    post_id INTEGER NOT NULL,
    content VARCHAR(160) NOT NULL,
    is_read BOOL NOT NULL DEFAULT FALSE,
    created DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    INDEX ix_inbox_owner (user_id, is_read, id),
    FOREIGN KEY (user_id) REFERENCES `user` (id),
    FOREIGN KEY (post_id) REFERENCES post (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS reward_claim (
    claim_key VARCHAR(64) NOT NULL,
    created DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (claim_key)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
