<script setup lang="ts">
import { ref } from 'vue';
import WordDocGraphic from '../common/WordDocGraphic.vue';
import { useAppStore } from '../../stores/useAppStore';

const appStore = useAppStore();
const fileInputRef = ref<HTMLInputElement | null>(null);
const isDragging = ref(false);

const handleDragOver = (e: DragEvent) => {
  e.preventDefault();
  isDragging.value = true;
};

const handleDragLeave = (e: DragEvent) => {
  e.preventDefault();
  isDragging.value = false;
};

const handleDrop = (e: DragEvent) => {
  e.preventDefault();
  isDragging.value = false;
  if (e.dataTransfer?.files && e.dataTransfer.files.length > 0) {
    processFile(e.dataTransfer.files[0]);
  }
};

const triggerFileInput = () => {
  fileInputRef.value?.click();
};

const onFileChange = (e: Event) => {
  const target = e.target as HTMLInputElement;
  if (target.files && target.files.length > 0) {
    processFile(target.files[0]);
    target.value = ''; // Reset input
  }
};

const processFile = (file: File) => {
  const validExtensions = ['.docx'];
  const name = file.name.toLowerCase();
  const isValidType = validExtensions.some((ext) => name.endsWith(ext));

  if (!isValidType) {
    appStore.showToast('请上传 .docx 格式的 Word 文档', 'error');
    return;
  }

  const maxSizeBytes = 50 * 1024 * 1024; // 50MB
  if (file.size > maxSizeBytes) {
    appStore.showToast('文件过大，单个文件不能超过 50MB', 'error');
    return;
  }

  appStore.startParsingProcess(file);
};
</script>

<template>
  <div class="relative w-full max-w-4xl mx-auto">
    <!-- Hidden File Input -->
    <input 
      ref="fileInputRef"
      type="file" 
      accept=".docx,application/vnd.openxmlformats-officedocument.wordprocessingml.document" 
      class="hidden" 
      @change="onFileChange"
    />

    <!-- Main Dropzone Box -->
    <div 
      class="relative rounded-3xl border-2 border-dashed transition-all duration-300 px-6 py-8 sm:py-10 flex flex-col items-center justify-center text-center cursor-pointer select-none overflow-visible"
      :class="[
        isDragging 
          ? 'border-purple-500 bg-purple-100/40 scale-[1.01] shadow-xl' 
          : 'border-purple-200/90 hover:border-purple-400 bg-gradient-to-b from-[#FAF8FF] via-[#F8FAFF] to-[#F5F8FF] hover:shadow-md'
      ]"
      @dragover="handleDragOver"
      @dragleave="handleDragLeave"
      @drop="handleDrop"
      @click="triggerFileInput"
    >
      <!-- Center 3D Word Illustration -->
      <div class="mb-3">
        <WordDocGraphic size="lg" />
      </div>

      <!-- Main Action Text -->
      <h3 class="text-base sm:text-lg font-bold text-slate-800 tracking-tight mb-1">
        点击上传或拖拽 Word 文件到这里
      </h3>

      <!-- Format Note -->
      <p class="text-xs text-slate-400 mb-5">
        仅支持 .docx 格式（单个文件不超过 50MB）
      </p>

      <!-- Neon Lime Pill Button -->
      <button 
        type="button"
        class="btn-lime px-6 py-2 rounded-full text-xs sm:text-sm font-bold flex items-center gap-2 shadow-xs pointer-events-auto"
        @click.stop="triggerFileInput"
      >
        <svg class="w-4 h-4 stroke-[2.5]" viewBox="0 0 24 24" fill="none" stroke="currentColor">
          <path stroke-linecap="round" stroke-linejoin="round" d="M3 16.5v2.25A2.25 2.25 0 005.25 21h13.5A2.25 2.25 0 0021 18.75V16.5m-13.5-9L12 3m0 0l4.5 4.5M12 3v13.5" />
        </svg>
        <span>选择文件</span>
      </button>

      <!-- Right Hand-Drawn Doodle Arrow pointing into box -->
      <div class="hidden md:flex absolute right-4 lg:right-8 top-1/2 -translate-y-1/2 pointer-events-none items-center">
        <div class="relative flex flex-col items-start rotate-[-2deg]">
          <!-- Doodle text -->
          <div class="font-bold text-purple-600 text-xs sm:text-sm tracking-wide font-sans mb-1 text-left leading-tight rotate-[5deg]">
            <span>拖拽文件到这里</span><br/>
            <span>开始解析吧！</span>
          </div>
          <!-- Curved Arrow line -->
          <svg class="w-20 h-14 text-purple-500 stroke-current -mt-1 ml-3" viewBox="0 0 100 65" fill="none" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round">
            <path d="M75 10 C 60 55, 30 50, 10 32" />
            <path d="M18 24 L 10 32 L 20 40" />
          </svg>
        </div>
      </div>
    </div>

  </div>
</template>
