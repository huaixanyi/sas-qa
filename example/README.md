# SAS-QA 文档生成 JSON 核心后端逻辑解析与迁移指南

> 本目录代码精炼迁移自 `D:\xian\qav3`，去除了繁重的外部依赖与专用二进制导出器，保留了**文档证据无损提取、确定性分块规划、跨块引用重写、选项编号自愈修复、以及端到端保真度校验**的最核心后端架构。

---

## 一、`D:\xian\qav3` 文档生成 JSON 的核心设计哲学

在 `qav3` 中，文档生成 JSON 并非传统“把 Word 当成纯文本扔给大模型做摘要”，而是采用了类似**现代编译器（Compiler Architecture）**的严谨分层设计：

```
Word 文档 (.docx)
       │
       ▼ 【阶段 1: 物理证据层 - word_parser.py】
  解构 OpenXML，生成带物理坐标的绝对证据块 (B0001, B0002...)，保留表格单元格/合并关系
       │
       ▼ 【阶段 2: 确定性分块规划 - questionnaire_chunking.py】
  按 Q/P/S 题号锚点聚合成最小题目单元 (Units)，绝不跨题目盲切，生成 Chunk 规划与题号映射表
       │
       ▼ 【阶段 3: 大模型语义结构化 - prompts/sur2_structure.md】
  输入 document.blocks，输出标准 JSON (包含 questions, source_coverage, rules)
       │
       ▼ 【阶段 4: 选项编号自愈修复 - option_code_repair.py】
  基于单元格坐标与引用检测，无歧义修复重复编号，保留原编号与修复溯源
       │
       ▼ 【阶段 5: 跨块引用重写与合并 - questionnaire_pipeline.py】
  递归重写跨分块题目引用 (如 Q10 依赖 Q9)，将指针路径 (/questions/0) 重映射为全局偏移
       │
       ▼ 【阶段 6: 严正保真度校验与规范化 - schema_validator.py】
  100% 原文证据覆盖审查 (validate_fidelity)，题型别名规范化，补齐业务缺省值
       │
       ▼
标准业务问卷 JSON (完整持久化至数据库，供前端无缝渲染与多格式导出)
```

---

## 二、关键迁移代码清单与职责划分

| 模块文件 | 对应 qav3 源码 | 核心职责与关键函数 |
| :--- | :--- | :--- |
| **[`word_parser.py`](file:///D:/xian/sas-qa/example/word_parser.py)** | `word_parser.py` | **底层无损证据提取**：解压 docx 读取 `document.xml`、`numbering.xml`、`styles.xml`。输出带物理坐标（如 `/tbl1/tr2/tc3/p1`）的只读证据块清单（`B0001`, `B0002`...）。 |
| **[`questionnaire_chunking.py`](file:///D:/xian/sas-qa/example/questionnaire_chunking.py)** | `questionnaire_chunking.py` | **确定性分块规划**：基于正则识别 `Q/P/S` 题号锚点，划分为不可拆分的最小题目单元（`units`），限制 `max_blocks` 组装为 Chunks，生成 `source_code_map`。 |
| **[`option_code_repair.py`](file:///D:/xian/sas-qa/example/option_code_repair.py)** | `option_code_repair.py` | **重复选项编号安全修复**：基于表格行证据自动给机器内部分配唯一编号（`1_2`、`2` 等），严密排查引用歧义，拒绝盲目改号。 |
| **[`schema_validator.py`](file:///D:/xian/sas-qa/example/schema_validator.py)** | `sur2_exporter.py` + `export_safety.py` 抽离 | **结构规范化与安全校验**：包含 `normalize_questionnaire`、题型映射（`TYPE_ALIASES`）、逻辑条件验证、矩阵行列对齐与 `validate_exportable`。 |
| **[`sur2_exporter.py`](file:///D:/xian/sas-qa/example/sur2_exporter.py)** | `sur2_exporter.py` 核心导出器 | **SUR2 工业级 XML 编译导出**：<br/>• `_id_factory`：64 位确定性实体 ID 生成；<br/>• `_append_scripts`：条件转为平台表达式（`#Q-S#=TRUE`, `IF ... THEN GOTO ...`）；<br/>• `export_sur2_bytes` / `export_sur2_file`：组装 15 类 VO 节点并输出标准 UTF-16 XML 二进制流。 |
| **[`questionnaire_pipeline.py`](file:///D:/xian/sas-qa/example/questionnaire_pipeline.py)** | `questionnaire_pipeline.py` | **流水线核心控制**：<br/>• `_rewrite_question_references`：递归改写跨块引用题号；<br/>• `merge_chunk_candidates`：确定性合并各分块并偏移 JSON 指针；<br/>• `validate_fidelity`：强类型保真度校验；<br/>• `render_txt` / `read_txt_json`：纯文本与无损 JSON 附录读写。 |
| **[`prompts/`](file:///D:/xian/sas-qa/example/prompts)** | `prompts/` | **专业提示词体系**：包含保真模式提示词 `sur2_structure.md` 与独立审计核对提示词 `questionnaire_audit.md`。 |
| **[`example_runner.py`](file:///D:/xian/sas-qa/example/example_runner.py)** | 原创测试执行器 | **端到端一键验证脚本**：加载真实 docx 文档，演练分块规划、跨块引用重写、结构规范化与 **SUR2 UTF-16 XML 导出**。 |

---

## 三、核心技术亮点剖析

### 1. 彻底解决“Q10 引用上一块 Q9”的实现机理
在 `questionnaire_pipeline.py` 中：
- `_rewrite_question_references(value, code_map)`：在合并分块结果时，模型输出的局部题号或旧题号（例如局部识别为 `Q1` 或原题号 `Q9`），会被全局映射表动态重命名为目标统一编号（例如 `Q1` -> `Q2`）。
- **JSON 指针重映射**：
  ```python
  # 自动将 Chunk 2 内部相对路径 /questions/0 转换为全卷全局索引 /questions/local_offset
  match = re.match(r"^/questions/(\d+)(/.*)?$", path)
  if match:
      binding["path"] = f"/questions/{local_offset + int(match.group(1))}{match.group(2) or ''}"
  ```
- 这样，负责 Chunk 2 的模型只需声明依赖 `Q9`，在合并阶段全局链接器会自动将其无缝挂接到 Chunk 1 的 `Q9` 实体上！

### 2. 证据块全覆盖校验（Fidelity Guard）
在 `validate_fidelity(document, data)` 中：
- 严格校验 `document.blocks` 中的每个 `id` 都必须出现在问卷的 `source_coverage` 清单中；
- 严禁大模型漏题、漏表格或臆造未出现的题目；
- 规则中提取的 `raw_text` 必须在引用的源文本块中逐字存在。

---

## 四、如何在 `sas-qa` 中运行与验证

在根目录下直接执行：
```powershell
python example/example_runner.py
```

执行后将自动检测 `backend/storage/uploads/` 中的真实 Word 文档（如《2023年广东电信第一季度满意度测评问卷》），完整输出：
1. 提取的 **659 个带物理坐标的证据块**；
2. 识别出的 **39 道真实题目**与分块规划；
3. 跨块引用自动重写与合并过程；
4. 规范化后的问卷结构。
