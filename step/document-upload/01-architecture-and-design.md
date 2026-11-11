# 步骤 01：文档上传架构与方案设计

## 1. 核心业务原则：文件先存文件系统，元数据存入 MySQL

在 SAS-QA 智能问卷系统中，文档上传与存储严格遵循 **「文件物理先行，元数据异步入库，失败补偿回滚」** 的高可靠原则：
1. **文件先物理落盘（Filesystem First）**：
   - 接收到客户端上传的 Word 二进制流后，先进行魔数安全检验与 SHA-256 计算；
   - 若未命中秒传，直接先以原子化写操作流式落盘到宿主机操作系统文件系统（按 `storage/uploads/YYYY/MM/DD/` 分级规划）；
   - 检验物理文件写入成功后，方可进入元数据入库阶段。避免先在数据库建记录却因磁盘满或 IO 失败导致产生脏数据。
2. **元数据存储到 MySQL（Metadata into MySQL）**：
   - 使用 MySQL 8.0 作为权威关系型数据中心（`utf8mb4` 字符集）；
   - 记录原始文件名、格式化大小、SHA-256 散列指纹、物理磁盘绝对路径、MIME 类型、生命周期状态；
   - 数据库中仅持久化物理路径字符串（`file_path`），严禁将二进制大对象（BLOB）混存在 MySQL 表中，确保 MySQL 缓存池的高周转性能。
3. **异常补偿与强一致性保障（Compensating Action）**：
   - 若 MySQL 入库事务发生异常（如 DB 超时、连接断开或冲突），系统捕获异常并自动执行物理回滚补偿——删除刚刚写入文件系统的物理文件，确保文件系统与 MySQL 记录 100% 强一致，彻底杜绝孤儿文件。

---

## 2. 上传与秒传业务流程时序图

```mermaid
sequenceDiagram
    autonumber
    actor Client as 前端/客户端
    participant Controller as documents.py 控制器
    participant Storage as StorageService (文件系统层)
    participant FS as 操作系统物理磁盘
    participant DocService as DocumentService (业务编排)
    participant MySQL as MySQL 8.0 数据库

    Client->>Controller: POST /api/v1/documents/upload (Multipart/form-data)
    Controller->>DocService: handle_upload(db, upload_file)
    DocService->>Storage: validate_file(filename, content)
    Storage-->>DocService: 魔数与扩展名安全校验通过
    DocService->>Storage: compute_sha256(content)
    Storage-->>DocService: file_hash (SHA-256 指纹)
    
    DocService->>MySQL: 查询 documents 表是否存在该 file_hash (秒传排重)
    alt 命中秒传 (isDuplicate = true)
        MySQL-->>DocService: 返回既有元数据记录
        Note over DocService: 复用已存在物理文件路径，不重复写盘
    else 新文档上传 (isDuplicate = false)
        DocService->>Storage: save_file_content(path, content)
        Storage->>FS: 【步骤一】文件物理落盘到文件系统 (storage/uploads/YYYY/MM/DD/...)
        FS-->>Storage: 写入磁盘完成
    end

    Note over DocService,MySQL: 【步骤二】元数据持久化至 MySQL
    DocService->>MySQL: 开启事务，插入 documents 与 history_records
    alt MySQL 提交成功
        MySQL-->>DocService: Commit 成功
        DocService-->>Controller: DocumentUploadResponse
        Controller-->>Client: 200 OK (docId, fileHash, isDuplicate, downloadUrl)
    else MySQL 提交异常
        MySQL-->>DocService: Exception (连接失败/冲突)
        Note over DocService,FS: 触发事务补偿机制
        DocService->>Storage: remove_physical_file(path)
        Storage->>FS: 自动删除刚才写盘的孤儿文件
        DocService-->>Controller: 500 Internal Server Error
        Controller-->>Client: 抛出清晰错误信息
    end
```

---

## 3. MySQL 数据库表设计（`documents` 表）

```sql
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
```
完整建表脚本参见 [`backend/db/init.sql`](file:///D:/xian/sas-qa/backend/db/init.sql)。
