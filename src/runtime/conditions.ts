import type {ConditionExpression,Question,LogicRule} from '../types/questionnaire.ts';
export const filled=(value:unknown):boolean=>value!=null && (typeof value==='string'?!!value.trim():Array.isArray(value)?value.some(filled):typeof value==='object'?Object.values(value).some(filled):true);
export function resolveQuestion(questions:Question[],ref:string):Question {
 const found=questions.filter(q=>q.id===ref || q.code===ref);
 if(found.length!==1) throw new Error(`题目引用不存在或不唯一：${ref}`);
 return found[0];
}
export const ruleCondition=(q:Question,rule:LogicRule):ConditionExpression=>rule.when || {op:({equals:'eq',includes:'in',not_equals:'ne'} as const)[rule.condition || 'equals'],questionId:q.id,value:rule.conditionValue,children:[]};
export const leaves=(node:ConditionExpression):ConditionExpression[]=>(node.children?.length?node.children.flatMap(leaves):[node]);
export function numeric(value:unknown):number {
 if(typeof value==='boolean' || typeof value==='object' || value==null || !String(value).trim() || !Number.isFinite(Number(value))) throw new Error(`无效数值条件：${String(value)}`);
 return Number(value);
}
export function optionCode(q:Question,value:unknown):string {
 const found=new Set((q.options || []).filter(o=>[o.id,o.code,o.sourceCode].includes(String(value))).map(o=>o.code));
 if(found.size>1) throw new Error(`${q.id} 的选项引用不唯一：${String(value)}`);
 if(found.size) return [...found][0];
 if((q.type==='rating'||q.type==='nps') && !q.options?.length) {
  const low=q.minScore??(q.type==='nps'?0:1),high=q.maxScore??(q.type==='nps'?10:null),n=numeric(value);
  if(high!=null && Number.isInteger(n) && n>=low && n<=high) return String(n);
 }
 throw new Error(`${q.id} 的条件引用了不存在的选项：${String(value)}`);
}
export function validateCondition(node:ConditionExpression,questions:Question[]):void {
 if(['all','any','not'].includes(node.op)) {
  if(!node.children?.length || (node.op==='not' && node.children.length!==1) || node.questionId!=null || node.value!=null) throw new Error('条件组不能为空，且 not 必须仅有一个子条件');
  node.children.forEach(child=>validateCondition(child,questions));return;
 }
 if(!node.questionId || node.children?.length) throw new Error('叶条件必须引用题目且不能包含子条件');
 const q=resolveQuestion(questions,node.questionId);
 if(q.type==='description' || q.isHidden || q.isSilentRecord || q.audience==='system') throw new Error(`${q.id} 不能作为当前执行器的答题条件来源`);
 if(node.op==='answered' || node.op==='not_answered') return;
 if(node.value==null) throw new Error('比较条件缺少值');
 if(q.type==='matrix') throw new Error(`${q.id} 的矩阵逐格条件尚未支持，请保留为待核对规则`);
 const values=Array.isArray(node.value)?node.value:[node.value];
 if(!values.length) throw new Error('条件值列表不能为空');
 if(['gt','gte','lt','lte'].includes(node.op) && (q.type!=='number_input' || values.length!==1)) throw new Error('大小比较目前仅支持数值题的单个数值');
 for(const value of values) {if(q.type==='number_input') numeric(value);else if(q.type!=='text') optionCode(q,value);}
}
export function evaluateCondition(node:ConditionExpression,questions:Question[],answers:Record<string,unknown>):boolean|null {
 if(['all','any','not'].includes(node.op)) {
  const values=node.children.map(child=>evaluateCondition(child,questions,answers));
  if(node.op==='not') return values[0]===null?null:!values[0];
  if(node.op==='all') return values.includes(false)?false:values.includes(null)?null:true;
  return values.includes(true)?true:values.includes(null)?null:false;
 }
 const q=resolveQuestion(questions,node.questionId!);const answer=answers[q.id],present=filled(answer);
 if(node.op==='answered') return present;if(node.op==='not_answered')return !present;if(!present)return null;
 const values=Array.isArray(node.value)?node.value:[node.value];let found=false;
 if(q.type==='number_input') {
  const actual=numeric(answer),expected=values.map(numeric);
  if(node.op==='gt')return actual>expected[0];if(node.op==='gte')return actual>=expected[0];if(node.op==='lt')return actual<expected[0];if(node.op==='lte')return actual<=expected[0];found=expected.includes(actual);
 } else if(q.type==='text') found=values.map(String).includes(String(answer));
 else {const selected=(Array.isArray(answer)?answer:[answer]).map(v=>optionCode(q,v));found=values.some(v=>selected.includes(optionCode(q,v)));}
 return node.op==='ne'||node.op==='not_in'?!found:found;
}
