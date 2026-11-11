# 步骤 04：业务服务层实现

业务服务层划分为两大核心类，严格遵循关注点分离（Separation of Concerns）原则：
1. **`StorageService`**：专注操作系统的物理文件系统磁盘、二进制流、魔数校验与分级目录路径规划。
2. **`DocumentService`**：专注系统业务逻辑、秒传决策、MySQL 事务持久化、历史关联与失败回滚补偿。

---

## 1. 存储服务（`backend/app/services/storage_service.py`）

核心方法列表：
- `sanitize_filename(filename)`：移除危险字符，防止跨目录攻击。
- `compute_sha256(content)`：计算 SHA-256 散列值。
- `validate_file(filename, content)`：三道防线依次执行格式、大小与 Magic Bytes 深度校验。
- `get_partitioned_storage_path(file_hash, filename)`：按 `YYYY/MM/DD` 年月日动态规划物理存储目录。
- `save_file_content(destination, content)`：原子化流式写入磁盘。
- `remove_physical_file(file_path_str)`：物理文件擦除清理。

---

## 2. 文档服务（`backend/app/services/document_service.py`）

核心业务编排严格遵循 **先存文件系统，后存 MySQL** 的顺序：

```python
@classmethod
async def handle_upload(
    cls,
    db: AsyncSession,
    upload_file: UploadFile,
    create_record: bool = True
) -> DocumentUploadResponse:
    content = await upload_file.read()
    clean_name, ext, mime_type = StorageService.validate_file(upload_file.filename, content)
    size_bytes = len(content)
    size_str = StorageService.format_file_size(size_bytes)
    file_hash = StorageService.compute_sha256(content)

    # 1. 查询 MySQL 是否存在重复哈希（秒传判断）
    stmt = select(DocumentModel).where(DocumentModel.file_hash == file_hash)
    existing_doc = (await db.execute(stmt)).scalars().first()

    is_duplicate = False
    newly_created_path = None

    if existing_doc and Path(existing_doc.file_path).exists():
        saved_path_str = existing_doc.file_path
        is_duplicate = True
    else:
        # 【阶段 1】：先将物理文件存储到文件系统磁盘
        target_path = StorageService.get_partitioned_storage_path(file_hash, clean_name)
        StorageService.save_file_content(target_path, content)
        newly_created_path = target_path
        saved_path_str = str(target_path.resolve())

    # 【阶段 2】：元数据持久化到 MySQL 数据库
    doc_id = f"doc-{uuid.uuid4().hex[:12]}"
    ...
    db.add(doc_model)

    try:
        await db.commit()
        await db.refresh(doc_model)
    except Exception as db_err:
        # 【事务异常补偿】：若 MySQL 入库失败，清理刚才写入文件系统的物理文件，防止孤儿文件残留
        await db.rollback()
        if newly_created_path and newly_created_path.exists():
            StorageService.remove_physical_file(str(newly_created_path))
        raise HTTPException(status_code=500, detail=f"元数据入库 MySQL 失败: {str(db_err)}")

    return DocumentUploadResponse(...)
```

### 关键特性说明：
- **两阶段写入与物理补偿**：文件写盘成功后再插入 MySQL；若 MySQL 出现写入超时或错误，触发补偿机制删除物理磁盘孤儿文件，保持强一致性。
- **高并发安全 ID 生成**：记录 ID 采用 `f"rec-{int(now.timestamp())}-{uuid.uuid4().hex[:6]}"`，杜绝同秒并发上传时的主键冲突。
- **引用计数防误删**：删除文档时，先查询当前物理文件是否被其他重复文档记录引用；只有引用计数为 0 时才物理擦除磁盘文件，避免破坏关联数据。
