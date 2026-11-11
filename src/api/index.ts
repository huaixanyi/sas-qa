import type {
  AuthSession,
  HistoryRecord,
  HistoryRecordPage,
  LoginResult,
  NotificationItem,
  ParseProgressEvent,
  QuestionnaireData,
} from '../types';

const envBackendPort = import.meta.env.VITE_BACKEND_PORT || '8000';
const defaultHost = typeof window !== 'undefined' && window.location.hostname ? window.location.hostname : 'localhost';
// Use Vite's same-origin proxy in development so the browser never needs a
// credentialed CORS preflight. Deployments keep their explicit backend URL.
export const BACKEND_BASE_URL = import.meta.env.VITE_BACKEND_URL || (
  import.meta.env.DEV ? '/api/v1' : `http://${defaultHost}:${envBackendPort}/api/v1`
);

let csrfToken: string | null = null;

function isWriteMethod(method?: string): boolean {
  return !!method && !['GET', 'HEAD', 'OPTIONS'].includes(method.toUpperCase());
}

async function request(path: string, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers);
  if (isWriteMethod(init.method) && csrfToken) headers.set('X-CSRF-Token', csrfToken);
  return fetch(`${BACKEND_BASE_URL}${path}`, { ...init, headers, credentials: 'include' });
}

async function errorMessage(res: Response, fallback: string): Promise<string> {
  const body = await res.json().catch(() => ({}));
  return typeof body.detail === 'string' ? body.detail : fallback;
}

/** Backend API client. Authentication uses an HttpOnly cookie; only CSRF state stays in memory. */
export const api = {
  setCsrfToken(token: string | null): void { csrfToken = token; },

  async login(username: string, password: string): Promise<LoginResult> {
    const res = await request('/auth/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username, password }),
    });
    if (!res.ok) throw new Error(await errorMessage(res, '登录失败'));
    return res.json();
  },

  async logout(): Promise<void> {
    const res = await request('/auth/logout', { method: 'POST' });
    if (!res.ok && res.status !== 401) throw new Error(await errorMessage(res, '退出登录失败'));
  },

  async getCurrentSession(): Promise<AuthSession> {
    const res = await request('/auth/me');
    if (!res.ok) throw new Error(await errorMessage(res, '登录状态已失效'));
    return res.json();
  },

  async downloadQuestionnaire(id: string, format: 'docx' | 'xlsx' | 'json' | 'sur2', name: string): Promise<void> {
    const res = await request(`/questionnaire/${id}/export?format=${format}`);
    if (!res.ok) throw new Error(await errorMessage(res, `导出失败: HTTP ${res.status}`));
    const url = URL.createObjectURL(await res.blob());
    const anchor = document.createElement('a');
    anchor.href = url;
    anchor.download = `${name}.${format}`;
    anchor.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  },

  async getHistoryRecords(options: {
    status?: string;
    keyword?: string;
    limit?: number;
    offset?: number;
  } = {}): Promise<HistoryRecordPage> {
    const params = new URLSearchParams();
    if (options.status) params.append('status', options.status);
    if (options.keyword) params.append('keyword', options.keyword);
    if (options.limit) params.append('limit', String(options.limit));
    if (options.offset) params.append('offset', String(options.offset));
    const res = await request(`/records${params.size ? `?${params}` : ''}`);
    if (!res.ok) throw new Error(await errorMessage(res, `获取历史记录失败: HTTP ${res.status}`));
    return res.json();
  },

  async getQuestionnaireById(id: string): Promise<QuestionnaireData | null> {
    const res = await request(`/questionnaire/${id}`);
    if (!res.ok) {
      if (res.status === 404) return null;
      throw new Error(await errorMessage(res, `获取问卷失败: HTTP ${res.status}`));
    }
    return res.json();
  },

  async getDocumentContent(recordId: string): Promise<{
    recordId: string;
    fileName: string;
    fileSize: string;
    markdown: string;
    rawText: string;
    wordCount: number;
    tableCount: number;
    paragraphCount: number;
    blocks: Array<{ id: string; kind: string; text: string; markdown?: string; morphology?: string | null; location?: string }>;
  } | null> {
    const res = await request(`/records/${recordId}/document-content`);
    if (!res.ok) {
      if (res.status === 404) return null;
      throw new Error(await errorMessage(res, `获取文档内容失败: HTTP ${res.status}`));
    }
    return res.json();
  },

  async deleteRecord(id: string): Promise<boolean> {
    const res = await request(`/records/${id}`, { method: 'DELETE' });
    if (!res.ok) throw new Error(await errorMessage(res, `删除记录失败: HTTP ${res.status}`));
    return true;
  },

  async renameRecord(id: string, newName: string): Promise<HistoryRecord | null> {
    const res = await request(`/records/${id}/rename`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ newFileName: newName }),
    });
    if (!res.ok) throw new Error(await errorMessage(res, `重命名失败: HTTP ${res.status}`));
    return this.getRecordById(id);
  },

  async getRecordById(id: string): Promise<HistoryRecord | null> {
    const res = await request(`/records/${id}`);
    if (!res.ok) {
      if (res.status === 404) return null;
      throw new Error(await errorMessage(res, `获取记录失败: HTTP ${res.status}`));
    }
    return res.json();
  },

  async uploadDocument(file: File) {
    if (!file.name.toLowerCase().endsWith('.docx')) throw new Error('只支持 DOCX 文档，请先将旧版 Word 文档另存为 .docx。');
    const formData = new FormData();
    formData.append('file', file);
    const res = await request('/documents/upload', { method: 'POST', body: formData });
    if (!res.ok) throw new Error(await errorMessage(res, '上传文件失败'));
    return res.json();
  },

  async startParseTask(file: File): Promise<{ taskId: string; recordId: string; fileName: string; fileSize: string; status: string }> {
    if (!file.name.toLowerCase().endsWith('.docx')) throw new Error('只支持 DOCX 文档，请先将旧版 Word 文档另存为 .docx。');
    const formData = new FormData();
    formData.append('file', file);
    const res = await request('/parse/upload', { method: 'POST', body: formData });
    if (!res.ok) throw new Error(await errorMessage(res, '启动解析任务失败'));
    return res.json();
  },

  async reparseRecord(recordId: string): Promise<{ taskId: string; recordId: string; fileName: string; fileSize: string; status: string }> {
    const res = await request(`/records/${recordId}/reparse`, { method: 'POST' });
    if (!res.ok) throw new Error(await errorMessage(res, '重新解析失败'));
    return res.json();
  },

  subscribeParseProgress(
    taskId: string,
    callbacks: {
      onProgress: (data: ParseProgressEvent) => void;
      onComplete: (data: ParseProgressEvent & { recordId: string }) => void;
      onError: (err: Event) => void;
    },
  ): () => void {
    const eventSource = new EventSource(`${BACKEND_BASE_URL}/parse/progress/${taskId}`, { withCredentials: true });
    eventSource.addEventListener('progress', (event: MessageEvent) => {
      try { callbacks.onProgress(JSON.parse(event.data)); } catch (error) { console.error('SSE parse progress error', error); }
    });
    eventSource.addEventListener('complete', (event: MessageEvent) => {
      try { callbacks.onComplete(JSON.parse(event.data)); } catch (error) { console.error('SSE parse complete error', error); } finally { eventSource.close(); }
    });
    eventSource.onerror = (error) => { callbacks.onError(error); eventSource.close(); };
    return () => eventSource.close();
  },

  getExportUrl(recordId: string, format: 'docx' | 'xlsx' | 'json' | 'sur2'): string {
    return `${BACKEND_BASE_URL}/questionnaire/${recordId}/export?format=${format}`;
  },

  async getNotifications(): Promise<NotificationItem[]> { return []; },
  async markNotificationsRead(): Promise<void> {},
  async resetToDefault(): Promise<HistoryRecord[]> { return (await this.getHistoryRecords()).items; },
};
