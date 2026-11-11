<script setup lang="ts">
import { ref, computed, onMounted, onUnmounted, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { useAppStore } from '../stores/useAppStore';
import { api } from '../api';
import { QuestionnaireData, Question, HistoryRecord, ParseProgressEvent } from '../types';
import QuestionCard from '../components/questionnaire/QuestionCard.vue';
import SurveyPreview from '../components/questionnaire/SurveyPreview.vue';
import WorkbenchNavbar from '../components/workbench/WorkbenchNavbar.vue';
import ToastNotification from '../components/common/ToastNotification.vue';
import confetti from 'canvas-confetti';

interface DocumentContent {
  recordId: string;
  fileName: string;
  fileSize: string;
  markdown: string;
  rawText: string;
  wordCount: number;
  tableCount: number;
  paragraphCount: number;
  blocks: Array<{
    id: string;
    kind: string;
    text: string;
    markdown?: string;
    morphology?: string | null;
    location?: string;
  }>;
}

const route = useRoute();
const router = useRouter();
const appStore = useAppStore();

const recordId = computed(() => (route.params.id as string) || '');
const taskId = computed(() => (route.query.taskId as string) || '');

// 数据状态
const currentRecord = ref<HistoryRecord | null>(null);
const questionnaire = ref<QuestionnaireData | null>(null);
const documentContent = ref<DocumentContent | null>(null);
const loadingDoc = ref(true);

type StructuralPreviewItem =
  | { kind: 'question'; id: string; order: number; question: Question }
  | { kind: 'section'; id: string; order: number; text: string };

const structuralPreviewItems = computed<StructuralPreviewItem[]>(() => {
  if (!questionnaire.value) return [];

  const sourceOrder = new Map(
    (documentContent.value?.blocks ?? []).map((block, index) => [block.id, index]),
  );
  const orderFromSources = (sourceIds: string[] | undefined, fallback: number) => {
    const positions = (sourceIds ?? [])
      .map(sourceId => sourceOrder.get(sourceId))
      .filter((position): position is number => position !== undefined);
    return positions.length ? Math.min(...positions) : fallback;
  };

  const questionItems = questionnaire.value.questions.map((question, index) => ({
    kind: 'question' as const,
    id: `question-${question.id}`,
    order: orderFromSources(question.sourceIds, 1_000_000 + index),
    question,
  }));
  const sectionItems = (questionnaire.value.contentBlocks ?? [])
    .filter(block => block.kind === 'section')
    .map((block, index) => ({
      kind: 'section' as const,
      id: `section-${block.id}`,
      order: block.orderIndex ?? orderFromSources(block.sourceIds, 900_000 + index),
      text: block.text,
    }));

  return [...questionItems, ...sectionItems]
    .sort((left, right) => left.order - right.order || left.id.localeCompare(right.id));
});

// AI 解析异常状态
const parseError = ref<{
  message: string;
  type?: string;
  detail?: string;
} | null>(null);
const isRetrying = ref(false);
const errorCopied = ref(false);


// 是否处于解析中状态
const isParsing = ref(false);
const parsingStep = ref(1);
const parsingPercent = ref(15);
const parsingMessage = ref('正在解析 Word 段落与版式结构...');
const parsingDetail = ref<ParseProgressEvent | null>(null);
// 全流程解析流水线阶段定义 (从文档结构化解析到最终生成问卷)
const pipelineStages = [
  {
    step: 1,
    title: '文档结构解析',
    minPercent: 15,
  },
  {
    step: 2,
    title: 'AI 语义识别',
    minPercent: 45,
  },
  {
    step: 3,
    title: '逻辑跳转推断',
    minPercent: 80,
  },
  {
    step: 4,
    title: '最终生成问卷',
    minPercent: 100,
  },
];

const detailStageLabel = computed(() => {
  switch (parsingDetail.value?.detailStage) {
    case 'type_classification': return '题型判断';
    case 'content_extraction': return '选项与上下文提取';
    case 'local_repair': return '定位问题局部修复';
    case 'rule_extraction': return '跨题逻辑提取';
    case 'global_merge': return '分块结果合并';
    case 'logic_linking': return '逻辑规则链接';
    case 'persistence': return '结构化问卷保存';
    default: return 'AI 语义识别';
  }
});

const detailChunkText = computed(() => {
  const detail = parsingDetail.value;
  if (!detail?.totalChunks) return '';
  return `第 ${detail.currentChunk || 1}/${detail.totalChunks} 块 · 已完成 ${detail.completedChunks || 0}/${detail.totalChunks}`;
});

const updateParsingProgress = (data: ParseProgressEvent) => {
  isParsing.value = true;
  parsingStep.value = data.step;
  parsingPercent.value = data.percent;
  parsingMessage.value = data.message;
  parsingDetail.value = data.detailStage ? data : null;
  appStore.parsingStep = data.step;
  appStore.parsingPercent = data.percent;
  appStore.parsingMessage = data.message;
  appStore.parsingProgressDetail = parsingDetail.value;
};

// 视图标签切换
const leftViewTab = ref<'rendered' | 'markdown' | 'blocks'>('rendered');
const activeRightTab = ref<'structure' | 'preview' | 'json'>('structure');

// 复制 Markdown 源码
const copyMarkdown = () => {
  if (!documentContent.value?.markdown) return;
  navigator.clipboard.writeText(documentContent.value.markdown);
  appStore.showToast('文档 Markdown 源码已复制到剪贴板！', 'success');
};

// 答卷人体验模式状态
const exportError = ref('');
const exportNotice = ref('');
const exporting = ref(false);

// 搜索文档关键词
const docSearchQuery = ref('');

// SSE 取消订阅函数
let unsubscribeSSE: (() => void) | null = null;

// 解析并加载数据
const initData = async () => {
  if (!recordId.value) return;

  // 1. 判断是否带有 parsing 标记
  if (route.query.parsing === 'true' || (appStore.parsingPercent < 100 && taskId.value)) {
    isParsing.value = true;
    parsingStep.value = appStore.parsingStep || 1;
    parsingPercent.value = appStore.parsingPercent || 15;
    parsingMessage.value = appStore.parsingMessage || '正在上传文档并启动底层拓扑分析...';
    parsingDetail.value = appStore.parsingProgressDetail;
  }

  // 2. 加载左侧文档内容 (底层 OpenXML 提取在 0.1 秒内就完成，可立即获取展示)
  loadDocumentContent();

  // 3. 加载已有记录与问卷
  try {
    const rec = await api.getRecordById(recordId.value);
    if (rec) {
      currentRecord.value = rec;
      if (rec.status === 'completed' && rec.questionnaire) {
        questionnaire.value = rec.questionnaire;
        isParsing.value = false;
        parseError.value = null;
        parsingPercent.value = 100;
        parsingStep.value = 4;
        parsingMessage.value = 'AI 问卷已生成';
      } else if (rec.status === 'failed') {
        isParsing.value = false;
        parseError.value = {
          message: rec.errorMessage || rec.statusText || 'AI 大模型接口调用失败，已终止非 AI 兜底解析。'
        };
      } else if (rec.status === 'parsing') {
        isParsing.value = true;
        if (rec.progress) parsingPercent.value = rec.progress;
        if (rec.statusText) parsingMessage.value = rec.statusText;
        if (parsingPercent.value >= 80) parsingStep.value = 3;
        else if (parsingPercent.value >= 45) parsingStep.value = 2;
        else parsingStep.value = 1;

        // 核心修复：从列表点进来时无论 URL 有无 taskId，都使用 rec.taskId、taskId 或 recordId 立即订阅 SSE 进度
        const activeTarget = taskId.value || rec.taskId || recordId.value;
        if (activeTarget) {
          subscribeProgress(activeTarget);
        }
      }
    }
  } catch (e) {
    console.error('Failed to load record', e);
  }

  // 4. 若直接携带 taskId、处于解析中且未失败，方可订阅
  if (taskId.value && isParsing.value && !parseError.value && !unsubscribeSSE) {
    subscribeProgress(taskId.value);
  }
};

const loadDocumentContent = async () => {
  loadingDoc.value = true;
  try {
    const doc = await api.getDocumentContent(recordId.value);
    if (doc) {
      documentContent.value = doc;
    }
  } catch (err) {
    console.warn('Document content not ready yet, will retry...', err);
  } finally {
    loadingDoc.value = false;
  }
};

const handleRetryParse = async () => {
  if (isRetrying.value || !recordId.value) return;
  isRetrying.value = true;
  parseError.value = null;
  isParsing.value = true;
  parsingPercent.value = 15;
  parsingStep.value = 1;
  parsingMessage.value = '正在重新启动 AI 语义解析流水线...';
  try {
    const res = await api.reparseRecord(recordId.value);
    appStore.showToast('已重新发起 AI 语义解析', 'info');
    if (res.taskId) {
      subscribeProgress(res.taskId);
    }
  } catch (err: any) {
    isParsing.value = false;
    parseError.value = {
      message: err.message || '重新发起解析失败'
    };
    appStore.showToast(err.message || '重新发起解析失败', 'error');
  } finally {
    isRetrying.value = false;
  }
};

const copyErrorInfo = async () => {
  if (!parseError.value) return;
  const fullText = `[SAS-QA AI 解析异常诊断报告]
文档名称: ${documentContent.value?.fileName || currentRecord.value?.fileName || '未知'}
记录 ID: ${recordId.value}
错误详情: ${parseError.value.message}
发生时间: ${new Date().toLocaleString()}
排查建议:
1. 检查 backend/.env 中的 OPENAI_BASE_URL 与 DEFAULT_LLM_MODEL
2. 确认 API Key 具备有效额度且网络连通正常`;
  try {
    await navigator.clipboard.writeText(fullText);
    errorCopied.value = true;
    appStore.showToast('排查诊断信息已复制到剪贴板', 'success');
    setTimeout(() => { errorCopied.value = false; }, 2500);
  } catch (e) {
    appStore.showToast('复制失败', 'error');
  }
};

const subscribeProgress = (tId: string) => {
  if (unsubscribeSSE) {
    unsubscribeSSE();
  }

  unsubscribeSSE = api.subscribeParseProgress(tId, {
    onProgress: (data) => {
      if (data.status === 'error') {
        isParsing.value = false;
        parseError.value = {
          message: data.message || 'AI 大模型接口调用失败，已终止解析。'
        };
        appStore.showToast(data.message || 'AI 解析中断', 'error');
        return;
      }
      parseError.value = null;
      updateParsingProgress(data);

      // 如果尚未拿到文档内容，在阶段 1 完成后重试拉取
      if (!documentContent.value) {
        loadDocumentContent();
      }
    },
    onComplete: async (data) => {
      if (data.status === 'error') {
        isParsing.value = false;
        parseError.value = {
          message: data.message || 'AI 大模型接口调用失败，已终止解析。'
        };
        const rec = await api.getRecordById(recordId.value);
        if (rec) currentRecord.value = rec;
        appStore.showToast(data.message || 'AI 解析中断', 'error');
        return;
      }

      parsingStep.value = 4;
      parsingPercent.value = 100;
      parsingMessage.value = 'AI 问卷已生成';
      appStore.parsingPercent = 100;
      parseError.value = null;

      // 重新拉取问卷与文档数据
      await loadDocumentContent();
      const q = await api.getQuestionnaireById(recordId.value);
      if (q) {
        questionnaire.value = q;
      }
      const rec = await api.getRecordById(recordId.value);
      if (rec) {
        currentRecord.value = rec;
      }

      isParsing.value = false;

      try {
        confetti({ particleCount: 80, spread: 70, origin: { y: 0.6 } });
      } catch (e) {}

      appStore.showToast('AI 问卷已生成', 'success');
    },
    onError: (err) => {
      console.warn('SSE stream notice:', err);
    }
  });
};

onMounted(() => {
  initData();
});

onUnmounted(() => {
  if (unsubscribeSSE) {
    unsubscribeSSE();
    unsubscribeSSE = null;
  }
});

watch(recordId, () => {
  initData();
});

// Markdown 转富文本 HTML 渲染 (支持各级标题、加粗、标准 Markdown 表格、引用块、箭头)
const renderMarkdownToHtml = (md: string) => {
  if (!md) return '';
  const lines = md.split('\n');
  const result: string[] = [];
  let inTable = false;
  let tableRows: string[][] = [];

  const flushTable = () => {
    if (tableRows.length === 0) return;
    let html = '<div class="overflow-x-auto my-3 rounded-2xl border border-purple-200/80 bg-white shadow-2xs"><table class="min-w-full text-xs divide-y divide-slate-200 text-left">';
    // 表头
    if (tableRows.length > 0) {
      html += '<thead class="bg-purple-50 text-slate-800 font-bold"><tr>';
      tableRows[0].forEach((cell) => {
        html += `<th class="px-3.5 py-2.5 border-r last:border-r-0 border-slate-200 whitespace-nowrap font-bold text-purple-950">${cell || '-'}</th>`;
      });
      html += '</tr></thead>';
    }
    // 表体
    if (tableRows.length > 1) {
      html += '<tbody class="divide-y divide-slate-100">';
      for (let i = 1; i < tableRows.length; i++) {
        html += '<tr class="hover:bg-purple-50/40 transition-colors even:bg-slate-50/40">';
        tableRows[i].forEach((cell) => {
          html += `<td class="px-3.5 py-2 border-r last:border-r-0 border-slate-100 text-slate-700 whitespace-nowrap">${cell || ''}</td>`;
        });
        html += '</tr>';
      }
      html += '</tbody>';
    }
    html += '</table></div>';
    result.push(html);
    tableRows = [];
    inTable = false;
  };

  for (const line of lines) {
    const trimmed = line.trim();
    if (trimmed.startsWith('|') && trimmed.endsWith('|')) {
      // 忽略 Markdown 分隔线 |--|--|
      if (trimmed.replace(/[\|\-\:\s]/g, '') === '') {
        continue;
      }
      inTable = true;
      const cells = trimmed
        .slice(1, -1)
        .split('|')
        .map((c) => c.trim());
      tableRows.push(cells);
    } else {
      if (inTable) {
        flushTable();
      }
      if (trimmed.startsWith('### ')) {
        result.push(`<h3 class="text-sm font-bold text-purple-900 bg-purple-50 px-3.5 py-2 rounded-xl my-3 border-l-4 border-purple-600 flex items-center gap-1.5"><span class="w-1.5 h-1.5 rounded-full bg-purple-600"></span>${trimmed.slice(4)}</h3>`);
      } else if (trimmed.startsWith('## ')) {
        result.push(`<h2 class="text-base font-extrabold text-slate-900 my-2.5 pb-1 border-b border-slate-200">${trimmed.slice(3)}</h2>`);
      } else if (trimmed.startsWith('# ')) {
        result.push(`<h1 class="text-lg font-black text-slate-900 my-3 pb-1 border-b-2 border-purple-200">${trimmed.slice(2)}</h1>`);
      } else if (trimmed.startsWith('> ')) {
        result.push(`<blockquote class="border-l-3 border-amber-400 bg-amber-50/70 text-amber-900 text-xs px-3.5 py-2 rounded-r-xl my-2 leading-relaxed">${trimmed.slice(2)}</blockquote>`);
      } else if (trimmed) {
        let textFormatted = trimmed.replace(/\*\*(.*?)\*\*/g, '<strong class="text-slate-900 font-bold">$1</strong>');
        // 高亮题号 (如 Q1, S1, P1, Q10-1)
        textFormatted = textFormatted.replace(
          /^(P\d+|S\d+|Q\d+(?:[\-_][0-9a-zA-Z]+)?)/,
          '<span class="inline-flex items-center px-2 py-0.5 rounded-md bg-purple-100 text-purple-800 font-black text-[11px] mr-1.5 shadow-2xs">$1</span>'
        );
        // 高亮跳转箭头 →
        textFormatted = textFormatted.replace(/(→\s*[^，,；;\n]+)/g, '<span class="text-purple-600 font-semibold">$1</span>');
        result.push(`<p class="text-xs text-slate-700 leading-relaxed my-1.5">${textFormatted}</p>`);
      }
    }
  }
  if (inTable) {
    flushTable();
  }

  return result.join('\n');
};

const scrollToQuestion = (qId: string) => {
  activeRightTab.value = 'structure';
  setTimeout(() => {
    const el = document.getElementById(`question-${qId}`);
    if (el) {
      el.scrollIntoView({ behavior: 'smooth', block: 'center' });
    }
  }, 50);
};

const copyJson = () => {
  if (!questionnaire.value) return;
  navigator.clipboard.writeText(JSON.stringify(questionnaire.value, null, 2));
  appStore.showToast('问卷结构化 JSON 已复制到剪贴板！', 'success');
};

const handleExport = async (type: 'json' | 'doc' | 'excel' | 'sur2' | 'link') => {
  if (!questionnaire.value || exporting.value) return;
  exportError.value = '';
  exportNotice.value = '';
  exporting.value = true;
  try {
    if (type === 'link') { await navigator.clipboard.writeText(window.location.href); return; }
    await api.downloadQuestionnaire(recordId.value, type === 'doc' ? 'docx' : type === 'excel' ? 'xlsx' : type, questionnaire.value.title);
    if (type === 'sur2') {
      exportNotice.value = 'SUR2 已下载。';
      appStore.showToast('SUR2 已下载', 'success');
    } else {
      appStore.showToast('导出文件已下载', 'success');
    }
  } catch (e) {
    exportError.value = e instanceof Error ? e.message : String(e);
    appStore.showToast('导出失败，请查看导出按钮下方的原因', 'error');
  } finally {
    exporting.value = false;
  }
};

</script>

<template>
  <div class="min-h-screen bg-[#FAFBFD] flex flex-col justify-between">
    <!-- Top Global Workbench Header -->
    <WorkbenchNavbar subTitle="工作台 / 双栏文档与问卷预览" />

    <!-- Secondary Sticky Action Toolbar -->
    <header class="bg-white/95 backdrop-blur-md sticky top-[61px] z-20 border-b border-slate-200/80 shadow-2xs px-4 sm:px-6 py-2.5">
      <div class="max-w-[1700px] mx-auto flex flex-col md:flex-row items-center justify-between gap-3">
        
        <!-- Left: Back Button + File Title & Status -->
        <div class="flex items-center gap-3 w-full md:w-auto justify-between md:justify-start min-w-0">
          <button 
            class="flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-slate-50 hover:bg-slate-100 text-slate-700 hover:text-slate-900 text-xs font-semibold border border-slate-200/80 transition-colors shrink-0 cursor-pointer"
            @click="router.push('/workbench')"
          >
            <svg class="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5">
              <path stroke-linecap="round" stroke-linejoin="round" d="M10.5 19.5L3 12m0 0l7.5-7.5M3 12h18" />
            </svg>
            <span>返回工作台</span>
          </button>

          <div class="h-5 w-px bg-slate-200 hidden sm:block"></div>

          <div class="flex items-center gap-2.5 min-w-0">
            <!-- Word Blue Icon -->
            <div class="w-8 h-8 rounded-lg bg-[#2B579A] text-white flex items-center justify-center font-black text-xs shrink-0 shadow-2xs">
              W
            </div>
            <div class="min-w-0">
              <div class="flex items-center gap-2">
                <h1 class="text-sm font-bold text-slate-900 truncate max-w-xs sm:max-w-md">
                  {{ documentContent?.fileName || currentRecord?.fileName || questionnaire?.title || '问卷文档解析中...' }}
                </h1>
                <!-- 解析状态徽章 -->
                <span 
                  v-if="isParsing" 
                  class="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[10px] font-bold bg-purple-50 text-purple-700 border border-purple-200/70 shrink-0 animate-pulse"
                >
                  <span class="w-1.5 h-1.5 rounded-full bg-purple-600 animate-ping"></span>
                  AI 解析中 {{ parsingPercent }}%
                </span>
                <span 
                  v-else-if="parseError || currentRecord?.status === 'failed'" 
                  class="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[10px] font-bold bg-rose-50 text-rose-700 border border-rose-200 shrink-0"
                >
                  <span class="w-1.5 h-1.5 rounded-full bg-rose-500 animate-pulse"></span>
                  AI 接口异常 · 终止解析
                </span>
                <span 
                  v-else-if="questionnaire" 
                  class="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold bg-emerald-50 text-emerald-600 border border-emerald-200/60 shrink-0"
                >
                  ● AI 问卷已生成
                </span>
                <span 
                  v-else 
                  class="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold bg-slate-100 text-slate-600 border border-slate-200 shrink-0"
                >
                  ● 未解析
                </span>
              </div>
              <p class="text-[11px] text-slate-400 truncate">
                {{ documentContent?.fileSize || currentRecord?.fileSize || '256 KB' }} · 
                {{ documentContent ? `统计 ${documentContent.wordCount} 字 · ${documentContent.tableCount} 个表格` : '底层 OpenXML 拓扑时序已载入' }}
              </p>
            </div>
          </div>
        </div>

        <!-- Right: Export Actions -->
        <div class="flex items-center gap-2 shrink-0">
          <button 
            class="px-3 py-1.5 rounded-xl border border-slate-200 hover:bg-slate-50 text-xs font-semibold text-slate-700 flex items-center gap-1.5 transition-colors cursor-pointer disabled:opacity-40 disabled:cursor-not-allowed shadow-2xs"
            :disabled="isParsing || !questionnaire || exporting"
            @click="handleExport('doc')"
          >
            <svg class="w-3.5 h-3.5 text-blue-600" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <path stroke-linecap="round" stroke-linejoin="round" d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-4l-4 4m0 0l-4-4m4 4V4" />
            </svg>
            <span>导出 Word</span>
          </button>

          <button 
            class="px-3 py-1.5 rounded-xl border border-indigo-200 bg-indigo-50/50 hover:bg-indigo-100/60 text-xs font-semibold text-indigo-700 flex items-center gap-1.5 transition-colors cursor-pointer disabled:opacity-40 disabled:cursor-not-allowed shadow-2xs"
            :disabled="isParsing || !questionnaire || exporting"
            @click="handleExport('sur2')"
            title="导出为 CATI 工业平台官方 .sur2 格式"
          >
            <svg class="w-3.5 h-3.5 text-indigo-600" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <path stroke-linecap="round" stroke-linejoin="round" d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
            </svg>
            <span>{{ exporting ? '正在导出…' : '导出 SUR2' }}</span>
          </button>

          <button 
            class="btn-lime px-3 py-1.5 rounded-xl text-xs font-bold flex items-center gap-1.5 shadow-2xs cursor-pointer disabled:opacity-40 disabled:cursor-not-allowed"
            :disabled="isParsing || !questionnaire || exporting"
            @click="handleExport('json')"
          >
            <svg class="w-3.5 h-3.5 stroke-[2.5]" viewBox="0 0 24 24" fill="none" stroke="currentColor">
              <path stroke-linecap="round" stroke-linejoin="round" d="M3 16.5v2.25A2.25 2.25 0 005.25 21h13.5A2.25 2.25 0 0021 18.75V16.5" />
            </svg>
            <span>导出 JSON</span>
          </button>
        </div>

      </div>
      <div v-if="exporting || exportError || exportNotice" class="max-w-[1700px] mx-auto mt-2" aria-live="polite">
        <p v-if="exporting" role="status" class="text-sm text-indigo-700">正在生成并下载文件，请稍候…</p>
        <p v-if="exportError" role="alert" class="rounded-xl p-3 bg-rose-50 text-rose-800 whitespace-pre-wrap"><strong>导出失败：</strong>{{ exportError }}</p>
        <p v-if="exportNotice" role="status" class="rounded-xl p-3 bg-amber-50 text-amber-900">{{ exportNotice }}</p>
      </div>
    </header>

    <!-- Main Workspace Body: Dual-Panel Split View (Left: Document, Right: Questionnaire/Waiting) -->
    <main class="flex-1 max-w-[1700px] w-full mx-auto px-4 sm:px-6 py-4 space-y-3.5">

      <!-- =============================================================== -->
      <!-- 预览区顶部：全流程解析总体进度 (圆形节点样式 · 紧凑不占高)       -->
      <!-- =============================================================== -->
      <div class="bg-white rounded-2xl border border-slate-200/80 shadow-2xs px-4 sm:px-6 py-2.5 flex items-center justify-between gap-3 sm:gap-6">
        <!-- Left: Status Indicator & Title -->
        <div class="flex items-center gap-2.5 shrink-0">
          <span class="relative flex h-2.5 w-2.5">
            <span v-if="isParsing" class="animate-ping absolute inline-flex h-full w-full rounded-full bg-purple-400 opacity-75"></span>
            <span class="relative inline-flex rounded-full h-2.5 w-2.5" :class="isParsing ? 'bg-purple-600' : (parseError || currentRecord?.status === 'failed') ? 'bg-rose-500' : 'bg-emerald-500'"></span>
          </span>
          <span class="font-bold text-xs text-slate-800 tracking-tight">解析总体进度</span>
          <span 
            class="text-[10px] px-2 py-0.5 rounded-full font-bold hidden md:inline-flex items-center"
            :class="isParsing ? 'bg-purple-100 text-purple-700' : (parseError || currentRecord?.status === 'failed') ? 'bg-rose-50 text-rose-700 border border-rose-200' : 'bg-emerald-50 text-emerald-700 border border-emerald-200/60'"
          >
            {{ isParsing ? parsingMessage : (parseError || currentRecord?.status === 'failed') ? 'AI 解析中断' : 'AI 问卷已生成' }}
          </span>
        </div>


        <!-- Center: Connected Circular Node Stepper -->
        <div class="flex-1 max-w-2xl mx-auto flex items-center justify-between">
          <template v-for="(stage, idx) in pipelineStages" :key="stage.step">
            <!-- Circular Node + Label -->
            <div class="flex items-center gap-1.5 sm:gap-2 shrink-0">
              <span 
                class="w-5 h-5 sm:w-6 sm:h-6 rounded-full flex items-center justify-center text-[10px] sm:text-[11px] font-bold shrink-0 transition-all duration-300"
                :class="[
                  (parsingStep > stage.step || (!isParsing && questionnaire))
                    ? 'bg-emerald-500 text-white shadow-xs'
                    : (isParsing && parsingStep === stage.step)
                      ? 'bg-purple-600 text-white ring-4 ring-purple-100 shadow-sm animate-pulse'
                      : 'bg-slate-100 text-slate-400 border border-slate-300/80'
                ]"
              >
                <template v-if="parsingStep > stage.step || (!isParsing && questionnaire)">
                  <svg class="w-3 h-3 stroke-[3]" viewBox="0 0 24 24" fill="none" stroke="currentColor">
                    <path stroke-linecap="round" stroke-linejoin="round" d="M4.5 12.75l6 6 9-13.5" />
                  </svg>
                </template>
                <template v-else-if="isParsing && parsingStep === stage.step">
                  <svg class="w-3 h-3 animate-spin" viewBox="0 0 24 24" fill="none" stroke="currentColor">
                    <circle cx="12" cy="12" r="10" stroke-width="4" stroke-dasharray="32" stroke-linecap="round" />
                  </svg>
                </template>
                <template v-else>{{ stage.step }}</template>
              </span>

              <span 
                class="text-xs transition-colors hidden sm:inline whitespace-nowrap"
                :class="[
                  (parsingStep > stage.step || (!isParsing && questionnaire))
                    ? 'font-bold text-slate-800'
                    : (isParsing && parsingStep === stage.step)
                      ? 'font-extrabold text-purple-700'
                      : 'font-medium text-slate-400'
                ]"
              >
                {{ stage.title }}
                <span
                  v-if="stage.step === 2 && isParsing && parsingDetail?.totalChunks"
                  class="ml-1 hidden lg:inline text-[10px] font-bold text-purple-600"
                >
                  {{ parsingDetail.completedChunks || 0 }}/{{ parsingDetail.totalChunks }} 块
                </span>
              </span>
            </div>

            <!-- Connecting Track Line (between circular nodes) -->
            <div 
              v-if="idx < pipelineStages.length - 1" 
              class="flex-1 h-0.5 mx-1.5 sm:mx-3 rounded-full overflow-hidden bg-slate-200 transition-colors"
            >
              <div 
                class="h-full transition-all duration-500"
                :class="[
                  (parsingStep > stage.step || (!isParsing && questionnaire))
                    ? 'bg-emerald-500 w-full'
                    : (isParsing && parsingStep === stage.step)
                      ? 'bg-gradient-to-r from-purple-600 to-slate-200 w-full animate-pulse'
                      : 'w-0'
                ]"
              ></div>
            </div>
          </template>
        </div>

        <!-- Right: Percentage & Summary Badge -->
        <div class="flex items-center gap-2 shrink-0">
          <span class="text-xs font-black font-mono" :class="isParsing ? 'text-purple-700' : (parseError || currentRecord?.status === 'failed') ? 'text-rose-600' : 'text-emerald-600'">
            {{ (parseError || currentRecord?.status === 'failed') ? '解析中断' : `${parsingPercent}%` }}
          </span>
          <span v-if="!isParsing && questionnaire" class="text-[10px] font-bold text-emerald-700 bg-emerald-50 border border-emerald-200/60 px-2 py-0.5 rounded-full hidden lg:inline">
            已识别 {{ questionnaire.questions?.length || 0 }} 题
          </span>
          <span v-else-if="parseError || currentRecord?.status === 'failed'" class="text-[10px] font-bold text-rose-700 bg-rose-50 border border-rose-200 px-2 py-0.5 rounded-full hidden lg:inline">
            未生成问卷
          </span>
        </div>

      </div>

      <!-- Dual-Panel Split View (Left: Document, Right: Questionnaire/Waiting) -->
      <div class="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
        
        <!-- =============================================================== -->
        <!-- 左侧面板：渲染文档区 (Document Rendering Area)                  -->
        <!-- =============================================================== -->
        <section class="lg:col-span-5 bg-white rounded-3xl border border-slate-200/80 shadow-2xs flex flex-col overflow-hidden sticky top-[130px] h-[calc(100vh-160px)]">
          <!-- Document Header Toolbar -->
          <div class="p-3.5 sm:px-5 border-b border-slate-100 flex items-center justify-between gap-2 bg-slate-50/60 shrink-0">
            <div class="flex items-center gap-2">
              <span class="w-2 h-4 bg-[#2B579A] rounded-full"></span>
              <span class="font-bold text-xs text-slate-800">原始 Word 文档预览</span>
              <span v-if="documentContent" class="text-[10px] px-2 py-0.5 rounded-full bg-slate-200/80 text-slate-700 font-medium">
                {{ documentContent.blocks.length }} 拓扑块
              </span>
            </div>

            <!-- Left Sub-Tabs -->
            <div class="flex items-center p-0.5 rounded-lg bg-slate-200/70 text-[11px] font-medium text-slate-600">
              <button 
                class="px-2.5 py-1 rounded-md transition-all cursor-pointer"
                :class="leftViewTab === 'rendered' ? 'bg-white text-slate-900 font-bold shadow-2xs' : 'hover:text-slate-900'"
                @click="leftViewTab = 'rendered'"
              >
                Markdown 渲染
              </button>
              <button 
                class="px-2.5 py-1 rounded-md transition-all cursor-pointer"
                :class="leftViewTab === 'markdown' ? 'bg-white text-slate-900 font-bold shadow-2xs' : 'hover:text-slate-900'"
                @click="leftViewTab = 'markdown'"
              >
                Markdown 源码
              </button>
              <button 
                class="px-2.5 py-1 rounded-md transition-all cursor-pointer"
                :class="leftViewTab === 'blocks' ? 'bg-white text-slate-900 font-bold shadow-2xs' : 'hover:text-slate-900'"
                @click="leftViewTab = 'blocks'"
              >
                时序块 (DOM)
              </button>
            </div>
          </div>

          <!-- Document Scrollable Content -->
          <div class="flex-1 overflow-y-auto p-4 sm:p-5 text-slate-800 leading-relaxed space-y-3">
            <!-- Loading skeleton if doc not loaded -->
            <div v-if="loadingDoc && !documentContent" class="py-20 text-center space-y-3">
              <div class="w-8 h-8 border-3 border-purple-200 border-t-purple-600 rounded-full animate-spin mx-auto"></div>
              <p class="text-xs text-slate-400 font-medium">正在读取 Word 底层时序结构...</p>
            </div>

            <!-- View 1: 格式化渲染视图 (Markdown / Tables) -->
            <div 
              v-else-if="leftViewTab === 'rendered' && documentContent" 
              class="prose prose-xs max-w-none prose-table:my-2"
              v-html="renderMarkdownToHtml(documentContent.markdown)"
            ></div>

            <!-- View 2: Markdown 源码视图 (含一键复制) -->
            <div v-else-if="leftViewTab === 'markdown' && documentContent" class="space-y-2">
              <div class="flex items-center justify-between px-1 text-[11px] text-slate-500">
                <span class="font-medium text-slate-600">规范化 Markdown 源码 (保留表格、标题与逻辑标记)</span>
                <button 
                  class="px-2.5 py-1 rounded-lg bg-purple-100 hover:bg-purple-200 text-purple-700 font-bold text-[11px] transition-colors flex items-center gap-1 cursor-pointer"
                  @click="copyMarkdown"
                >
                  <svg class="w-3.5 h-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8 16H6a2 2 0 01-2-2V6a2 2 0 012-2h8a2 2 0 012 2v2m-6 12h8a2 2 0 002-2v-8a2 2 0 00-2-2h-8a2 2 0 00-2 2v8a2 2 0 002 2z" />
                  </svg>
                  复制 Markdown
                </button>
              </div>
              <pre class="font-mono text-xs text-slate-100 whitespace-pre-wrap leading-relaxed bg-slate-900 p-4 rounded-2xl overflow-x-auto shadow-inner border border-slate-800 selection:bg-purple-600 selection:text-white">{{ documentContent.markdown }}</pre>
            </div>

            <!-- View 3: 时序拓扑块流 (DOM Blocks) -->
            <div v-else-if="leftViewTab === 'blocks' && documentContent" class="space-y-2">
              <div 
                v-for="b in documentContent.blocks" 
                :key="b.id"
                class="p-2.5 rounded-xl border border-slate-100 bg-slate-50/50 hover:bg-purple-50/40 transition-colors text-xs space-y-1"
              >
                <div class="flex items-center justify-between text-[10px] text-slate-400">
                  <span class="font-mono font-bold text-purple-600">[{{ b.id }}] {{ b.location }}</span>
                  <span 
                    class="px-1.5 py-0.2 rounded font-medium"
                    :class="b.kind === 'table' ? 'bg-blue-100 text-blue-700' : b.kind === 'heading' ? 'bg-amber-100 text-amber-800' : 'bg-slate-200 text-slate-600'"
                  >
                    {{ b.kind }}{{ b.morphology ? ` · ${b.morphology}` : '' }}
                  </span>
                </div>
                <div class="text-slate-700 break-words font-mono text-[11px] leading-relaxed">
                  {{ b.text }}
                </div>
              </div>
            </div>
          </div>
        </section>

        <!-- =============================================================== -->
        <!-- 右侧面板：问卷渲染等待区 / 问卷正式预览区                       -->
        <!-- =============================================================== -->
        <section class="lg:col-span-7 space-y-4">
          
          <!-- 问卷预览顶部工具栏 (参考文档预览的排版，放置问卷结构视图/答卷人体验模式/JSON Schema) -->
          <div class="bg-white rounded-3xl border border-slate-200/80 shadow-2xs p-3 sm:px-5 flex items-center justify-between gap-2 bg-slate-50/60 sticky top-[130px] z-20 backdrop-blur-md">
            <div class="flex items-center gap-2">
              <span class="w-2 h-4 bg-purple-600 rounded-full"></span>
              <span class="font-bold text-xs text-slate-800">结构化问卷预览</span>
              <span v-if="questionnaire" class="text-[10px] px-2 py-0.5 rounded-full bg-purple-100 text-purple-700 font-bold">
                {{ questionnaire.questions?.length || 0 }} 题
              </span>
              <span v-else-if="parseError || currentRecord?.status === 'failed'" class="text-[10px] px-2 py-0.5 rounded-full bg-rose-100 text-rose-700 font-bold">
                接口异常中断
              </span>
              <span v-else class="text-[10px] px-2 py-0.5 rounded-full bg-slate-200 text-slate-600 font-medium">
                生成中...
              </span>
            </div>

            <!-- Right Sub-Tabs: 问卷结构视图 / 答卷人体验模式 / JSON Schema -->
            <div class="flex items-center p-0.5 rounded-lg bg-slate-200/70 text-[11px] font-medium text-slate-600">
              <button 
                class="px-2.5 py-1 rounded-md transition-all cursor-pointer flex items-center gap-1"
                :class="activeRightTab === 'structure' ? 'bg-white text-slate-900 font-bold shadow-2xs' : 'hover:text-slate-900'"
                @click="activeRightTab = 'structure'"
              >
                <span>问卷结构视图</span>
                <span v-if="questionnaire" class="text-[9px] bg-purple-100 text-purple-700 px-1 rounded-full font-bold">
                  {{ questionnaire.questions?.length }}
                </span>
              </button>
              <button 
                class="px-2.5 py-1 rounded-md transition-all cursor-pointer flex items-center gap-1 disabled:opacity-40 disabled:cursor-not-allowed"
                :class="activeRightTab === 'preview' ? 'bg-white text-slate-900 font-bold shadow-2xs' : 'hover:text-slate-900'"
                @click="activeRightTab = 'preview'"
                :disabled="isParsing || !questionnaire"
              >
                <span>答卷人体验模式</span>
              </button>
              <button 
                class="px-2.5 py-1 rounded-md transition-all cursor-pointer flex items-center gap-1 disabled:opacity-40 disabled:cursor-not-allowed"
                :class="activeRightTab === 'json' ? 'bg-white text-slate-900 font-bold shadow-2xs' : 'hover:text-slate-900'"
                @click="activeRightTab = 'json'"
                :disabled="isParsing || !questionnaire"
              >
                <span>JSON Schema</span>
              </button>
            </div>

          </div>
          
          <!-- ------------------------------------------------------------- -->
          <!-- 状态 A：问卷渲染等待区 (While Parsing)                         -->
          <!-- ------------------------------------------------------------- -->
          <div v-if="isParsing" class="space-y-4">
            <!-- AI Waiting Master Card -->
            <div class="bg-white rounded-3xl p-6 sm:p-8 border border-slate-200/80 shadow-2xs relative overflow-hidden text-center">
              <div class="absolute top-0 right-0 w-64 h-64 bg-gradient-to-br from-purple-200/40 via-lime-100/30 to-transparent rounded-full blur-3xl pointer-events-none"></div>

              <!-- Animated AI Radar Ring -->
              <div class="relative z-10 mx-auto w-24 h-24 mb-5 flex items-center justify-center">
                <div class="absolute inset-0 rounded-full border-4 border-purple-100 animate-ping opacity-30"></div>
                <div class="absolute inset-1 rounded-full border-4 border-purple-200 border-t-purple-600 animate-spin"></div>
                <div class="w-16 h-16 rounded-full bg-gradient-to-tr from-purple-600 to-indigo-600 text-white flex items-center justify-center shadow-lg shadow-purple-500/20">
                  <span class="text-sm font-black">{{ parsingPercent }}%</span>
                </div>
              </div>

              <!-- Status Title & Dynamic Step Message -->
              <div class="relative z-10 max-w-md mx-auto">
                <span class="px-2.5 py-0.5 rounded-full text-[10px] font-bold bg-purple-100 text-purple-700">
                  SAS-QA AI 问卷智能解析中
                </span>
                <h2 class="text-lg sm:text-xl font-black text-slate-900 tracking-tight mt-2">
                  {{ parsingMessage }}
                </h2>
                <p class="text-xs text-slate-400 mt-1.5">
                  已保真提取左侧 Word 文档的时序拓扑，正在使用大语言模型解析题干、选项与跳转逻辑...
                </p>

                <!-- Full Linear Progress Bar -->
                <div class="mt-5 w-full bg-slate-100 rounded-full h-2.5 overflow-hidden p-0.5">
                  <div 
                    class="bg-gradient-to-r from-purple-600 via-indigo-600 to-lime-400 h-full rounded-full transition-all duration-500 shadow-sm"
                    :style="{ width: `${parsingPercent}%` }"
                  ></div>
                </div>

                <div
                  v-if="parsingDetail?.totalChunks && (parsingStep === 2 || parsingStep === 3)"
                  class="mt-3 flex flex-wrap items-center justify-between gap-x-3 gap-y-1 rounded-lg border border-purple-100 bg-purple-50/60 px-3 py-2 text-[11px]"
                  aria-live="polite"
                >
                  <span class="font-bold text-purple-800">{{ detailStageLabel }}</span>
                  <span class="text-slate-600">{{ detailChunkText }}</span>
                  <span v-if="parsingDetail.retryCount" class="font-medium text-amber-700">重试 {{ parsingDetail.retryCount }} 次</span>
                </div>
              </div>

              <!-- 4-Step Interactive Pipeline Status -->
              <div class="mt-8 pt-6 border-t border-slate-100 grid grid-cols-2 sm:grid-cols-4 gap-3 text-left">
                <!-- Step 1 -->
                <div 
                  class="p-3 rounded-xl border transition-all"
                  :class="parsingStep >= 1 ? 'bg-purple-50/60 border-purple-200 text-purple-900' : 'bg-slate-50 border-slate-100 text-slate-400'"
                >
                  <div class="flex items-center gap-1.5 text-xs font-bold mb-1">
                    <span class="w-4 h-4 rounded-full flex items-center justify-center text-[10px]" :class="parsingStep > 1 ? 'bg-emerald-500 text-white' : 'bg-purple-600 text-white'">
                      {{ parsingStep > 1 ? '✓' : '1' }}
                    </span>
                    <span>文档时序拓扑</span>
                  </div>
                  <p class="text-[10px] text-slate-500">OpenXML 节点与表格还原</p>
                </div>

                <!-- Step 2 -->
                <div 
                  class="p-3 rounded-xl border transition-all"
                  :class="parsingStep >= 2 ? 'bg-purple-50/60 border-purple-200 text-purple-900' : 'bg-slate-50 border-slate-100 text-slate-400'"
                >
                  <div class="flex items-center gap-1.5 text-xs font-bold mb-1">
                    <span class="w-4 h-4 rounded-full flex items-center justify-center text-[10px]" :class="parsingStep > 2 ? 'bg-emerald-500 text-white' : parsingStep === 2 ? 'bg-purple-600 text-white animate-pulse' : 'bg-slate-300 text-white'">
                      {{ parsingStep > 2 ? '✓' : '2' }}
                    </span>
                    <span>题型语义识别</span>
                  </div>
                  <p v-if="(parsingStep === 2 || parsingStep === 3) && parsingDetail?.totalChunks" class="text-[10px] text-purple-700 font-medium">
                    {{ detailStageLabel }} · {{ detailChunkText }}
                  </p>
                  <p v-else class="text-[10px] text-slate-500">单选/多选/打分矩阵抽取</p>
                </div>

                <!-- Step 3 -->
                <div 
                  class="p-3 rounded-xl border transition-all"
                  :class="parsingStep >= 3 ? 'bg-purple-50/60 border-purple-200 text-purple-900' : 'bg-slate-50 border-slate-100 text-slate-400'"
                >
                  <div class="flex items-center gap-1.5 text-xs font-bold mb-1">
                    <span class="w-4 h-4 rounded-full flex items-center justify-center text-[10px]" :class="parsingStep > 3 ? 'bg-emerald-500 text-white' : parsingStep === 3 ? 'bg-purple-600 text-white animate-pulse' : 'bg-slate-300 text-white'">
                      {{ parsingStep > 3 ? '✓' : '3' }}
                    </span>
                    <span>逻辑规则链接</span>
                  </div>
                  <p class="text-[10px] text-slate-500">条件跳转与分支依赖绑定</p>
                </div>

                <!-- Step 4 -->
                <div 
                  class="p-3 rounded-xl border transition-all"
                  :class="parsingStep >= 4 ? 'bg-purple-50/60 border-purple-200 text-purple-900' : 'bg-slate-50 border-slate-100 text-slate-400'"
                >
                  <div class="flex items-center gap-1.5 text-xs font-bold mb-1">
                    <span class="w-4 h-4 rounded-full flex items-center justify-center text-[10px]" :class="parsingStep >= 4 ? 'bg-emerald-500 text-white' : 'bg-slate-300 text-white'">
                      {{ parsingStep >= 4 ? '✓' : '4' }}
                    </span>
                    <span>结构持久化</span>
                  </div>
                  <p class="text-[10px] text-slate-500">MySQL 存储与即时渲染</p>
                </div>
              </div>
            </div>

            <!-- Shimmering Skeleton Cards (问卷渲染待定状态提示) -->
            <div class="space-y-3">
              <div class="flex items-center justify-between text-xs text-slate-400 px-1 font-medium">
                <span>问卷题目预览区 (即将呈现)</span>
                <span class="animate-pulse text-purple-600 font-bold">● 实时生成中...</span>
              </div>
              <div v-for="i in 3" :key="i" class="bg-white rounded-2xl p-5 border border-slate-200/70 shadow-2xs space-y-3 animate-pulse">
                <div class="flex items-center gap-2">
                  <div class="w-6 h-6 rounded-md bg-purple-100"></div>
                  <div class="h-4 bg-slate-200 rounded w-1/2"></div>
                  <div class="h-4 bg-purple-100 rounded w-12 ml-auto"></div>
                </div>
                <div class="space-y-2 pt-2">
                  <div class="h-8 bg-slate-100 rounded-xl w-full"></div>
                  <div class="h-8 bg-slate-100 rounded-xl w-4/5"></div>
                  <div class="h-8 bg-slate-100 rounded-xl w-3/5"></div>
                </div>
              </div>
            </div>
          </div>

          <!-- ------------------------------------------------------------- -->
          <!-- 状态 C：AI 接口调用失败提示区 (Strict AI Failure Alert)       -->
          <!-- ------------------------------------------------------------- -->
          <div v-else-if="parseError || (currentRecord?.status === 'failed' && !questionnaire)" class="space-y-4">
            <div class="bg-white/95 backdrop-blur-xl rounded-3xl p-6 sm:p-9 border border-rose-200/80 shadow-xl shadow-rose-500/5 relative overflow-hidden text-left">
              <!-- Decorative Ambient Glows -->
              <div class="absolute -top-12 -right-12 w-80 h-80 bg-gradient-to-br from-rose-200/35 via-purple-100/25 to-transparent rounded-full blur-3xl pointer-events-none"></div>
              <div class="absolute -bottom-12 -left-12 w-72 h-72 bg-gradient-to-tr from-amber-100/30 via-rose-100/20 to-transparent rounded-full blur-3xl pointer-events-none"></div>

              <!-- Top Policy Badges -->
              <div class="relative z-10 flex flex-wrap items-center gap-2 mb-5">
                <span class="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-[11px] font-bold bg-rose-100/80 text-rose-800 border border-rose-200/80 shadow-2xs">
                  <span class="w-1.5 h-1.5 rounded-full bg-rose-600 animate-pulse"></span>
                  纯 AI 语义提取策略已开启
                </span>
                <span class="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[11px] font-medium bg-slate-100 text-slate-600 border border-slate-200/70">
                  <svg class="w-3.5 h-3.5 text-slate-500" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                    <path stroke-linecap="round" stroke-linejoin="round" d="M18.364 18.364A9 9 0 005.636 5.636m12.728 12.728A9 9 0 015.636 5.636m12.728 12.728L5.636 5.636" />
                  </svg>
                  已拦截非 AI 规则兜底
                </span>
              </div>

              <!-- Main Hero Banner (Icon + Heading + Subtitle) -->
              <div class="relative z-10 flex flex-col sm:flex-row items-start gap-4 sm:gap-5 mb-6">
                <!-- Glowing Alert Icon Badge -->
                <div class="w-16 h-16 rounded-2xl bg-gradient-to-tr from-rose-500 via-rose-600 to-amber-500 p-[2px] shadow-lg shadow-rose-500/20 shrink-0">
                  <div class="w-full h-full bg-white rounded-[14px] flex items-center justify-center">
                    <svg class="w-8 h-8 text-rose-600" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                      <path stroke-linecap="round" stroke-linejoin="round" d="M12 9v3.75m-9.303 3.376c-.866 1.5.217 3.374 1.948 3.374h14.71c1.73 0 2.813-1.874 1.948-3.374L13.949 3.378c-.866-1.5-3.032-1.5-3.898 0L2.697 16.126zM12 15.75h.007v.008H12v-.008z" />
                    </svg>
                  </div>
                </div>

                <div class="flex-1">
                  <h2 class="text-lg sm:text-xl font-black text-slate-900 tracking-tight">
                    AI 大模型接口调用失败，已终止解析
                  </h2>
                  <p class="text-xs sm:text-sm text-slate-500 mt-2 leading-relaxed">
                    系统已严格关闭传统离线规则兜底，仅允许高精大模型进行语义抽取与逻辑关联。由于当前配置的 AI 模型接口未能成功响应，为保障问卷质量与数据准确性，系统未予生成问卷数据。
                  </p>
                </div>
              </div>

              <!-- Diagnostics Callout Card -->
              <div class="relative z-10 rounded-2xl bg-gradient-to-b from-rose-50/80 to-slate-50/80 border border-rose-200/70 p-4 sm:p-5 space-y-3 mb-6 shadow-2xs">
                <div class="flex items-center justify-between gap-2">
                  <div class="flex items-center gap-2">
                    <span class="w-2 h-2 rounded-full bg-rose-500"></span>
                    <span class="text-xs font-bold text-slate-800">接口异常诊断与响应明细</span>
                  </div>
                  <button 
                    class="text-[11px] font-semibold text-rose-700 hover:text-rose-900 flex items-center gap-1 px-2.5 py-1 rounded-lg bg-white border border-rose-200/60 hover:bg-rose-50 transition-colors cursor-pointer shadow-2xs"
                    @click="copyErrorInfo"
                  >
                    <svg class="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                      <path stroke-linecap="round" stroke-linejoin="round" d="M8 16H6a2 2 0 01-2-2V6a2 2 0 012-2h8a2 2 0 012 2v2m-6 12h8a2 2 0 002-2v-8a2 2 0 00-2-2h-8a2 2 0 00-2 2v8a2 2 0 002 2z" />
                    </svg>
                    <span>{{ errorCopied ? '已复制到剪贴板' : '复制诊断信息' }}</span>
                  </button>
                </div>

                <!-- Error Code Box -->
                <div class="font-mono text-xs text-rose-950 bg-white/90 p-3.5 rounded-xl border border-rose-200/60 break-words leading-relaxed selection:bg-rose-100 shadow-inner">
                  {{ parseError?.message || currentRecord?.errorMessage || currentRecord?.statusText || 'AI 语义解析接口调用失败，请检查网络连通性与模型配置。' }}
                </div>
              </div>

              <!-- Troubleshooting Checklist -->
              <div class="relative z-10 rounded-2xl bg-slate-50/70 border border-slate-200/80 p-4 sm:p-5 mb-6 space-y-3">
                <div class="flex items-center gap-2 text-xs font-bold text-slate-800">
                  <svg class="w-4 h-4 text-purple-600" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                    <path stroke-linecap="round" stroke-linejoin="round" d="M9 12l2 2 4-4m5.618-4.016A11.955 11.955 0 0112 2.944a11.955 11.955 0 01-8.618 3.04A12.02 12.02 0 003 9c0 5.591 3.824 10.29 9 11.622 5.176-1.332 9-6.03 9-11.622 0-1.042-.133-2.052-.382-3.016z" />
                  </svg>
                  <span>快速排查与恢复建议</span>
                </div>
                <div class="grid grid-cols-1 sm:grid-cols-3 gap-3 text-[11px] text-slate-600">
                  <div class="p-3 rounded-xl bg-white border border-slate-200/60 space-y-1">
                    <div class="font-bold text-slate-800">1. 核对模型名称与地址</div>
                    <p class="text-slate-500 leading-relaxed">
                      检查项目 <code class="text-purple-700 bg-purple-50 px-1 rounded font-mono">backend/.env</code> 中配置的 <code class="font-mono">DEFAULT_LLM_MODEL</code> 和 <code class="font-mono">OPENAI_BASE_URL</code> 是否匹配。
                    </p>
                  </div>
                  <div class="p-3 rounded-xl bg-white border border-slate-200/60 space-y-1">
                    <div class="font-bold text-slate-800">2. 检查密钥有效性与余额</div>
                    <p class="text-slate-500 leading-relaxed">
                      确认 <code class="text-purple-700 bg-purple-50 px-1 rounded font-mono">OPENAI_API_KEY</code> 具备调用权限，账户余额充足且上游服务状态正常。
                    </p>
                  </div>
                  <div class="p-3 rounded-xl bg-white border border-slate-200/60 space-y-1">
                    <div class="font-bold text-slate-800">3. 免重新上传快捷重试</div>
                    <p class="text-slate-500 leading-relaxed">
                      修复配置文件并保存后，无需重新上传，点击下方按钮即可直接一键重新发起 AI 语义解析。
                    </p>
                  </div>
                </div>
              </div>

              <!-- Action Buttons -->
              <div class="relative z-10 flex flex-wrap items-center gap-3">
                <button 
                  class="px-5 py-2.5 rounded-xl bg-gradient-to-r from-purple-600 via-indigo-600 to-purple-700 hover:from-purple-700 hover:to-indigo-700 text-white font-bold text-xs shadow-md shadow-purple-500/20 flex items-center justify-center gap-2 cursor-pointer transition-all hover:scale-[1.02] active:scale-[0.98] disabled:opacity-60 disabled:cursor-not-allowed"
                  :disabled="isRetrying"
                  @click="handleRetryParse"
                >
                  <svg v-if="isRetrying" class="w-4 h-4 animate-spin" viewBox="0 0 24 24" fill="none">
                    <circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4"></circle>
                    <path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
                  </svg>
                  <svg v-else class="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                    <path stroke-linecap="round" stroke-linejoin="round" d="M16.023 9.348h4.992v-.001M2.985 19.644v-4.992m0 0h4.992m-4.993 0l3.181 3.183a8.25 8.25 0 0013.803-3.7M4.031 9.865a8.25 8.25 0 0113.803-3.7l3.181 3.182m0-4.991v4.99" />
                  </svg>
                  <span>{{ isRetrying ? '正在重新发起 AI 解析...' : '重新发起 AI 解析' }}</span>
                </button>

                <button 
                  class="px-4 py-2.5 rounded-xl bg-white hover:bg-slate-50 border border-slate-200 text-slate-700 font-semibold text-xs flex items-center justify-center gap-1.5 cursor-pointer transition-colors shadow-2xs"
                  @click="router.push('/workbench')"
                >
                  <svg class="w-4 h-4 text-slate-500" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                    <path stroke-linecap="round" stroke-linejoin="round" d="M10.5 19.5L3 12m0 0l7.5-7.5M3 12h18" />
                  </svg>
                  <span>返回工作台</span>
                </button>
              </div>

              <!-- Context Footer -->
              <div class="relative z-10 pt-5 mt-5 border-t border-slate-100 flex items-center justify-between text-[11px] text-slate-400">
                <span>📄 左侧区域仍可正常浏览已提取的 Word 原文时序与 Markdown 结构</span>
                <span class="font-mono text-[10px]">Record ID: {{ recordId }}</span>
              </div>
            </div>
          </div>

          <!-- ------------------------------------------------------------- -->
          <!-- 状态 B：问卷已渲染就绪区 (When Completed)                     -->
          <!-- ------------------------------------------------------------- -->
          <div v-else-if="questionnaire" class="space-y-4">
            <!-- Mode 1: 问卷题目结构化大纲视图 -->
            <div v-if="activeRightTab === 'structure'" class="space-y-4">
              <!-- Survey Banner Card -->
              <div class="bg-white rounded-3xl p-5 sm:p-7 border border-slate-200/80 shadow-2xs relative overflow-hidden">
                <div class="absolute top-0 right-0 w-48 h-48 bg-purple-100/40 rounded-full blur-2xl pointer-events-none"></div>
                
                <div class="relative z-10">
                  <div class="flex items-center gap-2">
                    <span class="px-2.5 py-0.5 rounded-full text-[10px] font-bold bg-purple-100 text-purple-700">
                      SAS-QA AI 结构化问卷模型
                    </span>
                    <span class="text-[10px] font-bold text-emerald-600 bg-emerald-50 px-2 py-0.5 rounded-full border border-emerald-200/60">
                      共 {{ questionnaire.totalQuestions }} 道题目
                    </span>
                  </div>
                  <h2 class="text-xl sm:text-2xl font-black text-slate-900 tracking-tight mt-2">
                    {{ questionnaire.title }}
                  </h2>
                  <p v-if="questionnaire.subtitle" class="text-xs sm:text-sm font-medium text-purple-600 mt-1">
                    {{ questionnaire.subtitle }}
                  </p>
                  <p v-if="questionnaire.description" class="text-xs sm:text-sm text-slate-500 mt-2.5 leading-relaxed">
                    {{ questionnaire.description }}
                  </p>
                </div>
              </div>

              <!-- Question Cards List -->
              <div class="space-y-4">
                <div
                  v-for="item in structuralPreviewItems"
                  :key="item.id"
                  :id="item.kind === 'question' ? `question-${item.question.id}` : item.id"
                  class="transition-all duration-300"
                >
                  <QuestionCard v-if="item.kind === 'question'" :question="item.question" />
                  <div v-else class="rounded-2xl border border-violet-200 bg-violet-50/70 px-5 py-4 text-lg font-black text-slate-800">
                    {{ item.text }}
                  </div>
                </div>
              </div>

            </div>

            <SurveyPreview v-else-if="activeRightTab === 'preview'" :questionnaire="questionnaire" />

            <!-- Mode 3: JSON Schema 视图 -->
            <div v-else-if="activeRightTab === 'json'" class="space-y-4">
              <div class="bg-slate-900 rounded-3xl p-5 border border-slate-800 text-slate-200 text-xs font-mono shadow-2xs relative">
                <div class="flex items-center justify-between pb-3 border-b border-slate-800 mb-3 text-slate-400">
                  <span class="text-[11px] font-bold text-purple-400">标准 QuestionnaireData JSON Schema</span>
                  <button 
                    class="px-2.5 py-1 rounded-lg bg-slate-800 hover:bg-slate-700 text-white text-[11px] font-bold transition-colors cursor-pointer flex items-center gap-1"
                    @click="copyJson"
                  >
                    <span>一键复制 JSON</span>
                  </button>
                </div>
                <pre class="overflow-x-auto max-h-[550px] p-2 leading-relaxed">{{ JSON.stringify(questionnaire, null, 2) }}</pre>
              </div>
            </div>

          </div>

          <!-- Empty fallback -->
          <div v-else class="py-20 text-center bg-white rounded-3xl border border-slate-200/80 p-8 space-y-3">
            <p class="text-sm font-bold text-slate-700">未找到该问卷记录</p>
            <button class="px-4 py-2 rounded-xl bg-purple-600 text-white text-xs font-bold" @click="router.push('/workbench')">
              返回工作台
            </button>
          </div>

        </section>

      </div>
    </main>

    <!-- Global Toasts -->
    <ToastNotification />
  </div>
</template>
