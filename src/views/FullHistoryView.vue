<script setup lang="ts">
import { ref, computed, onMounted, onUnmounted, watch } from 'vue';
import { useRouter } from 'vue-router';
import WorkbenchNavbar from '../components/workbench/WorkbenchNavbar.vue';
import HistoryCard from '../components/workbench/HistoryCard.vue';
import ParsingModal from '../components/workbench/ParsingModal.vue';
import ToastNotification from '../components/common/ToastNotification.vue';
import { useAppStore, type HistoryQuery } from '../stores/useAppStore';

const router = useRouter();
const appStore = useAppStore();

const searchQuery = ref('');
const statusFilter = ref<'all' | 'completed' | 'parsing' | 'failed'>('all');
const pageSize = 20;
let searchTimer: ReturnType<typeof setTimeout> | null = null;

const currentPage = computed(() => Math.floor(appStore.historyQuery.offset / pageSize) + 1);
const pageCount = computed(() => Math.max(1, Math.ceil(appStore.historyTotal / pageSize)));
const displayedRecords = computed(() => appStore.records);

const queryFor = (offset = 0): HistoryQuery => ({
  status: statusFilter.value === 'all' ? undefined : statusFilter.value,
  keyword: searchQuery.value.trim() || undefined,
  limit: pageSize,
  offset,
});

const loadPage = async (offset = 0) => {
  await appStore.loadRecords(false, queryFor(offset));
};

onMounted(async () => {
  await loadPage();
  appStore.loadNotifications();
});

watch(statusFilter, () => { void loadPage(); });
watch(searchQuery, () => {
  if (searchTimer) clearTimeout(searchTimer);
  searchTimer = setTimeout(() => { void loadPage(); }, 300);
});
onUnmounted(() => {
  if (searchTimer) clearTimeout(searchTimer);
});
</script>

<template>
  <div class="min-h-screen bg-[#FAFBFD] flex flex-col justify-between">
    <!-- Navbar -->
    <WorkbenchNavbar />

    <!-- Main Container -->
    <main class="flex-1 max-w-6xl w-full mx-auto px-4 sm:px-6 py-8">
      <!-- Breadcrumb and title -->
      <div class="flex items-center justify-between gap-4 mb-6">
        <div>
          <button 
            class="text-xs text-purple-600 hover:text-purple-800 font-semibold flex items-center gap-1 mb-2"
            @click="router.push('/workbench')"
          >
            <svg class="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5">
              <path stroke-linecap="round" stroke-linejoin="round" d="M10.5 19.5L3 12m0 0l7.5-7.5M3 12h18" />
            </svg>
            <span>返回工作台</span>
          </button>
          <h1 class="text-2xl font-black text-slate-900 tracking-tight flex items-center gap-2">
            <span class="w-2 h-5 bg-lime-400 rounded-full"></span>
            <span>全部历史解析记录</span>
          </h1>
        </div>

        <button 
          class="btn-lime px-4 py-2 rounded-xl text-xs font-bold flex items-center gap-1.5 shadow-2xs cursor-pointer"
          @click="router.push('/workbench')"
        >
          <svg class="w-3.5 h-3.5 stroke-[2.5]" viewBox="0 0 24 24" fill="none" stroke="currentColor">
            <path stroke-linecap="round" stroke-linejoin="round" d="M12 4.5v15m7.5-7.5h-15" />
          </svg>
          <span>上传新文档</span>
        </button>
      </div>

      <!-- Filters & Search Bar -->
      <div class="bg-white rounded-2xl p-4 border border-slate-200/80 shadow-2xs mb-6 flex flex-wrap items-center justify-between gap-4">
        <!-- Status Tabs -->
        <div class="flex items-center gap-1.5 text-xs font-semibold">
          <button 
            class="px-3.5 py-1.5 rounded-xl transition-all"
            :class="statusFilter === 'all' ? 'bg-purple-50 text-purple-700 border border-purple-200' : 'text-slate-600 hover:bg-slate-50'"
            @click="statusFilter = 'all'"
          >
            全部
          </button>
          <button 
            class="px-3.5 py-1.5 rounded-xl transition-all"
            :class="statusFilter === 'completed' ? 'bg-emerald-50 text-emerald-700 border border-emerald-200' : 'text-slate-600 hover:bg-slate-50'"
            @click="statusFilter = 'completed'"
          >
            解析完成
          </button>
          <button 
            class="px-3.5 py-1.5 rounded-xl transition-all"
            :class="statusFilter === 'parsing' ? 'bg-blue-50 text-blue-700 border border-blue-200' : 'text-slate-600 hover:bg-slate-50'"
            @click="statusFilter = 'parsing'"
          >
            解析中
          </button>
          <button
            class="px-3.5 py-1.5 rounded-xl transition-all"
            :class="statusFilter === 'failed' ? 'bg-rose-50 text-rose-700 border border-rose-200' : 'text-slate-600 hover:bg-slate-50'"
            @click="statusFilter = 'failed'"
          >
            解析失败
          </button>
        </div>

        <!-- Search Input -->
        <div class="relative w-full sm:w-64">
          <svg class="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <path stroke-linecap="round" stroke-linejoin="round" d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" />
          </svg>
          <input 
            v-model="searchQuery"
            type="text" 
            placeholder="搜索文档名称..." 
            class="w-full pl-9 pr-4 py-2 text-xs rounded-xl border border-slate-200 focus:outline-hidden focus:border-purple-400 focus:ring-1 focus:ring-purple-200"
          />
        </div>
      </div>

      <!-- Results Grid -->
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

      <div v-if="displayedRecords.length > 0" class="mt-8 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-200 bg-white px-4 py-3">
        <p class="text-xs text-slate-500">共 {{ appStore.historyTotal }} 条记录，第 {{ currentPage }} / {{ pageCount }} 页</p>
        <div class="flex items-center gap-2">
          <button
            class="rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-semibold text-slate-700 disabled:cursor-not-allowed disabled:opacity-40"
            :disabled="currentPage <= 1 || appStore.loading"
            @click="loadPage(Math.max(0, appStore.historyQuery.offset - pageSize))"
          >上一页</button>
          <button
            class="rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-semibold text-slate-700 disabled:cursor-not-allowed disabled:opacity-40"
            :disabled="currentPage >= pageCount || appStore.loading"
            @click="loadPage(appStore.historyQuery.offset + pageSize)"
          >下一页</button>
        </div>
      </div>

      <!-- Empty State -->
      <div 
        v-else 
        class="bg-white rounded-3xl border border-dashed border-slate-200 p-12 text-center"
      >
        <div class="w-12 h-12 mx-auto rounded-full bg-slate-100 flex items-center justify-center text-slate-400 mb-3">
          🔍
        </div>
        <p class="text-sm font-semibold text-slate-700">未找到符合条件的记录</p>
        <p class="text-xs text-slate-400 mt-1">可以尝试更换搜索关键词或筛选条件</p>
      </div>
    </main>

    <!-- Modals -->
    <ParsingModal />
    <ToastNotification />
  </div>
</template>
