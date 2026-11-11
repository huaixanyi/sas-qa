# Autonomous Survey Quality Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make DOCX-to-questionnaire generation source-evidenced, transaction-safe, observable, recoverable, and privacy-aware without an online editing workflow.

**Architecture:** Validate every LLM audit patch against the normalized source topology before staging it on a questionnaire copy. Compile and simulate the staged copy before committing it. Persist retry-safe stage checkpoints and telemetry in the parse record, while the final questionnaire stores immutable extraction artefacts and quality metrics.

**Tech Stack:** FastAPI, SQLAlchemy async, Pydantic, OpenAI-compatible structured output, pytest, Vue history API.

---

### Task 1: Source-evidenced patch validation and transactional repair

**Files:**
- Create: `backend/app/services/parser/audit_patch_validator.py`
- Modify: `backend/app/services/parser/llm_pipeline.py`
- Test: `backend/tests/test_audit_patch_validator.py`

- [ ] Write tests rejecting unknown source IDs, absent owner codes, invalid condition references, and a patch that creates a flow error.
- [ ] Stage question and RuleMap patches on a deep copy; require every finding and changed record to cite an extant source block.
- [ ] Compile and simulate the staged survey. Commit it only if source, dependency, flow, and SUR2 checks pass; otherwise retain the original with an auditable failed attempt.

### Task 2: Program-directive extraction and focused audit units

**Files:**
- Create: `backend/app/services/parser/directive_audit.py`
- Modify: `backend/app/services/parser/program_blocks.py`, `backend/app/services/parser/llm_pipeline.py`
- Test: `backend/tests/test_directive_audit.py`

- [ ] Extract a structured local action/condition/target checklist from program blocks through a strict LLM schema.
- [ ] Match checklist items one-to-one against RuleMap records and send only missing or mismatched units for focused RuleMap repair.
- [ ] Build final semantic-audit units from dependency edges, direct source blocks, shared option tables, and impacted targets; cap each model context deterministically.

### Task 3: Independent model, prompt provenance, retry, and resume

**Files:**
- Modify: `backend/app/core/config.py`, `backend/app/services/parser/llm_pipeline.py`
- Create: `backend/app/services/parser/llm_retry.py`, `backend/app/services/parser/parse_checkpoint.py`
- Test: `backend/tests/test_llm_retry.py`, `backend/tests/test_parse_checkpoint.py`

- [ ] Add audit-model configuration and prompt/schema/model/process hashes to extraction artefacts.
- [ ] Retry transient provider failures with bounded exponential backoff and record attempts/reasons.
- [ ] Save successful stage artefacts as checkpoints and resume from the latest compatible checkpoint on a retry of the same record.

### Task 4: Persistent telemetry, quality score, and privacy filtering

**Files:**
- Modify: `backend/app/models/record.py`, `backend/app/core/database.py`, `backend/app/schemas/record.py`, `backend/app/services/record_service.py`
- Create: `backend/app/services/parser/privacy.py`, `backend/app/services/parser/quality_score.py`
- Test: `backend/tests/test_parse_telemetry.py`, `backend/tests/test_privacy.py`, `backend/tests/test_quality_score.py`

- [ ] Add `parse_metrics_json` and write telemetry after each LLM call, including failures before a questionnaire exists.
- [ ] Redact phone numbers, email addresses, identity numbers, and address-like details from LLM-bound text and persisted patch payloads while retaining block references.
- [ ] Produce source coverage, executable completeness, unresolved-semantic count, and repair count as a persisted quality score.

### Task 5: Controlled DOCX and SUR2 regression suite

**Files:**
- Modify: `backend/tests/fixtures/cati_brand_regression.expected.json`, `backend/tests/test_document_parser.py`
- Create: `backend/tests/test_controlled_docx_regression.py`
- Modify: `backend/app/services/sur2/rule_capabilities.py`

- [ ] Replay deterministic structured LLM responses for the fixed DOCX and assert QuestionMap, RuleMap, runtime paths, and SUR2 output.
- [ ] Preserve unsupported SUR2 capabilities as manual until an explicit target-platform evidence fixture is registered.

### Task 6: Verification

- [ ] Run focused new tests after each task, then `python -m pytest backend/tests -q` and `pnpm build`.
- [ ] Confirm no parser stage exposes online-editing controls or changes unsupported semantics into executable SUR2 scripts.
