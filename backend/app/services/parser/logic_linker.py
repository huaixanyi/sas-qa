"""
逻辑规则语义抽取与跨题链接器 (Logic Linker)
功能：
1. 识别并解析中国调查问卷中普遍存在的逻辑跳转表达式：
   - 【针对 Q9 选 1-6 分的客户询问】
   - 【针对 Q10 选 1 或 2 的客户询问】
   - 【限 Q1 选 A 作答】
   - 如选 A，跳至第 Q15 题 / 选项单元格中的 "→ 跳至 Q5" / "终止访问"
2. 跨题与跨块引用消解 (Cross-Question Linking):
   - 构建 原始题号 (S1, Q1, Q10-1 等) 与 系统内部标准 ID (q-1, q-2 等) 的符号映射表。
   - 双向链接：在依赖源题上注入触发规则 (如 Q9 选 1-6 分则 show Q10)，
     并在目标题记录来源前置条件，彻底解决分块导致的跨块断链。
"""

import re
from typing import List, Dict, Any, Optional
from backend.app.schemas.questionnaire import Question, LogicRule
from backend.app.services.survey_semantics import terminal_outcome


# 正则匹配题干中的前置依赖条件
INLINE_RULE_PATTERNS = [
    # 【针对Q9选1-6分】 / 【针对 Q9 选 1-6 分的客户询问】
    re.compile(
        r"【针对\s*([A-Za-z0-9_\-]+)\s*(?:中|题)?\s*(?:选择|选)\s*([0-9A-Za-z\s\-,、到至分或和]+)(?:的客户|的被访者)?(?:询问|作答|回答)?】"
    ),
    # 【限Q1选A作答】
    re.compile(
        r"【限\s*([A-Za-z0-9_\-]+)\s*(?:选择|选)\s*([0-9A-Za-z\s\-,、到至分或和]+)(?:作答|回答)?】"
    ),
    # 若Q1选A...
    re.compile(
        r"(?:若|如果|如)\s*([A-Za-z0-9_\-]+)\s*(?:选择|选)\s*([0-9A-Za-z\s\-,、到至分或和]+)"
    ),
    # 【程序员注意：A8=1-4时显示，否则跳过】 / A8=1-4时显示
    re.compile(
        r"([A-Za-z0-9_\-]+)\s*=\s*([0-9A-Za-z\s\-,、到至分或和]+)(?:时显示|时提问|显示|时作答)"
    ),
]

# 正则匹配选项或说明文字中的后置跳转条件 (支持 ->/=>/跳至/跳转到/转答/跳问/skip to/jump to)
JUMP_PATTERNS = [
    re.compile(
        r"(?:→|->|=>|跳至|跳到|跳转至|跳转到|转至|转到|互斥跳问|跳问|转答|skip\s*to|jump\s*to|go\s*to)\s*(?:第)?\s*([A-Za-z0-9_\-]+)\s*(?:题)?",
        re.IGNORECASE,
    ),
    re.compile(
        r"(?:如|若)?\s*(?:选择|选|填)(?:此项|本项)?[，,\s]*(?:则)?(?:跳至|跳到|跳转到|转至|转到)\s*(?:第)?\s*([A-Za-z0-9_\-]+)\s*(?:题)?",
        re.IGNORECASE,
    ),
]

# 行业通用的访问终止/甄别退出语义正则 (涵盖中文调查与英文CATI常用术语)
TERMINATION_PATTERN = re.compile(
    r"(?:终止(?:访问|调查)?|结束(?:访问|调查)?(?:[，,\s]*并致谢)?|甄别(?:出局|剔除)?|退出(?:访问|调查)?|跳出(?:问卷)?|配额(?:已)?满|淘汰|不合格|不符合|terminate|screen\s*out|filter\s*out|disqualif\w+|end\s*survey)",
    re.IGNORECASE,
)

# 排除普通语义中的“继续”、“以上皆无”等非终止项
TERMINATION_EXCLUSIONS = ["继续", "以上皆无", "以上均无", "以上都不", "正常进行"]



class LogicLinker:
    """逻辑规则语义提取与链接引擎"""

    @classmethod
    def link_question_logics(cls, questions: List[Question], *, infer_legacy: bool = True) -> List[Question]:
        """
        全量扫描题目集合，提取前置与后置规则，并完成 ID 跨题对齐与绑定
        """
        # 1. 建立题号索引映射字典
        # 例如 "Q1" -> "q-1", "S1" -> "q-3", "1" -> "q-1"
        code_to_q: Dict[str, Question] = {}
        for q in questions:
            code_to_q[q.id.lower()] = q
            code_to_q[q.id.upper()] = q
            code_to_q[str(q.number)] = q

            # 优先使用题目明确声明的 code (来自大模型语义直接识别)
            if q.code:
                code_to_q[q.code.lower()] = q
                code_to_q[q.code.upper()] = q

            # 从 title 中提取原始问卷题号作为兜底 (如 Q1, S1, P1, Q10-1, Q17.1)
            raw_code_match = re.match(r"^([A-Za-z0-9_\.\-]+)", q.title.strip())
            if raw_code_match:
                clean_code = raw_code_match.group(1).rstrip(".").upper()
                if clean_code:
                    code_to_q[clean_code.lower()] = q
                    code_to_q[clean_code] = q

        # 1.1 对大模型已生成的现有 logicRules 进行目标标准化对齐与区间值展开
        for current_q in questions:
            if not current_q.logicRules:
                continue
            normalized_rules: List[LogicRule] = []
            for r in current_q.logicRules:
                if r.when:
                    from backend.app.services.survey_conditions import leaves
                    for leaf in leaves(r.when):
                        source = code_to_q.get(leaf.questionId.lower()) or code_to_q.get(leaf.questionId.upper())
                        if source:
                            leaf.questionId = source.id
                tgt = str(r.targetQuestionId).strip()
                if tgt.upper() in ("TERMINATE", "END", "SCREENOUT", "Q10003", "结束访问", "终止访问"):
                    r.targetQuestionId = "TERMINATE"
                elif tgt.lower() in code_to_q:
                    r.targetQuestionId = code_to_q[tgt.lower()].id
                elif tgt.upper() in code_to_q:
                    r.targetQuestionId = code_to_q[tgt.upper()].id

                # 若 conditionValue 是区间文本（如 "1-4" 或 "1,2"），展开为列表
                if not r.when and isinstance(r.conditionValue, str) and current_q.type not in ('text', 'number_input'):
                    expanded = cls._expand_condition_values(r.conditionValue)
                    if len(expanded) > 1:
                        if r.condition != 'not_equals':
                            r.condition = "includes"
                        r.conditionValue = expanded
                    elif len(expanded) == 1:
                        r.conditionValue = expanded[0]

                r.outcome = terminal_outcome(r.targetQuestionId, r.outcome)
                normalized_rules.append(r)
            current_q.logicRules = normalized_rules

        # LLM questionnaires use RuleMap as the only semantic source. The
        # retained regex inference is solely for legacy/heuristic parser paths
        # that do not produce a RuleMap artefact.
        if not infer_legacy:
            return questions

        # 2. 逐题扫描题干与描述，提取前置依赖并挂载到源题 (作为大模型未提取时的启发式补充)
        for current_q in questions:
            search_text = f"{current_q.title} {current_q.description or ''}"
            condition_meta = cls._extract_condition(search_text)

            if condition_meta:
                source_code = condition_meta["source_code"]
                values = condition_meta["values"]

                source_q = code_to_q.get(source_code.lower()) or code_to_q.get(
                    source_code.upper()
                )
                if source_q and source_q.id != current_q.id:
                    # 在 source_q 上添加对 current_q 的驱动规则
                    rule = LogicRule(
                        targetQuestionId=current_q.id,
                        condition="includes" if len(values) > 1 else "equals",
                        conditionValue=values if len(values) > 1 else values[0],
                        action="show",
                    )
                    # 避免重复注入
                    if not any(
                        r.targetQuestionId == rule.targetQuestionId
                        and str(r.conditionValue) == str(rule.conditionValue)
                        for r in source_q.logicRules or []
                    ):
                        source_q.logicRules.append(rule)

            # 3. 逐选项扫描后置跳转（如选项文字带 → 跳至Q5）
            for opt in current_q.options or []:
                jump_target = cls._extract_jump_target(opt.label)
                if jump_target:
                    target_q = code_to_q.get(jump_target.lower()) or code_to_q.get(
                        jump_target.upper()
                    )
                    if target_q:
                        rule = LogicRule(
                            targetQuestionId=target_q.id,
                            condition="equals",
                            conditionValue=opt.id,
                            action="jump_to",
                        )
                        if not any(
                            r.targetQuestionId == rule.targetQuestionId
                            and str(r.conditionValue) == str(rule.conditionValue)
                            for r in current_q.logicRules or []
                        ):
                            current_q.logicRules.append(rule)

                # 检查选项文字是否包含终止/甄别/退出等访问终止信号
                if TERMINATION_PATTERN.search(opt.label):
                    explicit_terminal = opt.outcome or any(
                        terminal_outcome(r.targetQuestionId, r.outcome)
                        and (str(r.conditionValue) in (opt.code, opt.id) or
                             isinstance(r.conditionValue, list) and opt.code in r.conditionValue)
                        for r in current_q.logicRules or [])
                    if explicit_terminal:
                        continue
                    if not any(excl in opt.label for excl in TERMINATION_EXCLUSIONS):
                        inferred_outcome = 'overquota' if '配额' in opt.label else 'screenout'
                        rule = LogicRule(
                            targetQuestionId='OVERQUOTA' if inferred_outcome == 'overquota' else 'TERMINATE',
                            condition="equals",
                            conditionValue=opt.code or opt.id,
                            action="jump_to",
                            outcome=inferred_outcome,
                        )
                        if not any(
                            r.targetQuestionId == rule.targetQuestionId
                            and str(r.conditionValue) == str(rule.conditionValue)
                            for r in current_q.logicRules or []
                        ):
                            current_q.logicRules.append(rule)

            # 3.1 检查题目描述或说明中的程序终止访问指令（例如：【程序：若选择1，则终止访问】）
            desc_text = f"{current_q.title} {current_q.description or ''}"
            term_matches = re.finditer(
                r"(?:若|如果|如)?\s*(?:选择|选|填)\s*([0-9A-Za-z\s\-,、到至分或和]+)[，,\s]*(?:则)?(?:"
                r"终止(?:访问|调查)?|结束(?:访问|调查)?|甄别(?:出局|剔除)?|退出(?:访问|调查)?|跳出|淘汰|配额(?:已)?满|不合格|terminate|screen\s*out"
                r")",
                desc_text,
                re.IGNORECASE,
            )
            for m in term_matches:
                expanded_vals = cls._expand_condition_values(m.group(1).strip())
                for v in expanded_vals:
                    if any(terminal_outcome(r.targetQuestionId, r.outcome) and
                           (str(r.conditionValue) == v or isinstance(r.conditionValue, list) and v in r.conditionValue)
                           for r in current_q.logicRules or []):
                        continue
                    rule = LogicRule(
                        targetQuestionId="TERMINATE",
                        condition="equals",
                        conditionValue=v,
                        action="jump_to",
                    )
                    if not any(
                        r.targetQuestionId == rule.targetQuestionId
                        and str(r.conditionValue) == str(rule.conditionValue)
                        for r in current_q.logicRules or []
                    ):
                        current_q.logicRules.append(rule)

        # Keep unresolved rules: validation must report them instead of turning
        # a conditional questionnaire into an unconditional one.
        return questions

    @classmethod
    def _extract_condition(cls, text: str) -> Optional[Dict[str, Any]]:
        """从题干说明中提取诸如【针对Q9选1-6分】的依赖关系"""
        for pattern in INLINE_RULE_PATTERNS:
            m = pattern.search(text)
            if m:
                source_code = m.group(1).strip()
                val_raw = m.group(2).strip()
                values = cls._expand_condition_values(val_raw)
                return {"source_code": source_code, "values": values}
        return None

    @classmethod
    def _extract_jump_target(cls, text: str) -> Optional[str]:
        """从选项文本提取跳转目标题号"""
        for pattern in JUMP_PATTERNS:
            m = pattern.search(text)
            if m:
                return m.group(1).strip()
        return None

    @classmethod
    def _expand_condition_values(cls, val_str: str) -> List[str]:
        """
        展开区间条件：
        '1-6分' -> ['1', '2', '3', '4', '5', '6']
        '1或2' -> ['1', '2']
        'A, B' -> ['A', 'B']
        """
        val_clean = val_str.replace("分", "").strip()

        # 区间匹配 1-6 或 1~6 或 1到6
        range_match = re.match(r"^(\d+)\s*[-~到至]\s*(\d+)$", val_clean)
        if range_match:
            start = int(range_match.group(1))
            end = int(range_match.group(2))
            if start <= end and end - start <= 20:
                return [str(i) for i in range(start, end + 1)]

        # 枚举匹配 1或2 / 1、2 / A, B
        split_items = re.split(r"[,、\s或和/]+", val_clean)
        cleaned_items = [item.strip() for item in split_items if item.strip()]
        return cleaned_items if cleaned_items else [val_str]
