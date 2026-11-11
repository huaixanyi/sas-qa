<script setup lang="ts">
import { ParseStatus } from '../../types';

defineProps<{
  status: ParseStatus;
  text?: string;
}>();
</script>

<template>
  <div 
    v-if="status === 'completed'"
    class="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-semibold bg-emerald-50 text-emerald-600 border border-emerald-200/60"
  >
    <span class="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse"></span>
    <span>AI 问卷已生成</span>
  </div>

  <div 
    v-else-if="status === 'parsing'"
    class="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-semibold bg-blue-50 text-blue-600 border border-blue-200/60"
  >
    <svg class="w-3.5 h-3.5 animate-spin text-blue-500" viewBox="0 0 24 24" fill="none">
      <circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="3"></circle>
      <path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
    </svg>
    <span>{{ text || '解析中' }}</span>
  </div>

  <div 
    v-else
    class="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-semibold bg-rose-50 text-rose-600 border border-rose-200/60"
  >
    <span class="w-1.5 h-1.5 rounded-full bg-rose-500"></span>
    <span>{{ text || '解析失败' }}</span>
  </div>
</template>
