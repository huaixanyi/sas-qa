# RuleMap and Local Repair Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Separate cross-question semantics from question-detail extraction, compile only verified SUR2 capabilities, and repair only the source-backed questions that fail deterministic checks.

**Architecture:** DOCX topology and semantic chunks remain deterministic. Each chunk is classified, populated with type-constrained details, then sent to a RuleMap extraction call that returns canonical rule and unresolved-semantic records. After global linking, validators produce precise repair requests; a repair call receives one affected question and its direct source context, and results are revalidated before export.

**Tech Stack:** Python 3, Pydantic v2, OpenAI-compatible structured output, pytest.

---

### Task 1: Add RuleMap and unresolved-semantic contracts

**Files:**
- Modify: `backend/app/services/parser/extraction_contract.py`
- Modify: `backend/app/schemas/questionnaire.py`
- Test: `backend/tests/test_rule_map.py`

- [ ] Write failing tests that validate a source-backed `jump_to` RuleMap item and a preserved `loop` unresolved semantic.
- [ ] Add strict Pydantic RuleMap schemas and persisted unresolved-semantic records.
- [ ] Run `python -m pytest backend/tests/test_rule_map.py -q` and verify pass.

### Task 2: Run a third LLM RuleMap pass per semantic chunk

**Files:**
- Modify: `backend/app/services/parser/llm_pipeline.py`
- Modify: `backend/app/services/parser/extraction_contract.py`
- Test: `backend/tests/test_two_stage_extraction.py`

- [ ] Write a failing test proving each chunk invokes classification, detail extraction, then RuleMap extraction, and that a RuleMap rule is attached to its source question.
- [ ] Implement `_extract_rule_map_chunk`, merge its rules by original question code, and report this work as step 3 progress.
- [ ] Run the focused parser tests and verify pass.

### Task 3: Add deterministic local repair requests

**Files:**
- Modify: `backend/app/services/parser/llm_pipeline.py`
- Test: `backend/tests/test_rule_map.py`

- [ ] Write a failing test where a classified single-choice question with no detail options is repaired from its source chunk.
- [ ] Add a compact repair contract and invoke it only for source-backed `MISSING_OPTIONS` and `TYPE_OPTIONS_CONFLICT` candidates before model conversion.
- [ ] Reapply the immutable type plan, then continue global validation.
- [ ] Run focused tests and verify pass.

### Task 4: Preserve capability boundaries in validation and export

**Files:**
- Modify: `backend/app/services/survey_semantics.py`
- Modify: `backend/app/services/sur2/capabilities.py`
- Test: `backend/tests/test_rule_map.py`

- [ ] Write a failing test proving unresolved loop/random/quota semantics remain blocking and source-linked rather than becoming a generated route.
- [ ] Convert unresolved RuleMap records into review issues; leave only documented existing flow and answer-piping mappings as exportable.
- [ ] Run `python -m pytest backend/tests -q` and `pnpm build`.
