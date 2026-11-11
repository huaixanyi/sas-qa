<script setup lang="ts">
// 4 features section in Portal page
const features = [
  {
    title: '支持 Word 文档',
    desc: '仅 .docx 格式，轻松上传',
    iconBg: 'bg-lime-100',
    iconColor: 'text-slate-900',
    type: 'doc'
  },
  {
    title: '安全可靠',
    desc: '文件加密存储，保护你的数据安全',
    iconBg: 'bg-purple-100',
    iconColor: 'text-purple-600',
    type: 'shield'
  },
  {
    title: 'AI 智能解析',
    desc: '自动提取题目、选项和逻辑关系',
    iconBg: 'bg-lime-100',
    iconColor: 'text-slate-900',
    type: 'ai'
  },
  {
    title: '结构化结果',
    desc: '生成可编辑的问卷结构，支持导出',
    iconBg: 'bg-purple-100',
    iconColor: 'text-purple-600',
    type: 'nodes'
  }
];
</script>

<template>
  <section class="max-w-6xl mx-auto my-12 px-4">
    <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-6">
      <div 
        v-for="item in features" 
        :key="item.title"
        class="flex items-center gap-3.5 p-3.5 rounded-2xl bg-white/60 backdrop-blur-xs border border-slate-100 shadow-2xs hover:shadow-sm transition-all"
      >
        <!-- Circle Icon -->
        <div 
          class="w-12 h-12 rounded-full flex items-center justify-center shrink-0"
          :class="[item.iconBg, item.iconColor]"
        >
          <!-- Doc -->
          <svg v-if="item.type === 'doc'" class="w-6 h-6" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <path stroke-linecap="round" stroke-linejoin="round" d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
          </svg>
          <!-- Shield -->
          <svg v-else-if="item.type === 'shield'" class="w-6 h-6" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <path stroke-linecap="round" stroke-linejoin="round" d="M9 12l2 2 4-4m5.618-4.016A11.955 11.955 0 0112 2.944a11.955 11.955 0 01-8.618 3.04A12.02 12.02 0 003 9c0 5.591 3.824 10.29 9 11.622 5.176-1.332 9-6.03 9-11.622 0-1.042-.133-2.052-.382-3.016z" />
          </svg>
          <!-- AI -->
          <svg v-else-if="item.type === 'ai'" class="w-6 h-6" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <path stroke-linecap="round" stroke-linejoin="round" d="M13 10V3L4 14h7v7l9-11h-7z" />
          </svg>
          <!-- Nodes -->
          <svg v-else class="w-6 h-6" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <circle cx="18" cy="5" r="3" />
            <circle cx="6" cy="12" r="3" />
            <circle cx="18" cy="19" r="3" />
            <line x1="8.59" y1="13.51" x2="15.42" y2="17.49" />
            <line x1="15.41" y1="6.51" x2="8.59" y2="10.49" />
          </svg>
        </div>

        <!-- Texts -->
        <div>
          <h4 class="font-bold text-slate-900 text-sm">{{ item.title }}</h4>
          <p class="text-xs text-slate-400 mt-0.5 leading-snug">{{ item.desc }}</p>
        </div>
      </div>
    </div>
  </section>
</template>
