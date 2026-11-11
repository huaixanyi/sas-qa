import {test} from 'node:test';
import assert from 'node:assert/strict';
import {runFlow} from './flow.ts';
import {validateAnswer,syncFlowAnswers} from './survey.ts';
import {computed,reactive,watch} from 'vue';
const leaf=(questionId,value)=>({op:'in',questionId,value,children:[]});
const option=(code,extra={})=>({id:`o${code}`,code,sourceCode:`s${code}`,label:code,...extra});
const q=(id,options,extra={})=>({id,code:id,number:1,title:id,type:'single_choice',isRequired:true,options:options.map(value=>typeof value==='string'?option(value):value),...extra});
const fixture=()=>[
 q('AS3',['2','3','4','5','6']),q('AS7',['brand','other'],{type:'multiple_choice'}),
 q('AS8',[option('a',{visibleWhen:{op:'all',children:[leaf('AS7',['brand']),leaf('AS3',['2','3'])]},isTerminate:true}),option('b',{visibleWhen:{op:'all',children:[leaf('AS7',['brand']),leaf('AS3',['4','5','6'])]}}),option('999')],{type:'multiple_choice'}),
 q('later',['1'],{logicRules:[{action:'terminate',targetQuestionId:'SUCCESS',when:leaf('AS8',['a'])}]})
];
test('brand AND source group controls individual options, preserving question identity and unconditional 999',()=>{
 const questions=fixture();
 for(const group of ['2','3','4','5','6']) {
  const state=runFlow(questions,{AS3:`o${group}`,AS7:['obrand']});
  assert.deepEqual(state.errors,[]);
  assert.equal(state.active[2],questions[2]);
  assert.deepEqual(state.visibleOptions.AS8.map(o=>o.code),[Number(group)<4?'a':'b','999']);
 }
 for(const answers of [{},{AS3:'o2'},{AS3:'o2',AS7:['oother']}]) assert.deepEqual(runFlow(questions,answers).visibleOptions.AS8.map(o=>o.code),['999']);
});
test('reversed source answers clear hidden aliases before routes and downstream conditions',()=>{
 const questions=fixture();
 for(const value of ['oa','a','sa']) {
  assert.equal(runFlow(questions,{AS3:'o2',AS7:['obrand'],AS8:[value]}).outcome,'screenout');
  const raw={AS3:'o4',AS7:['obrand'],AS8:[value,'o999']};
  const switched=runFlow(questions,raw);
  assert.deepEqual(raw.AS8,[value,'o999']);
  assert.equal(switched.outcome,null);
  assert.deepEqual(switched.answers.AS8,['o999']);
  const switchedBack=runFlow(questions,{...switched.answers,AS3:'o2'});
  assert.equal(switchedBack.outcome,null);
  assert.deepEqual(switchedBack.answers.AS8,['o999']);
 }
 questions[2].type='single_choice';
 assert.equal(runFlow(questions,{AS3:'o4',AS7:['obrand'],AS8:'sa'}).answers.AS8,undefined);
});
test('unknown source, self and future references and unsupported option owners block flow',()=>{
 const textQuestions=fixture();textQuestions[0].type='text';assert.ok(runFlow(textQuestions,{}).errors.length);
 for(const ref of ['missing','AS8','later']) {
  const questions=fixture();questions[2].options[0].visibleWhen=leaf(ref,['a']);
  assert.ok(runFlow(questions,{}).errors.length);
 }
 for(const type of ['rating','ranking','matrix','text']) {
  const questions=fixture();questions[2].type=type;assert.ok(runFlow(questions,{}).errors.length);
 }
 for(const field of ['rows','columns']) {
  const questions=fixture();questions[2][field]=[option('r',{visibleWhen:leaf('AS3',['2'])})];assert.ok(runFlow(questions,{}).errors.length);
 }
});
test('empty visible choices report an explicit validation error even on optional questions',()=>{
 const questions=fixture();questions[2].options.pop();
 const state=runFlow(questions,{});
 assert.deepEqual(state.visibleOptions.AS8,[]);
 assert.match(validateAnswer({...questions[2],isRequired:false,options:state.visibleOptions.AS8},undefined)[0],/没有可选项/);
});
test('missing attachment catalogs block preview instead of accepting placeholder answers',()=>{
 for(const field of ['options','rows','columns']) {
  const questions=fixture();questions[2][field]=[option('stub',{label:'详见附件型号列表'})];
  const state=runFlow(questions,{AS8:['ostub']});
  assert.deepEqual(state.active,[]);assert.match(state.errors.join(' '),/附件型号列表/);
 }
});
test('inactive orphan attachments are removed even without a raw answer key',()=>{
 const questions=fixture();questions[2].isHidden=true;questions[2].options[0].isTerminate=false;questions[3].logicRules=[];
 const answers={AS3:'o2',AS7:['obrand']},attached={AS8:{oa:'stale orphan'}};
 syncFlowAnswers(runFlow(questions,answers),answers,attached);
 assert.deepEqual(attached,{});
});
test('preview synchronous cleanup removes hidden attachments and never restores stale selections',()=>{
 const questions=fixture();
 questions[2].options[0].isTerminate=false;
 questions[3].logicRules=[];
 questions.push(q('matrix',[],{type:'matrix'}),q('rating',[],{type:'rating',maxScore:5}),q('ranking',['1','2'],{type:'ranking'}));
 const answers=reactive({AS3:'o2',AS7:['obrand'],AS8:['oa','o999'],later:'o1',matrix:{r:'c'},rating:3,ranking:['o2','o1']});
 const attached=reactive({AS8:{oa:'old detail',o999:'keep'}});
 const state=computed(()=>runFlow(questions,answers));
 const stop=watch(state,current=>syncFlowAnswers(current,answers,attached),{flush:'sync'});
 answers.AS3='o4';
 assert.deepEqual(answers.AS8,['o999']);assert.deepEqual(attached.AS8,{o999:'keep'});
 answers.AS3='o2';
 assert.deepEqual(answers.AS8,['o999']);assert.deepEqual(attached.AS8,{o999:'keep'});
 assert.equal(answers.later,'o1');assert.deepEqual(answers.matrix,{r:'c'});assert.equal(answers.rating,3);assert.deepEqual(answers.ranking,['o2','o1']);
 stop();
});
