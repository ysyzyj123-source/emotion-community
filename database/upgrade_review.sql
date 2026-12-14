-- 在已选中的 Empathia 旧库执行。仅新增列和表，不删改历史记录。
-- MySQL 8 DDL 隐式提交。执行前备份，先检查 warning、teacher 及其主键类型。
SELECT DATABASE() AS target_database;

SET @review_ddl = IF(EXISTS(
    SELECT 1 FROM information_schema.columns
    WHERE table_schema = DATABASE() AND table_name = 'warning' AND column_name = 'reply_id'
), 'SELECT 1', 'ALTER TABLE warning ADD COLUMN reply_id INTEGER NULL');
PREPARE review_stmt FROM @review_ddl;
EXECUTE review_stmt;
DEALLOCATE PREPARE review_stmt;

SET @review_ddl = IF(EXISTS(
    SELECT 1 FROM information_schema.columns
    WHERE table_schema = DATABASE() AND table_name = 'warning' AND column_name = 'review_reason'
), 'SELECT 1', 'ALTER TABLE warning ADD COLUMN review_reason VARCHAR(160) NULL');
PREPARE review_stmt FROM @review_ddl;
EXECUTE review_stmt;
DEALLOCATE PREPARE review_stmt;

SET @review_ddl = IF(EXISTS(
    SELECT 1 FROM information_schema.columns
    WHERE table_schema = DATABASE() AND table_name = 'warning' AND column_name = 'review_outcome'
), 'SELECT 1', 'ALTER TABLE warning ADD COLUMN review_outcome VARCHAR(16) NULL');
PREPARE review_stmt FROM @review_ddl;
EXECUTE review_stmt;
DEALLOCATE PREPARE review_stmt;

CREATE TABLE IF NOT EXISTS warning_event (
    id INTEGER NOT NULL AUTO_INCREMENT,
    warning_id INTEGER NOT NULL,
    teacher_id INTEGER NOT NULL,
    status VARCHAR(20) NOT NULL,
    outcome VARCHAR(16),
    remark TEXT,
    created_at DATETIME NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY(warning_id) REFERENCES warning (id),
    FOREIGN KEY(teacher_id) REFERENCES teacher (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
