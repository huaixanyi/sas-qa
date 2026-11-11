# DOCX survey pipeline implementation plan

> Execute with subagent-driven-development; use regression tests before changing behavior. User authorized steps 1–6. No Git repository; no commits or worktrees. Do not call live LLMs or overwrite saved surveys during tests.

**Goal:** Source-traceable DOCX text/table extraction, explicit SUR2 capability boundaries, compound survey rules, consistent simulation/export and visual correction.

**Architecture:** Keep QuestionnaireData backward-compatible. Add `sourceBlocks`, matrix subtypes and recursive `when` conditions to existing rules. Normalize aliases and legacy rules once; validate and compile the resulting flow. Frontend uses the same condition contract and shared conformance cases. Preserve unsupported semantics as blocking review issues. Images/OCR are excluded, without detection.

**Tech stack:** Python/Pydantic/FastAPI, python-docx, Vue/TypeScript, SUR2 XML/Java reader-writer.

## Contract

- `SourceBlock`: id, kind, text, location, story (`body|header|footer`), orderIndex. Auxiliary stories are reviewable source material, not automatically executable questions.
- `Question.matrixType`: `single|multiple|text`, default single for legacy matrix.
- `ConditionExpression`: op (`all|any|not|eq|ne|in|not_in|gt|gte|lt|lte|answered|not_answered`), optional questionId, value (string/number/string[]/null), children[]. Composite arity validated. References use question IDs or original codes.
- `LogicRule.when`: optional ConditionExpression. Legacy condition/conditionValue remain accepted; when takes precedence. Rules remain attached to the step where jump/end executes; display rules are evaluated before their target.
- Missing answers make ordinary comparisons unknown, including negation; only explicit not_answered matches missing. Optional empty steps and description owners still execute explicit routes. Multiple show constraints are AND, any hide wins. Multiple different jump/end destinations matching at once are errors. Backward/future dependencies cannot silently execute.
- GET `/questionnaire/capabilities` exposes supported/manual semantics with mapping evidence. POST `/questionnaire/analyze` accepts an unsaved draft for the same validation used on export. POST `/questionnaire/simulate` provides backend reference execution.

## Tasks

- [x] 1. Add failing DOCX scope/nested/story tests; restrict upload to DOCX and preserve nested text order/cell coordinates. Files: storage_service.py, topology_extractor.py, frontend upload surfaces. Headers/footers retained separately.
- [x] 2. Read local SUR2 docs/code, create capability registry + endpoint + user-facing matrix. Mark unverified target behaviors manual instead of guessing fields.
- [x] 3. Add schema models and failing compound condition/matrix tests. Implement typed condition normalization, evaluation and flow checks in focused service modules.
- [x] 4. Extend strict extraction contract, classify then assemble then globally link references. Preserve source snapshots, matrixType and when. Retain unknown semantics/issues and source locations.
- [x] 5. Validate option/axis references, bounds, dependencies, conflicting routes and basic reachability. Compile compound conditions with matching missing-answer semantics; use shared fixtures for Python/TS execution.
- [x] 6. Implement visual editor for survey/questions/options/matrix axes/rules, source/issue navigation, unsaved draft validation, matrix preview and supported SUR2 mappings. Save only on explicit editor action.
- [x] Review requirements, code quality, targeted tests, TypeScript/build and browser scenarios. Java round-trip validates serialization, not target-platform script execution.

## Verification

`rtk proxy python -X utf8 -m pytest backend/tests/test_docx_scope.py backend/tests/test_flow_contract.py backend/tests/test_survey_fidelity.py backend/tests/test_document_parser.py backend/tests/test_sur2_export.py -q -k "not real_docx_parsing and not api_endpoint" --tb=short`

`rtk proxy node --experimental-strip-types --test src/runtime/survey.test.mjs src/runtime/conditions.test.mjs src/runtime/editor.test.mjs src/api/api.test.mjs`

`rtk proxy npx tsc --noEmit`

`rtk npm run build`

Browser: edit a synthetic draft, validate compound rule, preview paths/matrix answers, inspect source location and unsupported capability messages without writing production records.

## Completion evidence

- Final safe backend suite: **60 passed, 2 deselected**. The excluded tests call live LLM/database paths. New mapping test round-trips Decimal, multiple/text matrices and static Hidden through the local Java Reader/Writer.
- Frontend: **32 passed**; TypeScript noEmit and Vite production build passed.
- Browser actual Vue component: title edit remained an unsaved draft; analyze did not save; age >= 18 AND buyer=yes revealed multiple matrix, age=17 removed it; multiple matrix answers plus one optional text-matrix cell passed simulation.
- Additional independent review compared 8,100 synthetic execution cases with an independent SUR2 IR interpreter. This is logic-level evidence, not execution in the target CATI platform.
- Existing uploaded DOCX files were re-read with heuristics only, without database writes or provider calls. They still report manual-review/unsupported-content issues and are not represented as universally correct conversions.
- Source snapshots now include cell coordinates; auxiliary header/footer stories stay outside executable body order. No image detection or OCR was added.
- No historical saved record was overwritten; no commit was possible because this workspace has no Git repository.

## Boundaries

Confirmed mapping: basic questions, three matrix subtypes, compound conditions, Decimal number fields, static hidden nonrequired nonexecuting fields. Platform-specific interviewer-only visibility, callback/refusal status configuration, silent assignment, text comparison escaping, matrix-cell branches and advanced random/loop/piping/quota remain explicit manual blockers. Flow analysis partitions answers up to 4096 combinations; over-limit reachability is disclosed as partial, and unresolved route-overlap analysis blocks export. Floating textboxes follow XML anchor order, not inferred visual page coordinates. Live LLM quality and real target-platform script behavior were not end-to-end validated.
