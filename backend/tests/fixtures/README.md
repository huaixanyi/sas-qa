# 脱敏 DOCX 回归库

`cati_brand_regression.docx` 是固定的真实 Word 结构样本，不依赖上传目录或在线模型。它覆盖：电访接触结果、回访/拒访终止、共享品牌选项表、自动回圈指令和答案插入标记。

同名 `.expected.json` 保存这份样本应具备的题号、RuleMap 语义类别、SUR2 目标能力与关键运行路径。拓扑回归在每次测试执行；涉及 LLM 的 QuestionMap/RuleMap/SUR2 断言应使用同一清单和受控模型响应，不能用生产模型输出作为固定真值。
