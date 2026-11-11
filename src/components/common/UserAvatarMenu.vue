<script setup lang="ts">
import { computed, ref } from 'vue';
import { useRouter } from 'vue-router';
import { useAuthStore } from '../../stores/useAuthStore';

const isOpen = ref(false);
const router = useRouter();
const auth = useAuthStore();
const initials = computed(() => auth.user?.username.slice(0, 1).toUpperCase() || 'U');

const close = () => { isOpen.value = false; };
const navigate = async (path: string) => { close(); await router.push(path); };
const logout = async () => { close(); await auth.logout(); await router.replace('/login'); };
</script>

<template>
  <div class="relative">
    <button class="flex min-h-11 items-center gap-1.5 rounded-full p-1 transition-colors hover:bg-slate-100 focus:outline-none focus:ring-2 focus:ring-blue-600"
      aria-label="打开用户菜单" :aria-expanded="isOpen" @click="isOpen = !isOpen">
      <div class="grid h-8 w-8 place-items-center rounded-full bg-blue-600 text-sm font-bold text-white">{{ initials }}</div>
      <svg class="h-3.5 w-3.5 text-slate-500 transition-transform duration-200" :class="{ 'rotate-180': isOpen }" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" aria-hidden="true"><path stroke-linecap="round" stroke-linejoin="round" d="m19 9-7 7-7-7" /></svg>
    </button>
    <div v-if="isOpen" class="fixed inset-0 z-40" @click="close"></div>
    <div v-if="isOpen" class="absolute right-0 z-50 mt-2 w-56 rounded-xl border border-slate-200 bg-white p-2 shadow-lg">
      <div class="border-b border-slate-100 px-3 py-2"><p class="text-xs text-slate-500">当前登录用户</p><p class="truncate text-sm font-semibold text-slate-900">{{ auth.user?.username }}</p></div>
      <div class="py-1 text-sm text-slate-700"><button class="w-full rounded-lg px-3 py-2 text-left hover:bg-slate-50" @click="navigate('/workbench')">工作台</button><button class="w-full rounded-lg px-3 py-2 text-left hover:bg-slate-50" @click="navigate('/history')">历史记录</button></div>
      <div class="border-t border-slate-100 pt-1"><button class="w-full rounded-lg px-3 py-2 text-left text-sm font-medium text-red-700 hover:bg-red-50" @click="logout">退出登录</button></div>
    </div>
  </div>
</template>
