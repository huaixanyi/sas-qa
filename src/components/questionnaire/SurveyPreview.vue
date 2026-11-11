<script setup lang="ts">
import { computed, ref, watch, nextTick } from 'vue';
import type { QuestionnaireData, Question } from '../../types';
import { pipeQuestion } from '../../runtime/piping';
import { evaluateSurvey, syncFlowAnswers, validateAnswer, toggleOption, moveRanking, outcomeLabels, isLegacySurvey, scoreValues, type Answers, type Answer } from '../../runtime/survey';
const props=defineProps<{questionnaire:QuestionnaireData}>();
const mode=ref<'cati'|'cawi'>(props.questionnaire.surveyMode==='cawi'?'cawi':'cati');
const answers=ref<Answers>({});
const attached=ref<Record<string,Record<string,string>>>({});
const submitted=ref(false); const attempted=ref(false);
const summary=ref<HTMLElement|null>(null);
const blocked=computed(()=>mode.value==='cawi' && props.questionnaire.surveyMode==='cati');
const legacyBlocked=computed(()=>isLegacySurvey(props.questionnaire));
const visibleBlocks=computed(()=>(props.questionnaire.contentBlocks || []).filter(b=>b.audience!=='system' && (mode.value==='cati'||b.audience==='respondent')));
const opening=computed(()=>props.questionnaire.welcomeText || visibleBlocks.value.filter(b=>b.kind==='introduction').map(b=>b.text).join('\n'));
const closing=computed(()=>props.questionnaire.endText || visibleBlocks.value.filter(b=>b.kind==='closing').map(b=>b.text).join('\n'));
const state=computed(()=>evaluateSurvey(props.questionnaire.questions,answers.value,mode.value));
const piped=computed(()=>state.value.active.map(q=>pipeQuestion(q,props.questionnaire.questions,state.value.answers,attached.value)));
const displayQuestions=computed(()=>piped.value.map(({question:q})=>state.value.visibleOptions[q.id] ? {...q,options:q.options?.filter(option=>state.value.visibleOptions[q.id].some(visible=>visible.id===option.id))} : q));
const pipingWarnings=computed(()=>[...new Set(piped.value.flatMap(result=>result.warnings))]);
const pipingErrors=computed(()=>[...new Set(piped.value.flatMap(result=>result.blockingErrors))]);
const errors=computed(()=>Object.fromEntries(displayQuestions.value.map(q=>[q.id,validateAnswer(q,state.value.answers[q.id] as Answer,attached.value[q.id])])));
const hasErrors=computed(()=>state.value.errors.length>0 || pipingErrors.value.length>0 || Object.values(errors.value).some(e=>e.length));
const reset=()=>{answers.value={};attached.value={};submitted.value=false;attempted.value=false;};
watch(()=>props.questionnaire,reset,{deep:true}); watch(mode,reset);
watch(state,current=>syncFlowAnswers(current,answers.value,attached.value),{flush:'sync'});
watch(answers,()=>{submitted.value=false;},{deep:true});
const selected=(q:Question,id:string)=>Array.isArray(answers.value[q.id])?(answers.value[q.id] as string[]).includes(id):answers.value[q.id]===id;
const toggle=(q:Question,id:string)=>{answers.value[q.id]=toggleOption(q,Array.isArray(answers.value[q.id])?answers.value[q.id] as string[]:[],id);};
const setAttached=(q:string,o:string,event:Event)=>{(attached.value[q] ||= {})[o]=(event.target as HTMLInputElement).value;submitted.value=false;};
const setMatrix=(q:string,row:string,event:Event)=>{answers.value[q]={...(answers.value[q] as Record<string,string> || {}),[row]:(event.target as HTMLSelectElement).value};};
const matrixRow=(q:string,row:string)=>{const answer=answers.value[q];return answer&&typeof answer==='object'&&!Array.isArray(answer)?answer[row]:undefined;};
const matrixChecked=(q:string,row:string,col:string)=>{const value=matrixRow(q,row);return Array.isArray(value)&&value.includes(col);};
const toggleMatrix=(q:string,row:string,col:string)=>{const previous=matrixRow(q,row),values=Array.isArray(previous)?previous:[];answers.value[q]={...(answers.value[q] as object||{}),[row]:values.includes(col)?values.filter(v=>v!==col):[...values,col]};};
const matrixText=(q:string,row:string,col:string)=>{const value=matrixRow(q,row);return value&&typeof value==='object'&&!Array.isArray(value)?value[col]||'':'';};
const setMatrixText=(q:string,row:string,col:string,event:Event)=>{const previous=matrixRow(q,row),cells=previous&&typeof previous==='object'&&!Array.isArray(previous)?previous:{};answers.value[q]={...(answers.value[q] as object||{}),[row]:{...cells,[col]:(event.target as HTMLInputElement).value}};};
const rankingOrder=(q:Question):string[]=>Array.isArray(answers.value[q.id])?answers.value[q.id] as string[]:(q.options || []).map(o=>o.id);
const moveRank=(q:Question,index:number,offset:number)=>{answers.value[q.id]=moveRanking(rankingOrder(q),index,offset);};
const scores=scoreValues;
const submit=async()=>{attempted.value=true;submitted.value=!hasErrors.value;await nextTick();summary.value?.focus();};
</script>

<template>
 <section class="rounded-3xl border border-slate-200 bg-white p-6 space-y-5">
  <div class="flex flex-wrap gap-3 items-center justify-between">
   <h2 class="text-lg font-bold">{{ questionnaire.title }}</h2>
   <label class="text-sm">预览方式 <select v-model="mode" class="border rounded-lg p-2"><option value="cati">CATI 访员预览</option><option value="cawi">CAWI 自填预览</option></select></label>
  </div>
  <p class="text-xs text-slate-600">仅在本页模拟作答，不发送答卷或创建回访任务。</p>
  <p v-if="legacyBlocked" role="alert" class="p-4 bg-amber-50 rounded-xl text-amber-900">历史问卷缺少场景与流程语义，请使用原 Word 重新解析后预览。</p>
  <p v-else-if="blocked" role="alert" class="p-4 bg-amber-50 rounded-xl text-amber-900">来源是电话访问问卷。请先另存并人工改写为自填问卷，再将 surveyMode 改为 cawi；当前可使用 CATI 访员预览。</p>
  <template v-else>
   <ul v-if="state.errors.length" role="alert" class="rounded-xl p-4 bg-rose-50 text-rose-800"><li v-for="error in state.errors" :key="error">{{ error }}</li><li>当前流程不能可靠模拟，请先修正规则。</li></ul>
   <ul v-if="pipingWarnings.length" role="status" class="rounded-xl p-4 bg-amber-50 text-amber-900 text-sm"><li v-for="warning in pipingWarnings" :key="warning">{{ warning }}</li></ul>
   <p v-if="opening" class="whitespace-pre-wrap text-sm leading-relaxed">{{ opening }}</p>
   <div v-for="block in visibleBlocks.filter(b=>b.kind!=='introduction' && b.kind!=='closing')" :key="block.id" class="text-sm whitespace-pre-wrap text-slate-700"><span v-if="block.audience==='interviewer'" class="font-semibold">访员提示：</span>{{ block.text }}</div>
   <div v-if="attempted" ref="summary" tabindex="-1" role="status" class="rounded-xl p-4" :class="hasErrors?'bg-rose-50 text-rose-800':'bg-lime-50 text-slate-800'">
    <ul v-if="pipingErrors.length"><li v-for="error in pipingErrors" :key="error">{{ error }}</li></ul>
    <template v-if="hasErrors"><p class="font-bold">请修正以下问题</p><ul><template v-for="q in state.active" :key="q.id"><li v-for="error in errors[q.id]" :key="error"><a class="underline" :href="`#preview-${q.id}`">{{ q.id }}：{{ error }}</a></li></template><li v-for="error in state.errors" :key="error">{{ error }}</li></ul></template>
    <p v-else-if="submitted">模拟校验通过 · {{ state.outcome ? outcomeLabels[state.outcome] : '完成作答（无终止标记）' }}</p>
   </div>
   <fieldset v-for="q in displayQuestions" :id="`preview-${q.id}`" :key="q.id" class="border border-slate-200 rounded-2xl p-4 space-y-3" :aria-describedby="attempted && errors[q.id]?.length ? `error-${q.id}` : undefined">
    <legend class="font-semibold px-1">{{ q.id }} · {{ q.title }} <span v-if="q.isRequired && q.type!=='description'" class="text-rose-600 text-xs">必填</span></legend>
    <p v-if="q.description" class="text-sm text-slate-600 whitespace-pre-wrap">{{ q.description }}</p>
    <p v-if="mode==='cati' && q.interviewerInstruction" class="text-sm bg-amber-50 p-3 rounded-lg whitespace-pre-wrap">访员提示：{{ q.interviewerInstruction }}</p>
    <template v-if="q.type==='single_choice' || q.type==='multiple_choice' || ((q.type==='rating' || q.type==='nps') && q.options?.length)">
     <p v-if="!q.options?.length" role="alert" class="text-sm text-rose-700">当前没有可选项，请先完成前置题目或核对选项显示条件。</p>
     <div v-for="option in q.options" :key="option.id">
      <label class="flex gap-3 items-center min-h-11 p-2 border rounded-xl cursor-pointer">
       <input v-if="q.type!=='multiple_choice'" v-model="answers[q.id]" type="radio" :name="q.id" :value="option.id">
       <input v-else type="checkbox" :checked="selected(q,option.id)" @change="toggle(q,option.id)">
       <span>{{ option.code }}. {{ option.label }}</span>
      </label>
      <p v-if="mode==='cati' && option.instruction" class="text-xs text-amber-900 ml-3 py-2">访员提示：{{ option.instruction }}</p>
      <label v-if="option.hasInput && selected(q,option.id)" class="block text-sm mt-2">{{ option.outcome==='callback'?'预约时间 / 回访备注':'补充信息' }}<input class="block w-full border rounded-lg p-3 mt-1" :value="attached[q.id]?.[option.id] || ''" @input="setAttached(q.id,option.id,$event)"></label>
     </div>
    </template>
    <label v-else-if="q.type==='text'" class="block text-sm">填写答案<textarea v-model="answers[q.id]" class="w-full border rounded-xl p-3 mt-1" rows="3" /></label>
    <label v-else-if="q.type==='number_input'" class="block text-sm">填写数值<input v-model="answers[q.id]" type="number" :min="q.minValue" :max="q.maxValue" class="block w-full border rounded-xl p-3 mt-1"></label>
    <div v-else-if="q.type==='rating' || q.type==='nps'" class="flex flex-wrap gap-2"><p v-if="!scores(q).length" role="alert" class="text-rose-700">评分题缺少原始选项或明确分值范围，请对照原文补充。</p><label v-for="score in scores(q)" :key="score" class="min-w-11 min-h-11 p-3 border rounded-xl flex gap-2 items-center"><input v-model="answers[q.id]" type="radio" :name="q.id" :value="score">{{ score }}</label></div>
    <div v-else-if="q.type==='matrix'" class="space-y-3"><fieldset v-for="row in q.rows" :key="row.id" class="border rounded-xl p-3 space-y-2"><legend class="text-sm px-1 font-medium">{{ row.label }}</legend><template v-if="q.matrixType==='multiple'"><label v-for="col in q.columns" :key="col.id" class="flex gap-2 items-center min-h-11 text-sm"><input type="checkbox" :checked="matrixChecked(q.id,row.id,col.id)" @change="toggleMatrix(q.id,row.id,col.id)">{{ col.label }}</label></template><template v-else-if="q.matrixType==='text'"><label v-for="col in q.columns" :key="col.id" class="block text-sm">{{ col.label }}<input :value="matrixText(q.id,row.id,col.id)" class="block border rounded-lg p-3 w-full" @input="setMatrixText(q.id,row.id,col.id,$event)"></label></template><label v-else class="block text-sm">选择一项<select :value="matrixRow(q.id,row.id)||''" class="block p-3 border rounded-xl w-full" @change="setMatrix(q.id,row.id,$event)"><option value="">请选择</option><option v-for="col in q.columns" :key="col.id" :value="col.id">{{ col.label }}</option></select></label></fieldset></div>
    <div v-else-if="q.type==='ranking'" class="space-y-3">
     <p class="text-sm text-slate-600">从上到下为第 1 名至最后一名。使用上下移动调整；若保持原序，请点击确认。</p>
     <ol class="space-y-2"><li v-for="(id,index) in rankingOrder(q)" :key="id" class="flex items-center flex-wrap gap-2 rounded-xl border p-2"><strong class="text-purple-700">第 {{ index+1 }} 名</strong><span class="flex-1">{{ q.options?.find(o=>o.id===id)?.label }}</span><button class="min-h-11 border rounded-lg px-3 disabled:opacity-40" :aria-label="`上移 ${q.options?.find(o=>o.id===id)?.label}`" :disabled="index===0" @click="moveRank(q,index,-1)">上移</button><button class="min-h-11 border rounded-lg px-3 disabled:opacity-40" :aria-label="`下移 ${q.options?.find(o=>o.id===id)?.label}`" :disabled="index===rankingOrder(q).length-1" @click="moveRank(q,index,1)">下移</button></li></ol>
     <button class="border rounded-lg px-4 py-3" @click="answers[q.id]=[...rankingOrder(q)]">{{ answers[q.id]?'顺序已记录 · 再次确认':'确认此排序' }}</button>
    </div>
    <ul v-if="attempted && errors[q.id]?.length" :id="`error-${q.id}`" role="alert" class="text-sm text-rose-700"><li v-for="error in errors[q.id]" :key="error">{{ error }}</li></ul>
   </fieldset>
   <p v-if="state.outcome" class="p-4 rounded-xl bg-purple-50 font-semibold" role="status">当前路径：{{ outcomeLabels[state.outcome] }}，不再展示后续题目。</p>
   <p v-if="closing && (!state.outcome || state.outcome==='success')" class="whitespace-pre-wrap text-sm">{{ closing }}</p>
   <div class="flex gap-3"><button class="btn-lime px-5 py-3 rounded-xl font-bold text-sm" @click="submit">校验模拟答卷</button><button class="border px-5 py-3 rounded-xl text-sm" @click="reset">重置作答</button></div>
  </template>
 </section>
</template>
