<script setup lang="ts">
import { useAppStore } from '../../stores/useAppStore';

defineProps<{
  isOpen: boolean;
}>();

const emit = defineEmits<{
  (e: 'close'): void;
}>();

const appStore = useAppStore();
</script>

<template>
  <div v-if="isOpen" class="relative">
    <!-- Backdrop for click away -->
    <div class="fixed inset-0 z-40" @click="emit('close')"></div>

    <!-- Dropdown Panel -->
    <div class="absolute right-0 mt-3 w-80 sm:w-96 bg-white rounded-2xl shadow-2xl border border-slate-150 p-4 z-50 animate-in fade-in zoom-in-95 duration-200">
      <div class="flex items-center justify-between pb-3 border-b border-slate-100">
        <div class="flex items-center gap-2">
          <span class="font-bold text-slate-800 text-sm">系统通知</span>
          <span 
            v-if="appStore.unreadNotificationsCount > 0"
            class="px-2 py-0.5 rounded-full text-[11px] font-bold bg-purple-100 text-purple-700"
          >
            {{ appStore.unreadNotificationsCount }} 未读
          </span>
        </div>
        <button 
          class="text-xs text-purple-600 hover:text-purple-800 font-medium"
          @click="appStore.markAllNotificationsRead"
        >
          全部标为已读
        </button>
      </div>

      <div class="divide-y divide-slate-100 max-h-80 overflow-y-auto mt-2">
        <div 
          v-for="item in appStore.notifications" 
          :key="item.id"
          class="py-3 px-2 rounded-xl transition-colors hover:bg-slate-50 flex items-start gap-3"
          :class="{ 'opacity-65': item.read }"
        >
          <span 
            class="w-2 h-2 rounded-full mt-1.5 shrink-0"
            :class="item.read ? 'bg-slate-300' : 'bg-purple-600 ring-2 ring-purple-200'"
          ></span>
          <div class="flex-1 min-w-0">
            <div class="flex items-center justify-between gap-2">
              <h4 class="text-xs font-bold text-slate-800 truncate">{{ item.title }}</h4>
              <span class="text-[11px] text-slate-400 shrink-0">{{ item.time }}</span>
            </div>
            <p class="text-xs text-slate-500 mt-1 line-clamp-2 leading-relaxed">{{ item.content }}</p>
          </div>
        </div>

        <div v-if="appStore.notifications.length === 0" class="py-8 text-center text-xs text-slate-400">
          暂无新通知
        </div>
      </div>
    </div>
  </div>
</template>
