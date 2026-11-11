# Step 05: Word 文档解析与 AI 智能提取流水线

## 1. 底层文档解析器 (`backend/app/services/docx_parser.py`)

底层利用 `python-docx` 原生提取 Word 内部结构，包含：
1. **正文段落提取**：去除首尾冗余空白，规整各级段落文本流；
2. **表格内容打平**：遍历表格单元格，将矩阵量表转换为标准文本行；
3. **统计特征采集**：提取总段落数、表格数及有效中英文字符字数。

```python
class DocxParser:
    @staticmethod
    def parse_docx(file_path: Path) -> Dict[str, Any]:
        doc = docx.Document(file_path)
        paragraphs = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
        
        tables_data = []
        full_text_list = list(paragraphs)
        for table in doc.tables:
            for row in table.rows:
                row_cells = [cell.text.strip() for cell in row.cells]
                full_text_list.append(" | ".join(row_cells))
                
        raw_text = "\n".join(full_text_list)
        return {
            "paragraphs": paragraphs,
            "raw_text": raw_text,
            "word_count": len(raw_text.replace(" ", "").replace("\n", ""))
        }
```

---

## 2. AI 语义提取引擎（双模态调度） (`backend/app/services/ai_extractor.py`)

系统支持 **“在线大模型 API + 离线高精启发式规则”** 双模调度架构：

```mermaid
flowchart TD
    Start["输入解析文档文本"] --> CheckKey{"是否配置 OPENAI_API_KEY ?"}
    
    CheckKey -->|已配置| CallLLM["调用大模型 API (DeepSeek / Qwen)"]
    CallLLM --> CheckSuccess{"LLM 返回与 JSON 解析成功?"}
    
    CheckSuccess -->|成功| OutputSchema["输出标准化 QuestionnaireData"]
    CheckSuccess -->|异常/超时| Fallback["自动平滑降级至规则引擎"]
    
    CheckKey -->|未配置| Fallback
    Fallback --> RuleRegex["启发式正则与题目语法树提取"]
    RuleRegex --> OutputSchema
```

---

## 3. 大模型结构化提取实现（JSON Mode）

基于标准 OpenAI Client，约束严格的结构化 Prompt 与 JSON Mode 输出：

```python
system_prompt = """你是一个专业的调查问卷数字化解析引擎。
请仔细阅读输入的 Word 文档内容，识别提取出标准化的结构化问卷模型，并以 JSON 格式输出。
JSON 规范要求字段：
- title: 问卷标题
- subtitle: 问卷副标题说明
- description: 问卷导言或背景
- questions: 题目列表，每题包含:
  - id: 字符串唯一编号如 "q1"
  - number: 题号整数
  - type: 题型 ('single_choice'|'multiple_choice'|'text'|'rating'|'matrix')
  - title: 题干内容
  - description: 补充提示
  - isRequired: 是否必填布尔值
  - options: 选项列表，每项包含 id, code (如A,B), label, hasInput (若包含'其他'填空则为true)
  - logicRules: 若有跳转规则（如'若选A跳至第4题'）请提取为 targetQuestionId, condition, conditionValue, action
只输出标准 JSON，不要带有 markdown 之外的多余解释。"""

response = await client.chat.completions.create(
    model=settings.DEFAULT_LLM_MODEL,
    messages=[
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": f"文档名称: {file_name}\n\n文档内容:\n{content_sample}"}
    ],
    response_format={"type": "json_object"},
    temperature=0.1
)
```

---

## 4. 离线启发式规则引擎实现

当处于断网环境或未配置 API Key 时，触发内置中文问卷模式规则抽取：
- **题号模式识别**：匹配 `1.`、`1、`、`（1）`、`第1题` 等模式；
- **题型语义分类**：
  - 出现“多选”、“可多选”、“限选” ➔ 判定为 `multiple_choice`
  - 出现“评分”、“满意度”、“打分”、“分值” ➔ 判定为 `rating`（满分 5 分）
  - 出现“问答”、“建议”、“请简述” ➔ 判定为 `text`
  - 默认 ➔ `single_choice`
- **选项与子输入框抽取**：匹配 `A.`、`B、`、`[C]`，当内容包含“其他（请注明）”时标记 `hasInput=true`；
- **跳转规则关联**：匹配“若选A跳至第N题”，自动构建有向跳转规则 `LogicRule`。
