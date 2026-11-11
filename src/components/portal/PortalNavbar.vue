<script setup lang="ts">
import { useRouter } from 'vue-router';
import BrandLogo from '../common/BrandLogo.vue';

const router = useRouter();

const navItems = [
  { label: '产品', hasDropdown: true },
  { label: '方案', hasDropdown: true },
  { label: '资源', hasDropdown: true },
  { label: '定价', hasDropdown: false }
];
</script>

<template>
  <header class="w-full bg-white/70 backdrop-blur-md sticky top-0 z-30 border-b border-slate-100/60 px-4 sm:px-8 py-3.5">
    <div class="max-w-7xl mx-auto flex items-center justify-between">
      <!-- Left: Logo -->
      <BrandLogo />

      <!-- Center: Navigation Links -->
      <nav class="hidden md:flex items-center gap-7 text-sm font-medium text-slate-700">
        <div 
          v-for="item in navItems" 
          :key="item.label"
          class="flex items-center gap-1 hover:text-purple-600 transition-colors cursor-pointer"
        >
          <span>{{ item.label }}</span>
          <svg 
            v-if="item.hasDropdown" 
            class="w-3.5 h-3.5 text-slate-400" 
            viewBox="0 0 24 24" 
            fill="none" 
            stroke="currentColor" 
            stroke-width="2.5"
          >
            <path stroke-linecap="round" stroke-linejoin="round" d="m19 9-7 7-7-7" />
          </svg>
        </div>
      </nav>

      <!-- Right: Action Button -->
      <div class="flex items-center gap-3">
        <button 
          class="btn-dark px-5 py-2 rounded-full text-xs sm:text-sm font-bold flex items-center gap-1.5 shadow-sm"
          @click="router.push('/workbench')"
        >
          <span>立即使用</span>
          <svg class="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5">
            <path stroke-linecap="round" stroke-linejoin="round" d="M13.5 4.5L21 12m0 0l-7.5 7.5M21 12H3" />
          </svg>
        </button>
      </div>
    </div>
  </header>
</template>
