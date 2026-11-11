"""Locate DOCX program-instruction blocks before semantic RuleMap auditing."""
from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any, Iterable

_QUESTION = re.compile(r'(?<![A-Za-z0-9_-])([A-Za-z]{1,8}\d+[A-Za-z0-9_-]*)(?![A-Za-z0-9_-])')
_KIND_PATTERNS = {
    'text_binding': re.compile(r'(?:插入|引用|代入|带入).{0,24}(?:题答案|答案|选项|填写内容)|[（(【\[].{0,40}(?:插入|引用|代入|带入)'),
    'route': re.compile(r'(?:若|如果|当|则|跳至|跳转|结束访问|终止访问|结束问卷|筛选终止)'),
    'visibility': re.compile(r'(?:显示|隐藏|不显示|跳过)'),
    'loop': re.compile(r'(?:回圈|循环|逐一|依次询问)'),
    'randomization': re.compile(r'(?:随机|乱序)'),
    'quota': re.compile(r'(?:配额|满额)'),
    'carry_forward': re.compile(r'(?:自动带入|带入.{0,24}选项|复制.{0,24}选项)'),
}


@dataclass(frozen=True)
class ProgramDirective:
    kind: str
    source_id: str
    raw_text: str
    question_codes: tuple[str, ...]
    has_condition: bool
    has_target: bool
    target_question_code: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {'kind': self.kind, 'sourceIds': [self.source_id], 'rawText': self.raw_text,
                'questionCodes': list(self.question_codes), 'hasCondition': self.has_condition,
                'hasTarget': self.has_target, 'targetQuestionCode': self.target_question_code}


def extract_program_blocks(blocks: Iterable[Any]) -> list[ProgramDirective]:
    """Return procedural instructions, excluding ordinary question wording."""
    directives: list[ProgramDirective] = []
    for block in blocks:
        text, source_id = str(getattr(block, 'text', '') or ''), str(getattr(block, 'id', '') or '')
        if not text or not source_id:
            continue
        codes = tuple(dict.fromkeys(code.upper() for code in _QUESTION.findall(text)))
        has_condition = bool(re.search(r'(?:若|如果|当|选(?:中|择)|=|等于|不等于|大于|小于)', text))
        has_target = bool(re.search(r'(?:跳至|跳转|显示|隐藏|结束|终止|插入|带入|回圈|循环)', text))
        target_match = re.search(r'(?:跳至|跳到|跳转至|跳转到|显示|隐藏)\s*(?:第)?\s*([A-Za-z]{1,8}\d+[A-Za-z0-9_-]*)', text)
        target_code = target_match.group(1).upper() if target_match else None
        structural = bool(re.search(r'(?:程序|逻辑|跳转|访问|规则)', text))
        for kind, pattern in _KIND_PATTERNS.items():
            if pattern.search(text) and (structural or kind in {
                'text_binding', 'route', 'visibility', 'loop', 'randomization', 'quota', 'carry_forward',
            }):
                directives.append(ProgramDirective(kind, source_id, text, codes, has_condition, has_target, target_code))
    return directives
