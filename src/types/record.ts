import { QuestionnaireData } from './questionnaire';

export type ParseStatus = 'completed' | 'parsing' | 'failed' | 'uploaded';

export interface HistoryRecord {
  id: string;
  fileName: string;
  fileSize: string;
  uploadTime: string;
  status: ParseStatus;
  progress?: number; // 0 - 100 for parsing
  statusText?: string;
  errorMessage?: string | null;
  taskId?: string;
  parseStartedAt?: string | null;
  parseCompletedAt?: string | null;
  parsingDurationMs?: number | null;
  questionnaire?: QuestionnaireData;
}

export interface HistoryRecordPage {
  total: number;
  limit: number;
  offset: number;
  items: HistoryRecord[];
}

export interface ParseStep {
  id: number;
  title: string;
  description: string;
  status: 'pending' | 'running' | 'completed' | 'error';
}

export interface ParseProgressEvent {
  step: number;
  percent: number;
  message: string;
  status: 'running' | 'completed' | 'error';
  recordId?: string;
  detailStage?: 'type_classification' | 'content_extraction' | 'local_repair' | 'rule_extraction' | 'global_merge' | 'logic_linking' | 'persistence' | 'completed';
  completedChunks?: number;
  totalChunks?: number;
  currentChunk?: number;
  retryCount?: number;
}

export interface NotificationItem {
  id: string;
  title: string;
  content: string;
  time: string;
  read: boolean;
  type: 'info' | 'success' | 'warning';
}
