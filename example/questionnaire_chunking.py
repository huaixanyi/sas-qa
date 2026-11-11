"""
确定性无损分块规划器 (源自 qav3/questionnaire_chunking.py)
核心特性:
1. 识别题号锚点 (QUESTION_HEADER: Q/P/S+数字)，将文档证据块聚合成最小不可拆分单元 (Units)。
2. 将前导说明 (如开场白、导言) 紧密绑定到第一道题，避免孤立块丢失。
3. 严格在题目边界处规划分块 (Chunks)，限制 max_blocks，保证题干、表格与选项绝不跨块撕裂。
4. 建立统一的全局题号映射字典 (source_code_map)，给每个 Chunk 赋予独立的 question_codes 清单。
"""
from __future__ import annotations

import re
from typing import Any


QUESTION_HEADER = re.compile(
    r"^\s*(?P<code>[QPS]\s*\d+(?:\.\d+)?)(?!\d)",
    re.IGNORECASE,
)


def _source_code(text: str) -> str | None:
    match = QUESTION_HEADER.match(text or "")
    if not match:
        return None
    return re.sub(r"\s+", "", match.group("code")).upper().rstrip(".．、:：")


def _units(blocks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """以题目为粒度划分连续单元，前置导语与第一题保持同一单元"""
    units: list[dict[str, Any]] = []
    leading: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    for block in blocks:
        source_code = _source_code(str(block.get("text", "")))
        if source_code:
            if current is not None:
                units.append(current)
            current = {"source_code": source_code, "blocks": [*leading, block]}
            leading = []
        elif current is None:
            leading.append(block)
        else:
            current["blocks"].append(block)
    if current is not None:
        units.append(current)
    elif leading:
        units.append({"source_code": None, "blocks": leading})
    return units


def plan_questionnaire_chunks(document: dict[str, Any], *, max_blocks: int = 96) -> dict[str, Any]:
    """
    对文档所有证据块进行确定性分块规划，绝不拆断识别出的任何一个题目单元。
    该结果为纯规划清单，不消耗 LLM Token，作为下游分块调用的调度输入。
    """
    blocks = document.get("blocks") if isinstance(document, dict) else None
    if not isinstance(blocks, list) or not blocks:
        raise ValueError("document.blocks 必须是非空数组")
    if not isinstance(max_blocks, int) or max_blocks < 1:
        raise ValueError("max_blocks 必须为正整数")
    if any(not isinstance(block, dict) or not isinstance(block.get("id"), str) for block in blocks):
        raise ValueError("每个证据块必须是带有唯一 id 的对象")

    units = _units(blocks)
    chunks: list[dict[str, Any]] = []
    current: list[dict[str, Any]] = []
    for unit in units:
        unit_blocks = unit["blocks"]
        if current and len(current) + len(unit_blocks) > max_blocks:
            chunks.append({"blocks": current})
            current = []
        current.extend(unit_blocks)
    if current:
        chunks.append({"blocks": current})

    questions: list[dict[str, str]] = []
    source_to_code: dict[str, str] = {}
    for unit in units:
        source_code = unit["source_code"]
        if source_code is None:
            continue
        if source_code in source_to_code:
            continue
        code = f"Q{len(questions) + 1}"
        source_to_code[source_code] = code
        questions.append({"code": code, "source_code": source_code, "source_id": unit["blocks"][-1]["id"]})

    for index, chunk in enumerate(chunks, start=1):
        chunk["id"] = f"C{index}"
        chunk["source_ids"] = [block["id"] for block in chunk["blocks"]]
        chunk["question_codes"] = [
            entry["code"] for entry in questions if entry["source_id"] in chunk["source_ids"]
        ]

    return {
        "version": "questionnaire-chunk-plan-v1",
        "chunks": chunks,
        "questions": questions,
        "source_code_map": source_to_code,
    }
