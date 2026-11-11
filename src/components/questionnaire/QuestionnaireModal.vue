<script setup lang="ts">
import { ref, computed } from 'vue';
import { useAppStore } from '../../stores/useAppStore';
import QuestionCard from './QuestionCard.vue';
import SurveyPreview from './SurveyPreview.vue';
import { api } from '../../api';
const exportError = ref('');

const appStore = useAppStore();
const activeTab = ref<'structure' | 'preview' | 'json'>('structure');

const questionnaire = computed(() => appStore.activeQuestionnaire);

const copyJson = () => {
  if (!questionnaire.value) return;
  navigator.clipboard.writeText(JSON.stringify(questionnaire.value, null, 2));
  appStore.showToast('问卷结构化 JSON 已复制到剪贴板！', 'success');
};

const handleExport = async (type: 'json' | 'doc' | 'link') => {
  if (!questionnaire.value) return;
  exportError.value = '';
  try {
    if (type === 'link') { await navigator.clipboard.writeText(window.location.href); return; }
    await api.downloadQuestionnaire(appStore.activeRecord?.id || questionnaire.value.id, type === 'doc' ? 'docx' : 'json', questionnaire.value.title);
    appStore.showToast('导出文件已下载', 'success');
  } catch (e) { exportError.value = e instanceof Error ? e.message : String(e); }
};
</script>

<template>
  <div v-if="appStore.isPreviewOpen && questionnaire" class="fixed inset-0 z-50 flex items-center justify-center p-3 sm:p-6">
    <!-- Backdrop -->
    <div class="fixed inset-0 bg-slate-900/50 backdrop-blur-xs" @click="appStore.closePreview"></div>

    <!-- Modal Card -->
    <div class="relative w-full max-w-4xl h-[90vh] bg-white rounded-3xl shadow-2xl border border-slate-150 flex flex-col z-10 overflow-hidden animate-in fade-in zoom-in-95 duration-200">
      
      <!-- Top Header -->
      <div class="px-6 py-4 border-b border-slate-100 flex items-center justify-between bg-slate-50/70">
        <div class="flex items-center gap-3 min-w-0">
          <div class="w-10 h-10 rounded-xl bg-[#2B579A] text-white flex items-center justify-center font-black text-sm shrink-0">
            W
          </div>
          <div class="min-w-0">
            <div class="flex items-center gap-2">
              <h3 class="text-base font-bold text-slate-900 truncate">
                {{ questionnaire.title }}
              </h3>
              <span class="px-2 py-0.5 rounded-full text-[10px] font-bold bg-emerald-100 text-emerald-700">
                AI 问卷已生成
              </span>
            </div>
            <p class="text-xs text-slate-400 truncate mt-0.5">
              源文件: {{ questionnaire.metadata?.originalFileName || appStore.activeRecord?.fileName }} · 解析耗时 {{ questionnaire.metadata?.parsingDuration || '未记录' }}
            </p>
          </div>
        </div>

        <!-- Close button -->
        <button 
          class="w-8 h-8 rounded-full flex items-center justify-center text-slate-400 hover:text-slate-700 hover:bg-slate-200/60 transition-colors"
          @click="appStore.closePreview"
        >
          <svg class="w-5 h-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <path stroke-linecap="round" stroke-linejoin="round" d="M6 18L18 6M6 6l12 12" />
          </svg>
        </button>
      </div>

      <!-- Toolbar: View Switcher & Actions -->
      <div class="px-6 py-2.5 bg-white border-b border-slate-100 flex flex-wrap items-center justify-between gap-3">
        <!-- View tabs -->
        <div class="flex items-center p-1 rounded-xl bg-slate-100 text-xs font-semibold text-slate-600">
          <button 
            class="px-3 py-1.5 rounded-lg transition-all"
            :class="activeTab === 'structure' ? 'bg-white text-slate-900 shadow-2xs' : 'hover:text-slate-900'"
            @click="activeTab = 'structure'"
          >
            结构化视图 ({{ questionnaire.questions.length }}题)
          </button>
          <button 
            class="px-3 py-1.5 rounded-lg transition-all"
            :class="activeTab === 'preview' ? 'bg-white text-slate-900 shadow-2xs' : 'hover:text-slate-900'"
            @click="activeTab = 'preview'"
          >
            答卷人体验模式
          </button>
          <button 
            class="px-3 py-1.5 rounded-lg transition-all"
            :class="activeTab === 'json' ? 'bg-white text-slate-900 shadow-2xs' : 'hover:text-slate-900'"
            @click="activeTab = 'json'"
          >
            JSON 源码
          </button>
        </div>

        <!-- Export Buttons -->
        <div class="flex items-center gap-2">
          <button 
            class="px-3 py-1.5 rounded-xl border border-slate-200 hover:bg-slate-50 text-xs font-medium text-slate-700 flex items-center gap-1.5 transition-colors cursor-pointer"
            @click="handleExport('doc')"
          >
            <svg class="w-3.5 h-3.5 text-blue-600" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <path stroke-linecap="round" stroke-linejoin="round" d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-4l-4 4m0 0l-4-4m4 4V4" />
            </svg>
            <span>导出 Word</span>
          </button>

          <button 
            class="btn-lime px-3.5 py-1.5 rounded-xl text-xs font-bold flex items-center gap-1.5 shadow-2xs cursor-pointer"
            @click="handleExport('json')"
          >
            <svg class="w-3.5 h-3.5 stroke-[2.5]" viewBox="0 0 24 24" fill="none" stroke="currentColor">
              <path stroke-linecap="round" stroke-linejoin="round" d="M3 16.5v2.25A2.25 2.25 0 005.25 21h13.5A2.25 2.25 0 0021 18.75V16.5" />
            </svg>
            <span>导出 JSON Schema</span>
          </button>
        </div>
      </div>

      <p v-if="exportError" role="alert" class="p-4 text-rose-700">{{ exportError }}</p>
      <!-- Main Scrollable Content -->
      <div class="flex-1 overflow-y-auto p-6 bg-[#FAFBFD]">
        
        <!-- Tab 1: Structure Mode -->
        <div v-if="activeTab === 'structure'" class="max-w-3xl mx-auto space-y-4">
          <!-- Survey Banner -->
          <div class="p-5 rounded-2xl bg-gradient-to-r from-purple-50/80 to-blue-50/50 border border-purple-100">
            <h2 class="text-lg font-black text-slate-900">{{ questionnaire.title }}</h2>
            <p v-if="questionnaire.subtitle" class="text-xs font-medium text-purple-700 mt-1">
              {{ questionnaire.subtitle }}
            </p>
            <p v-if="questionnaire.description" class="text-xs text-slate-500 mt-2 leading-relaxed">
              {{ questionnaire.description }}
            </p>
          </div>

          <!-- Questions List -->
          <div class="space-y-3.5">
            <QuestionCard 
              v-for="q in questionnaire.questions" 
              :key="q.id" 
              :question="q" 
              :interactive="false"
            />
          </div>
        </div>

        <SurveyPreview v-else-if="activeTab === 'preview'" :questionnaire="questionnaire" />

        <!-- Tab 3: Raw JSON -->
        <div v-else class="max-w-3xl mx-auto">
          <div class="flex items-center justify-between mb-2">
            <span class="text-xs font-mono text-slate-500">schema.json</span>
            <button 
              class="text-xs text-purple-600 hover:text-purple-800 font-semibold cursor-pointer"
              @click="copyJson"
            >
              复制 JSON 代码
            </button>
          </div>
          <pre class="bg-slate-900 text-slate-100 p-5 rounded-2xl text-xs font-mono overflow-x-auto shadow-inner leading-relaxed"><code>{{ JSON.stringify(questionnaire, null, 2) }}</code></pre>
        </div>

      </div>

      <!-- Footer Info Bar -->
      <div class="px-6 py-3 bg-white border-t border-slate-100 flex items-center justify-between text-xs text-slate-400">
        <div>
          <span>准确率评级: </span>
          <span class="font-bold text-emerald-600">{{ questionnaire.metadata?.accuracyScore == null ? '未评估' : `${questionnaire.metadata.accuracyScore}%` }}</span>
          <span class="mx-2">·</span>
          <span>总字符数: {{ questionnaire.metadata?.wordCount ?? '未记录' }}</span>
        </div>
        <button 
          class="text-purple-600 hover:text-purple-800 font-medium"
          @click="appStore.closePreview"
        >
          返回工作台
        </button>
      </div>

    </div>
  </div>
</template>
