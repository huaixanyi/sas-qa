<script setup lang="ts">
// Playful SVG doodles and decorative pastel curves based on the reference design
</script>

<template>
  <div class="pointer-events-none select-none absolute inset-0 overflow-hidden">
    <!-- Left Hand-drawn Doodle Note -->
    <div class="hidden xl:flex flex-col items-center absolute left-8 2xl:left-24 top-24 rotate-[-10deg] z-10 transition-transform duration-300">
      <div class="font-bold text-lg text-purple-600 tracking-wide font-sans flex items-center gap-1.5 drop-shadow-xs">
        <span>让文档</span>
      </div>
      <div class="font-bold text-lg text-purple-600 tracking-wide font-sans flex items-center gap-1">
        <span>变成可用的数据！</span>
        <span class="text-purple-400 text-sm">✧</span>
      </div>
      <!-- Swirl loop doodle -->
      <svg class="w-16 h-16 text-purple-500 mt-2 stroke-current" viewBox="0 0 80 80" fill="none" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round">
        <path d="M25 15 C 45 10, 65 30, 45 55 C 30 70, 15 50, 30 35 C 45 25, 60 45, 68 55" />
        <path d="M60 55 L 68 55 L 67 47" />
      </svg>
    </div>

    <!-- Right Hand-drawn Doodle Note -->
    <div class="hidden xl:flex flex-col items-start absolute right-10 2xl:right-28 top-20 rotate-[8deg] z-10 transition-transform duration-300">
      <div class="flex items-center gap-2 font-bold text-lg text-purple-600 tracking-wide font-sans">
        <span>AI 助力</span>
        <!-- Small lime sparkles -->
        <span class="inline-flex gap-1">
          <span class="w-1.5 h-3.5 bg-lime-400 rounded-full rotate-25"></span>
          <span class="w-1.5 h-4.5 bg-lime-400 rounded-full rotate-35"></span>
        </span>
      </div>
      <div class="font-bold text-lg text-purple-600 tracking-wide font-sans ml-4">
        <span>高效解析</span>
      </div>
      <!-- Accent burst lines -->
      <svg class="w-14 h-12 text-purple-500 ml-2 mt-1 stroke-current" viewBox="0 0 60 50" fill="none" stroke-width="2.6" stroke-linecap="round">
        <path d="M8 28 L18 18" />
        <path d="M20 40 L26 24" />
        <path d="M38 35 L48 20" />
      </svg>
    </div>

    <!-- Soft flowing background ribbons/doodle curves -->
    <svg class="absolute top-10 right-2 w-96 h-80 text-lime-300/40 pointer-events-none stroke-current" viewBox="0 0 400 300" fill="none" stroke-width="6" stroke-linecap="round">
      <path d="M 50,200 C 150,120 280,260 380,100" />
    </svg>

    <svg class="absolute top-36 left-0 w-80 h-72 text-purple-200/50 pointer-events-none stroke-current" viewBox="0 0 350 300" fill="none" stroke-width="5" stroke-linecap="round">
      <path d="M 10,250 C 120,200 180,80 320,150" />
    </svg>
  </div>
</template>
