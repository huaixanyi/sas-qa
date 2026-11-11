<script setup lang="ts">
import { useRouter } from 'vue-router';

const router = useRouter();

const steps = [
  {
    stepNumber: '01',
    title: '拖拽上传 Word 原稿',
    subtitle: '极简无门槛',
    desc: '直接拖拽上传日常使用的调研报告、需求文档或Word题库草稿，支持各类复杂表格与混排格式。',
    tag: '仅支持 .docx',
    badgeBg: 'bg-lime-100 text-slate-900'
  },
  {
    stepNumber: '02',
    title: 'AI 语义全维深度提取',
    subtitle: '毫秒级精准识别',
    desc: '深度学习模型逐段拆解题干、选项编码、必填约束及跳转关联条件，直接生成结构化问卷。',
    tag: 'AI 自动生成',
    badgeBg: 'bg-purple-100 text-purple-700'
  },
  {
    stepNumber: '03',
    title: '预览与导出',
    subtitle: '多端自由流转',
    desc: '直接查看结构化问卷，切换至答卷人模式体验，并一键导出 SUR2、JSON 或 Word。',
    tag: '多格式一键导出',
    badgeBg: 'bg-blue-100 text-blue-700'
  }
];
</script>

<template>
  <section class="max-w-6xl mx-auto my-14 px-4">
    <!-- Header -->
    <div class="text-center max-w-2xl mx-auto mb-10">
      <span class="px-3 py-1 rounded-full text-xs font-bold bg-lime-100 text-slate-800 tracking-wide">
        HOW IT WORKS · 核心操作流程
      </span>
      <h2 class="text-2xl sm:text-3xl font-black text-slate-900 tracking-tight mt-3">
        仅需 3 步，完成问卷数字化全流转
      </h2>
      <p class="text-xs sm:text-sm text-slate-500 mt-2">
        简单直观的操作逻辑，无需经过专业培训，每一位团队成员都能迅速上手
      </p>
    </div>

    <!-- Steps Grid -->
    <div class="grid grid-cols-1 md:grid-cols-3 gap-6 relative">
      <div 
        v-for="(item, idx) in steps" 
        :key="item.stepNumber"
        class="relative bg-white rounded-3xl p-6 sm:p-7 border border-slate-200/80 shadow-2xs hover:shadow-md hover:border-purple-200 transition-all group flex flex-col justify-between"
      >
        <div>
          <!-- Step Header -->
          <div class="flex items-center justify-between mb-4">
            <span class="text-3xl font-black tracking-tight text-slate-200 group-hover:text-purple-600 transition-colors">
              {{ item.stepNumber }}
            </span>
            <span class="text-[11px] font-bold px-2.5 py-1 rounded-full" :class="item.badgeBg">
              {{ item.tag }}
            </span>
          </div>

          <!-- Title -->
          <h3 class="text-base font-bold text-slate-900 group-hover:text-purple-700 transition-colors">
            {{ item.title }}
          </h3>
          <p class="text-xs text-purple-600 font-semibold mt-0.5">
            {{ item.subtitle }}
          </p>

          <!-- Description -->
          <p class="text-xs text-slate-500 mt-3 leading-relaxed">
            {{ item.desc }}
          </p>
        </div>

        <!-- Indicator arrow connector -->
        <div v-if="idx < 2" class="hidden md:block absolute -right-3.5 top-1/2 -translate-y-1/2 z-10">
          <div class="w-7 h-7 rounded-full bg-white border border-slate-200 shadow-xs flex items-center justify-center text-slate-400">
            →
          </div>
        </div>
      </div>
    </div>
  </section>
</template>
