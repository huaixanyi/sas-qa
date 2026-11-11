<script setup lang="ts">
import { computed } from 'vue';
import { useAppStore } from '../../stores/useAppStore';

const appStore = useAppStore();

const steps = [
  { id: 1, title: '文档上传与段落解析', desc: '读取 Word 结构与版式样式' },
  { id: 2, title: 'AI 语义大模型识别', desc: '自动提取题干、选项与题型' },
  { id: 3, title: '逻辑分支与跳题推断', desc: '构建题目关联与条件跳转规则' },
  { id: 4, title: '提取结构化问卷', desc: '输出标准化问卷模型及数据定义' }
];

const currentStep = computed(() => appStore.parsingStep);
const currentPercent = computed(() => appStore.parsingPercent);
</script>

<template>
  <div v-if="appStore.isParsingModalOpen" class="fixed inset-0 z-50 flex items-center justify-center p-4">
    <!-- Backdrop -->
    <div class="fixed inset-0 bg-slate-900/40 backdrop-blur-xs"></div>

    <!-- Modal Content -->
    <div class="relative w-full max-w-lg bg-white rounded-3xl shadow-2xl border border-slate-100 p-6 sm:p-8 z-10 animate-in fade-in zoom-in-95 duration-200">
      <!-- Header -->
      <div class="text-center">
        <!-- Animated AI Pulse Icon -->
        <div class="w-16 h-16 mx-auto mb-4 rounded-2xl bg-gradient-to-tr from-lime-300 via-purple-400 to-indigo-500 p-[2px] shadow-lg animate-pulse">
          <div class="w-full h-full bg-white rounded-[14px] flex items-center justify-center">
            <svg class="w-8 h-8 text-purple-600 animate-spin" style="animation-duration: 4s;" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <path stroke-linecap="round" stroke-linejoin="round" d="M9.813 15.904L9 18.75l-.813-2.846a4.5 4.5 0 00-3.09-3.09L2.25 12l2.846-.813a4.5 4.5 0 003.09-3.09L9 5.25l.813 2.846a4.5 4.5 0 003.09 3.09L15.75 12l-2.846.813a4.5 4.5 0 00-3.09 3.09zM18.259 8.715L18 9.75l-.259-1.035a3.375 3.375 0 00-2.455-2.456L14.25 6l1.036-.259a3.375 3.375 0 002.455-2.456L18 2.25l.259 1.035a3.375 3.375 0 002.456 2.456L21.75 6l-1.035.259a3.375 3.375 0 00-2.456 2.456zM16.894 20.567L16.5 21.75l-.394-1.183a2.25 2.25 0 00-1.423-1.423L13.5 18.75l1.183-.394a2.25 2.25 0 001.423-1.423l.394-1.183.394 1.183a2.25 2.25 0 001.423 1.423l1.183.394-1.183.394a2.25 2.25 0 00-1.423 1.423z" />
            </svg>
          </div>
        </div>

        <h3 class="text-lg font-black text-slate-900">
          AI 正在极速解析 Word 文档
        </h3>
        <p class="text-xs text-slate-500 mt-1 max-w-sm mx-auto truncate">
          {{ appStore.currentParsingFile?.name || '文档' }}
        </p>
      </div>

      <!-- Progress Bar -->
      <div class="my-6">
        <div class="flex items-center justify-between text-xs font-semibold mb-1.5">
          <span class="text-purple-700">解析进度</span>
          <span class="text-slate-600">{{ currentPercent }}%</span>
        </div>
        <div class="w-full h-2.5 bg-slate-100 rounded-full overflow-hidden p-0.5">
          <div 
            class="h-full bg-gradient-to-r from-lime-400 via-purple-500 to-indigo-600 rounded-full transition-all duration-300"
            :style="{ width: `${currentPercent}%` }"
          ></div>
        </div>
      </div>

      <!-- Steps List -->
      <div class="space-y-3.5 my-6">
        <div 
          v-for="step in steps" 
          :key="step.id"
          class="flex items-start gap-3 p-2.5 rounded-xl transition-all"
          :class="{
            'bg-purple-50/70 border border-purple-100': currentStep === step.id,
            'opacity-40': currentStep < step.id,
            'text-slate-700': currentStep > step.id
          }"
        >
          <!-- Step Status Icon -->
          <div class="mt-0.5 shrink-0">
            <span 
              v-if="currentStep > step.id"
              class="w-5 h-5 rounded-full bg-emerald-500 text-white flex items-center justify-center text-xs"
            >
              ✓
            </span>
            <span 
              v-else-if="currentStep === step.id"
              class="w-5 h-5 rounded-full bg-purple-600 text-white flex items-center justify-center text-xs animate-spin"
            >
              ⟳
            </span>
            <span 
              v-else
              class="w-5 h-5 rounded-full bg-slate-200 text-slate-500 flex items-center justify-center text-xs"
            >
              {{ step.id }}
            </span>
          </div>

          <!-- Step Info -->
          <div class="flex-1">
            <div class="flex items-center justify-between">
              <span class="text-xs font-bold" :class="currentStep === step.id ? 'text-purple-900' : 'text-slate-800'">
                {{ step.title }}
              </span>
              <span v-if="currentStep > step.id" class="text-[10px] text-emerald-600 font-medium">已完成</span>
              <span v-else-if="currentStep === step.id" class="text-[10px] text-purple-600 font-medium animate-pulse">执行中...</span>
            </div>
            <p class="text-[11px] text-slate-400 mt-0.5">{{ step.desc }}</p>
          </div>
        </div>
      </div>

      <!-- Footer Info -->
      <div class="text-center pt-2">
        <p class="text-[11px] text-slate-400">
          ✨ 解析完成后将自动开启在线结构化结果预览
        </p>
      </div>
    </div>
  </div>
</template>
