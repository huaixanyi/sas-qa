import type {Question,QuestionOption,LogicRule,Outcome} from '../types/questionnaire.ts';
import {ruleCondition,validateCondition,resolveQuestion,leaves,evaluateCondition} from './conditions.ts';
const terminals:Record<string,Outcome>={TERMINATE:'screenout',END:'screenout',SCREENOUT:'screenout',Q10003:'screenout','结束访问':'screenout','终止访问':'screenout',SUCCESS:'success',Q10002:'success',OVERQUOTA:'overquota',Q10004:'overquota',REFUSAL:'refusal',CALLBACK:'callback'};
const outcomeFor=(rule:LogicRule)=>rule.outcome || terminals[rule.targetQuestionId.toUpperCase()] || null;
function effectiveRules(q:Question):LogicRule[] {
 const rules=[...(q.logicRules || [])];
 for(const option of q.options || []) {
  const outcome=option.outcome || terminals[(option.jumpTo||'').toUpperCase()] || (option.isTerminate?'screenout':null);
  const target=outcome?outcome.toUpperCase():option.jumpTo;
  if(target && !rules.some(r=>!r.when && (r.condition||'equals')==='equals' && [option.id,option.code].includes(String(r.conditionValue)) && (outcome?outcomeFor(r)===outcome:r.targetQuestionId===target))) rules.push({targetQuestionId:target,action:outcome?'terminate':'jump_to',outcome,condition:'equals',conditionValue:option.code});
 }
 return rules;
}
export function flowErrors(questions:Question[]):string[] {
 const errors:string[]=[];
 for(const [index,q] of questions.entries()) {
  if([...(q.options||[]),...(q.rows||[]),...(q.columns||[])].some(option=>/(?:详见|参见|见)\s*(?:附件|附表).*?(?:型号|列表)/.test(option.label))) errors.push(`${q.id} 的附件型号列表尚未展开，请补齐真实选项后预览`);
  for(const [location,options] of [['options',q.options],['rows',q.rows],['columns',q.columns]] as const) for(const option of options || []) if(option.visibleWhen) try {
   if(location!=='options' || !['single_choice','multiple_choice'].includes(q.type)) throw new Error(`${q.id} 的选项显隐仅支持普通单选或多选选项，不支持矩阵行列或其他题型`);
   validateCondition(option.visibleWhen,questions);
   for(const leaf of leaves(option.visibleWhen)) {
    const source=resolveQuestion(questions,leaf.questionId!);
    if(questions.indexOf(source)>=index) throw new Error(`${q.id} 的选项显隐条件必须引用严格位于本题之前的题目`);
    if(source.type==='text' && !['answered','not_answered'].includes(leaf.op)) throw new Error(`${q.id} 的选项显隐尚不支持文本比较条件`);
   }
  } catch(e) {errors.push(e instanceof Error?e.message:String(e));}
  const routes=new Map<string,string>();
  for(const rule of effectiveRules(q)) try {
   const node=ruleCondition(q,rule);validateCondition(node,questions);const outcome=outcomeFor(rule);
   if(rule.outcome && terminals[rule.targetQuestionId.toUpperCase()]!==rule.outcome)throw new Error('结束状态与目标不一致；修改为跳题或显隐时请清除旧结束状态');
   if(outcome && (rule.action==='show'||rule.action==='hide'))throw new Error('显示／隐藏规则不能带结束状态');
   if(rule.action==='terminate' && !outcome) throw new Error('结束规则必须指定明确结束状态');
   let limit=index,target:Question|undefined;
   if(rule.action==='show'||rule.action==='hide') {target=resolveQuestion(questions,rule.targetQuestionId);limit=questions.indexOf(target)-1;if(questions.indexOf(target)<=index)throw new Error('显示/隐藏目标必须位于规则挂载题之后');}
   else if(!outcome) {target=resolveQuestion(questions,rule.targetQuestionId);if(questions.indexOf(target)<=index)throw new Error('跳转目标必须为后续题目，不能形成回跳或循环');}
   for(const leaf of leaves(node)) {const source=resolveQuestion(questions,leaf.questionId!);if(questions.indexOf(source)>limit)throw new Error(`条件依赖尚未作答的后续题目：${source.code || source.id}`);}
   if(rule.action==='jump_to'||rule.action==='terminate') {const key=JSON.stringify(node),destination=outcome || target!.id;if(routes.has(key)&&routes.get(key)!==destination)throw new Error('相同条件触发不同跳转或结束状态。');routes.set(key,destination);}
  } catch(e) {errors.push(e instanceof Error?e.message:String(e));}
 }
 return errors;
}
export function runFlow(questions:Question[],answers:Record<string,unknown>,mode:'cati'|'cawi'='cati') {
 const errors=flowErrors(questions),active:Question[]=[],activeAnswers:Record<string,unknown>={},visibleOptions:Record<string,QuestionOption[]>={};let outcome:Outcome|null=null;
 if(errors.length)return {active,answers:activeAnswers,visibleOptions,outcome,errors};
 const displays=new Map<string,{owner:Question;rule:LogicRule}[]>();
 for(const owner of questions)for(const rule of effectiveRules(owner))if(rule.action==='show'||rule.action==='hide') {const id=resolveQuestion(questions,rule.targetQuestionId).id;displays.set(id,[...(displays.get(id)||[]),{owner,rule}]);}
 let index=0;
 while(index<questions.length) {
  const q=questions[index++];
  if(q.isHidden||q.isSilentRecord||q.audience==='system'||(mode==='cawi'&&q.audience==='interviewer'))continue;
  let allowed=true;
  try {for(const {owner,rule} of displays.get(q.id)||[]) {const matched=evaluateCondition(ruleCondition(owner,rule),questions,activeAnswers)===true;if((rule.action==='show'&&!matched)||(rule.action==='hide'&&matched))allowed=false;}}
  catch(e){errors.push(e instanceof Error?e.message:String(e));break;}
  if(!allowed)continue;
  active.push(q);
  if(q.type==='single_choice'||q.type==='multiple_choice') {
   visibleOptions[q.id]=(q.options || []).filter(option=>!option.visibleWhen || evaluateCondition(option.visibleWhen,questions,activeAnswers)===true);
   activeAnswers[q.id]=sanitizeVisibleAnswer(q,answers[q.id],visibleOptions[q.id]);
  } else activeAnswers[q.id]=answers[q.id];
  const destinations=new Map<string,{kind:'end'|'jump';target:string}>();
  for(const rule of effectiveRules(q)) {
   if(rule.action==='show'||rule.action==='hide')continue;
   try {if(evaluateCondition(ruleCondition(q,rule),questions,activeAnswers)===true) {const terminal=outcomeFor(rule),kind=terminal?'end':'jump',target=terminal||resolveQuestion(questions,rule.targetQuestionId).id;destinations.set(`${kind}:${target}`,{kind,target});}}
   catch(e){errors.push(e instanceof Error?e.message:String(e));}
  }
  if(destinations.size>1){errors.push(`${q.id} 同时触发不同跳转或结束状态，请修正规则。`);break;}
  if(destinations.size) {const {kind,target}=[...destinations.values()][0];if(kind==='end'){outcome=target as Outcome;break;}index=questions.findIndex(item=>item.id===target);}
 }
 return {active,answers:activeAnswers,visibleOptions,outcome,errors};
}

export function sanitizeVisibleAnswer(q:Question,answer:unknown,options:QuestionOption[]):unknown {
 if(!['single_choice','multiple_choice'].includes(q.type))return answer;
 const hidden=(q.options || []).filter(option=>!options.includes(option));
 const isHidden=(value:unknown)=>hidden.some(option=>[option.id,option.code,option.sourceCode].filter(v=>v!=null).includes(String(value)));
 return Array.isArray(answer)?answer.filter(value=>!isHidden(value)):isHidden(answer)?undefined:answer;
}
