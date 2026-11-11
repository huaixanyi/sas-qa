import type { Question, LogicRule, Outcome, QuestionnaireData, ConditionExpression } from '../types/questionnaire.ts';
export type MatrixAnswer = Record<string, string | string[] | Record<string,string>>;
export type Answer = string | number | string[] | MatrixAnswer | undefined;
export type Answers = Record<string, Answer>;
import {filled} from './conditions.ts';
import {runFlow} from './flow.ts';
export const outcomeLabels: Record<Outcome,string> = {success:'访问成功',screenout:'筛选终止',overquota:'配额已满',refusal:'拒绝访问',callback:'预约回访'};
export const isLegacySurvey=(survey:Pick<QuestionnaireData,'metadata'>)=>!survey.metadata?.parserMode || survey.metadata.parserMode==='legacy';
export function scoreValues(q:Question):number[] {
 if(q.options?.length) return [];
 const min=q.minScore??(q.type==='nps'?0:1);const max=q.maxScore??(q.type==='nps'?10:null);
 if(max==null || !Number.isInteger(min) || !Number.isInteger(max) || max<min || max-min>100) return [];
 return Array.from({length:max-min+1},(_,index)=>min+index);
}
const optionMatches=(option:Question['options'][number], value:unknown)=>value===option.id || value===option.code || (option.sourceCode!=null && value===option.sourceCode);
export function evaluateSurvey(questions:Question[],answers:Answers,mode:'cati'|'cawi'='cati') {
 return runFlow(questions,answers,mode);
}
export function syncFlowAnswers(current:ReturnType<typeof runFlow>,answers:Answers,attached:Record<string,Record<string,string>>):void {
 if(current.errors.length)return;
 const active=new Set(current.active.map(q=>q.id));
 for(const id of Object.keys(answers)) if(!active.has(id)) {delete answers[id];delete attached[id];}
 for(const id of Object.keys(attached)) if(!active.has(id))delete attached[id];
 for(const q of current.active) if(current.visibleOptions[q.id]) {
  const sanitized=current.answers[q.id] as Answer;
  if(JSON.stringify(answers[q.id])!==JSON.stringify(sanitized)) answers[q.id]=sanitized;
  const allowed=new Set(current.visibleOptions[q.id].map(option=>option.id));
  for(const id of Object.keys(attached[q.id] || {})) if(!allowed.has(id))delete attached[q.id][id];
 }
}
export function toggleOption(q:Question, current:string[], id:string):string[] {
 if(current.includes(id)) return current.filter(v=>v!==id);
 if(q.options?.find(o=>o.id===id)?.isExclusive) return [id];
 return [...current.filter(v=>!q.options?.find(o=>o.id===v)?.isExclusive),id];
}
export function moveRanking(current:string[], index:number, offset:number):string[] {
 const order=[...current]; const target=index+offset;
 if(index<0 || index>=order.length || target<0 || target>=order.length) return order;
 [order[index],order[target]]=[order[target],order[index]];
 return order;
}
export function validateAnswer(q:Question, answer:Answer, attached:Record<string,string> = {}):string[] {
 if(q.type==='description') return [];
 if(['single_choice','multiple_choice'].includes(q.type) && !q.options?.length) return ['当前没有可选项，请先完成前置题目或核对选项显示条件。'];
 const explicitScoreOptions=(q.type==='rating' || q.type==='nps') && !!q.options?.length;
 if((q.type==='rating' || q.type==='nps') && !explicitScoreOptions && !scoreValues(q).length) return ['评分题缺少有效的原始选项或明确分值范围，请对照原文补充。'];
 if(!filled(answer)) return q.isRequired ? ['请完成此必填题。'] : [];
 const errors:string[]=[];
 if(q.type==='ranking') {
  const options=q.options || [];
  if(!Array.isArray(answer) || !options.length || answer.length!==options.length || new Set(answer).size!==options.length || options.some(o=>!answer.includes(o.id))) errors.push('请将所有选项各排序一次，并确认完整顺序。');
 }
 if(q.type==='single_choice' || q.type==='multiple_choice' || explicitScoreOptions) {
  const values=Array.isArray(answer)?answer:[answer];
  if((q.type==='single_choice' || explicitScoreOptions) && Array.isArray(answer)) errors.push('此题只能提交一个选项值。');
  if(q.type==='multiple_choice' && !Array.isArray(answer)) errors.push('多选题必须提交选项列表。');
  if(values.some(v=>!q.options?.some(o=>optionMatches(o,v)))) errors.push('包含无效选项。');
  const selected=q.options?.filter(o=>values.some(v=>optionMatches(o,v))) || [];
  if(q.type==='multiple_choice') {
   if(selected.some(o=>o.isExclusive) && values.length>1) errors.push('互斥选项不能与其他选项同时选择。');
   if(!selected.some(o=>o.isExclusive) && q.minSelect!=null && values.length<q.minSelect) errors.push(`至少选择 ${q.minSelect} 项。`);
   if(q.maxSelect!=null && values.length>q.maxSelect) errors.push(`最多选择 ${q.maxSelect} 项。`);
   if(q.mutexPairs?.some(pair=>pair.filter(v=>selected.some(o=>optionMatches(o,v))).length>1)) errors.push('所选选项存在互斥关系。');
  }
  if(selected.some(o=>o.hasInput && !attached[o.id]?.trim())) errors.push('请填写所选选项的补充信息或预约时间。');
 }
 if(['number_input','rating','nps'].includes(q.type) && !explicitScoreOptions) {
  const n=Number(answer); const min=q.type==='number_input'?q.minValue:(q.minScore??(q.type==='nps'?0:1)); const max=q.type==='number_input'?q.maxValue:(q.maxScore??(q.type==='nps'?10:null));
  if(!Number.isFinite(n) || (min!=null && n<min) || (max!=null && n>max)) errors.push(`请输入有效数值（${min??'不限'} 至 ${max??'不限'}）。`);
 }
 if(q.type==='matrix') {
  const rows=q.rows || [],columns=q.columns || [];
  if(!rows.length || !columns.length) errors.push('矩阵缺少行或列定义。');
  if(typeof answer!=='object' || Array.isArray(answer)) return [...errors,'矩阵答案格式不正确。'];
  for(const row of rows) {
   const value=answer[row.id];
   if(!q.isRequired&&!filled(value))continue;
   if(q.matrixType==='multiple') {
    if(!Array.isArray(value)||!value.length||new Set(value).size!==value.length||value.some(v=>!columns.some(c=>c.id===v)))errors.push(`请为「${row.label}」选择有效选项。`);
    if(Array.isArray(value) && q.minSelect!=null && value.length<q.minSelect)errors.push(`「${row.label}」至少选择 ${q.minSelect} 项。`);
    if(Array.isArray(value) && q.maxSelect!=null && value.length>q.maxSelect)errors.push(`「${row.label}」最多选择 ${q.maxSelect} 项。`);
   } else if(q.matrixType==='text') {
    if(!value||typeof value!=='object'||Array.isArray(value))errors.push(`「${row.label}」的逐格文本格式不正确。`);
    else if(q.isRequired&&columns.some(c=>!filled(value[c.id])))errors.push(`请填写「${row.label}」每一列。`);
   } else if(!columns.some(c=>c.id===value)) errors.push(`请为「${row.label}」选择一项。`);
  }
 }

 return errors;
}
export function describeRule(rule:LogicRule):string {
 if(rule.when) return `当 ${describeCondition(rule.when)} 时，${{show:'显示',hide:'隐藏',jump_to:'跳至',terminate:'结束访问'}[rule.action]} ${rule.outcome ? outcomeLabels[rule.outcome] : rule.targetQuestionId}`;
 return `当答案${{equals:'等于',includes:'包含',not_equals:'不等于'}[rule.condition || 'equals']} ${[].concat(rule.conditionValue as any).join(' / ')} 时，${{show:'显示',hide:'隐藏',jump_to:'跳至',terminate:'结束访问'}[rule.action]} ${rule.outcome ? outcomeLabels[rule.outcome] : rule.targetQuestionId}`;
}
export function describeCondition(node:ConditionExpression):string {
 if(node.op==='not')return `不满足（${describeCondition(node.children[0])}）`;
 if(node.op==='all'||node.op==='any')return `（${node.children.map(describeCondition).join(node.op==='all'?' 且 ':' 或 ')}）`;
 const label={eq:'等于',ne:'不等于',in:'包含',not_in:'不包含',gt:'大于',gte:'大于等于',lt:'小于',lte:'小于等于',answered:'已作答',not_answered:'未作答'}[node.op];
 return `${node.questionId} ${label} ${['answered','not_answered'].includes(node.op)?'':Array.isArray(node.value)?node.value.join(' / '):node.value??''}`;
}
