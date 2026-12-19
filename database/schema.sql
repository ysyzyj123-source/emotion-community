-- Current ORM schema. Existing databases: use backend/manage_db.py plan / upgrade.
CREATE DATABASE IF NOT EXISTS emotion_community CHARACTER SET utf8mb4;
USE emotion_community;

-- Generated from current ORM; select the target database before running.
CREATE TABLE IF NOT EXISTS `admin` (
	id INTEGER NOT NULL AUTO_INCREMENT,
	username VARCHAR(64) NOT NULL,
	password VARCHAR(255) NOT NULL,
	create_time DATETIME,
	PRIMARY KEY (id),
	UNIQUE (username)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS category (
	id INTEGER NOT NULL AUTO_INCREMENT,
	name VARCHAR(32) NOT NULL,
	description VARCHAR(255),
	sort INTEGER,
	status INTEGER,
	is_fallback BOOL,
	PRIMARY KEY (id),
	UNIQUE (name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS model_feedback (
	id BIGINT NOT NULL AUTO_INCREMENT,
	post_id BIGINT NOT NULL,
	warning_id BIGINT,
	model_version VARCHAR(100),
	pred_sentiment VARCHAR(20),
	pred_emergency VARCHAR(20),
	pred_topic VARCHAR(50),
	pred_confidence FLOAT,
	actual_sentiment VARCHAR(20),
	actual_emergency VARCHAR(20),
	actual_topic VARCHAR(50),
	sentiment_correct BOOL,
	emergency_correct BOOL,
	topic_correct BOOL,
	reviewer_id BIGINT,
	remark TEXT,
	review_time DATETIME,
	PRIMARY KEY (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS notice (
	id INTEGER NOT NULL AUTO_INCREMENT,
	content VARCHAR(500),
	create_time DATETIME,
	PRIMARY KEY (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS sentiment_result (
	id INTEGER NOT NULL AUTO_INCREMENT,
	target_id INTEGER NOT NULL,
	target_type VARCHAR(16) NOT NULL,
	sentiment VARCHAR(16),
	emergency VARCHAR(16),
	score FLOAT,
	valence FLOAT,
	create_time DATETIME,
	PRIMARY KEY (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS teacher (
	id INTEGER NOT NULL AUTO_INCREMENT,
	job_no VARCHAR(32) NOT NULL,
	name VARCHAR(64) NOT NULL,
	password VARCHAR(255) NOT NULL,
	`role` VARCHAR(16),
	create_time DATETIME,
	PRIMARY KEY (id),
	UNIQUE (job_no)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS user (
    session_version INTEGER,
	id INTEGER NOT NULL AUTO_INCREMENT,
	student_no VARCHAR(32),
	nickname VARCHAR(64) NOT NULL,
	password VARCHAR(255) NOT NULL,
	avatar VARCHAR(255),
	anonymous BOOL,
	points INTEGER,
	level INTEGER,
	status INTEGER,
	create_time DATETIME,
	PRIMARY KEY (id),
	UNIQUE (student_no),
	UNIQUE (nickname)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS feedback (
	id INTEGER NOT NULL AUTO_INCREMENT,
	user_id INTEGER NOT NULL,
	type VARCHAR(16),
	content TEXT,
	status INTEGER,
	create_time DATETIME,
	PRIMARY KEY (id),
	FOREIGN KEY(user_id) REFERENCES user (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS point_record (
	id INTEGER NOT NULL AUTO_INCREMENT,
	user_id INTEGER NOT NULL,
	`change` INTEGER NOT NULL,
	action VARCHAR(32),
	remark VARCHAR(255),
	create_time DATETIME,
	PRIMARY KEY (id),
	FOREIGN KEY(user_id) REFERENCES user (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS post (
	id INTEGER NOT NULL AUTO_INCREMENT,
	category_id INTEGER NOT NULL,
	user_id INTEGER NOT NULL,
	title VARCHAR(200) NOT NULL,
	content TEXT NOT NULL,
	sentiment_label VARCHAR(16),
	sentiment_conf FLOAT,
	emergency VARCHAR(16),
	emergency_level INTEGER,
	emergency_conf FLOAT,
	category_label VARCHAR(32),
	model_version VARCHAR(32),
	risk_keyword_hit BOOL,
	seeking_support BOOL,
	progress_text VARCHAR(200),
	progress_at DATETIME,
	tags VARCHAR(255),
	emotion_value FLOAT,
	status INTEGER,
	create_time DATETIME,
	PRIMARY KEY (id),
	FOREIGN KEY(category_id) REFERENCES category (id),
	FOREIGN KEY(user_id) REFERENCES user (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS report (
    resolution VARCHAR(16),
	id INTEGER NOT NULL AUTO_INCREMENT,
	user_id INTEGER NOT NULL,
	target_type VARCHAR(16),
	target_id INTEGER NOT NULL,
	reason VARCHAR(255),
	status INTEGER,
	create_time DATETIME,
	PRIMARY KEY (id),
	FOREIGN KEY(user_id) REFERENCES user (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS collect (
	id INTEGER NOT NULL AUTO_INCREMENT,
	user_id INTEGER NOT NULL,
	post_id INTEGER NOT NULL,
	create_time DATETIME,
	PRIMARY KEY (id),
	CONSTRAINT uq_collect UNIQUE (user_id, post_id),
	FOREIGN KEY(user_id) REFERENCES user (id),
	FOREIGN KEY(post_id) REFERENCES post (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS post_sentiment_state (
	id BIGINT NOT NULL AUTO_INCREMENT,
	post_id INTEGER NOT NULL,
	initial_valence FLOAT NOT NULL,
	comment_valence FLOAT,
	current_valence FLOAT NOT NULL,
	comment_count INTEGER,
	model_version VARCHAR(100),
	updated_at DATETIME,
	PRIMARY KEY (id),
	UNIQUE (post_id),
	FOREIGN KEY(post_id) REFERENCES post (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS reply (
    hidden BOOL,
	id INTEGER NOT NULL AUTO_INCREMENT,
	post_id INTEGER NOT NULL,
	user_id INTEGER NOT NULL,
	parent_id INTEGER,
	content TEXT NOT NULL,
	result VARCHAR(16),
	aggression FLOAT,
	sunshine FLOAT,
	adopted BOOL,
	pinned BOOL,
	like_count INTEGER,
	ai_sentiment VARCHAR(20),
	ai_valence FLOAT,
	ai_confidence FLOAT,
	ai_model_version VARCHAR(100),
	create_time DATETIME,
	PRIMARY KEY (id),
	FOREIGN KEY(post_id) REFERENCES post (id),
	FOREIGN KEY(user_id) REFERENCES user (id),
	FOREIGN KEY(parent_id) REFERENCES reply (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS risk_recheck_record (
	id BIGINT NOT NULL AUTO_INCREMENT,
	post_id INTEGER NOT NULL,
	bert_emergency VARCHAR(16),
	bert_emergency_confidence FLOAT,
	risk_rule_hit BOOL,
	risk_recheck_triggered BOOL,
	risk_recheck_result VARCHAR(16),
	risk_recheck_confidence FLOAT,
	final_emergency VARCHAR(16),
	decision_source VARCHAR(32),
	reason VARCHAR(255),
	llm_evidence TEXT,
	create_time DATETIME,
	PRIMARY KEY (id),
	UNIQUE (post_id),
	FOREIGN KEY(post_id) REFERENCES post (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS topic_result (
	id INTEGER NOT NULL AUTO_INCREMENT,
	post_id INTEGER NOT NULL,
	topic_label VARCHAR(32),
	category_id INTEGER,
	final_score FLOAT,
	semantic_category VARCHAR(32),
	lda_category VARCHAR(32),
	rule_category VARCHAR(32),
	uncertain BOOL,
	decision_source VARCHAR(32),
	model_version VARCHAR(32),
	create_time DATETIME,
	PRIMARY KEY (id),
	FOREIGN KEY(post_id) REFERENCES post (id),
	FOREIGN KEY(category_id) REFERENCES category (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS warning (
	reply_id INTEGER,
	review_reason VARCHAR(160),
	review_outcome VARCHAR(16),
	id INTEGER NOT NULL AUTO_INCREMENT,
	post_id INTEGER NOT NULL,
	emergency VARCHAR(16),
	status VARCHAR(20),
	handled_by INTEGER,
	handled_at DATETIME,
	handle_remark TEXT,
	create_time DATETIME,
	PRIMARY KEY (id),
	FOREIGN KEY(post_id) REFERENCES post (id),
	FOREIGN KEY(handled_by) REFERENCES teacher (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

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
    post_id INTEGER,
    content VARCHAR(160) NOT NULL,
    kind VARCHAR(16),
    reply_id INTEGER,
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

CREATE TABLE IF NOT EXISTS point_rule (
    action VARCHAR(32) NOT NULL PRIMARY KEY,
    points INTEGER NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS admin_log (
    id INTEGER NOT NULL AUTO_INCREMENT PRIMARY KEY,
    admin_id INTEGER NOT NULL,
    action VARCHAR(128) NOT NULL,
    created DATETIME
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;


CREATE TABLE IF NOT EXISTS help_credit (
    pair_key VARCHAR(64) NOT NULL PRIMARY KEY,
    recipient_id INTEGER NOT NULL,
    KEY ix_help_credit_recipient_id (recipient_id),
    FOREIGN KEY (recipient_id) REFERENCES user(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS reward_unlock (
    user_id INTEGER NOT NULL,
    item VARCHAR(32) NOT NULL,
    currency VARCHAR(12) NOT NULL,
    cost INTEGER NOT NULL,
    equipped BOOL NOT NULL,
    PRIMARY KEY (user_id, item),
    FOREIGN KEY (user_id) REFERENCES user(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;


CREATE TABLE IF NOT EXISTS post_follow (
    post_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    PRIMARY KEY (post_id, user_id),
    FOREIGN KEY (post_id) REFERENCES post(id),
    FOREIGN KEY (user_id) REFERENCES user(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS post_return (
    post_id INTEGER NOT NULL PRIMARY KEY,
    first_at DATETIME NOT NULL,
    FOREIGN KEY (post_id) REFERENCES post(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS mood_day (
	user_id INTEGER NOT NULL,
	day DATE NOT NULL,
	weather VARCHAR(16),
	diary TEXT,
	ai_label VARCHAR(16),
	PRIMARY KEY (user_id, day),
	FOREIGN KEY(user_id) REFERENCES user (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS future_letter (
	id INTEGER NOT NULL AUTO_INCREMENT,
	user_id INTEGER NOT NULL,
	open_day DATE NOT NULL,
	title VARCHAR(100) NOT NULL,
	content TEXT NOT NULL,
	notified BOOL NOT NULL,
	created DATETIME NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(user_id) REFERENCES user (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS anonymous_hug (
	user_id INTEGER NOT NULL,
	post_id INTEGER NOT NULL,
	kind VARCHAR(16),
	PRIMARY KEY (user_id, post_id),
	FOREIGN KEY(user_id) REFERENCES user (id),
	FOREIGN KEY(post_id) REFERENCES post (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS warm_favorite (
	user_id INTEGER NOT NULL,
	reply_id INTEGER NOT NULL,
	folder VARCHAR(32) NOT NULL,
	created DATETIME NOT NULL,
	PRIMARY KEY (user_id, reply_id),
	FOREIGN KEY(user_id) REFERENCES user (id),
	FOREIGN KEY(reply_id) REFERENCES reply (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS support_case (
	id INTEGER NOT NULL AUTO_INCREMENT,
	student_id INTEGER NOT NULL,
	teacher_id INTEGER NOT NULL,
	warning_id INTEGER,
	origin VARCHAR(16) NOT NULL,
	status VARCHAR(16) NOT NULL,
	introduction TEXT NOT NULL,
	teacher_note TEXT,
	student_unread BOOL NOT NULL,
	teacher_unread BOOL NOT NULL,
	rating INTEGER,
	feedback TEXT,
	created DATETIME NOT NULL,
	updated DATETIME NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(student_id) REFERENCES user (id),
	FOREIGN KEY(teacher_id) REFERENCES teacher (id),
	UNIQUE (warning_id),
	FOREIGN KEY(warning_id) REFERENCES warning (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS support_message (
	id INTEGER NOT NULL AUTO_INCREMENT,
	case_id INTEGER NOT NULL,
	sender_role VARCHAR(16) NOT NULL,
	content TEXT NOT NULL,
	created DATETIME NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(case_id) REFERENCES support_case (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS consultation_slot (
	id INTEGER NOT NULL AUTO_INCREMENT,
	teacher_id INTEGER NOT NULL,
	starts_at DATETIME NOT NULL,
	mode VARCHAR(120) NOT NULL,
	enabled BOOL NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_teacher_slot_start UNIQUE (teacher_id, starts_at),
	FOREIGN KEY(teacher_id) REFERENCES teacher (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS consultation_booking (
	id INTEGER NOT NULL AUTO_INCREMENT,
	slot_id INTEGER NOT NULL,
	student_id INTEGER NOT NULL,
	status VARCHAR(16) NOT NULL,
	reason TEXT NOT NULL,
	created DATETIME NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(slot_id) REFERENCES consultation_slot (id),
	FOREIGN KEY(student_id) REFERENCES user (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS teacher_response (
	id INTEGER NOT NULL AUTO_INCREMENT,
	post_id INTEGER NOT NULL,
	teacher_id INTEGER NOT NULL,
	content TEXT NOT NULL,
	created DATETIME NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(post_id) REFERENCES post (id),
	FOREIGN KEY(teacher_id) REFERENCES teacher (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS teacher_presence (
	teacher_id INTEGER NOT NULL,
	seen_at DATETIME NOT NULL,
	PRIMARY KEY (teacher_id),
	FOREIGN KEY(teacher_id) REFERENCES teacher (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS community_media (
    id VARCHAR(32) NOT NULL,
    post_id INTEGER NOT NULL,
    reply_id INTEGER,
    kind VARCHAR(10) NOT NULL,
    status VARCHAR(16) NOT NULL,
    mime VARCHAR(32),
    payload MEDIUMBLOB,
    position INTEGER NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY(post_id) REFERENCES post(id) ON DELETE CASCADE,
    FOREIGN KEY(reply_id) REFERENCES reply(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
