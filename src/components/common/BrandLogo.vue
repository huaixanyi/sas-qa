<script setup lang="ts">
import { useRouter } from 'vue-router';

const props = withDefaults(
  defineProps<{
    subTitle?: string;
    showDropdown?: boolean;
    clickable?: boolean;
  }>(),
  {
    subTitle: '',
    showDropdown: false,
    clickable: true
  }
);

const emit = defineEmits<{
  (e: 'dropdownClick'): void;
}>();

const router = useRouter();

const handleLogoClick = () => {
  if (props.clickable) {
    router.push('/');
  }
};
</script>

<template>
  <div class="inline-flex items-center gap-2 select-none">
    <!-- Brand Icon -->
    <div 
      class="w-9 h-9 rounded-xl bg-gradient-to-tr from-[#34D399] via-[#3B82F6] to-[#8B5CF6] p-[2px] shadow-sm flex items-center justify-center cursor-pointer transition-transform hover:scale-105 active:scale-95"
      @click="handleLogoClick"
    >
      <div class="w-full h-full rounded-[10px] bg-white/20 backdrop-blur-xs flex items-center justify-center">
        <!-- 4-point star -->
        <svg class="w-5 h-5 text-white fill-current" viewBox="0 0 24 24">
          <path d="M12 2L14.2 9.8L22 12L14.2 14.2L12 22L9.8 14.2L2 12L9.8 9.8L12 2Z" />
        </svg>
      </div>
    </div>

    <!-- Title and Breadcrumb -->
    <div class="flex items-center gap-1.5">
      <span 
        class="font-black text-xl tracking-tight text-slate-900 cursor-pointer"
        @click="handleLogoClick"
      >
        SAS-QA
      </span>

      <template v-if="subTitle">
        <span class="text-slate-300 mx-0.5 text-lg font-light">/</span>
        <button 
          v-if="showDropdown"
          class="flex items-center gap-1 text-slate-700 hover:text-slate-950 font-semibold text-sm px-2 py-1 rounded-lg hover:bg-slate-100 transition-colors"
          @click="emit('dropdownClick')"
        >
          <span>{{ subTitle }}</span>
          <svg class="w-3.5 h-3.5 text-slate-500" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5">
            <path stroke-linecap="round" stroke-linejoin="round" d="m19 9-7 7-7-7" />
          </svg>
        </button>
        <span v-else class="text-slate-600 font-medium text-sm">{{ subTitle }}</span>
      </template>
    </div>
  </div>
</template>
