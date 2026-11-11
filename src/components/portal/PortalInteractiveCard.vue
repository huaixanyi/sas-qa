<script setup lang="ts">
import BrandLogo from '../common/BrandLogo.vue';
import UserAvatarMenu from '../common/UserAvatarMenu.vue';
import UploadDropzone from '../workbench/UploadDropzone.vue';
import HistorySection from '../workbench/HistorySection.vue';
import NotificationPopover from '../common/NotificationPopover.vue';
import { ref } from 'vue';
import { useAppStore } from '../../stores/useAppStore';

const appStore = useAppStore();
const isNotifOpen = ref(false);
</script>

<template>
  <div class="max-w-6xl mx-auto my-6 px-4">
    <!-- Embedded Workbench Container -->
    <div class="bg-white rounded-3xl shadow-xl shadow-slate-200/50 border border-slate-150/90 overflow-hidden p-6 sm:p-8">
      <!-- Mini Header inside container -->
      <div class="flex items-center justify-between pb-6 border-b border-slate-100">
        <BrandLogo :clickable="false" />
        <div class="flex items-center gap-3">
          <!-- Notification -->
          <div class="relative">
            <button 
              class="w-8 h-8 rounded-full flex items-center justify-center hover:bg-slate-100 text-slate-500 transition-colors"
              @click="isNotifOpen = !isNotifOpen"
            >
              <svg class="w-4.5 h-4.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <path stroke-linecap="round" stroke-linejoin="round" d="M15 17h5l-1.405-1.405A2.032 2.032 0 0118 14.158V11a6.002 6.002 0 00-4-5.659V5a2 2 0 10-4 0v.341C7.67 6.165 6 8.388 6 11v3.159c0 .538-.214 1.055-.595 1.436L4 17h5m6 0v1a3 3 0 11-6 0v-1m6 0H9" />
              </svg>
            </button>
            <NotificationPopover :isOpen="isNotifOpen" @close="isNotifOpen = false" />
          </div>

          <!-- Avatar -->
          <UserAvatarMenu />
        </div>
      </div>

      <!-- Content Area -->
      <div class="pt-6">
        <!-- Title & description -->
        <div class="text-center mb-6">
          <h2 class="text-xl sm:text-2xl font-black text-slate-900 tracking-tight">
            上传 Word 文档
          </h2>
          <p class="text-xs sm:text-sm text-slate-400 mt-1">
            上传 Word 文件，让 SAS-QA 帮快速解析问卷内容，提取题目与选项，生成结构化结果。
          </p>
        </div>

        <!-- Dropzone -->
        <UploadDropzone />

        <!-- History Records inside card -->
        <div class="mt-8 pt-4 border-t border-slate-100">
          <HistorySection :limit="4" :showSubtitle="false" />
        </div>
      </div>
    </div>
  </div>
</template>
