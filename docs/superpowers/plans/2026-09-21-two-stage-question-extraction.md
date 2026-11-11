# Two-stage Question Extraction Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make question-type classification a separately validated prerequisite to extracting options and execution logic from DOCX questionnaire blocks.

**Architecture:** The parser will create semantic chunks from complete question units and direct source dependencies. A compact LLM classification pass identifies each primary question's type and evidence blocks; a second extraction pass receives that immutable type map and may only create fields permitted by each type. Deterministic validation catches choice questions without source-backed options and numeric questions that incorrectly retain coded options, reporting issues instead of silently exporting a contradictory structure.

**Tech Stack:** Python 3, Pydantic v2, OpenAI-compatible structured output, pytest.

---

### Task 1: Define the type-classification contract

**Files:**
- Modify: `backend/app/services/parser/extraction_contract.py`
- Test: `backend/tests/test_two_stage_extraction.py`

- [ ] **Step 1: Write failing contract tests**

```python
def test_type_classification_schema_requires_primary_question_evidence():
    from backend.app.services.parser.extraction_contract import question_type_plan_schema
    item = question_type_plan_schema()['properties']['questions']['items']
    assert set(item['required']) >= {'code', 'type', 'sourceIds', 'captureKind'}


def test_numeric_with_coded_bands_is_a_supported_classifier_capture_kind():
    from backend.app.services.parser.extraction_contract import TypeClassificationResult
    result = TypeClassificationResult.model_validate({
        'questions': [{'code': 'AS2', 'type': 'single_choice',
                       'captureKind': 'numeric_with_coded_band',
                       'sourceIds': ['B0012', 'B0014']}]
    })
    assert result.questions[0].captureKind == 'numeric_with_coded_band'
```

- [ ] **Step 2: Run the targeted test and verify it fails because the contract does not exist**

Run: `rtk pytest backend/tests/test_two_stage_extraction.py -q`

Expected: import failure for `question_type_plan_schema` and `TypeClassificationResult`.

- [ ] **Step 3: Add Pydantic models and a strict JSON schema**

```python
class TypeClassificationQuestion(BaseModel):
    code: Optional[str] = None
    sourceIds: list[str] = Field(default_factory=list)
    type: QuestionType
    captureKind: Literal['simple', 'numeric_with_coded_band'] = 'simple'


class TypeClassificationResult(BaseModel):
    questions: list[TypeClassificationQuestion] = Field(default_factory=list)


def question_type_plan_schema():
    return strict_schema(TypeClassificationResult.model_json_schema())
```

Use the same recursive strict-schema normalization used by `extraction_schema`, so both structured-output calls reject unspecified properties.

- [ ] **Step 4: Run the targeted test and verify it passes**

Run: `rtk pytest backend/tests/test_two_stage_extraction.py -q`

Expected: 2 passed.

### Task 2: Make semantic chunk planning the parser input

**Files:**
- Modify: `backend/app/services/parser/llm_pipeline.py`
- Modify: `backend/tests/test_context_builder.py`
- Test: `backend/tests/test_two_stage_extraction.py`

- [ ] **Step 1: Write failing pipeline tests for classification-before-extraction and chunk contexts**

```python
def test_pipeline_classifies_each_semantic_chunk_before_detail_extraction(monkeypatch):
    classifier = AsyncMock(return_value={'questions': [
        {'code': 'Q1', 'type': 'single_choice', 'captureKind': 'simple', 'sourceIds': ['B0001']}
    ]})
    extractor = AsyncMock(return_value={'title': '问卷', 'questions': [
        {'id': 'Q1', 'code': 'Q1', 'type': 'single_choice', 'title': '品牌？',
         'sourceIds': ['B0001'], 'options': [{'code': '1', 'label': '甲', 'sourceIds': ['B0002']}]}
    ]})
    monkeypatch.setattr(LLMPipeline, '_classify_chunk', classifier)
    monkeypatch.setattr(LLMPipeline, '_extract_chunk', extractor)
    result = asyncio.run(LLMPipeline.parse(doc, 'sample.docx'))
    assert classifier.await_count == len(SemanticChunker.plan_chunks(doc))
    assert extractor.await_count == len(SemanticChunker.plan_chunks(doc))
    assert result.questions[0].type == 'single_choice'
```

- [ ] **Step 2: Run the test and verify it fails because the two call boundaries do not exist**

Run: `rtk pytest backend/tests/test_two_stage_extraction.py::test_pipeline_classifies_each_semantic_chunk_before_detail_extraction -q`

Expected: attribute error for `_classify_chunk` or failed assertion that the old pipeline makes one request.

- [ ] **Step 3: Replace the full-document call with semantic chunk passes**

```python
chunks = SemanticChunker.plan_chunks(topology)
for chunk in chunks:
    context = build_chunk_context(topology, chunk.blocks)
    type_plans.append(await cls._classify_chunk(client, context, file_name, chunk.index, len(chunks)))
for chunk, type_plan in zip(chunks, type_plans):
    detail_parts.append(await cls._extract_chunk(client, context, type_plan, file_name, chunk.index, len(chunks)))
```

`_classify_chunk` uses the compact type-plan schema and a classifier-only system prompt. `_extract_chunk` uses the existing questionnaire schema, receives a JSON type plan in its user prompt, and uses a detail prompt that forbids changing classified types. Keep all calls sequential in this change so request concurrency cannot exceed the configured provider limit.

- [ ] **Step 4: Update the former single-call test**

Replace `test_pipeline_sends_entire_document_once_even_above_chunk_threshold` with a test that forces two chunks, asserts two classifier calls and two extractor calls, and confirms each detail context contains its direct dependencies but not unrelated question units.

- [ ] **Step 5: Run context and pipeline tests**

Run: `rtk pytest backend/tests/test_context_builder.py backend/tests/test_two_stage_extraction.py -q`

Expected: all selected tests pass.

### Task 3: Enforce type-driven extraction and diagnose contradictions

**Files:**
- Modify: `backend/app/services/parser/extraction_contract.py`
- Modify: `backend/app/services/parser/llm_pipeline.py`
- Test: `backend/tests/test_two_stage_extraction.py`

- [ ] **Step 1: Write failing regression tests for the two observed failures**

```python
def test_choice_type_with_source_backed_options_is_not_saved_empty(monkeypatch):
    result = parse_with_type_plan('AS7', 'single_choice', ['B0028', 'B0029'])
    assert any(issue.code == 'MISSING_OPTIONS' and issue.questionId == 'q-1'
               for issue in result.issues)


def test_numeric_with_coded_bands_keeps_codes_as_choice_and_reports_composite_capture(monkeypatch):
    result = parse_with_type_plan('AS2', 'single_choice', ['B0012', 'B0014'])
    assert result.questions[0].type == 'single_choice'
    assert any(issue.code == 'UNSUPPORTED_COMPOSITE_CAPTURE' for issue in result.issues)
```

- [ ] **Step 2: Run the regression tests and verify they fail**

Run: `rtk pytest backend/tests/test_two_stage_extraction.py -q`

Expected: missing issue assertions fail under the old conversion behavior.

- [ ] **Step 3: Add type-plan validation before conversion**

```python
def apply_type_plan(part, type_plan):
    by_code = {item.code.upper(): item for item in type_plan['questions'] if item.get('code')}
    for question in part.get('questions', []):
        planned = by_code.get(str(question.get('code') or '').upper())
        if planned:
            question['type'] = planned['type']
            if planned['captureKind'] == 'numeric_with_coded_band':
                part.setdefault('issues', []).append({
                    'code': 'UNSUPPORTED_COMPOSITE_CAPTURE',
                    'questionId': question.get('id') or question.get('code'),
                    'message': '原文同时要求记录数值和圈选编码区间，当前目标模型需人工确认数值字段映射。',
                    'sourceIds': planned['sourceIds'], 'blocking': True,
                })
```

For every choice-like planned type, if no extracted options are source-backed after `resolve_shared_options`, append a blocking `MISSING_OPTIONS` issue. For a `number_input` with extracted options, append `TYPE_OPTIONS_CONFLICT`; do not discard the source evidence.

- [ ] **Step 4: Extend detail prompt rules**

Add explicit instructions: the provided type plan is authoritative; choice types must enumerate source-backed options; number inputs must not output option lists; and `numeric_with_coded_band` must preserve coded bands as choices plus a composite-capture issue.

- [ ] **Step 5: Run the targeted regression tests**

Run: `rtk pytest backend/tests/test_two_stage_extraction.py -q`

Expected: all tests pass.

### Task 4: Preserve compatibility and verify parser behavior

**Files:**
- Modify: `backend/tests/test_shared_options.py`
- Modify: `backend/tests/test_flow_contract.py`
- Modify: `backend/tests/test_answer_piping.py`

- [ ] **Step 1: Update LLM-pipeline mocks to supply classifier and detail responses separately**

Every test that mocks the former `_call_llm_for_chunk` must mock `_classify_chunk` with matching `code`, `type`, and `sourceIds`, then mock `_extract_chunk` with the existing detail fixture.

- [ ] **Step 2: Run parser-focused tests**

Run: `rtk pytest backend/tests/test_context_builder.py backend/tests/test_shared_options.py backend/tests/test_flow_contract.py backend/tests/test_answer_piping.py backend/tests/test_option_visibility.py -q`

Expected: all selected tests pass.

- [ ] **Step 3: Run the complete backend test suite**

Run: `rtk pytest backend/tests -q`

Expected: exit code 0.

- [ ] **Step 4: Inspect changed files and test output before reporting completion**

Run: `rtk git diff -- backend/app/services/parser/extraction_contract.py backend/app/services/parser/llm_pipeline.py backend/tests/test_two_stage_extraction.py`

Expected: only the two-stage contract, parser path, and regression tests are changed. This workspace is not currently a Git repository, so use `rtk proxy python` to print changed-file timestamps and `rtk pytest` output as the verification record if `git diff` is unavailable.
