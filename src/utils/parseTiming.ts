type TimingRecord = {
  status: string;
  parseStartedAt?: string | null;
  parsingDurationMs?: number | null;
  questionnaire?: { metadata?: { parsingDuration?: string | null } | null } | null;
};

export function formatParseDuration(milliseconds: number): string {
  const totalSeconds = Math.max(0, Math.floor(milliseconds / 1000));
  const hours = Math.floor(totalSeconds / 3600);
  const minutes = Math.floor((totalSeconds % 3600) / 60);
  const seconds = totalSeconds % 60;
  if (hours) return `${hours}小时${String(minutes).padStart(2, '0')}分${String(seconds).padStart(2, '0')}秒`;
  if (minutes) return `${minutes}分${String(seconds).padStart(2, '0')}秒`;
  return `${seconds}秒`;
}

export function historyParseDurationText(record: TimingRecord, now = Date.now()): string {
  if (record.parsingDurationMs != null) return `解析耗时 ${formatParseDuration(record.parsingDurationMs)}`;
  if (record.status === 'parsing' && record.parseStartedAt) {
    const started = Date.parse(record.parseStartedAt);
    if (Number.isFinite(started)) return `已耗时 ${formatParseDuration(now - started)}`;
  }
  if (record.status === 'completed') {
    const legacy = record.questionnaire?.metadata?.parsingDuration;
    if (legacy) return `解析耗时 ${legacy}`;
  }
  return '';
}

export function shouldRefreshHistory(records: Array<{ status: string }>): boolean {
  return records.some(record => record.status === 'parsing');
}
