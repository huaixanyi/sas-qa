<script setup lang="ts">
import BrandLogo from '../common/BrandLogo.vue';
</script>

<template>
  <footer class="w-full border-t border-slate-150 bg-white/70 backdrop-blur-xs mt-20 py-12 px-4 sm:px-8">
    <div class="max-w-6xl mx-auto flex flex-col md:flex-row items-center justify-between gap-6">
      <div class="flex flex-col items-center md:items-start gap-2">
        <BrandLogo :clickable="false" />
        <p class="text-xs text-slate-400 mt-1">
          基于大模型 AI 深度语义理解的 Word 问卷结构化解析引擎
        </p>
      </div>

      <div class="flex flex-wrap items-center justify-center gap-6 text-xs text-slate-500 font-medium">
        <a href="javascript:void(0)" class="hover:text-purple-600 transition-colors">使用指南</a>
        <a href="javascript:void(0)" class="hover:text-purple-600 transition-colors">API 接口</a>
        <a href="javascript:void(0)" class="hover:text-purple-600 transition-colors">隐私政策</a>
        <a href="javascript:void(0)" class="hover:text-purple-600 transition-colors">服务条款</a>
        <a href="javascript:void(0)" class="hover:text-purple-600 transition-colors">技术支持</a>
      </div>

      <div class="text-xs text-slate-400 text-center md:text-right">
        <p>© 2024 - 2026 SAS-QA. All rights reserved.</p>
      </div>
    </div>
  </footer>
</template>
