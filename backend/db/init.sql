-- ====================================================================
-- SAS-QA 智能问卷结构化解析平台 - MySQL 8.0 数据库初始化脚本
-- 字符集：utf8mb4，排序规则：utf8mb4_unicode_ci
-- ====================================================================

CREATE DATABASE IF NOT EXISTS `sas_qa` 
  DEFAULT CHARACTER SET utf8mb4 
  COLLATE utf8mb4_unicode_ci;

USE `sas_qa`;

-- --------------------------------------------------------------------
-- 1. 文档元数据表 (documents)
-- 记录上传到文件系统物理磁盘的 Word 文档元信息、SHA-256 哈希及文件路径
-- --------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `documents` (
  `id` VARCHAR(64) NOT NULL COMMENT '文档全局唯一ID (doc-xxxx)',
  `file_name` VARCHAR(255) NOT NULL COMMENT '原始文件名',
  `file_ext` VARCHAR(16) NOT NULL COMMENT '文件扩展名 (.docx / .doc)',
  `file_size_bytes` INT UNSIGNED NOT NULL COMMENT '物理文件字节大小',
  `file_size_str` VARCHAR(32) NOT NULL COMMENT '人类可读文件大小 (如 2.4 MB)',
  `file_hash` VARCHAR(64) NOT NULL COMMENT '文件 SHA-256 校验哈希 (秒传核心索引)',
  `file_path` VARCHAR(500) NOT NULL COMMENT '操作系统物理存储绝对路径',
  `mime_type` VARCHAR(128) NOT NULL COMMENT 'MIME媒体类型',
  `status` VARCHAR(32) NOT NULL DEFAULT 'uploaded' COMMENT '状态: uploaded, parsing, completed, failed',
  `is_duplicate` TINYINT(1) NOT NULL DEFAULT 0 COMMENT '是否命中秒传复用',
  `record_id` VARCHAR(64) DEFAULT NULL COMMENT '关联的问卷历史解析记录ID',
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '文件上传入库时间',
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '最后更新时间',
  PRIMARY KEY (`id`),
  INDEX `idx_doc_file_hash` (`file_hash`),
  INDEX `idx_doc_record_id` (`record_id`),
  INDEX `idx_doc_status` (`status`),
  INDEX `idx_doc_created_at` (`created_at`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='已上传文档物理存储与元数据表';

-- --------------------------------------------------------------------
-- 2. 问卷解析历史记录表 (history_records)
-- 工作台展示的问卷任务流水、解析进度、准确率与耗时
-- --------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `history_records` (
  `id` VARCHAR(64) NOT NULL COMMENT '记录唯一ID (rec-xxxx)',
  `file_name` VARCHAR(255) NOT NULL COMMENT '文档名称',
  `file_size` VARCHAR(64) NOT NULL COMMENT '文档体积',
  `upload_time` VARCHAR(64) NOT NULL COMMENT '上传展示时间串',
  `status` VARCHAR(32) NOT NULL DEFAULT 'parsing' COMMENT '解析状态: completed, parsing, failed, uploaded',
  `progress` INT NOT NULL DEFAULT 0 COMMENT '解析进度百分比 (0-100)',
  `status_text` VARCHAR(64) NOT NULL DEFAULT '等待解析' COMMENT '状态文案',
  `error_message` TEXT DEFAULT NULL COMMENT '异常错误详细信息',
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
  PRIMARY KEY (`id`),
  INDEX `idx_record_status` (`status`),
  INDEX `idx_record_created_at` (`created_at`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='问卷解析任务历史记录表';

-- --------------------------------------------------------------------
-- 3. 结构化问卷实体表 (questionnaires)
-- 存储经过 AI 语义解析后的结构化题目树与逻辑分支网络
-- --------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `questionnaires` (
  `id` VARCHAR(64) NOT NULL COMMENT '问卷唯一ID (q-xxxx)',
  `record_id` VARCHAR(64) NOT NULL COMMENT '对应历史解析记录ID (唯一外键)',
  `title` VARCHAR(255) NOT NULL COMMENT '问卷主标题',
  `subtitle` VARCHAR(255) DEFAULT NULL COMMENT '问卷副标题',
  `description` TEXT DEFAULT NULL COMMENT '问卷开篇说明',
  `total_questions` INT NOT NULL DEFAULT 0 COMMENT '提取题目总数',
  `accuracy_score` FLOAT NOT NULL DEFAULT 99.0 COMMENT '结构化提取准确率 (0-100)',
  `parsing_duration` VARCHAR(32) NOT NULL DEFAULT '3.5 秒' COMMENT 'AI 解析总耗时',
  `word_count` INT NOT NULL DEFAULT 0 COMMENT '文档统计原始词数',
  `data_json` LONGTEXT NOT NULL COMMENT '完整的题目定义与跳题逻辑网络 JSON 树',
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '生成时间',
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_q_record_id` (`record_id`),
  INDEX `idx_q_created_at` (`created_at`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='AI 提取结构化问卷模型表';
