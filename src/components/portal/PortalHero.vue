<script setup lang="ts">
import { useRouter } from 'vue-router';
import { useAppStore } from '../../stores/useAppStore';
import DoodleDecorations from '../common/DoodleDecorations.vue';

const router = useRouter();
const appStore = useAppStore();

const handleViewSample = () => {
  router.push('/preview/rec-1');
};
</script>

<template>
  <section class="relative pt-12 pb-8 px-4 text-center overflow-hidden">
    <!-- Playful Hand-drawn Doodles (Left & Right) -->
    <DoodleDecorations />

    <div class="max-w-4xl mx-auto relative z-10">
      <!-- Main Title -->
      <h1 class="text-3xl sm:text-4xl md:text-5xl lg:text-[52px] font-black text-slate-900 tracking-tight leading-[1.25]">
        <span>上传 </span>
        <span class="relative inline-block text-purple-600 font-extrabold mx-1">
          <!-- Playful Lime Marks on Top Right of Word -->
          <span class="absolute -top-3.5 -right-3 flex gap-1 pointer-events-none">
            <span class="w-1.5 h-4 bg-lime-400 rounded-full rotate-25"></span>
            <span class="w-1.5 h-5 bg-lime-400 rounded-full rotate-35"></span>
          </span>
          Word
        </span>
        <span> 文档，快速生成结构化问卷</span>
      </h1>

      <!-- Subtitle -->
      <p class="mt-5 text-sm sm:text-base text-slate-500 max-w-2xl mx-auto leading-relaxed">
        SAS-QA 基于 AI 智能解析 Word 版问卷，自动提取题目、选项与逻辑关系，一键生成结构化结果，支持在线预览与导出，助你高效完成问卷数字化。
      </p>

      <!-- CTA Buttons -->
      <div class="mt-8 flex flex-wrap items-center justify-center gap-4">
        <!-- Primary CTA: 免费开始使用 -->
        <button 
          class="btn-dark px-7 py-3 rounded-full text-sm font-bold flex items-center gap-2 shadow-md cursor-pointer group"
          @click="router.push('/workbench')"
        >
          <span>免费开始使用</span>
          <svg class="w-4 h-4 group-hover:translate-x-1 transition-transform" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5">
            <path stroke-linecap="round" stroke-linejoin="round" d="M13.5 4.5L21 12m0 0l-7.5 7.5M21 12H3" />
          </svg>
        </button>

        <!-- Secondary CTA: 查看示例 -->
        <button 
          class="px-6 py-3 rounded-full text-sm font-bold text-slate-700 hover:text-slate-900 bg-white hover:bg-slate-50 border border-slate-200/90 shadow-2xs flex items-center gap-2 transition-all cursor-pointer"
          @click="handleViewSample"
        >
          <svg class="w-4 h-4 text-slate-500" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <path stroke-linecap="round" stroke-linejoin="round" d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
          </svg>
          <span>查看示例</span>
        </button>
      </div>
    </div>
  </section>
</template>
