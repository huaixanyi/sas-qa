import assert from 'node:assert/strict';
import test from 'node:test';
import { formatParseDuration, historyParseDurationText, shouldRefreshHistory } from './parseTiming.ts';

test('formats final and active parse durations without fractional seconds', () => {
  assert.equal(formatParseDuration(964_400), '16分04秒');
  assert.equal(formatParseDuration(45_999), '45秒');
  assert.equal(formatParseDuration(3_661_000), '1小时01分01秒');
  assert.equal(historyParseDurationText({status:'parsing', parseStartedAt:'2026-09-21T00:00:00Z'}, Date.parse('2026-09-21T00:02:15Z')), '已耗时 2分15秒');
  assert.equal(historyParseDurationText({status:'failed', parsingDurationMs:964_400}), '解析耗时 16分04秒');
});

test('uses legacy metadata only when new timing is genuinely absent', () => {
  assert.equal(historyParseDurationText({status:'completed', questionnaire:{metadata:{parsingDuration:'300.7 秒'}}}), '解析耗时 300.7 秒');
  assert.equal(historyParseDurationText({status:'completed', parsingDurationMs:0, questionnaire:{metadata:{parsingDuration:'300.7 秒'}}}), '解析耗时 0秒');
  assert.equal(historyParseDurationText({status:'uploaded', questionnaire:{metadata:{parsingDuration:'300.7 秒'}}}), '');
});

test('only refreshes the history list while a record is parsing', () => {
  assert.equal(shouldRefreshHistory([{status:'completed'}, {status:'parsing'}]), true);
  assert.equal(shouldRefreshHistory([{status:'completed'}, {status:'failed'}]), false);
});
