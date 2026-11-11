import type {ConditionExpression,LogicRule,QuestionnaireData,Question} from '../types/questionnaire.ts';
import {numeric} from './conditions.ts';

/** Actions have different destination semantics. Never carry a terminal outcome into a jump. */
export function changeRuleAction(rule:LogicRule,action:LogicRule['action']):LogicRule {
 return {...rule,action,targetQuestionId:'',outcome:null};
}

/** Preserve invalid text for correction; never serialize NaN as a misleading JSON null. */
export function parseConditionValue(raw:string,isNumeric:boolean,isList:boolean):{value:ConditionExpression['value'];error:string} {
 if(isList) {
  const values=raw.split(',').map(value=>value.trim());
  if(values.some(value=>!value))return {value:values,error:'比较值列表不能包含空项，请用英文逗号分隔。'};
  if(isNumeric)try{values.forEach(numeric);}catch(e){return {value:values,error:e instanceof Error?e.message:String(e)};}
  return {value:values,error:''};
 }
 if(isNumeric&&raw.trim())try{return {value:numeric(raw),error:''};}catch(e){return {value:raw,error:e instanceof Error?e.message:String(e)};}
 return {value:raw,error:''};
}

/** Explicit editorial actions only: retain the source block as a classified trace. */
export function placeContentBlock(survey:QuestionnaireData,id:string,kind:'introduction'|'closing'):QuestionnaireData {
 const block=survey.contentBlocks?.find(item=>item.id===id);
 if(!block)return survey;
 const key=kind==='introduction'?'welcomeText':'endText';
 const existing=survey[key]||'',incoming=block.text.trim();
 const text=!incoming||existing.includes(incoming)?existing:existing?`${existing}\n\n${block.text}`:block.text;
 return {...survey,[key]:text,contentBlocks:survey.contentBlocks!.map(item=>item.id===id?{...item,kind,audience:'respondent',sourceIds:[...item.sourceIds]}:item)};
}

/** Moving content to an instruction question preserves its audience and provenance. */
export function contentBlockToQuestion(survey:QuestionnaireData,id:string,questionId:string):QuestionnaireData {
 const block=survey.contentBlocks?.find(item=>item.id===id);
 if(!block)return survey;
 const question:Question={id:questionId,number:Math.max(0,...survey.questions.map(q=>q.number||0))+1,type:'description',title:block.text,rawText:block.text,isRequired:false,requiredSource:'explicit',audience:block.audience,role:'research',sourceIds:[...block.sourceIds],options:[],logicRules:[]};
 const questions=[...survey.questions,question];
 const result={...survey,questions,totalQuestions:questions.length,contentBlocks:survey.contentBlocks!.filter(item=>item.id!==id)};
 if(block.kind==='introduction'||block.kind==='closing') {
  const key=block.kind==='introduction'?'welcomeText':'endText',current=survey[key]||'',text=block.text;
  if(current===text)result[key]='';
  else if(current.endsWith(`\n\n${text}`))result[key]=current.slice(0,-text.length-2);
  else if(current.startsWith(`${text}\n\n`))result[key]=current.slice(text.length+2);
  else result[key]=current.replace(`\n\n${text}\n\n`,'\n\n');
 }
 return result;
}
