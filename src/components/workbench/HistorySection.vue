<script setup lang="ts">
import { computed } from 'vue';
import { useRouter } from 'vue-router';
import HistoryCard from './HistoryCard.vue';
import { useAppStore } from '../../stores/useAppStore';

const props = withDefaults(
  defineProps<{
    limit?: number;
    showSubtitle?: boolean;
    showViewAll?: boolean;
  }>(),
  {
    limit: 4,
    showSubtitle: true,
    showViewAll: true
  }
);

const appStore = useAppStore();
const router = useRouter();

const displayedRecords = computed(() => {
  if (props.limit && props.limit > 0) {
    return appStore.records.slice(0, props.limit);
  }
  return appStore.records;
});
</script>

<template>
  <section id="history-section" class="w-full max-w-6xl mx-auto my-6 px-4">
    <!-- Header -->
    <div class="flex items-center justify-between mb-4">
      <div>
        <div class="flex items-center gap-2">
          <!-- Lime vertical accent bar -->
          <span class="w-1.5 h-4.5 bg-lime-400 rounded-full"></span>
          <h3 class="text-base sm:text-lg font-black text-slate-900 tracking-tight">
            历史解析记录
          </h3>
        </div>
        <p v-if="showSubtitle" class="text-xs text-slate-400 mt-1 pl-3.5">
          查看和管理你之前上传的 Word 文档及解析结果。
        </p>
      </div>

      <!-- View All Link -->
      <button 
        v-if="showViewAll"
        class="text-xs sm:text-sm font-semibold text-purple-600 hover:text-purple-800 flex items-center gap-1 group transition-colors"
        @click="router.push('/history')"
      >
        <span>查看全部</span>
        <svg class="w-3.5 h-3.5 group-hover:translate-x-0.5 transition-transform" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5">
          <path stroke-linecap="round" stroke-linejoin="round" d="M13.5 4.5L21 12m0 0l-7.5 7.5M21 12H3" />
        </svg>
      </button>
    </div>

    <!-- Cards Grid -->
    <div 
      v-if="displayedRecords.length > 0"
      class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4"
    >
      <HistoryCard 
        v-for="record in displayedRecords" 
        :key="record.id" 
        :record="record" 
      />
    </div>

    <!-- Empty State -->
    <div 
      v-else 
      class="bg-white rounded-2xl border border-dashed border-slate-200 p-8 text-center text-slate-400 text-xs"
    >
      暂无历史记录，点击上方选择文件即可开始智能解析
    </div>
  </section>
</template>
