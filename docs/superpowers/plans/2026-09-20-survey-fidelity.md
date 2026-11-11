# Survey fidelity implementation plan

> Execute using subagent-driven-development for the independent frontend task; keep backend extraction, validation and export changes sequential.

**Goal:** Restore source-faithful CATI/CAWI survey content and make unsupported SUR2 semantics explicit.

**Architecture:** Extend the persisted QuestionnaireData contract rather than replace it. Extract source-backed content and typed outcomes, validate before export, and use the same rules for interactive previews. No automatic telephone-to-web rewriting or invented appointment platform integration.

**Tech stack:** Python/Pydantic/FastAPI, Vue 3/TypeScript, existing SUR2 compiler and Java regression validator.

## Contract

Questionnaire: surveyMode (`unknown|cati|cawi`), welcomeText, endText, contentBlocks (`id,kind,text,sourceIds,audience`; kind `introduction|closing|section|admin|unclassified`), issues (`code,message,questionId?,sourceIds,blocking`), reviewStatus (`unreviewed|reviewed`). Metadata: parserMode (`llm|heuristics|fallback|legacy`), fallbackReason, nullable accuracyScore.

Question: existing fields plus type `description`, role (`research|screening|contact|callback`), audience (`respondent|interviewer|system`), interviewerInstruction, sourceIds, rawText, isHidden, isSilentRecord, minScore, requiredSource (`explicit|default|unspecified`). Option: instruction, sourceIds, outcome (`success|screenout|overquota|refusal|callback|null`). Rule: outcome and sourceIds/rawText.

## Tasks

- [x] Add failing regression tests in backend/tests/test_survey_fidelity.py: actual CATI introduction branches, mocked LLM rule conversion, no fabricated fallback questions, round-trip extra fields, unknown target preservation, distinct terminal outcomes, incomplete choice/matrix export rejection, proper opening export, negated conditions, unsupported callback and hidden-node export rejection.
- [x] Extend backend/app/schemas/questionnaire.py; centralize semantic validation and source coverage in backend/app/services/survey_semantics.py. GET /questionnaire/{id}/validation returns {issues,canExportSur2}; export recomputes and returns HTTP 422 for blocking issues.
- [x] Fix parser LogicRule import; add source block IDs to model input; constrain prompt to faithful extraction and typed flow content; preserve new fields across chunks. Improve heuristic contact branches and source coverage. Expose fallback provenance instead of invented accuracy.
- [x] Update SUR2 adapter to preserve welcome/end, source numbering, negative conditions and supported outcomes. Remove fabricated choice/matrix content; reject unsupported visit outcomes and hidden/audience semantics. Existing low-level SUR2 IR stays compatible.
- [x] Frontend independent task: extend TS types; implement tested shared rule runtime and actual conditional CATI/CAWI preview; display real logic and source-backed instructions; surface validation and download failures; remove fake success/accuracy; allow saving explicit editorial changes using existing API.
- [x] Run targeted pytest suite, frontend runtime tests, TypeScript/build, then existing local parser/export tests and Java round-trip where available. Reparse actual uploaded example read-only and report limitations. Do not overwrite existing saved surveys automatically.

## Verification commands

```text
rtk proxy python -m pytest backend/tests/test_survey_fidelity.py -q
rtk proxy python -m pytest backend/tests/test_document_parser.py backend/tests/test_sur2_export.py -q
rtk npm run build
```

Expected: red tests first; passing regression tests after changes; export blocks semantic loss even if an XML file could technically be generated. Database/network integration tests must not write to real records. No Git commits: this workspace has no repository.

## Completion evidence (2026-09-20)

- Backend: `rtk proxy python -X utf8 -m pytest backend/tests/test_survey_fidelity.py backend/tests/test_document_parser.py backend/tests/test_sur2_export.py -q -k "not real_docx_parsing and not api_endpoint" --tb=short` — 30 passed; 2 live LLM/database tests deliberately excluded. Includes Java Reader/Writer round-trip.
- Frontend: `rtk proxy node --experimental-strip-types --test src/runtime/survey.test.mjs src/api/api.test.mjs` — 16 passed. `rtk proxy npx tsc --noEmit` and `rtk npm run build` passed.
- Browser: actual SurveyPreview component in `tests/survey-preview.html` verified callback attachment required/accepted, refusal ends the path, NPS 0 shows follow-up, 10 hides it, and CATI-to-CAWI mode conflict is explicit.
- Existing historical record validation returned `canExportSur2=false` with `LEGACY_REPARSE`; no stored record was overwritten.
- Real Word heuristic reparse now retains the complete introduction and contact options 1/2/3. It still contains unclassified source blocks and unsupported semantics; it is not represented as a fully verified questionnaire.

## Remaining platform-dependent work

Callback/refusal status mappings, hidden/silent fields and interviewer-only visibility require verified target-platform semantics. They are retained and export-blocking instead of being converted to screenout or respondent-visible content. Complex unsupported rules remain review issues. Live LLM output quality and an actual target CATI application import were not validated in this implementation; schema/mocked-model tests and Java format round-trip do not establish those guarantees. Old stored records require a new parse from the original Word document.
