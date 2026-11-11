# Extraction Artifacts and Unified RuleMap Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make question boundaries, type evidence, typed question details, cross-question rules, and answer references explicit, source-backed artifacts before SUR2 compilation.

**Architecture:** The DOCX topology remains the only source of document order and source IDs. Persist a parser-owned `ExtractionArtifacts` object beside the normalized questionnaire: `questionMap`, `questionDetails`, and `ruleMap`. The compiler consumes only normalized questions plus a linked rule graph; it never asks the LLM to produce SUR2 syntax. Existing exported questionnaires remain readable because all new artifact fields default to empty arrays.

**Tech Stack:** Python 3, Pydantic v2, OpenAI-compatible structured output, FastAPI, Vue 3, TypeScript, pytest, Node test runner.

---

## Implementation status — 2026-09-23

- [x] Task 1: persisted backward-compatible extraction artifacts.
- [x] Task 2: QuestionMap boundary/evidence validation and persistence.
- [x] Task 3: the detail LLM request now uses a discriminated QuestionDetail Structured Output schema. Choice, matrix, scale, number and text records own only legal fields; options and axes require source IDs at runtime.
- [x] Task 4: RuleMap is the exclusive cross-question semantic source for the LLM path. Detail output is stripped of routes, bindings and visibility; legacy regex inference is available only to non-LLM parser paths.
- [x] Task 5: unresolved semantics are emitted as manual SUR2 records; the review UI exposes QuestionMap evidence.
- [x] P1 follow-up: post-link global dependency review checks forward references, unresolved sources, backwards jumps and explicit shared-table associations. Shared headers are persisted as typed `SharedOptionLink` artefacts.
- [x] P1 follow-up: local repair receives only the affected QuestionMap, QuestionDetail, same-chunk RuleMap and cited source blocks, then repeats typed-detail, dependency and permissive SUR2 compilation validation.
- [x] P2 follow-up: a real-survey acceptance suite covers CATI consent/callback/refusal, shared brands, matrix, conditional model options, answer piping, cross-question jump and manual loop/quota/carry-forward records. `script.pdf` documents script primitives but has no target-platform validation for advanced flows, so those remain manual records.

## Locked decisions

1. A QuestionMap item is an auditable inference, not a second executable question model. It includes `code`, `type`, `captureKind`, `boundaryStartSourceId`, `boundaryEndSourceId`, `typeEvidenceSourceIds`, `boundaryEvidenceSourceIds`, `confidence`, and `rationale`.
2. Question details stay in the existing normalized `Question` fields for runtime and editing. `questionDetails` is an audit view keyed by original code and carries only source-backed extraction data and source IDs.
3. RuleMap owns all cross-question semantics: routes, question visibility, option visibility, answer bindings, and unresolved semantics. `logicRules`, `visibleWhen`, and `textBindings` are derived linked fields, not independently inferred in two stages.
4. Automatic local repair remains opt-in by deterministic failures. A repair may replace only the failing detail fields and may never change QuestionMap type or boundaries.
5. The SUR2 compiler accepts only the documented mappings. An unresolved semantic is kept source-linked, shown to the user, and emitted as a manual/export warning when unresolved export is allowed.

### Task 1: Persist source-backed extraction artifacts

**Files:**
- Create: `backend/app/schemas/extraction_artifacts.py`
- Modify: `backend/app/schemas/questionnaire.py`
- Modify: `src/types/questionnaire.ts`
- Test: `backend/tests/test_extraction_artifacts.py`

- [ ] **Step 1: Write failing persistence and compatibility tests.**

```python
def test_questionnaire_round_trips_question_map_with_evidence():
    data = QuestionnaireData.model_validate({
        **base_questionnaire(),
        'extractionArtifacts': {
            'questionMap': [{
                'code': 'AS8', 'type': 'single_choice', 'captureKind': 'simple',
                'boundaryStartSourceId': 'B0040', 'boundaryEndSourceId': 'B0042',
                'typeEvidenceSourceIds': ['B0040'], 'boundaryEvidenceSourceIds': ['B0040', 'B0042'],
                'confidence': 0.94, 'rationale': '题干明确标有单选',
            }],
            'questionDetails': [], 'ruleMap': {'rules': [], 'textBindings': [], 'unresolvedSemantics': []},
        },
    })
    assert data.extractionArtifacts.questionMap[0].boundaryEndSourceId == 'B0042'

def test_legacy_questionnaire_defaults_artifacts_to_empty():
    assert QuestionnaireData.model_validate(base_questionnaire()).extractionArtifacts.questionMap == []
```

- [ ] **Step 2: Run the tests before implementation.**

Run: `rtk proxy python -c "import sys,pytest; sys.path.insert(0, r'D:\\xian\\sas-qa'); raise SystemExit(pytest.main(['-q','backend/tests/test_extraction_artifacts.py']))"`

Expected: collection failure because `ExtractionArtifacts` does not exist.

- [ ] **Step 3: Define artifact models in one shared schema module.**

```python
class QuestionMapItem(BaseModel):
    code: str
    type: QuestionType
    captureKind: Literal['simple', 'numeric_with_coded_band']
    boundaryStartSourceId: str
    boundaryEndSourceId: str
    typeEvidenceSourceIds: list[str]
    boundaryEvidenceSourceIds: list[str]
    confidence: float = Field(ge=0, le=1)
    rationale: str

class ExtractionArtifacts(BaseModel):
    questionMap: list[QuestionMapItem] = Field(default_factory=list)
    questionDetails: list[QuestionDetailArtifact] = Field(default_factory=list)
    ruleMap: RuleMapArtifact = Field(default_factory=RuleMapArtifact)
```

Add `extractionArtifacts: ExtractionArtifacts = Field(default_factory=ExtractionArtifacts)` to `QuestionnaireData`, and mirror these types in the Vue model. Do not import parser contracts from a persistence schema; parser contracts import these shared types.

- [ ] **Step 4: Re-run focused tests.**

Run: same command as Step 2.

Expected: all tests pass.

### Task 2: Produce a complete QuestionMap before detail extraction

**Files:**
- Modify: `backend/app/services/parser/extraction_contract.py`
- Modify: `backend/app/services/parser/llm_pipeline.py`
- Modify: `backend/app/services/parser/semantic_chunker.py`
- Test: `backend/tests/test_question_map.py`

- [ ] **Step 1: Write failing tests for LLM evidence and local boundary validation.**

```python
def test_question_map_rejects_boundary_outside_primary_chunk():
    item = QuestionMapItem.model_validate(question_map_item('AS8', 'B0040', 'B0042'))
    assert validate_question_boundary(item, primary_source_ids={'B0040', 'B0041'}) == 'BOUNDARY_OUTSIDE_PRIMARY'

def test_pipeline_persists_classifier_evidence_and_confidence(monkeypatch):
    result = run_pipeline_with_classifier(monkeypatch, question_map_item('AS8', 'B0040', 'B0041'))
    assert result.extractionArtifacts.questionMap[0].confidence == 0.94
```

- [ ] **Step 2: Run the tests before implementation.**

Run: `rtk proxy python -c "import sys,pytest; sys.path.insert(0, r'D:\\xian\\sas-qa'); raise SystemExit(pytest.main(['-q','backend/tests/test_question_map.py']))"`

Expected: failure because the classifier contract has no boundary/evidence fields.

- [ ] **Step 3: Expand the first-pass strict contract and prompt.**

Replace `TypeClassificationQuestion` with `QuestionMapItem` in the first-pass response. The prompt must require evidence IDs from topology, a 0–1 confidence score, a concise rationale, and explicit first/last source blocks. Before accepting output, verify source IDs exist, `start <= end` in topology order, and the range does not claim a read-only dependency as a new question boundary. Emit `INVALID_QUESTION_BOUNDARY` instead of silently widening a boundary.

- [ ] **Step 4: Persist map entries and retain local topology ownership.**

```python
question_map = validate_question_map(classifier_result.questionMap, topology, chunk)
artifacts.questionMap.extend(question_map)
detail_context = build_chunk_context(topology, chunk.blocks, question_map=question_map)
```

Do not make the LLM decide document order. `SemanticChunker` remains the authority for chunk membership; the map only records and validates the inferred boundary.

- [ ] **Step 5: Re-run focused parser tests.**

Run: the commands from Steps 1 and 2 plus `backend/tests/test_two_stage_extraction.py`.

Expected: QuestionMap evidence is persisted and invalid boundaries become source-linked issues.

### Task 3: Replace the generic detail output with type-discriminated details

**Files:**
- Create: `backend/app/services/parser/question_detail_contract.py`
- Modify: `backend/app/services/parser/extraction_contract.py`
- Modify: `backend/app/services/parser/llm_pipeline.py`
- Test: `backend/tests/test_question_detail_contract.py`

- [ ] **Step 1: Write failing schema tests.**

```python
def test_matrix_detail_requires_matrix_type_and_source_backed_axes():
    with pytest.raises(ValidationError):
        QuestionDetailBatch.model_validate({'details': [{'code': 'M1', 'type': 'matrix', 'rows': []}]})

def test_choice_detail_cannot_return_matrix_axes():
    with pytest.raises(ValidationError):
        QuestionDetailBatch.model_validate({'details': [{'code': 'Q1', 'type': 'single_choice', 'rows': []}]})
```

- [ ] **Step 2: Run the tests before implementation.**

Run: `rtk proxy python -c "import sys,pytest; sys.path.insert(0, r'D:\\xian\\sas-qa'); raise SystemExit(pytest.main(['-q','backend/tests/test_question_detail_contract.py']))"`

Expected: import failure because the discriminated detail union does not exist.

- [ ] **Step 3: Create a discriminated union keyed by immutable QuestionMap type.**

```python
QuestionDetail = Annotated[
    ChoiceDetail | MatrixDetail | ScaleDetail | NumberDetail | TextDetail | DescriptionDetail,
    Field(discriminator='type'),
]

class ChoiceDetail(BaseModel):
    code: str
    type: Literal['single_choice', 'multiple_choice', 'ranking']
    options: list[QuestionOption]
    sourceIds: list[str]
    sharedOptionLinks: list[SharedOptionLink]
```

Define exact equivalents for matrix, rating/NPS, number input, text, and description. Every option, row, column, scale boundary, interview instruction, and shared-table header link must have source IDs. Arrays may be empty only when the model also emits a source-linked issue; this preserves incomplete source documents without allowing invented choices.

- [ ] **Step 4: Make the second LLM pass use the matching batch schema.**

Use the persisted QuestionMap as the only list of detail records that the LLM may return. Validate that each returned `code` exists once in the map and the returned discriminant equals its mapped type. Convert the typed detail to existing `Question` fields only after validation. Run `resolve_shared_options` only as corroboration; it must not create an association missing from both `sharedOptionLinks` and table headers.

- [ ] **Step 5: Re-run focused tests.**

Run: `rtk proxy python -c "import sys,pytest; sys.path.insert(0, r'D:\\xian\\sas-qa'); raise SystemExit(pytest.main(['-q','backend/tests/test_question_detail_contract.py','backend/tests/test_shared_options.py']))"`

Expected: invalid type fields fail schema validation; legitimate cross-block shared option tables keep their explicit associations.

### Task 4: Make RuleMap the single owner of cross-question semantics

**Files:**
- Modify: `backend/app/schemas/extraction_artifacts.py`
- Modify: `backend/app/services/parser/extraction_contract.py`
- Modify: `backend/app/services/parser/llm_pipeline.py`
- Modify: `backend/app/services/parser/logic_linker.py`
- Modify: `backend/app/services/answer_piping.py`
- Test: `backend/tests/test_rule_map.py`
- Test: `backend/tests/test_answer_piping.py`

- [ ] **Step 1: Write failing tests for text bindings and option visibility from RuleMap.**

```python
def test_rule_map_links_answer_binding_to_original_question_code():
    map_result = RuleMapArtifact.model_validate({
        'rules': [],
        'textBindings': [{'ownerQuestionCode': 'AS8', 'fieldPath': 'title',
                          'placeholder': '【插入AS7题答案】', 'sourceQuestionCode': 'AS7',
                          'valueType': 'answer', 'sourceIds': ['B0040']}],
        'unresolvedSemantics': [],
    })
    linked = link_rule_map(question_map(), details(), map_result)
    assert linked.questions_by_code['AS8'].textBindings[0].sourceQuestionId == 'AS7'
```

- [ ] **Step 2: Run the tests before implementation.**

Run: `rtk proxy python -c "import sys,pytest; sys.path.insert(0, r'D:\\xian\\sas-qa'); raise SystemExit(pytest.main(['-q','backend/tests/test_rule_map.py','backend/tests/test_answer_piping.py']))"`

Expected: failure because RuleMap has no `textBindings` field.

- [ ] **Step 3: Extend RuleMap artifacts and prompt.**

Add `textBindings` and `optionVisibilityRules` arrays. Each record names its owner code, target scope, source code, exact placeholder or option code, value type, condition tree where relevant, raw source text, and source IDs. The third LLM pass receives the complete QuestionMap and validated detail registry. For large documents, run it per connected dependency component, then run one small global reconciliation pass for edges crossing components.

- [ ] **Step 4: Derive executable fields only in the linker.**

```python
linked = link_rule_map(question_map, question_details, rule_map)
apply_logic_rules(linked.questions, linked.routes)
apply_visible_when(linked.questions, linked.option_visibility)
apply_text_bindings(linked.questions, linked.text_bindings)
```

Remove cross-question inference from the second-pass prompt. Keep the conservative legacy marker recognizer only for existing saved surveys without extraction artifacts; label its output as `LEGACY_INFERRED_BINDING`.

- [ ] **Step 5: Preserve unsupported records exactly.**

Map loop, randomization, carry-forward, quota, matrix branch, and unsupported dynamic binding to `unresolvedSemantics`. Do not convert them into `logicRules`, and do not remove their source text during linking.

- [ ] **Step 6: Re-run focused tests.**

Run: `rtk proxy python -c "import sys,pytest; sys.path.insert(0, r'D:\\xian\\sas-qa'); raise SystemExit(pytest.main(['-q','backend/tests/test_rule_map.py','backend/tests/test_answer_piping.py','backend/tests/test_option_visibility.py']))"`

Expected: answer references, routes, and option visibility derive from one RuleMap; unsupported semantics remain source-linked blockers.

### Task 5: Compile from linked artifacts and expose auditability

**Files:**
- Modify: `backend/app/services/survey_semantics.py`
- Modify: `backend/app/services/sur2/flow_adapter.py`
- Modify: `backend/app/services/sur2/sur2_exporter.py`
- Modify: `backend/app/api/v1/endpoints/questionnaire.py`
- Modify: `src/components/questionnaire/SurveyReview.vue`
- Test: `backend/tests/test_sur2_export.py`
- Test: `backend/tests/test_flow_contract.py`

- [ ] **Step 1: Write failing compiler-boundary tests.**

```python
def test_export_compiles_only_linked_answer_binding_and_keeps_loop_manual():
    result = export_sur2(questionnaire_with_linked_binding_and_loop())
    assert '#Q1-V#' in result.xml
    assert 'AS5 自动回圈 AS4' in result.manual_items
    assert 'FOR EACH' not in result.xml
```

- [ ] **Step 2: Run the tests before implementation.**

Run: `rtk proxy python -c "import sys,pytest; sys.path.insert(0, r'D:\\xian\\sas-qa'); raise SystemExit(pytest.main(['-q','backend/tests/test_sur2_export.py','backend/tests/test_flow_contract.py']))"`

Expected: failure because export does not report manual items from the unified artifact graph.

- [ ] **Step 3: Compile only the linked graph.**

`flow_adapter` must reject a route, option visibility rule, or text binding that has no valid QuestionMap/RuleMap source. `sur2_exporter` compiles supported linked records and puts unresolved records into existing `unresolved_rules`/warnings when `allow_unresolved=True`; otherwise it returns the same blocking issues without creating invalid scripts.

- [ ] **Step 4: Add a read-only audit panel.**

Expose QuestionMap evidence, QuestionDetail source links, RuleMap rules, and unresolved semantics in the review API. Add a collapsible “解析依据” panel showing original code, source block IDs, inference rationale, and compiler status. Editing a survey does not overwrite these artifacts; a reparse creates a fresh artifact set.

- [ ] **Step 5: Run full verification.**

Run:

```text
rtk proxy python -c "import sys,pytest; sys.path.insert(0, r'D:\\xian\\sas-qa'); raise SystemExit(pytest.main(['-q','backend/tests']))"
rtk proxy pnpm build
```

Expected: all backend tests pass and Vite production build completes with exit code 0.

## Plan self-review

- QuestionMap persistence and boundary evidence: Task 1–2.
- Per-type QuestionDetail and explicit shared table links: Task 3.
- Unified routes, visibility, answer references, and unsupported semantics: Task 4.
- SUR2 compilation limits, API audit view, and regression verification: Task 5.
- No target-platform behavior is assumed beyond the current documented compiler mappings; unsupported semantics remain manual records.
