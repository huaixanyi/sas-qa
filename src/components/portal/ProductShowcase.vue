<script setup lang="ts">
import { ref } from 'vue';
import { useRouter } from 'vue-router';
import { useAppStore } from '../../stores/useAppStore';

const router = useRouter();
const appStore = useAppStore();

const activeTab = ref<'compare' | 'logic' | 'export'>('compare');

const handleTrySample = () => {
  router.push('/preview/rec-1');
};
</script>

<template>
  <section class="max-w-6xl mx-auto my-8 px-4">
    <!-- Showcase Container -->
    <div class="bg-white rounded-3xl shadow-xl shadow-slate-200/50 border border-slate-200/80 overflow-hidden p-6 sm:p-8">
      
      <!-- Top Showcase Header & Tabs -->
      <div class="flex flex-col md:flex-row items-center justify-between gap-4 pb-6 border-b border-slate-100">
        <div>
          <div class="flex items-center gap-2">
            <span class="w-1.5 h-4.5 bg-lime-400 rounded-full"></span>
            <h2 class="text-xl sm:text-2xl font-black text-slate-900 tracking-tight">
              告别手动录入，AI 重塑问卷数字化全流程
            </h2>
          </div>
          <p class="text-xs sm:text-sm text-slate-400 mt-1 pl-3.5">
            传统耗时 2 小时的 Word 问卷排版与录题，现在只需 3 秒即可自动提取结构化问卷。
          </p>
        </div>

        <!-- Interactive Showcase Tabs -->
        <div class="flex items-center p-1 rounded-2xl bg-slate-100 text-xs font-semibold text-slate-600 shrink-0">
          <button 
            class="px-3.5 py-2 rounded-xl transition-all flex items-center gap-1.5 cursor-pointer"
            :class="activeTab === 'compare' ? 'bg-white text-slate-900 shadow-2xs' : 'hover:text-slate-900'"
            @click="activeTab = 'compare'"
          >
            <span>📄 原文档与生成对比</span>
          </button>
          <button 
            class="px-3.5 py-2 rounded-xl transition-all flex items-center gap-1.5 cursor-pointer"
            :class="activeTab === 'logic' ? 'bg-white text-slate-900 shadow-2xs' : 'hover:text-slate-900'"
            @click="activeTab = 'logic'"
          >
            <span>⚡ 智能跳题逻辑引擎</span>
          </button>
          <button 
            class="px-3.5 py-2 rounded-xl transition-all flex items-center gap-1.5 cursor-pointer"
            :class="activeTab === 'export' ? 'bg-white text-slate-900 shadow-2xs' : 'hover:text-slate-900'"
            @click="activeTab = 'export'"
          >
            <span>🚀 多端一键分发与导出</span>
          </button>
        </div>
      </div>

      <!-- Tab 1: Before & After Visual Comparison -->
      <div v-if="activeTab === 'compare'" class="pt-6 animate-in fade-in duration-200">
        <div class="grid grid-cols-1 lg:grid-cols-2 gap-6 items-stretch">
          <!-- Left: Before (Word Document) -->
          <div class="rounded-2xl border border-slate-200 bg-slate-50/70 p-5 flex flex-col justify-between">
            <div>
              <div class="flex items-center justify-between pb-3 border-b border-slate-200">
                <div class="flex items-center gap-2">
                  <span class="w-6 h-6 rounded-md bg-[#2B579A] text-white text-xs font-black flex items-center justify-center">W</span>
                  <span class="text-xs font-bold text-slate-700">原始 Word 文档 (产品需求调研.docx)</span>
                </div>
                <span class="text-[11px] text-slate-400 bg-white px-2 py-0.5 rounded border border-slate-200">非结构化文本</span>
              </div>

              <!-- Word Document Mock Body -->
              <div class="mt-4 font-mono text-xs text-slate-600 space-y-2.5 bg-white p-4 rounded-xl border border-slate-200/80 shadow-2xs leading-relaxed select-none">
                <p class="font-bold text-slate-800">一、基础信息调研（必选）</p>
                <p class="text-slate-700">1. 您当前所在的行业领域是？（单选）</p>
                <p class="pl-4 text-slate-500">A. 互联网 / IT技术   B. 金融 / 银行证券</p>
                <p class="pl-4 text-slate-500">C. 教育 / 科研咨询   D. 制造业 / 消费品</p>
                <div class="h-px bg-slate-100 my-2"></div>
                <p class="text-slate-700">2. 问卷数字化过程中的核心痛点（多选，限3项）</p>
                <p class="pl-4 text-slate-500">[ ] 题目与选项逻辑容易错漏</p>
                <p class="pl-4 text-slate-500">[ ] 人工录入问卷平台耗时长</p>
                <p class="pl-4 text-slate-500">[ ] 难以批量导出标准题库格式</p>
                <p class="text-purple-600 text-[11px] italic mt-2">※ 注：若第一题选A，请直接跳转至第4题补充技术架构评测</p>
              </div>
            </div>

            <!-- Pain points annotation -->
            <div class="mt-4 flex items-center gap-2 text-xs text-rose-500 bg-rose-50/80 p-2.5 rounded-xl border border-rose-100">
              <svg class="w-4 h-4 shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <circle cx="12" cy="12" r="10"/>
                <line x1="12" y1="8" x2="12" y2="12"/>
                <line x1="12" y1="16" x2="12.01" y2="16"/>
              </svg>
              <span>痛点：人工录入需逐题复制粘贴、手动配置选项与跳题关系，耗时极长且极易遗漏错配。</span>
            </div>
          </div>

          <!-- Right: After (AI Structured Questionnaire) -->
          <div class="rounded-2xl border-2 border-purple-200 bg-gradient-to-b from-purple-50/40 via-white to-blue-50/20 p-5 flex flex-col justify-between shadow-sm">
            <div>
              <div class="flex items-center justify-between pb-3 border-b border-purple-100">
                <div class="flex items-center gap-2">
                  <div class="w-6 h-6 rounded-md bg-gradient-to-tr from-lime-400 to-purple-600 text-white text-xs font-black flex items-center justify-center">
                    AI
                  </div>
                  <span class="text-xs font-bold text-purple-950">SAS-QA 自动提取结构化结果</span>
                </div>
                <span class="text-[11px] font-bold text-emerald-600 bg-emerald-50 px-2.5 py-0.5 rounded-full border border-emerald-200">AI 自动生成</span>
              </div>

              <!-- Questionnaire interactive snippet -->
              <div class="mt-4 space-y-3">
                <!-- Question 1 card -->
                <div class="bg-white p-3.5 rounded-xl border border-purple-100 shadow-2xs">
                  <div class="flex items-center justify-between text-xs">
                    <span class="font-bold text-slate-800">1. 您当前所在的行业领域是？</span>
                    <span class="text-[10px] bg-rose-50 text-rose-600 px-1.5 py-0.5 rounded font-semibold">必填</span>
                  </div>
                  <div class="mt-2.5 grid grid-cols-2 gap-1.5 text-xs">
                    <div class="p-2 rounded-lg bg-purple-50/80 text-purple-900 border border-purple-200 font-medium flex items-center gap-1.5">
                      <span class="w-3.5 h-3.5 rounded-full bg-purple-600 text-white flex items-center justify-center text-[9px]">✓</span>
                      <span>A. 互联网 / IT技术</span>
                    </div>
                    <div class="p-2 rounded-lg bg-slate-50 text-slate-600 border border-slate-100 flex items-center gap-1.5">
                      <span class="w-3.5 h-3.5 rounded-full border border-slate-300 bg-white"></span>
                      <span>B. 金融 / 银行证券</span>
                    </div>
                  </div>
                  <div class="mt-2 text-[10px] text-purple-600 flex items-center gap-1">
                    <span class="font-bold">↳ 自动关联逻辑：</span>已识别并自动绑定题号4关联跳题
                  </div>
                </div>

                <!-- Question 2 card -->
                <div class="bg-white p-3.5 rounded-xl border border-purple-100 shadow-2xs">
                  <div class="flex items-center justify-between text-xs">
                    <span class="font-bold text-slate-800">2. 问卷数字化核心痛点？</span>
                    <span class="text-[10px] bg-purple-50 text-purple-700 px-1.5 py-0.5 rounded font-semibold">多选题 (最多3项)</span>
                  </div>
                  <div class="mt-2 space-y-1 text-xs">
                    <div class="p-1.5 rounded-lg bg-slate-50 text-slate-700 flex items-center gap-2 border border-slate-100">
                      <span class="w-3.5 h-3.5 rounded bg-purple-600 text-white flex items-center justify-center text-[9px]">✓</span>
                      <span>题目与选项逻辑容易错漏</span>
                    </div>
                    <div class="p-1.5 rounded-lg bg-slate-50 text-slate-700 flex items-center gap-2 border border-slate-100">
                      <span class="w-3.5 h-3.5 rounded bg-purple-600 text-white flex items-center justify-center text-[9px]">✓</span>
                      <span>人工录入问卷平台耗时长</span>
                    </div>
                  </div>
                </div>
              </div>
            </div>

            <!-- Value badge -->
            <div class="mt-4 flex items-center justify-between pt-3 border-t border-purple-100/60">
              <span class="text-xs text-purple-700 font-semibold">✨ 耗时缩短 95%，支持即刻预览作答与全格式导出</span>
              <button 
                class="btn-lime px-3.5 py-1.5 rounded-xl text-xs font-bold flex items-center gap-1 cursor-pointer"
                @click="handleTrySample"
              >
                <span>查看完整问卷</span>
                <svg class="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                  <path stroke-linecap="round" stroke-linejoin="round" d="M13.5 4.5L21 12m0 0l-7.5 7.5M21 12H3"/>
                </svg>
              </button>
            </div>
          </div>
        </div>
      </div>

      <!-- Tab 2: Intelligent Logic Engine -->
      <div v-else-if="activeTab === 'logic'" class="pt-6 animate-in fade-in duration-200">
        <div class="bg-gradient-to-r from-purple-50/60 via-white to-blue-50/60 p-6 rounded-2xl border border-purple-100">
          <div class="grid grid-cols-1 md:grid-cols-3 gap-6">
            <div class="bg-white p-5 rounded-2xl border border-slate-200/80 shadow-2xs">
              <div class="w-10 h-10 rounded-xl bg-purple-100 text-purple-700 flex items-center justify-center font-bold mb-3">
                🔀
              </div>
              <h4 class="font-bold text-slate-800 text-sm">条件跳转逻辑识别</h4>
              <p class="text-xs text-slate-500 mt-1.5 leading-relaxed">
                精准理解中文语境中的“若选A跳至第N题”、“选中后继续回答后续小问”等复杂跳转指示。
              </p>
            </div>

            <div class="bg-white p-5 rounded-2xl border border-slate-200/80 shadow-2xs">
              <div class="w-10 h-10 rounded-xl bg-lime-100 text-slate-900 flex items-center justify-center font-bold mb-3">
                👁
              </div>
              <h4 class="font-bold text-slate-800 text-sm">动态显示/隐藏分支</h4>
              <p class="text-xs text-slate-500 mt-1.5 leading-relaxed">
                自动提取填空补充题（如“其他（请注明）”附带输入框），并在问卷引擎中生成联动显示属性。
              </p>
            </div>

            <div class="bg-white p-5 rounded-2xl border border-slate-200/80 shadow-2xs">
              <div class="w-10 h-10 rounded-xl bg-blue-100 text-blue-700 flex items-center justify-center font-bold mb-3">
                🛡
              </div>
              <h4 class="font-bold text-slate-800 text-sm">逻辑自洽性校验</h4>
              <p class="text-xs text-slate-500 mt-1.5 leading-relaxed">
                智能排查死循环、悬空题目与题号错漏，确保生成的问卷在答卷端 100% 顺畅流转。
              </p>
            </div>
          </div>
        </div>
      </div>

      <!-- Tab 3: Multi-Platform Export -->
      <div v-else class="pt-6 animate-in fade-in duration-200">
        <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          <div class="p-4 rounded-2xl border border-slate-200 bg-white hover:border-purple-300 transition-colors">
            <div class="text-2xl mb-2">📋</div>
            <h4 class="font-bold text-slate-800 text-sm">问卷星 / 腾讯问卷导入</h4>
            <p class="text-xs text-slate-400 mt-1">一键生成平台标准导入文本，秒级发布在线答卷</p>
          </div>
          <div class="p-4 rounded-2xl border border-slate-200 bg-white hover:border-purple-300 transition-colors">
            <div class="text-2xl mb-2">⚡</div>
            <h4 class="font-bold text-slate-800 text-sm">标准 JSON Schema</h4>
            <p class="text-xs text-slate-400 mt-1">开放 RESTful 数据格式，无缝对接企业内部业务系统</p>
          </div>
          <div class="p-4 rounded-2xl border border-slate-200 bg-white hover:border-purple-300 transition-colors">
            <div class="text-2xl mb-2">📊</div>
            <h4 class="font-bold text-slate-800 text-sm">Excel 题库与编码表</h4>
            <p class="text-xs text-slate-400 mt-1">自动清洗题目代码、选项编号与数据字典分列导出</p>
          </div>
          <div class="p-4 rounded-2xl border border-slate-200 bg-white hover:border-purple-300 transition-colors">
            <div class="text-2xl mb-2">📑</div>
            <h4 class="font-bold text-slate-800 text-sm">规范化 Word 文档</h4>
            <p class="text-xs text-slate-400 mt-1">重新梳理版式与统一排版，去除杂乱样式便于打印</p>
          </div>
        </div>
      </div>

    </div>
  </section>
</template>
