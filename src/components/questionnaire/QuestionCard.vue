<script setup lang="ts">
import { ref } from 'vue';
import { Question } from '../../types';
import { describeRule, describeCondition, outcomeLabels } from '../../runtime/survey';
const typeLabels={single_choice:'单选题',multiple_choice:'多选题',text:'问答题',number_input:'数值题',rating:'评分题',ranking:'排序题',matrix:'矩阵题',nps:'推荐意愿评分',description:'说明文字'};
const roleLabels={research:'研究问题',screening:'筛选问题',contact:'联系访问',callback:'预约回访'};
const audienceLabels={respondent:'受访者',interviewer:'访员',system:'系统记录'};

const props = defineProps<{
  question: Question;
  interactive?: boolean;
}>();

const selectedSingle = ref<string>('');
const selectedMultiple = ref<string[]>([]);
const currentRating = ref<number>(0);
const textAnswer = ref<string>('');

const handleMultiToggle = (optId: string) => {
  if (!props.interactive) return;
  const index = selectedMultiple.value.indexOf(optId);
  if (index > -1) {
    selectedMultiple.value.splice(index, 1);
  } else {
    if (props.question.maxSelect && selectedMultiple.value.length >= props.question.maxSelect) {
      return;
    }
    selectedMultiple.value.push(optId);
  }
};
</script>

<template>
  <div class="bg-white rounded-2xl p-5 border border-slate-200/80 shadow-2xs hover:border-purple-200 hover:shadow-xs transition-all">
    <!-- Question Header -->
    <div class="flex items-start justify-between gap-3">
      <div class="flex items-start gap-2.5 flex-1">
        <!-- Number Badge -->
        <span class="w-6 h-6 rounded-lg bg-purple-100 text-purple-700 text-xs font-bold flex items-center justify-center shrink-0 mt-0.5">
          {{ question.number }}
        </span>

        <!-- Title & Required badge -->
        <div class="flex-1">
          <div class="flex flex-wrap items-center gap-2">
            <span class="font-bold text-slate-800 text-sm sm:text-base leading-snug">
              {{ question.title }}
            </span>
            <span 
              v-if="question.isRequired" 
              class="text-[10px] font-semibold px-1.5 py-0.5 rounded bg-rose-50 text-rose-600 border border-rose-100"
            >
              必填
            </span>
            <span 
              v-else 
              class="text-[10px] font-semibold px-1.5 py-0.5 rounded bg-slate-100 text-slate-500"
            >
              选填
            </span>
            <!-- Type badge -->
            <span class="text-[10px] font-medium px-2 py-0.5 rounded-full bg-slate-50 text-slate-500 border border-slate-200/60">
              {{ typeLabels[question.type] || question.type }}
            </span>
          </div>

          <!-- Description / hints -->
          <p v-if="question.description" class="text-xs text-slate-400 mt-1">
            {{ question.description }}
          </p>
        </div>
      </div>
    </div>

    <p class="mt-2 text-xs text-slate-600">用途：{{ roleLabels[question.role || 'research'] }} · 展示给：{{ audienceLabels[question.audience || 'respondent'] }}<span v-if="question.isHidden || question.isSilentRecord"> · 隐藏 / 静默记录</span></p>
    <p v-if="question.interviewerInstruction" class="mt-2 text-xs bg-amber-50 p-3 rounded-lg whitespace-pre-wrap">访员提示：{{ question.interviewerInstruction }}</p>
    <!-- Question Body / Options -->
    <div class="mt-4 pl-8 space-y-2.5">
      <!-- Single Choice -->
      <template v-if="(question.type === 'single_choice' || question.type === 'rating' || question.type === 'nps') && question.options?.length">
        <div 
          v-for="opt in question.options" 
          :key="opt.id"
          class="flex items-center gap-3 p-2.5 rounded-xl border transition-colors cursor-pointer text-xs sm:text-sm"
          :class="[
            selectedSingle === opt.id 
              ? 'border-purple-400 bg-purple-50/50 text-purple-900 font-semibold' 
              : 'border-slate-150 hover:bg-slate-50 text-slate-700'
          ]"
          @click="interactive && (selectedSingle = opt.id)"
        >
          <!-- Radio Icon -->
          <span 
            class="w-4 h-4 rounded-full border flex items-center justify-center shrink-0 transition-colors"
            :class="selectedSingle === opt.id ? 'border-purple-600 bg-purple-600' : 'border-slate-300 bg-white'"
          >
            <span v-if="selectedSingle === opt.id" class="w-1.5 h-1.5 rounded-full bg-white"></span>
          </span>

          <!-- Code Badge e.g. A, B -->
          <span class="font-bold text-slate-400 text-xs w-4">{{ opt.code }}.</span>

          <span class="flex-1">{{ opt.label }}<small v-if="opt.instruction" class="block text-amber-900 mt-1">访员提示：{{ opt.instruction }}</small><small v-if="opt.outcome || opt.jumpTo" class="block text-purple-700">分支：{{ opt.outcome ? outcomeLabels[opt.outcome] : opt.jumpTo }}</small></span>
        </div>
      </template>

      <!-- Multiple Choice -->
      <template v-else-if="question.type === 'multiple_choice' && question.options">
        <div 
          v-for="opt in question.options" 
          :key="opt.id"
          class="flex items-center gap-3 p-2.5 rounded-xl border transition-colors cursor-pointer text-xs sm:text-sm"
          :class="[
            selectedMultiple.includes(opt.id) 
              ? 'border-purple-400 bg-purple-50/50 text-purple-900 font-semibold' 
              : 'border-slate-150 hover:bg-slate-50 text-slate-700'
          ]"
          @click="handleMultiToggle(opt.id)"
        >
          <!-- Checkbox Icon -->
          <span 
            class="w-4 h-4 rounded-md border flex items-center justify-center shrink-0 transition-colors"
            :class="selectedMultiple.includes(opt.id) ? 'border-purple-600 bg-purple-600 text-white' : 'border-slate-300 bg-white'"
          >
            <svg v-if="selectedMultiple.includes(opt.id)" class="w-3 h-3 stroke-[3]" viewBox="0 0 24 24" fill="none" stroke="currentColor">
              <path stroke-linecap="round" stroke-linejoin="round" d="M4.5 12.75l6 6 9-13.5" />
            </svg>
          </span>

          <span class="font-bold text-slate-400 text-xs w-4">{{ opt.code }}.</span>
          <span class="flex-1">{{ opt.label }}<small v-if="opt.instruction" class="block text-amber-900 mt-1">访员提示：{{ opt.instruction }}</small><small v-if="opt.outcome || opt.jumpTo" class="block text-purple-700">分支：{{ opt.outcome ? outcomeLabels[opt.outcome] : opt.jumpTo }}</small></span>
        </div>
      </template>

      <!-- Rating Scale -->
      <template v-else-if="question.type === 'rating' && interactive && question.maxScore != null">
        <div class="flex items-center gap-2 py-2">
          <button 
            v-for="star in question.maxScore"
            :key="star"
            class="w-9 h-9 rounded-xl border flex items-center justify-center font-bold text-sm transition-transform hover:scale-110 cursor-pointer"
            :class="[
              currentRating >= star 
                ? 'bg-lime-300 border-lime-400 text-slate-900 shadow-xs' 
                : 'border-slate-200 text-slate-400 hover:bg-slate-50'
            ]"
            @click="interactive && (currentRating = star)"
          >
            ★ {{ star }}
          </button>
          <span class="text-xs text-slate-400 ml-2" v-if="currentRating > 0">
            已评 {{ currentRating }} 分
          </span>
        </div>
      </template>

      <!-- Open Textarea -->
      <template v-else-if="question.type === 'text'">
        <textarea 
          v-model="textAnswer"
          :readonly="!interactive"
          rows="3"
          placeholder="请输入您对此题目的详细解答与意见..."
          class="w-full text-xs sm:text-sm p-3 border border-slate-200 rounded-xl focus:outline-hidden focus:border-purple-400 focus:ring-1 focus:ring-purple-200"
        ></textarea>
      </template>

      <p v-else-if="question.type==='rating' || question.type==='nps'" class="text-sm text-slate-700">评分范围：{{ question.minScore ?? (question.type==='nps'?0:1) }} 至 {{ question.maxScore ?? (question.type==='nps'?10:'未定义，请复核原文') }}</p>
      <p v-else-if="question.type==='number_input'" class="text-sm text-slate-700">数值范围：{{ question.minValue ?? '未设下限' }} 至 {{ question.maxValue ?? '未设上限' }}</p>
      <div v-else-if="question.type==='matrix'" class="text-sm space-y-2"><p class="font-semibold">矩阵行</p><ul><li v-for="row in question.rows" :key="row.id">{{ row.code }} · {{ row.label }}</li></ul><p class="font-semibold">可选列</p><ul><li v-for="column in question.columns" :key="column.id">{{ column.code }} · {{ column.label }}</li></ul><p v-if="!question.rows?.length || !question.columns?.length" class="text-amber-800">缺少矩阵行或列，请对照原文补充。</p></div>
      <div v-else-if="question.type==='ranking'" class="text-sm space-y-2"><p>待排序选项（以下为原始排列，不代表作答名次）</p><ul><li v-for="option in question.options" :key="option.id">{{ option.code }} · {{ option.label }}</li></ul></div>
      <p v-else-if="question.type==='description'" class="text-sm text-slate-600">仅展示说明，不收集答案。</p>
      <!-- Logic Rule Indicator if any -->
      <div v-if="question.options?.some(option=>option.visibleWhen)" class="mt-3 pt-2.5 border-t border-dashed border-slate-200 text-xs text-purple-600 space-y-1">
       <span class="px-1.5 py-0.5 rounded bg-purple-100 font-bold text-[10px]">选项显示条件</span>
       <ul><template v-for="option in question.options" :key="option.id"><li v-if="option.visibleWhen">{{ option.code }} · {{ option.label }}：仅当 {{ describeCondition(option.visibleWhen) }} 时显示</li></template></ul>
      </div>
      <div 
        v-if="question.logicRules && question.logicRules.length > 0" 
        class="mt-3 pt-2.5 border-t border-dashed border-slate-200 text-xs text-purple-600 flex items-center gap-1.5"
      >
        <span class="px-1.5 py-0.5 rounded bg-purple-100 font-bold text-[10px]">跳转规则</span>
        <ul><li v-for="(rule, index) in question.logicRules" :key="index">{{ describeRule(rule) }}</li></ul>
      </div>
    </div>
  </div>
</template>
