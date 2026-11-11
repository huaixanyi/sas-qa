<script setup lang="ts">
const stats = [
  { value: '50万+', label: '文档解析量' },
  { value: '98%', label: '解析准确率' },
  { value: '10倍', label: '问卷制作效率提升' }
];
</script>

<template>
  <section class="max-w-4xl mx-auto my-14 px-4 text-center">
    <!-- Header Divider -->
    <div class="flex items-center justify-center gap-3 text-xs sm:text-sm text-slate-400 font-medium mb-8">
      <span class="w-12 h-px bg-slate-200"></span>
      <span>已帮助众多团队更高效地完成问卷数字化</span>
      <span class="w-12 h-px bg-slate-200"></span>
    </div>

    <!-- Stats Grid -->
    <div class="grid grid-cols-1 sm:grid-cols-3 gap-8 sm:gap-4 divide-y sm:divide-y-0 sm:divide-x divide-slate-150">
      <div 
        v-for="item in stats" 
        :key="item.label" 
        class="pt-4 sm:pt-0 sm:px-6 flex flex-col items-center"
      >
        <span class="text-3xl sm:text-4xl lg:text-5xl font-black text-slate-900 tracking-tight">
          {{ item.value }}
        </span>
        <span class="text-xs sm:text-sm text-slate-400 mt-2 font-medium">
          {{ item.label }}
        </span>
      </div>
    </div>
  </section>
</template>
