<script setup lang="ts">
// 3 feature highlights matching the Workbench design
</script>

<template>
  <div class="grid grid-cols-1 md:grid-cols-3 gap-6 max-w-4xl mx-auto my-8">
    <!-- Feature 1: Word Format -->
    <div class="flex items-center gap-3.5 p-3">
      <div class="w-12 h-12 rounded-full bg-lime-100 flex items-center justify-center shrink-0">
        <svg class="w-6 h-6 text-slate-800" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
          <path stroke-linecap="round" stroke-linejoin="round" d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
        </svg>
      </div>
      <div>
        <h4 class="font-bold text-slate-900 text-sm">支持 Word 文档</h4>
        <p class="text-xs text-slate-400 mt-0.5">仅 .docx 格式</p>
      </div>
    </div>

    <!-- Feature 2: Safe & Reliable -->
    <div class="flex items-center gap-3.5 p-3">
      <div class="w-12 h-12 rounded-full bg-purple-100 flex items-center justify-center shrink-0">
        <svg class="w-6 h-6 text-purple-600" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
          <path stroke-linecap="round" stroke-linejoin="round" d="M9 12l2 2 4-4m5.618-4.016A11.955 11.955 0 0112 2.944a11.955 11.955 0 01-8.618 3.04A12.02 12.02 0 003 9c0 5.591 3.824 10.29 9 11.622 5.176-1.332 9-6.03 9-11.622 0-1.042-.133-2.052-.382-3.016z" />
        </svg>
      </div>
      <div>
        <h4 class="font-bold text-slate-900 text-sm">安全可靠</h4>
        <p class="text-xs text-slate-400 mt-0.5">文件会保存到历史记录，方便后续查看</p>
      </div>
    </div>

    <!-- Feature 3: AI Smart Parsing -->
    <div class="flex items-center gap-3.5 p-3">
      <div class="w-12 h-12 rounded-full bg-lime-100 flex items-center justify-center shrink-0">
        <svg class="w-6 h-6 text-slate-800" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
          <path stroke-linecap="round" stroke-linejoin="round" d="M13 10V3L4 14h7v7l9-11h-7z" />
        </svg>
      </div>
      <div>
        <h4 class="font-bold text-slate-900 text-sm">AI 智能解析</h4>
        <p class="text-xs text-slate-400 mt-0.5">自动提取题目、选项和逻辑关系</p>
      </div>
    </div>
  </div>
</template>
