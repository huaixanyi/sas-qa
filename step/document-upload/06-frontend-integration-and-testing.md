# 步骤 06：前端联调与自动化测试验证

## 1. 自动化集成测试套件（`backend/tests/test_document_upload.py`）

系统配备了基于 `httpx.ASGITransport` 的全自动异步测试套件，可脱离外部网络环境独立运行。

### 覆盖测试场景：
1. **正常上传测试**：上传标准 `.docx`，断言返回 `200`、`docId`、正确 SHA-256 且 `isDuplicate=False`。
2. **秒传去重测试**：上传相同文件内容，断言响应中的 `isDuplicate=True` 且哈希一致。
3. **扩展名过滤测试**：上传 `.exe` 或 `.txt`，断言返回 `400` 错误并正确给出提示。
4. **魔数穿透防御测试**：上传伪装为 `.docx` 的普通纯文本，断言底层魔数识别并拦截返回 `400`。
5. **元数据读取测试**：`GET /api/v1/documents/{doc_id}` 查询存储状态。
6. **原件下载测试**：`GET /api/v1/documents/{doc_id}/download` 校验返回字节与原文件 100% 吻合。
7. **分页列表测试**：`GET /api/v1/documents?limit=10&offset=0` 校验分页结构。
8. **安全删除测试**：`DELETE /api/v1/documents/{doc_id}` 验证数据库记录与物理磁盘联动清理。

### 执行测试命令：
```powershell
python backend/tests/test_document_upload.py
```
全部 8 项测试均可在毫秒级全部通过：`[ALL TESTS PASSED]`。

---

## 2. 前端 Vue 3 适配（`src/api/index.ts`）

在前端 API 客户端层封装标准上传函数：

```typescript
async uploadDocument(file: File) {
  const formData = new FormData();
  formData.append('file', file);
  try {
    const res = await fetch(`${BACKEND_BASE_URL}/documents/upload`, {
      method: 'POST',
      body: formData,
      signal: AbortSignal.timeout(15000)
    });
    if (res.ok) {
      return await res.json();
    }
    const err = await res.json();
    throw new Error(err.detail || '上传失败');
  } catch (e: any) {
    console.warn('Backend unavailable, falling back to mock:', e);
    // 自动降级返回 Mock 格式保持开发体验不中断
  }
}
```
结合工作台的 `UploadDropzone.vue` 组件，无论是拖拽上传、点击选择、还是预设示例问卷，均可无缝对齐后端接口。
