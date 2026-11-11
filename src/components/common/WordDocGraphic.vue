<script setup lang="ts">
withDefaults(
  defineProps<{
    size?: 'sm' | 'md' | 'lg';
  }>(),
  {
    size: 'md'
  }
);
</script>

<template>
  <div class="relative inline-flex items-center justify-center select-none">
    <!-- Outer Glow -->
    <div class="absolute inset-0 bg-blue-400/20 blur-xl rounded-full scale-125"></div>

    <!-- Paper Graphic Container -->
    <div 
      :class="[
        'relative flex items-center justify-center transition-transform hover:scale-105 duration-300',
        size === 'sm' ? 'w-16 h-16' : size === 'lg' ? 'w-32 h-32' : 'w-24 h-24'
      ]"
    >
      <!-- Background Folded Papers -->
      <div 
        class="absolute w-[80%] h-[90%] bg-gradient-to-br from-purple-100 to-indigo-100 rounded-2xl shadow-sm rotate-[-8deg] border border-white/60"
      ></div>
      <div 
        class="absolute w-[84%] h-[92%] bg-gradient-to-br from-white to-blue-50/80 rounded-2xl shadow-md rotate-[4deg] border border-white/80"
      ></div>

      <!-- Main Front Document -->
      <div 
        class="relative w-[88%] h-[96%] bg-white rounded-2xl shadow-lg border border-slate-100 flex flex-col justify-between p-2.5 overflow-hidden"
      >
        <!-- Blue Word Badge + Lines -->
        <div class="flex items-start gap-2">
          <div class="w-8 h-8 rounded-lg bg-[#2B579A] flex items-center justify-center shadow-md shrink-0">
            <span class="text-white font-black text-sm tracking-tight font-sans">W</span>
          </div>
          <!-- Text placeholder lines -->
          <div class="flex-1 pt-1 space-y-1.5">
            <div class="w-full h-1.5 bg-slate-200 rounded-full"></div>
            <div class="w-3/4 h-1.5 bg-slate-200/80 rounded-full"></div>
            <div class="w-1/2 h-1.5 bg-slate-200/60 rounded-full"></div>
          </div>
        </div>

        <div class="space-y-1">
          <div class="w-full h-1.5 bg-slate-100 rounded-full"></div>
          <div class="w-4/5 h-1.5 bg-slate-100 rounded-full"></div>
        </div>
      </div>

      <!-- Lime Arrow Sticker on bottom right -->
      <div 
        class="absolute -bottom-1.5 -right-1.5 w-7 h-7 bg-lime-300 rounded-full border-2 border-white shadow-md flex items-center justify-center z-10 animate-bounce"
        style="animation-duration: 2.5s;"
      >
        <svg class="w-3.5 h-3.5 text-slate-900 stroke-current" viewBox="0 0 24 24" fill="none" stroke-width="3" stroke-linecap="round" stroke-linejoin="round">
          <path d="M12 19V5M5 12l7-7 7 7" />
        </svg>
      </div>

      <!-- Top Right Sparkles -->
      <div class="absolute -top-2 -right-3 flex flex-col items-center">
        <svg class="w-6 h-6 text-lime-400" viewBox="0 0 24 24" fill="currentColor">
          <path d="M12 0L14 9L23 12L14 15L12 24L10 15L1 12L10 9Z" />
        </svg>
      </div>
    </div>
  </div>
</template>
