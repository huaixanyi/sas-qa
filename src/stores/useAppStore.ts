import { defineStore } from 'pinia';
import { ref, computed, onScopeDispose } from 'vue';
import { HistoryRecord, ParseProgressEvent, QuestionnaireData, NotificationItem } from '../types';
import { api } from '../api';
import confetti from 'canvas-confetti';
import router from '../router';
import { shouldRefreshHistory } from '../utils/parseTiming';

export interface ToastItem {
  id: string;
  message: string;
  type: 'success' | 'info' | 'error';
}

export interface HistoryQuery {
  status?: 'completed' | 'parsing' | 'failed';
  keyword?: string;
  limit: number;
  offset: number;
}

const DEFAULT_HISTORY_QUERY: HistoryQuery = { limit: 20, offset: 0 };

export const useAppStore = defineStore('app', () => {
  // State
  const records = ref<HistoryRecord[]>([]);
  const historyTotal = ref(0);
  const historyQuery = ref<HistoryQuery>({ ...DEFAULT_HISTORY_QUERY });
  const loading = ref(false);
  const activeRecord = ref<HistoryRecord | null>(null);
  const activeQuestionnaire = ref<QuestionnaireData | null>(null);
  const isPreviewOpen = ref(false);
  
  // Parsing animation & modal state
  const isParsingModalOpen = ref(false);
  const parsingStep = ref(1);
  const parsingPercent = ref(0);
  const parsingMessage = ref('正在解析 Word 段落与版式结构...');
  const parsingProgressDetail = ref<ParseProgressEvent | null>(null);
  const currentParsingFile = ref<{ name: string; size: number } | null>(null);

  // Notifications
  const notifications = ref<NotificationItem[]>([]);
  const isNotificationOpen = ref(false);

  // Toasts
  const toasts = ref<ToastItem[]>([]);
  let historyRefreshTimer: ReturnType<typeof setInterval> | null = null;

  // Computed
  const unreadNotificationsCount = computed(() => {
    return notifications.value.filter((n) => !n.read).length;
  });

  // Actions
  const showToast = (message: string, type: 'success' | 'info' | 'error' = 'success') => {
    const id = 'toast-' + Date.now() + Math.random();
    toasts.value.push({ id, message, type });
    setTimeout(() => {
      toasts.value = toasts.value.filter((t) => t.id !== id);
    }, 4000);
  };

  const updateHistoryRefresh = () => {
    if (shouldRefreshHistory(records.value)) {
      if (!historyRefreshTimer) {
        historyRefreshTimer = setInterval(() => {
          void loadRecords(true, historyQuery.value);
        }, 2000);
      }
    } else if (historyRefreshTimer) {
      clearInterval(historyRefreshTimer);
      historyRefreshTimer = null;
    }
  };

  const loadRecords = async (silent = false, query?: HistoryQuery) => {
    if (loading.value) return;
    loading.value = true;
    try {
      const nextQuery = { ...(query || DEFAULT_HISTORY_QUERY) };
      const data = await api.getHistoryRecords(nextQuery);
      records.value = data.items;
      historyTotal.value = data.total;
      historyQuery.value = {
        ...nextQuery,
        limit: data.limit,
        offset: data.offset,
      };
      updateHistoryRefresh();
    } catch (err: any) {
      if (!silent) showToast(err.message || '加载记录失败', 'error');
    } finally {
      loading.value = false;
    }
  };

  onScopeDispose(() => {
    if (historyRefreshTimer) clearInterval(historyRefreshTimer);
  });

  const loadNotifications = async () => {
    notifications.value = await api.getNotifications();
  };

  const markAllNotificationsRead = async () => {
    await api.markNotificationsRead();
    notifications.value.forEach((n) => (n.read = true));
  };

  const openPreview = (record: HistoryRecord) => {
    activeRecord.value = record;
    if (record.questionnaire) {
      activeQuestionnaire.value = record.questionnaire;
    }
    if (record.status === 'parsing') {
      if (record.progress) parsingPercent.value = record.progress;
      if (record.statusText) parsingMessage.value = record.statusText;
      router.push({
        path: `/preview/${record.id}`,
        query: { parsing: 'true', ...(record.taskId ? { taskId: record.taskId } : {}) }
      });
    } else {
      router.push(`/preview/${record.id}`);
    }
  };

  const closePreview = () => {
    router.push('/workbench');
  };

  const deleteRecord = async (id: string) => {
    try {
      const ok = await api.deleteRecord(id);
      if (ok) {
        records.value = records.value.filter((r) => r.id !== id);
        historyTotal.value = Math.max(0, historyTotal.value - 1);
        showToast('文档记录已成功删除', 'info');
      }
    } catch (err: any) {
      showToast(err.message || '删除记录失败', 'error');
    }
  };

  const renameRecord = async (id: string, newName: string) => {
    try {
      const updated = await api.renameRecord(id, newName);
      if (updated) {
        const index = records.value.findIndex((r) => r.id === id);
        if (index !== -1) {
          records.value[index] = updated;
        }
        showToast('文件重命名成功', 'success');
      }
    } catch (err: any) {
      showToast(err.message || '重命名失败', 'error');
    }
  };

  /**
   * 启动真实后端 AI 流水线解析并直接跳转至预览页面
   */
  const startParsingProcess = async (fileInput: File | { name: string; size: number }) => {
    if (!(fileInput instanceof File) || !fileInput.name.toLowerCase().endsWith('.docx')) {
      showToast('请选择真实的 DOCX 文件；旧版 .doc 请先另存为 .docx。', 'error');
      return;
    }
    const file = fileInput;

    currentParsingFile.value = { name: file.name, size: file.size };
    isParsingModalOpen.value = false;
    parsingStep.value = 1;
    parsingPercent.value = 15;
    parsingMessage.value = '正在上传文档并启动底层拓扑分析...';
    parsingProgressDetail.value = null;

    try {
      // 1. 发起后端异步解析任务
      const taskRes = await api.startParseTask(file);
      const taskId = taskRes.taskId;
      const recordId = taskRes.recordId;

      // 2. 核心交互升级：立即直接跳转到预览页面！
      router.push({
        path: `/preview/${recordId}`,
        query: { taskId, parsing: 'true' }
      });

      // 3. 建立真实 SSE 长连接推流，更新进度状态
      api.subscribeParseProgress(taskId, {
        onProgress: (data) => {
          if (data.status === 'error') {
            parsingStep.value = 4;
            parsingPercent.value = 100;
            parsingMessage.value = data.message || 'AI 解析中断';
            parsingProgressDetail.value = data;
            showToast(data.message || 'AI 大模型接口调用失败，已终止解析', 'error');
            return;
          }
          parsingStep.value = data.step;
          parsingPercent.value = data.percent;
          parsingMessage.value = data.message;
          parsingProgressDetail.value = data;
        },
        onComplete: async (data) => {
          await loadRecords();
          if (data.status === 'error') {
            parsingStep.value = 4;
            parsingPercent.value = 100;
            parsingMessage.value = data.message || 'AI 解析中断';
            showToast(data.message || 'AI 大模型接口调用失败，已终止解析', 'error');
            return;
          }
          parsingStep.value = 4;
          parsingPercent.value = 100;
          parsingMessage.value = 'AI 问卷已生成';

          try {
            confetti({
              particleCount: 80,
              spread: 70,
              origin: { y: 0.6 }
            });
          } catch (e) {}

          showToast(`《${file.name}》AI 问卷已生成`, 'success');
        },
        onError: (err) => {
          console.error('SSE Progress Error', err);
          loadRecords();
        }
      });
    } catch (err: any) {
      console.error('Failed to start parse task', err);
      showToast(err.message || '上传并启动解析失败', 'error');
    }
  };

  /**
   * 重新触发已存在文档记录的 AI 解析
   */
  const reparseRecord = async (recordId: string) => {
    try {
      const taskRes = await api.reparseRecord(recordId);
      router.push({
        path: `/preview/${recordId}`,
        query: { taskId: taskRes.taskId, parsing: 'true' }
      });
      showToast('已重新发起 AI 语义解析任务...', 'info');
      await loadRecords();
    } catch (err: any) {
      showToast(err.message || '重新发起解析失败', 'error');
    }
  };

  return {
    records,
    historyTotal,
    historyQuery,
    loading,
    activeRecord,
    activeQuestionnaire,
    isPreviewOpen,
    isParsingModalOpen,
    parsingStep,
    parsingPercent,
    parsingMessage,
    parsingProgressDetail,
    currentParsingFile,
    notifications,
    isNotificationOpen,
    unreadNotificationsCount,
    toasts,
    showToast,
    loadRecords,
    loadNotifications,
    markAllNotificationsRead,
    openPreview,
    closePreview,
    deleteRecord,
    renameRecord,
    startParsingProcess,
    reparseRecord
  };
});
