# Step 06: RESTful 接口开发与 SSE 实时推流机制

## 1. 核心接口清单

系统全套接口挂载在 `/api/v1` 前缀下：

| 端点路径 | 请求方法 | 功能说明 | 核心交互逻辑 |
| :--- | :--- | :--- | :--- |
| `/parse/upload` | `POST` | Word 文档上传并启动解析 | 接收二进制流并落盘，生成任务与初始记录，投递到后台异步任务池 |
| `/parse/progress/{taskId}` | `GET` | **SSE 实时进度流式推流** | HTTP 单向推流下发 4 阶段解析百分比、状态与日志 |
| `/records` | `GET` | 历史记录列表检索 | 支持按 `status`（`all`/`completed`/`parsing`）及关键词 `keyword` 筛选 |
| `/records/{id}` | `GET` | 获取单条历史记录与问卷 | 查询单条记录信息及关联问卷对象 |
| `/records/{id}/rename` | `PUT` | 重命名文件名 | 更新记录文件名并自动补齐 `.docx` 后缀 |
| `/records/{id}` | `DELETE` | 物理删除记录 | 级联删除历史记录与存储的问卷模型 |
| `/questionnaire/{id}` | `GET` | 获取结构化问卷模型 | 为独立预览页提供标准数据输入 |
| `/questionnaire/{id}` | `PUT` | 在线保存/修改题目 | 支持前端微调题干、增删选项并热更新入库 |
| `/questionnaire/{id}/export` | `GET` | **多格式问卷导出** | 查询参数 `format=docx\|xlsx\|json`，直接返回生成的文件下载流 |

---

## 2. SSE 实时多阶段进度推流实现

使用 `sse_starlette.sse.EventSourceResponse`，建立轻量级事件流：

```python
@router.get("/progress/{task_id}")
async def get_parse_progress_stream(task_id: str):
    async def event_generator():
        last_percent = -1
        while True:
            progress = active_task_progress.get(task_id, {
                "step": 1, "percent": 5, "message": "正在准备任务...", "status": "running"
            })
            
            if progress["percent"] != last_percent:
                last_percent = progress["percent"]
                yield {
                    "event": "progress" if progress["status"] == "running" else "complete",
                    "data": json.dumps(progress, ensure_ascii=False)
                }

            if progress["status"] in ["completed", "error"]:
                break
                
            await asyncio.sleep(0.3)

    return EventSourceResponse(event_generator())
```

---

## 3. 多端导出服务实现 (`backend/app/services/export_service.py`)

支持生成 3 种企业标准格式：

### 3.1 规范化 Word 文档导出 (`export_docx`)
- 使用 `docx.Document()` 重新生成整洁排版；
- 标题居中加大、副标题居中浅灰；
- 题干加粗并标注 `【必填】`、`[单选题]` 题型；
- 单选渲染空心圆 `○ A. xxx`，多选渲染复选方框 `□ A. xxx`；
- 评分题渲染高亮星级行 `★ 1分  ★ 2分 ...`。

### 3.2 Excel 题库与编码字典导出 (`export_excel`)
- 使用 `openpyxl` 建立题库数据表；
- 表头样式：浅灰背景底色（`F1F5F9`）、加粗雅黑字、细线灰边框；
- 拆分为 8 列标准数据字典：
  `[题号, 题型, 题干, 必填, 选项编码, 选项内容, 包含输入框, 关联跳题]`
- 自动适配各列列宽，方便直接导入第三方平台题库。

### 3.3 标准 JSON Schema 导出 (`export_json`)
- 输出标准格式化 JSON 文本，包含全部题目与元数据，便于研发团队通过 API 快速对接内部系统。
