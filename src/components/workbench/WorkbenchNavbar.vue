<script setup lang="ts">
import { ref } from 'vue';
import { useRouter } from 'vue-router';
import BrandLogo from '../common/BrandLogo.vue';
import UserAvatarMenu from '../common/UserAvatarMenu.vue';
import NotificationPopover from '../common/NotificationPopover.vue';
import { useAppStore } from '../../stores/useAppStore';
const props = withDefaults(
  defineProps<{
    subTitle?: string;
  }>(),
  {
    subTitle: '工作台'
  }
);

const router = useRouter();
const appStore = useAppStore();
const isNotifOpen = ref(false);
const isSpaceDropdownOpen = ref(false);

const toggleNotifications = () => {
  isNotifOpen.value = !isNotifOpen.value;
};

const goToHistory = () => {
  const el = document.getElementById('history-section');
  if (el) {
    el.scrollIntoView({ behavior: 'smooth' });
  } else {
    router.push('/history');
  }
};
</script>

<template>
  <header class="w-full bg-white/80 backdrop-blur-md sticky top-0 z-40 border-b border-slate-100 px-4 sm:px-8 py-3.5">
    <div class="max-w-7xl mx-auto flex items-center justify-between">
      <!-- Left: Logo + Breadcrumb -->
      <div class="relative">
        <BrandLogo 
          :subTitle="subTitle" 
          :showDropdown="true"
          @dropdownClick="isSpaceDropdownOpen = !isSpaceDropdownOpen"
        />

        <!-- Overlay Backdrop -->
        <div v-if="isSpaceDropdownOpen" class="fixed inset-0 z-40" @click="isSpaceDropdownOpen = false"></div>

        <!-- Space Dropdown -->
        <div 
          v-if="isSpaceDropdownOpen" 
          class="absolute left-0 mt-2 w-48 bg-white rounded-2xl shadow-xl border border-slate-150 p-2 z-50 animate-in fade-in zoom-in-95"
        >
          <div class="text-[11px] font-semibold text-slate-400 px-3 py-1">空间切换</div>
          <button 
            class="w-full text-left px-3 py-2 text-xs font-semibold rounded-xl bg-purple-50 text-purple-700 flex items-center justify-between cursor-pointer hover:bg-purple-100/70 transition-colors"
            @click="router.push('/workbench'); isSpaceDropdownOpen = false"
          >
            <span>个人工作台</span>
            <span class="w-1.5 h-1.5 rounded-full bg-purple-600"></span>
          </button>
          <button 
            class="w-full text-left px-3 py-2 text-xs font-medium text-slate-600 rounded-xl hover:bg-slate-50 transition-colors cursor-pointer"
            @click="router.push('/'); isSpaceDropdownOpen = false"
          >
            返回门户首页
          </button>
        </div>
      </div>

      <!-- Right: History Link + Notification + Avatar -->
      <div class="flex items-center gap-3">
        <!-- History Records Button -->
        <button 
          class="flex items-center gap-1.5 px-3.5 py-1.5 rounded-full text-xs font-semibold text-slate-700 hover:text-slate-900 bg-slate-50 hover:bg-slate-100 border border-slate-200/80 transition-colors shadow-2xs"
          @click="goToHistory"
        >
          <svg class="w-4 h-4 text-slate-500" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <path stroke-linecap="round" stroke-linejoin="round" d="M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z" />
          </svg>
          <span>历史记录</span>
        </button>

        <!-- Notification Bell -->
        <div class="relative">
          <button 
            class="relative w-9 h-9 rounded-full flex items-center justify-center hover:bg-slate-100 text-slate-600 transition-colors focus:outline-hidden"
            @click="toggleNotifications"
          >
            <svg class="w-5 h-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <path stroke-linecap="round" stroke-linejoin="round" d="M15 17h5l-1.405-1.405A2.032 2.032 0 0118 14.158V11a6.002 6.002 0 00-4-5.659V5a2 2 0 10-4 0v.341C7.67 6.165 6 8.388 6 11v3.159c0 .538-.214 1.055-.595 1.436L4 17h5m6 0v1a3 3 0 11-6 0v-1m6 0H9" />
            </svg>
            <!-- Badge -->
            <span 
              v-if="appStore.unreadNotificationsCount > 0"
              class="absolute top-1 right-1 w-4 h-4 rounded-full bg-rose-500 text-white text-[10px] font-bold flex items-center justify-center ring-2 ring-white"
            >
              {{ appStore.unreadNotificationsCount }}
            </span>
          </button>

          <!-- Notification Popover -->
          <NotificationPopover :isOpen="isNotifOpen" @close="isNotifOpen = false" />
        </div>

        <!-- User Avatar Dropdown -->
        <UserAvatarMenu />
      </div>
    </div>
  </header>
</template>
