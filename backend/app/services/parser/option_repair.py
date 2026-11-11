"""
选项编号与完整性自愈修复器 (Option Repairer)
功能：
1. 识别并修复选项编号重复 (例如表格中多次出现选项编号 1, 1, 1 或空白)。
2. 在保证无歧义前提下，自动重排并赋予全局唯一的标准内部 code 与 id。
3. 忠实保留原编号为 source_code，确保物理追溯性。
4. 智能检测填空选项（如含有“其他”、“请注明”时自动设置 hasInput=True）。
"""

from collections import Counter
from typing import List, Dict, Any, Tuple
from backend.app.schemas.questionnaire import Question, QuestionOption


class OptionRepairer:
    """选项安全自愈修复器"""

    @classmethod
    def repair_questions(
        cls, questions: List[Question]
    ) -> Tuple[List[Question], List[Dict[str, Any]]]:
        """
        对所有题目的选项进行编号冲突消解、自增补齐与填空标记修复
        返回: (修复后的题目列表, 修复变更记录)
        """
        repairs_log: List[Dict[str, Any]] = []

        for q in questions:
            if not q.options:
                if q.type in ["single_choice", "multiple_choice", "ranking"]:
                    if any(kw in q.title for kw in ["（填空）", "（填空题）", "填空", "请注明", "请简述", "请记录"]):
                        q.type = "text"
                continue

            codes = [str(opt.code).strip() for opt in q.options]
            code_counts = Counter(codes)
            has_duplicates = any(c and count > 1 for c, count in code_counts.items())
            has_blanks = any(not c for c in codes)

            used_codes = set()
            new_options: List[QuestionOption] = []

            for idx, opt in enumerate(q.options):
                orig_code = str(opt.code).strip()
                label = opt.label.strip()

                # 智能识别填空型选项
                has_input = opt.hasInput or any(
                    kw in label for kw in ["请注明", "请填写", "其他", "其它", "指定"]
                )

                # 智能识别排他互斥选项
                is_exclusive = bool(opt.isExclusive) or any(
                    label == kw or label.startswith(kw) for kw in ["以上均无", "以上都无", "以上都不", "以上都不是", "都不", "没有", "均无", "均不是"]
                )

                # 判定是否需要重新编号
                assigned_code = orig_code
                if not assigned_code or assigned_code in used_codes:
                    # 分配自增代号
                    if orig_code.isdecimal():
                        candidate_num = int(orig_code) + 1 if orig_code else (idx + 1)
                        while str(candidate_num) in used_codes:
                            candidate_num += 1
                        assigned_code = str(candidate_num)
                    else:
                        candidate_letter = chr(ord('A') + idx) if idx < 26 else f"OPT_{idx + 1}"
                        while candidate_letter in used_codes:
                            candidate_letter = f"{candidate_letter}_{idx + 1}"
                        assigned_code = candidate_letter

                    repairs_log.append({
                        "question_id": q.id,
                        "question_number": q.number,
                        "option_index": idx,
                        "original_code": orig_code,
                        "repaired_code": assigned_code,
                        "label": label,
                        "reason": "选项编号缺失或重复，自动分配唯一标识",
                    })

                used_codes.add(assigned_code)

                # 生成标准 Option ID
                opt_id = f"opt-{q.number}-{assigned_code}"

                repaired_opt = opt.model_copy(update=dict(
                    id=opt_id, code=assigned_code, sourceCode=opt.sourceCode if opt.sourceCode is not None else orig_code,
                    label=label, hasInput=has_input, isExclusive=is_exclusive,
                ))
                new_options.append(repaired_opt)

            q.options = new_options

        return questions, repairs_log
