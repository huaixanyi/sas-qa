<script setup lang="ts">
import { useRouter } from 'vue-router';
import { useAppStore } from '../../stores/useAppStore';

const router = useRouter();
const appStore = useAppStore();

const handleViewSample = () => {
  router.push('/preview/rec-1');
};
</script>

<template>
  <section class="max-w-6xl mx-auto my-14 px-4">
    <div class="relative rounded-3xl bg-slate-900 text-white p-8 sm:p-12 overflow-hidden shadow-2xl">
      <!-- Ambient background decoration -->
      <div class="absolute -right-16 -bottom-16 w-80 h-80 bg-purple-600/30 rounded-full blur-3xl pointer-events-none"></div>
      <div class="absolute -left-16 -top-16 w-80 h-80 bg-lime-400/20 rounded-full blur-3xl pointer-events-none"></div>

      <div class="relative z-10 max-w-2xl">
        <span class="px-3 py-1 rounded-full text-xs font-bold bg-white/10 text-lime-300 border border-white/10 tracking-wide">
          READY TO START · 立即体验
        </span>
        <h2 class="text-2xl sm:text-3xl lg:text-4xl font-black tracking-tight mt-3">
          立即开启高效问卷数字化工作流
        </h2>
        <p class="text-xs sm:text-sm text-slate-300 mt-3 leading-relaxed">
          体验前沿 AI 对 Word 复杂文档的语义理解力。告别枯燥的格式排版与人工录入，让问卷生成如行云流水般轻快。
        </p>

        <div class="mt-8 flex flex-wrap items-center gap-4">
          <button 
            class="btn-lime px-8 py-3 rounded-full text-xs sm:text-sm font-bold flex items-center gap-2 shadow-lg cursor-pointer"
            @click="router.push('/workbench')"
          >
            <span>进入工作台开始解析</span>
            <svg class="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5">
              <path stroke-linecap="round" stroke-linejoin="round" d="M13.5 4.5L21 12m0 0l-7.5 7.5M21 12H3" />
            </svg>
          </button>

          <button 
            class="px-6 py-3 rounded-full text-xs sm:text-sm font-semibold text-white/90 hover:text-white bg-white/10 hover:bg-white/15 border border-white/20 transition-all cursor-pointer"
            @click="handleViewSample"
          >
            查看解析效果示例
          </button>
        </div>
      </div>
    </div>
  </section>
</template>
