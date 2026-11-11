# History Parse Timing Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Persist parse start/end/duration on every history record and show live or final elapsed time in history cards.

**Architecture:** `history_records` owns authoritative task timestamps and milliseconds. `RecordService` maps those fields to the REST schema, while the Pinia store refreshes only while records are parsing. The card formats duration from the supplied record and falls back only to legacy questionnaire metadata.

**Tech Stack:** FastAPI, SQLAlchemy async, Pydantic, Vue 3, Pinia, TypeScript, pytest, Node test runner.

---

### Task 1: Persist and expose timing fields

**Files:**
- Modify: `backend/app/models/record.py`
- Modify: `backend/app/schemas/record.py`
- Modify: `backend/app/core/database.py`
- Modify: `backend/app/services/record_service.py`
- Test: `backend/tests/test_record_timing.py`

- [ ] **Step 1: Write failing tests**

```python
async def test_complete_record_exposes_authoritative_parse_timing():
    record = await RecordService.create_record(db, 'r1', 'a.docx', '1 KB')
    assert record.parse_started_at is not None
    await RecordService.update_record_complete(db, 'r1', questionnaire)
    result = await RecordService.get_record_by_id(db, 'r1')
    assert result.parseStartedAt is not None
    assert result.parseCompletedAt is not None
    assert result.parsingDurationMs >= 0
```

- [ ] **Step 2: Run test to verify it fails**

Run: `rtk proxy python -X utf8 -m pytest backend/tests/test_record_timing.py -q`

Expected: FAIL because timing fields do not exist.

- [ ] **Step 3: Implement persistence and schema mapping**

```python
parse_started_at = Column(DateTime, nullable=True)
parse_completed_at = Column(DateTime, nullable=True)
parsing_duration_ms = Column(Integer, nullable=True)

def finish_parse(record, now):
    record.parse_completed_at = now
    record.parsing_duration_ms = max(0, round((now - record.parse_started_at).total_seconds() * 1000))
```

Use this helper for both successful and failed records. Add idempotent `ALTER TABLE ... ADD COLUMN` checks for existing databases. Return ISO 8601 UTC timestamps and nullable duration in `HistoryRecordSchema`.

- [ ] **Step 4: Run backend timing tests**

Run: `rtk proxy python -X utf8 -m pytest backend/tests/test_record_timing.py -q`

Expected: PASS.

### Task 2: Mark failure timing and keep completed behavior

**Files:**
- Modify: `backend/app/api/v1/endpoints/parse.py`
- Modify: `backend/app/services/record_service.py`
- Test: `backend/tests/test_record_timing.py`

- [ ] **Step 1: Write failing failure-path test**

```python
async def test_failed_parse_has_end_and_duration():
    await RecordService.mark_record_failed(db, 'r1', '解析异常')
    result = await RecordService.get_record_by_id(db, 'r1')
    assert result.status == 'failed'
    assert result.parseCompletedAt is not None
    assert result.parsingDurationMs >= 0
```

- [ ] **Step 2: Run test to verify it fails**

Run: `rtk proxy python -X utf8 -m pytest backend/tests/test_record_timing.py -q`

Expected: FAIL because failed records are not persisted with timing.

- [ ] **Step 3: Implement the failure transition**

```python
await RecordService.mark_record_failed(db_session, record_id, '解析异常')
```

Call it from the background parsing exception path before publishing the error progress event. Preserve safe user-facing error text and do not persist provider response bodies.

- [ ] **Step 4: Run backend timing and parser endpoint tests**

Run: `rtk proxy python -X utf8 -m pytest backend/tests/test_record_timing.py backend/tests/test_document_upload.py -q`

Expected: PASS.

### Task 3: Render and refresh history timing

**Files:**
- Modify: `src/types/record.ts`
- Modify: `src/stores/useAppStore.ts`
- Modify: `src/components/workbench/HistoryCard.vue`
- Modify: `src/views/FullHistoryView.vue`
- Test: `src/stores/useAppStore.test.mjs`
- Test: `src/components/workbench/history-timing.test.mjs`

- [ ] **Step 1: Write failing formatting and refresh tests**

```javascript
test('formats a completed duration and legacy fallback', () => {
  assert.equal(formatParseDuration(964400), '16分04秒');
  assert.equal(displayParseDuration(legacyRecord), '解析耗时 5分01秒');
});

test('refresh loop exists only while parsing records exist', async () => {
  store.applyRecords([{ status: 'parsing' }]);
  assert.equal(intervals.size, 1);
  store.applyRecords([{ status: 'completed' }]);
  assert.equal(intervals.size, 0);
});
```

- [ ] **Step 2: Run test to verify it fails**

Run: `rtk proxy node --experimental-strip-types --test src/stores/useAppStore.test.mjs src/components/workbench/history-timing.test.mjs`

Expected: FAIL because duration utilities and parsing refresh management do not exist.

- [ ] **Step 3: Implement type, rendering, and refresh lifecycle**

```ts
parseStartedAt?: string | null;
parseCompletedAt?: string | null;
parsingDurationMs?: number | null;
```

Format active duration as `Date.now() - Date.parse(parseStartedAt)`. Start one 2-second interval after each successful list load only when a parsing record exists; clear it otherwise and during store disposal. For legacy completed records, retain metadata `parsingDuration` as text fallback only.

- [ ] **Step 4: Run frontend tests and build**

Run: `rtk proxy node --experimental-strip-types --test src/stores/useAppStore.test.mjs src/components/workbench/history-timing.test.mjs src/api/api.test.mjs`

Expected: PASS.

Run: `rtk proxy npx tsc --noEmit && rtk proxy npm run build`

Expected: PASS.
