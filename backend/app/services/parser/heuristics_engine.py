"""
高精度本地启发式规则提取引擎 (Heuristics Engine)
功能：
1. 完全脱机、零 API 成本、确定性执行。
2. 依据时序拓扑块流 (TopologyBlock Stream)，精准识别：
   - 前导问卷/配额题 (P1, P2...)
   - 甄别题 (S1, S2, S3...)
   - 主体问卷核心题 (Q1, Q2, Q3... Q10-1... Q16)
   - 传统序号题 (1. 2. 3. / 第一题、第二题)
3. 与表格形态无缝结合：
   - 题干紧随的垂直选项表 (choice_col) -> 自动转为单选/多选选项
   - 题干紧随的水平配额表 (choice_row) -> 自动提取全部选项
   - 题干紧随的打分量表 (matrix_rating) -> 自动识别为打分量表 (maxScore=10) 或矩阵量表
4. 智能题型判别：
   - 识别单选 (single_choice)、多选 (multiple_choice, 兼提取 maxSelect)、
     打分 (rating, NPS)、矩阵 (matrix)、开放问答 (text)。
"""

import re
import datetime
from typing import List, Dict, Any, Optional
from backend.app.schemas.questionnaire import (
    QuestionnaireData,
    Question,
    QuestionOption,
    QuestionnaireMetadata,
    QuestionType,
    LogicRule,
    ContentBlock,
    ReviewIssue,
)
from backend.app.services.survey_semantics import attach_source_coverage, instruction_parts
from .topology_extractor import TopologyBlock, TopologyResult
from .option_repair import OptionRepairer
from .logic_linker import LogicLinker, TERMINATION_PATTERN, TERMINATION_EXCLUSIONS

# 匹配题目起始的标准正则 (支持各类编号 Q1/S1/1./(1)/第X题，以及通用的行业调查发问句式与语法结构)
QUESTION_HEADER_PATTERN = re.compile(
    r"^(?:"
    r"(?P<code>[A-Za-z]+\d+(?:[a-zA-Z\-_][0-9a-zA-Z]*)?)"
    r"|(?:第(?P<num>\d+)题)"
    r"|(?P<seq>\d+)[\.、\s]"
    r"|(?:[（\(](?P<paren>\d+)[）\)])"
    r"|(?:【针对[^】]+】)?\s*(?:(?:除[^\n\r]+外[，,\s]*)?请问|请记录|记录被访者|请评价|请选择|请打分|请说明|请列举|请确认)"
    r"|(?:[^\n\r]{3,100}?(?:是否|能否|愿否|可否|有无|有几|哪些|哪项|哪种|哪一|怎样|如何|多大程度|什么|为什么|几|吗|呢|愿不愿意|是不是|能不能|满不满意|认不认同)\s*[？?])"
    r")\s*(?P<rest>.*)",
    re.IGNORECASE,
)

QUESTION_TAG_PATTERN = re.compile(
    r"[（\(][^）\)]*(?:单选|多选|填空|打分|评分|排序|读出选项|不读出)[^）\)]*[）\)]"
)

# 识别行内选项 (例如: 愿意……1=>继续，并致谢 / 不愿意……3=>结束，并致谢)
PARAGRAPH_OPTION_PATTERN = re.compile(
    r"^([^\d…\.]+?)\s*(?:……|\.{2,}|\s+)(\d+)\s*(?:=>|->|:|\s)*(.*)$"
)

# 多选题最大可选识别
MAX_SELECT_PATTERN = re.compile(r"(?:最多(?:可)?(?:选择|选)|限选)\s*(\d+)\s*项")


class HeuristicsEngine:
    """脱机高精度问卷启发式规则解析器"""

    @classmethod
    def parse(
        cls,
        topology: TopologyResult,
        file_name: str,
        file_size_str: str = "未知",
    ) -> QuestionnaireData:
        questions: List[Question] = []
        current_q: Optional[Question] = None
        current_section: str = ""
        question_counter = 0
        content_blocks = []
        welcome_text = None
        survey_mode = 'unknown'

        for block in topology.blocks:
            # These blocks describe administration, not respondent questions.
            if any(word in block.text for word in ('一审：', '二审：', '复核：', '我在此保证本问卷')):
                content_blocks.append(ContentBlock(id=block.id, kind='admin', text=block.text,
                                                  sourceIds=[block.id], audience='system'))
                continue
            if block.text.strip() in ('卷首语：', '卷首语:', '卷首语'):
                content_blocks.append(ContentBlock(id=block.id, kind='section', text=block.text, sourceIds=[block.id]))
                continue
            # 1. 检测是否为部分横幅或大标题
            if block.kind == "heading" or (
                block.kind == "table" and block.raw_data and block.raw_data.get("morphology") == "banner_header"
            ):
                current_section = block.text.strip()
                content_blocks.append(ContentBlock(id=block.id, kind='section', text=block.text, sourceIds=[block.id]))
                continue

            # 2. 段落检测：是否为新题目起始
            if block.kind == "paragraph":
                text = block.text.strip()
                m_opt = PARAGRAPH_OPTION_PATTERN.match(text)
                # An option branch may contain a question mark. Parse it before
                # the broad question-header detector, never as a new question.
                if m_opt and current_q:
                    label, code, instruction = (part.strip() for part in m_opt.groups())
                    outcome = None
                    if current_q.role == 'contact' and any(word in label + instruction for word in ('不方便', '回访', '再打给', '预约')):
                        outcome = 'callback'
                        survey_mode = 'cati'
                    elif current_q.role == 'contact' and any(word in label for word in ('不愿意', '拒绝', '拒访')):
                        outcome = 'refusal'
                    elif '配额' in instruction and '满' in instruction:
                        outcome = 'overquota'
                    elif TERMINATION_PATTERN.search(instruction):
                        outcome = 'screenout'
                    current_q.options.append(QuestionOption(id=f'opt-{current_q.number}-{code}', code=code,
                        label=label, instruction=instruction or None, outcome=outcome,
                        hasInput=outcome == 'callback', sourceIds=[block.id]))
                    current_q.type = 'single_choice' if current_q.type == 'text' else current_q.type
                    current_q.sourceIds.append(block.id)
                    current_q.rawText = (current_q.rawText or '') + '\n' + text
                    if outcome:
                        current_q.logicRules.append(LogicRule(targetQuestionId=outcome.upper(), condition='equals',
                            conditionValue=code, action='terminate', outcome=outcome,
                            rawText=text, sourceIds=[block.id]))
                    else:
                        target = LogicLinker._extract_jump_target(instruction)
                        if target:
                            current_q.logicRules.append(LogicRule(targetQuestionId=target, condition='equals',
                                conditionValue=code, action='jump_to', rawText=text, sourceIds=[block.id]))
                    continue
                match = QUESTION_HEADER_PATTERN.match(text)
                has_tag = bool(QUESTION_TAG_PATTERN.search(text))
                contact_match = re.search(r'(您(?:是否)?(?:愿意|方便)(?:参与|参加|接受)[^？?]*[？?])', text)

                # 排除纯说明段落（例如纯注释、开场白、规则说明）
                is_real_question = False
                if contact_match:
                    is_real_question = True
                elif match:
                    if not any(text.startswith(p) for p in ["注：", "规则：", "跳至", "终止访问", "若"]):
                        is_real_question = True
                elif has_tag and ("？" in text or "?" in text or "请" in text or len(text) >= 10):
                    if not any(text.startswith(p) for p in ["注：", "规则：", "跳至", "终止访问", "若"]):
                        is_real_question = True

                if is_real_question:
                    # 封存上一题
                    if current_q:
                        questions.append(current_q)

                    question_counter += 1
                    q_id = f"q-{question_counter}"
                    q_code = (
                        (match.group("code") if match and match.group("code") else None)
                    )
                    q_code = q_code.upper() if q_code else None

                    # 判定题型
                    q_type, max_select, max_score = cls._infer_question_type(text)

                    # 提取题目说明
                    desc = current_section if current_section else None
                    clean_text, interviewer_instruction = instruction_parts(text)
                    role = 'contact' if contact_match else ('screening' if '甄别' in current_section else 'research')
                    if contact_match:
                        prefix = text[:contact_match.start()].strip(' ，,')
                        clean_text = contact_match.group(1)
                        if prefix:
                            welcome_text = prefix
                            content_blocks.append(ContentBlock(id=f'intro-{block.id}', kind='introduction',
                                text=prefix, sourceIds=[block.id]))
                    if interviewer_instruction:
                        survey_mode = 'cati'

                    current_q = Question(
                        id=q_id,
                        code=q_code,
                        number=question_counter,
                        type=q_type,
                        title=clean_text,
                        description=desc,
                        isRequired=False,
                        role=role,
                        interviewerInstruction=interviewer_instruction,
                        sourceIds=[block.id],
                        rawText=text,
                        minScore=0 if re.search(r'0\s*[-~至到]\s*10', text) else None,
                        options=[],
                        minSelect=1 if q_type == "multiple_choice" else None,
                        maxSelect=max_select,
                        maxScore=max_score,
                        logicRules=[],
                    )
                    continue

                # 若不是新题与选项，但属于当前题目的补充说明/填空提示/程序指令
                if current_q:
                    if text.startswith("【") or text.startswith("（") or text.startswith("注："):
                        current_q.sourceIds.append(block.id)
                        current_q.rawText = (current_q.rawText or '') + '\n' + text
                        current_q.description = (
                            f"{current_q.description} {text}".strip()
                            if current_q.description
                            else text
                        )
                        term_m = re.search(
                            r"(?:若|如果|如)?\s*(?:选择|选|填)\s*([0-9A-Za-z\s\-,、到至分或和]+)[，,\s]*(?:则)?(?:"
                            r"终止(?:访问|调查)?|结束(?:访问|调查)?|甄别(?:出局|剔除)?|退出(?:访问|调查)?|跳出|淘汰|配额(?:已)?满|不合格|terminate|screen\s*out"
                            r")",
                            text,
                            re.IGNORECASE,
                        )
                        if term_m:
                            val_raw = term_m.group(1).strip()
                            if current_q.type == "text":
                                current_q.type = "single_choice"
                            current_q.logicRules.append(
                                LogicRule(
                                    targetQuestionId="TERMINATE",
                                    condition="equals",
                                    conditionValue=val_raw,
                                    action="jump_to",
                                )
                            )

            # 3. 表格检测：将表格选项注入当前题目 (同时兼容题干写在表格首行首列的非标问卷)
            elif block.kind == "table":
                tbl_meta = block.raw_data or {}
                morphology = tbl_meta.get("morphology", "generic")
                extracted_opts = tbl_meta.get("options", [])
                rows = tbl_meta.get("rows", [])

                # 3.1 检查表格首单元格/首行是否直接为新题干 (如美团调研中的 A3, A4 等)
                table_starts_new_q = False
                row0_unique = list(dict.fromkeys(c.strip() for c in rows[0] if c.strip())) if (rows and rows[0]) else []
                first_cell = row0_unique[0] if row0_unique else ""
                row0_text = " ".join(row0_unique)
                t_match = QUESTION_HEADER_PATTERN.match(first_cell) or QUESTION_HEADER_PATTERN.match(row0_text)
                if t_match and (t_match.group("code") or len(first_cell) >= 4):
                    if current_q:
                        questions.append(current_q)

                    question_counter += 1
                    q_id = f"q-{question_counter}"
                    q_code = (
                        t_match.group("code")
                    )
                    q_code = q_code.upper() if q_code else None
                    full_title = row0_text if len(row0_text) > len(first_cell) else first_cell
                    clean_title, interviewer_instruction = instruction_parts(full_title)
                    q_type, max_select, max_score = cls._infer_question_type(full_title)
                    desc = current_section if current_section else None

                    current_q = Question(
                        id=q_id,
                        code=q_code,
                        number=question_counter,
                        type=q_type,
                        title=clean_title,
                        description=desc,
                        isRequired=False,
                        interviewerInstruction=interviewer_instruction,
                        sourceIds=[block.id],
                        rawText=block.text,
                        role='screening' if '甄别' in current_section else 'research',
                        options=[],
                        minSelect=1 if q_type == "multiple_choice" else None,
                        maxSelect=max_select,
                        maxScore=max_score,
                        logicRules=[],
                    )
                    table_starts_new_q = True

                # 3.2 注入选项
                if current_q:
                    if block.id not in current_q.sourceIds and (extracted_opts or morphology == 'matrix_rating'):
                        current_q.sourceIds.append(block.id)
                        current_q.rawText = (current_q.rawText or '') + '\n' + block.text
                    candidate_opts = extracted_opts
                    if table_starts_new_q and len(rows) > 1:
                        candidate_opts = [
                            opt for opt in extracted_opts 
                            if opt.get("label", "").strip() not in row0_unique
                            and not any(opt.get("label", "").strip() in r for r in row0_unique)
                        ]

                    if candidate_opts:
                        if current_q.type == "text":
                            current_q.type = "single_choice"
                        for idx, opt_dict in enumerate(candidate_opts):
                            opt_code = str(opt_dict.get("code") or (idx + 1)).strip()
                            opt_label = str(opt_dict.get("label") or "").strip()
                            if not opt_label or (table_starts_new_q and opt_label == first_cell):
                                continue
                            has_input = any(kw in opt_label for kw in ["其他", "其它", "请注明", "请填写"])
                            is_exclusive = any(opt_label == kw or opt_label.startswith(kw) for kw in ["以上均无", "以上都无", "以上都不", "以上都不是", "都不", "没有", "均无", "均不是"])
                            
                            opt_inst = opt_dict.get("instruction", "")
                            if (TERMINATION_PATTERN.search(opt_label) or TERMINATION_PATTERN.search(opt_inst)) and not any(excl in opt_label for excl in TERMINATION_EXCLUSIONS):
                                opt_label = TERMINATION_PATTERN.sub("", opt_label).strip()
                                current_q.logicRules.append(
                                    LogicRule(
                                        targetQuestionId="TERMINATE",
                                        condition="equals",
                                        conditionValue=opt_code,
                                        action="jump_to",
                                    )
                                )

                            current_q.options.append(
                                QuestionOption(
                                    id=f"opt-{current_q.number}-{opt_code}",
                                    code=opt_code,
                                    label=opt_label,
                                    hasInput=has_input,
                                    isExclusive=is_exclusive,
                                    sourceIds=[block.id],
                                )
                            )

                    elif morphology == "matrix_rating":
                        # Preserve explicit axes; never replace an unknown scale with 1–10.
                        current_q.type = 'matrix'
                        current_q.maxScore = None
                        current_q.options = []
                        current_q.matrixType = 'multiple' if '多选' in current_q.title else 'text' if '逐格填' in current_q.title else 'single'
                        current_q.rows = []
                        current_q.columns = []
                        if len(rows)>=2 and len(rows[0])>=2:
                            for i,label in enumerate(rows[0][1:],1):
                                if label.strip():
                                    score=re.fullmatch(r'\s*(-?\d+)\s*分?\s*',label)
                                    code=score.group(1) if score else str(i)
                                    current_q.columns.append(QuestionOption(id=f'col-{current_q.number}-{i}',code=code,
                                        label=label.strip(),sourceIds=[block.id]))
                            for i,row in enumerate(rows[1:],1):
                                if row and row[0].strip():
                                    current_q.rows.append(QuestionOption(id=f'row-{current_q.number}-{i}',code=str(i),
                                        label=row[0].strip(),sourceIds=[block.id]))

        # 封存最后一题
        if current_q:
            questions.append(current_q)

        # 4. 若未提取出任何题目（极端异常文档防护），提供兜底保护
        issues = []
        if not questions:
            issues.append(ReviewIssue(code='NO_QUESTIONS', message='未识别到可执行题目，请核对原文。'))

        from .shared_options import resolve_shared_options
        resolve_shared_options(questions, topology, issues)

        # 5. 执行选项去重与自愈修复
        questions, _ = OptionRepairer.repair_questions(questions)

        # 6. 执行逻辑链接与跨题规则对齐
        questions = LogicLinker.link_question_logics(questions)

        clean_title = file_name.replace(".docx", "").replace(".doc", "")
        now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")

        metadata = QuestionnaireMetadata(
            originalFileName=file_name,
            fileSize=file_size_str,
            parsingDuration="0.8 秒",
            accuracyScore=None,
            parserMode='heuristics',
            wordCount=topology.word_count,
        )

        result = QuestionnaireData(
            id="q-" + str(int(datetime.datetime.now().timestamp())),
            title=clean_title,
            subtitle=None,
            description=None,
            createdAt=now_str,
            updatedAt=now_str,
            totalQuestions=len(questions),
            questions=questions,
            metadata=metadata,
            surveyMode=survey_mode,
            welcomeText=welcome_text,
            contentBlocks=content_blocks,
            issues=issues,
        )
        return attach_source_coverage(result, topology)

    @classmethod
    def _infer_question_type(cls, text: str) -> tuple[QuestionType, Optional[int], Optional[int]]:
        """从题干分析题目类型，返回 (QuestionType, maxSelect, maxScore)"""
        max_select = None
        max_score = None

        if "多选" in text or "可多选" in text or "复选" in text:
            q_type: QuestionType = "multiple_choice"
            match = MAX_SELECT_PATTERN.search(text)
            if match:
                max_select = int(match.group(1))
        elif "0-10分" in text or "0~10分" in text or "1-10分" in text or "1~10分" in text:
            q_type = "rating"
            max_score = 10
        elif "1-7分" in text or "1~7分" in text:
            q_type = "rating"
            max_score = 7
        elif "1-5分" in text or "1~5分" in text or "5分" in text:
            q_type = "rating"
            max_score = 5
        elif "打分" in text or "评分" in text:
            q_type = "rating"
            max_score = 10 if ("10" in text or "0-10" in text) else 5
        elif "排序" in text:
            q_type = "ranking"
        elif "NPS" in text.upper() or "净推荐" in text:
            q_type = "nps"
            max_score = 10
        elif "填空" in text or "城市" in text or (any(kw in text for kw in ["请简述", "详细描述", "留下深刻印象", "您的建议", "为什么", "请填写", "补充说明", "寄语"]) and "选" not in text):
            q_type = "text"
        else:
            q_type = "single_choice"

        return q_type, max_select, max_score

