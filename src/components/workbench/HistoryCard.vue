<script setup lang="ts">
import { computed, onUnmounted, ref, watch } from 'vue';
import { HistoryRecord } from '../../types';
import StatusBadge from '../common/StatusBadge.vue';
import { useAppStore } from '../../stores/useAppStore';
import { historyParseDurationText } from '../../utils/parseTiming';

const props = defineProps<{
  record: HistoryRecord;
}>();

const appStore = useAppStore();
const isMenuOpen = ref(false);
const isRenaming = ref(false);
const newFileName = ref(props.record.fileName);
const currentTime = ref(Date.now());
let elapsedTimer: ReturnType<typeof setInterval> | null = null;
const updateElapsedTimer = () => {
  if (elapsedTimer) clearInterval(elapsedTimer);
  elapsedTimer = props.record.status === 'parsing'
    ? setInterval(() => { currentTime.value = Date.now(); }, 1000)
    : null;
};
watch(() => props.record.status, updateElapsedTimer, { immediate: true });
onUnmounted(() => { if (elapsedTimer) clearInterval(elapsedTimer); });
const durationText = computed(() => historyParseDurationText(props.record, currentTime.value));

const handlePreview = () => {
  appStore.openPreview(props.record);
};

const handleRename = async () => {
  if (newFileName.value.trim() && newFileName.value !== props.record.fileName) {
    await appStore.renameRecord(props.record.id, newFileName.value.trim());
  }
  isRenaming.value = false;
  isMenuOpen.value = false;
};

const handleDelete = async () => {
  if (confirm(`确定要删除记录《${props.record.fileName}》吗？`)) {
    await appStore.deleteRecord(props.record.id);
  }
  isMenuOpen.value = false;
};

const handleReparse = () => {
  isMenuOpen.value = false;
  appStore.reparseRecord(props.record.id);
};
</script>

<template>
  <div class="bg-white rounded-2xl p-4 sm:p-5 border border-slate-200/70 shadow-xs hover:shadow-md transition-all duration-200 flex flex-col justify-between group">
    <!-- Top Row: Icon + Title/Date + More Menu -->
    <div>
      <div class="flex items-start justify-between gap-2.5">
        <div class="flex items-center gap-3 min-w-0">
          <!-- Word Blue Icon -->
          <div class="w-10 h-10 rounded-xl bg-[#2B579A] text-white flex items-center justify-center font-black text-sm shrink-0 shadow-xs">
            W
          </div>

          <!-- Title & Date -->
          <div class="min-w-0 flex-1">
            <!-- Edit Mode -->
            <div v-if="isRenaming" class="flex items-center gap-1.5" @click.stop>
              <input 
                v-model="newFileName"
                class="text-xs px-2 py-1 border border-purple-300 rounded-md focus:outline-hidden focus:ring-1 focus:ring-purple-500 w-full"
                @keyup.enter="handleRename"
                @blur="handleRename"
              />
            </div>
            <!-- Normal Mode -->
            <h4 
              v-else 
              class="text-xs sm:text-sm font-bold leading-5 text-slate-800 whitespace-normal break-all group-hover:text-purple-700 transition-colors"
              :title="record.fileName"
            >
              {{ record.fileName }}
            </h4>

            <p class="text-[11px] text-slate-400 mt-0.5">
              上传时间: {{ record.uploadTime }}
            </p>
          </div>
        </div>

        <!-- More Menu Button -->
        <div class="relative">
          <button 
            class="w-7 h-7 rounded-lg flex items-center justify-center text-slate-400 hover:text-slate-700 hover:bg-slate-100 transition-colors"
            @click.stop="isMenuOpen = !isMenuOpen"
          >
            <svg class="w-4 h-4" viewBox="0 0 24 24" fill="currentColor">
              <circle cx="5" cy="12" r="2" />
              <circle cx="12" cy="12" r="2" />
              <circle cx="19" cy="12" r="2" />
            </svg>
          </button>

          <!-- Dropdown -->
          <div 
            v-if="isMenuOpen" 
            class="absolute right-0 mt-1 w-32 bg-white rounded-xl shadow-lg border border-slate-150 py-1.5 z-30 animate-in fade-in zoom-in-95 text-xs"
          >
            <button 
              class="w-full text-left px-3 py-1.5 hover:bg-slate-50 text-slate-700 flex items-center gap-2"
              @click="isRenaming = true; isMenuOpen = false"
            >
              <span>重命名</span>
            </button>
            <button 
              class="w-full text-left px-3 py-1.5 hover:bg-slate-50 text-slate-700 flex items-center gap-2"
              @click="handleReparse"
            >
              <span>重新解析</span>
            </button>
            <div class="h-px bg-slate-100 my-1"></div>
            <button 
              class="w-full text-left px-3 py-1.5 hover:bg-rose-50 text-rose-600 flex items-center gap-2"
              @click="handleDelete"
            >
              <span>删除记录</span>
            </button>
          </div>

          <div v-if="isMenuOpen" class="fixed inset-0 z-20" @click="isMenuOpen = false"></div>
        </div>
      </div>

      <!-- Status Tag -->
      <div class="mt-3.5 flex items-center justify-between gap-2">
        <StatusBadge :status="record.status" :text="record.statusText" />
        <button 
          v-if="record.status === 'failed'"
          class="text-[11px] text-purple-600 hover:text-purple-800 font-bold flex items-center gap-1 cursor-pointer transition-colors"
          @click.stop="handleReparse"
          title="重新触发 AI 语义解析"
        >
          <span>重试解析</span>
          <span>↻</span>
        </button>
      </div>
      <div v-if="record.status === 'failed' && (record.errorMessage || record.statusText)" class="mt-2 p-2 rounded-xl bg-rose-50/70 border border-rose-100 text-[11px] text-rose-700 line-clamp-2 leading-tight" :title="record.errorMessage || record.statusText">
        {{ record.errorMessage || record.statusText }}
      </div>
      <div v-if="record.status === 'parsing'" class="mt-2 space-y-1.5">
        <div class="flex justify-between text-[11px] text-slate-500"><span>{{ durationText }}</span><span>{{ record.progress ?? 0 }}%</span></div>
        <div class="h-1.5 overflow-hidden rounded-full bg-purple-100"><div class="h-full rounded-full bg-purple-500 transition-all duration-500" :style="{ width: `${record.progress ?? 0}%` }"></div></div>
      </div>
      <p v-else-if="durationText && record.status !== 'failed'" class="mt-2 text-[11px] text-slate-500">{{ durationText }}</p>
    </div>

    <!-- Bottom Preview Button -->
    <div class="mt-5 pt-3 border-t border-slate-100/80">
      <button 
        type="button"
        class="w-full py-2 px-3 rounded-xl text-xs font-semibold flex items-center justify-center gap-1.5 transition-all cursor-pointer"
        :class="record.status === 'parsing' 
          ? 'bg-purple-50 text-purple-700 hover:bg-purple-100 border border-purple-200' 
          : record.status === 'failed'
          ? 'bg-rose-50 hover:bg-rose-100/80 text-rose-700 border border-rose-200/60'
          : 'bg-[#F4F6F9] hover:bg-[#E8EDF5] text-slate-700 hover:text-slate-900'"
        @click="handlePreview"
      >
        <span v-if="record.status === 'parsing'" class="relative flex h-2 w-2">
          <span class="animate-ping absolute inline-flex h-full w-full rounded-full bg-purple-400 opacity-75"></span>
          <span class="relative inline-flex rounded-full h-2 w-2 bg-purple-600"></span>
        </span>
        <svg v-else-if="record.status === 'failed'" class="w-3.5 h-3.5 text-rose-600" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
          <path stroke-linecap="round" stroke-linejoin="round" d="M12 9v3.75m9-.75a9 9 0 11-18 0 9 9 0 0118 0zm-9 3.75h.008v.008H12v-.008z" />
        </svg>
        <svg v-else class="w-3.5 h-3.5 text-slate-500" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
          <path stroke-linecap="round" stroke-linejoin="round" d="M15 12a3 3 0 11-6 0 3 3 0 016 0z" />
          <path stroke-linecap="round" stroke-linejoin="round" d="M2.458 12C3.732 7.943 7.523 5 12 5c4.478 0 8.268 2.943 9.542 7-1.274 4.057-5.064 7-9.542 7-4.477 0-8.268-2.943-9.542-7z" />
        </svg>
        <span>{{ record.status === 'parsing' ? '实时查看解析进度' : record.status === 'failed' ? '查看文档与异常原因' : '预览' }}</span>
      </button>
    </div>

  </div>
</template>
