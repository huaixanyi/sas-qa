# DOCX 上下文保留实施计划

**目标：** 按已获用户授权的方案补全编号、保留表格结构、为 LLM 提供可追溯的跨块原文依赖。只读取 DOCX，不做图片识别。

**架构：** 继续使用 python-docx/OpenXML。独立编号解析器生成可追溯标签；结构数据与 Markdown 并存；全文依赖索引为每个分块附加只读原文。原文中的程序说明仍是数据，不能覆盖系统提示。

**边界：** 不承诺所有 Word 编号格式无损；不认识的编号明确记录问题，不猜题号。不实现自动回圈执行，不修改历史问卷数据。当前目录无 Git，不创建提交。

- [x] 编号测试：合成 DOCX 验证 decimal/字母、多级、起始覆盖、样式继承、表格内编号及未知格式告警；先运行失败，再实现 `numbering.py` 并接入 `topology_extractor.py`。
- [x] 结构测试：合成横纵合并表，验证原始行列、合并范围、样式、编号信息能进入来源快照与 LLM 输入；扩展来源模型，保持旧数据默认值兼容。
- [x] 分块测试：强制题干、共享表、引用规则处于不同块，确认输入包含需要的前后依赖、明确只读范围，未引用内容不扩散；实现独立上下文构造器，接入 `llm_pipeline.py`。
- [x] 全文验证：继续执行共享表关联与逻辑校验；对不支持编号保留阻断。用原品牌 DOCX 只读验证 AS4–AS6 编号和选项数量。
- [x] 回归：运行新增测试、DOCX/保真/共享选项/流程/SUR2 后端安全测试及 TypeScript 检查；更新用户指南和计划结果。

测试命令：`rtk proxy python -X utf8 -m pytest backend/tests/test_docx_context.py backend/tests/test_context_builder.py backend/tests/test_shared_options.py backend/tests/test_docx_scope.py backend/tests/test_flow_contract.py backend/tests/test_survey_fidelity.py backend/tests/test_document_parser.py backend/tests/test_sur2_export.py -q -k "not real_docx_parsing and not api_endpoint" --tb=short`。

结果：82 passed，2 deselected（排除真实 LLM 请求和写数据库测试）；前端 32 项通过，`npx tsc --noEmit` 通过。原 DOCX 编号还原无告警，AS4/AS5/AS6 分别 25/25/24 个选项。独立复核发现并修复了数字选项分块、表格内依赖、嵌套表外层结构以及显式关闭 isLgl 四个问题；复核通过。LLM 请求通过 mock 检查，未运行真实模型生成或修改历史记录。
