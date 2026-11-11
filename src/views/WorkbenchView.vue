<script setup lang="ts">
import { onMounted } from 'vue';
import WorkbenchNavbar from '../components/workbench/WorkbenchNavbar.vue';
import UploadDropzone from '../components/workbench/UploadDropzone.vue';
import WorkbenchFeatures from '../components/workbench/WorkbenchFeatures.vue';
import HistorySection from '../components/workbench/HistorySection.vue';
import ParsingModal from '../components/workbench/ParsingModal.vue';
import ToastNotification from '../components/common/ToastNotification.vue';
import DoodleDecorations from '../components/common/DoodleDecorations.vue';
import { useAppStore } from '../stores/useAppStore';

const appStore = useAppStore();

onMounted(() => {
  if (appStore.records.length === 0) {
    appStore.loadRecords();
    appStore.loadNotifications();
  }
});
</script>

<template>
  <div class="min-h-screen bg-mesh-workbench relative flex flex-col justify-between overflow-x-hidden pb-16">
    <!-- Ambient glowing backdrop blobs -->
    <div class="pointer-events-none fixed inset-0 overflow-hidden z-0">
      <div class="absolute -top-24 -left-20 w-96 h-96 bg-emerald-100/40 rounded-full blur-3xl"></div>
      <div class="absolute top-10 -right-20 w-[30rem] h-[30rem] bg-purple-200/40 rounded-full blur-3xl"></div>
      <div class="absolute bottom-20 left-1/4 w-[28rem] h-[28rem] bg-amber-50/50 rounded-full blur-3xl"></div>
    </div>

    <!-- Top Navigation Bar -->
    <WorkbenchNavbar />

    <!-- Main Workspace Area -->
    <main class="relative z-10 flex-1 px-4 sm:px-6 max-w-7xl mx-auto w-full pt-8 sm:pt-12">
      <!-- Playful Hand-drawn Doodles (Left & Right) -->
      <DoodleDecorations />

      <!-- Section Title & Intro -->
      <div class="text-center max-w-3xl mx-auto mb-8">
        <h1 class="text-3xl sm:text-4xl md:text-5xl font-black text-slate-900 tracking-tight leading-[1.25]">
          <span>上传 </span>
          <span class="relative inline-block text-purple-600 font-extrabold mx-1">
            <!-- Playful Lime Marks -->
            <span class="absolute -top-3.5 -right-3 flex gap-1 pointer-events-none">
              <span class="w-1.5 h-4 bg-lime-400 rounded-full rotate-25"></span>
              <span class="w-1.5 h-5 bg-lime-400 rounded-full rotate-35"></span>
            </span>
            Word
          </span>
          <span> 文档</span>
        </h1>

        <p class="mt-4 text-xs sm:text-sm text-slate-500 max-w-xl mx-auto leading-relaxed">
          上传 Word 文件，让 SAS-QA 帮快速解析问卷内容，提取题目与选项，生成结构化结果。
        </p>
      </div>

      <!-- Upload Drop Area -->
      <div class="mb-6">
        <UploadDropzone />
      </div>

      <!-- 3 Feature Highlight Badges -->
      <WorkbenchFeatures />

      <!-- History Section -->
      <div class="mt-4">
        <HistorySection :limit="4" :showSubtitle="true" :showViewAll="true" />
      </div>
    </main>

    <!-- Modals & Overlays -->
    <ParsingModal />
    <ToastNotification />
  </div>
</template>
