-- =============================================================================
-- 大学生穷游旅行规划助手 · MySQL 初始化脚本（MVP-2）
-- 字符集：utf8mb4 / utf8mb4_unicode_ci
--
-- 使用方式（在项目根目录执行，-p 会提示输入密码，不把密码写在命令行历史里）：
--   mysql -h 127.0.0.1 -P 3306 -u root -p < backend/sql/init.sql
--
-- 说明：
--   1. 后端启动时会通过 SQLAlchemy 自动建表（create_all），本脚本用于手动初始化 / 部署前预建；
--   2. 本文件不包含任何真实密码、API Key；如需专用账号，请复制注释示例并把占位符替换为强密码后
--      在本地执行，不要把替换后的文件提交到 Git。
-- =============================================================================

CREATE DATABASE IF NOT EXISTS `campus_trip`
  DEFAULT CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE `campus_trip`;

-- 可选：创建最小权限的专用数据库账号（在本地手动执行，勿提交真实密码）
-- CREATE USER IF NOT EXISTS 'campus_app'@'localhost' IDENTIFIED BY '<YOUR_STRONG_PASSWORD>';
-- GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, INDEX ON `campus_trip`.* TO 'campus_app'@'localhost';
-- FLUSH PRIVILEGES;

-- -----------------------------------------------------------------------------
-- trips：已保存的行程（plan_id 唯一；迭代修改按 plan_id 原地更新）
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `trips` (
  `id`             INT           NOT NULL AUTO_INCREMENT COMMENT '自增主键',
  `plan_id`        VARCHAR(64)   NOT NULL COMMENT '方案编号（唯一，迭代修改保持不变）',
  `city`           VARCHAR(32)   NOT NULL COMMENT '目的地城市',
  `days`           INT           NOT NULL COMMENT '行程天数 1-7',
  `budget`         FLOAT         NOT NULL COMMENT '总预算（元）',
  `preference`     VARCHAR(300)  NOT NULL DEFAULT '学生穷游' COMMENT '生成偏好',
  `itinerary_json` LONGTEXT      NOT NULL COMMENT '完整 TripPlan JSON（含每日行程、来源、Agent 轨迹）',
  `created_at`     DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间（UTC）',
  `updated_at`     DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '最近更新时间（UTC）',
  PRIMARY KEY (`id`),
  UNIQUE KEY `ix_trips_plan_id` (`plan_id`),
  KEY `ix_trips_city` (`city`),
  KEY `ix_trips_updated_at` (`updated_at`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='学生穷游行程';

-- -----------------------------------------------------------------------------
-- chat_logs：统一 Agent 入口对话与安全审计日志（blocked=1 表示被注入检测拦截）
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `chat_logs` (
  `id`           INT           NOT NULL AUTO_INCREMENT COMMENT '自增主键',
  `session_id`   VARCHAR(64)   NOT NULL DEFAULT 'anonymous' COMMENT '会话标识',
  `intent`       VARCHAR(32)   NOT NULL DEFAULT 'unknown' COMMENT '意图：generate_plan / query_guide / revise_plan / blocked',
  `user_message` TEXT          NOT NULL COMMENT '用户原始消息',
  `reply_json`   LONGTEXT      NOT NULL COMMENT '响应 JSON（拒绝时记录拒绝原因）',
  `blocked`      TINYINT(1)    NOT NULL DEFAULT 0 COMMENT '是否被安全检测拦截',
  `created_at`   DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间（UTC）',
  PRIMARY KEY (`id`),
  KEY `ix_chat_logs_session_id` (`session_id`),
  KEY `ix_chat_logs_blocked` (`blocked`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Agent 对话与安全审计日志';
