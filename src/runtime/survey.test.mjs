import { test } from 'node:test';
import assert from 'node:assert/strict';
import { evaluateSurvey, validateAnswer, toggleOption, moveRanking, isLegacySurvey, scoreValues } from './survey.ts';
const q = (id, extra = {}) => ({id, number:1, type:'single_choice', title:id, isRequired:true, options:[{id:'a',code:'A',label:'Yes'},{id:'b',code:'B',label:'No'}], ...extra});
test('show/hide and negation ignore unanswered and inactive answers', () => {
 const questions = [q('one',{logicRules:[{condition:'equals',conditionValue:'A',action:'show',targetQuestionId:'two'}]}), q('two',{logicRules:[{condition:'not_equals',conditionValue:'A',action:'terminate',targetQuestionId:'END'}]}),q('three')];
 assert.deepEqual(evaluateSurvey(questions,{one:'b',two:'b'}).active.map(x=>x.id),['one','three']);
 assert.equal(evaluateSurvey(questions,{}).outcome,null);
 assert.equal(evaluateSurvey(questions,{one:'a',two:'b'}).outcome,'screenout');
});
test('multiple show constraints require all active sources and hide always wins',()=>{
 const rule=(action)=>({action,condition:'equals',conditionValue:'A',targetQuestionId:'target'});
 const questions=[q('first',{logicRules:[rule('show')]}),q('second',{logicRules:[rule('show')]}),q('third',{logicRules:[rule('hide')]}),q('target')];
 const visible=answers=>evaluateSurvey(questions,answers).active.some(q=>q.id==='target');
 assert.equal(visible({first:'a',second:'b'}),false);
 assert.equal(visible({first:'a',second:'a'}),true);
 assert.equal(visible({first:'a',second:'a',third:'a'}),false);
 questions[0].isHidden=true;
 assert.equal(visible({first:'a',second:'a'}),false);
});
test('forward jumps remove skipped answers and each terminal outcome stops flow', () => {
 const questions=[q('one',{logicRules:[{condition:'includes',conditionValue:['A'],action:'jump_to',targetQuestionId:'three'}]}),q('two'),q('three')];
 assert.deepEqual(evaluateSurvey(questions,{one:['a'],two:'a'}).active.map(x=>x.id),['one','three']);
 for(const outcome of ['success','screenout','overquota','refusal','callback']) {
  assert.equal(evaluateSurvey([q('one',{options:[{id:'a',code:'A',label:'x',outcome}]}),q('two')],{one:'a'}).outcome,outcome);
  assert.equal(evaluateSurvey([q('one',{options:[{id:'a',code:'A',label:'x',outcome}]}),q('two')],{one:'a'}).active.length,1);
 }
});
test('validation includes zero scores, ranges, matrix, exclusive choices and ranking support',()=>{
 assert.deepEqual(validateAnswer(q('n',{type:'nps',options:[],minScore:0,maxScore:10}),0),[]);
 assert.ok(validateAnswer(q('n',{type:'number_input',minValue:2}),1).length);
 assert.ok(validateAnswer(q('m',{type:'matrix',rows:[{id:'r'}],columns:[{id:'c'}]}),{}).length);
 const multi=q('x',{type:'multiple_choice',minSelect:2,options:[{id:'a',code:'A',label:'A'},{id:'b',code:'B',label:'B',isExclusive:true}]});
 assert.deepEqual(toggleOption(multi,['a'],'b'),['b']);
 assert.ok(validateAnswer(multi,['a','b']).length);
 assert.deepEqual(validateAnswer(q('r',{type:'ranking'}),['a','b']),[]);
});
test('rating and NPS preserve explicit source options instead of inventing numeric choices',()=>{
 for(const type of ['rating','nps']) {
  const question=q('score',{type,options:[{id:'bad',code:'1',label:'不满意'},{id:'good',code:'9',label:'满意'}]});
  assert.deepEqual(validateAnswer(question,'good'),[]);
  assert.ok(validateAnswer(question,5).length);
  assert.deepEqual(scoreValues(question),[]);
 }
 const missing=q('score',{type:'rating',options:[],isRequired:false});
 assert.ok(validateAnswer(missing,undefined).length);
 assert.deepEqual(scoreValues(missing),[]);
 assert.deepEqual(scoreValues(q('nps',{type:'nps',options:[]})),[0,1,2,3,4,5,6,7,8,9,10]);
 assert.deepEqual(scoreValues(q('rating',{type:'rating',options:[],minScore:0,maxScore:2})),[0,1,2]);
});
test('legacy preview blocks missing metadata and missing parser provenance',()=>{
 for(const metadata of [undefined,null,{}, {parserMode:'legacy'}]) assert.equal(isLegacySurvey({metadata}),true);
 for(const parserMode of ['llm','heuristics','fallback']) assert.equal(isLegacySurvey({metadata:{parserMode}}),false);
});
test('references resolve original question codes and source option codes',()=>{
 const first=q('one',{options:[{id:'a',code:'A',sourceCode:'01',label:'yes'}],logicRules:[{condition:'equals',conditionValue:'01',action:'jump_to',targetQuestionId:'S3'}]});
 assert.deepEqual(evaluateSurvey([first,q('two'),q('three',{code:'S3'})],{one:'a'}).active.map(x=>x.id),['one','three']);
 first.logicRules[0].action='show';
 assert.deepEqual(evaluateSurvey([first,q('three',{code:'S3'})],{}).active.map(x=>x.id),['one']);
 assert.deepEqual(evaluateSurvey([first,q('three',{code:'S3'})],{one:'a'}).active.map(x=>x.id),['one','three']);
});
test('backward visibility targets are explicit errors without hiding prior questions',()=>{
 for(const action of ['show','hide']) {
  const result=evaluateSurvey([q('one'),q('two',{logicRules:[{action,condition:'equals',conditionValue:'A',targetQuestionId:'one'}]})],{two:'a'});
  assert.ok(result.errors.length);
  assert.deepEqual(result.active,[]);
 }
});
test('additional terminal aliases follow backend outcomes',()=>{
 for(const target of ['SCREENOUT','Q10003','结束访问','终止访问']) assert.equal(evaluateSurvey([q('one',{options:[{id:'a',code:'A',label:'end',jumpTo:target}]}),q('two')],{one:'a'}).outcome,'screenout');
});
test('blank required text and malformed choice values fail; optional empty matrix is omitted',()=>{
 assert.ok(validateAnswer(q('text',{type:'text'}),'   \n ').length);
 assert.ok(validateAnswer(q('one'),['a','b']).length);
 assert.deepEqual(validateAnswer(q('m',{type:'matrix',isRequired:false,rows:[{id:'r'}],columns:[{id:'c'}]}),{}),[]);
 assert.deepEqual(validateAnswer(q('m',{type:'matrix',isRequired:false,rows:[{id:'r'}],columns:[{id:'c'}]}),{r:''}),[]);
});
test('ranking requires each option exactly once in answer order',()=>{
 const ranking=q('r',{type:'ranking'});
 assert.deepEqual(validateAnswer(ranking,['b','a']),[]);
 assert.ok(validateAnswer(ranking,['a','a']).length);
 assert.ok(validateAnswer(ranking,['a']).length);
 assert.ok(validateAnswer(ranking,'a').length);
 assert.deepEqual(moveRanking(['a','b','c'],2,-1),['a','c','b']);
 assert.deepEqual(moveRanking(['a','b'],0,-1),['a','b']);
});
test('hidden/system/interviewer questions never reach web respondents',()=>{
 const questions=[q('a',{isHidden:true}),q('b',{audience:'system'}),q('c',{audience:'interviewer'}),q('d')];
 assert.deepEqual(evaluateSurvey(questions,{},'cawi').active.map(x=>x.id),['d']);
});
test('hide rules, legacy terminal destinations and invalid jumps remain explicit',()=>{
 const hide=q('one',{logicRules:[{condition:'equals',conditionValue:'B',action:'hide',targetQuestionId:'two'}]});
 assert.deepEqual(evaluateSurvey([hide,q('two')],{one:'b',two:'a'}).active.map(x=>x.id),['one']);
 for(const [target,outcome] of Object.entries({END:'screenout',TERMINATE:'screenout',SUCCESS:'success',Q10002:'success',OVERQUOTA:'overquota',Q10004:'overquota',REFUSAL:'refusal',CALLBACK:'callback'})) {
  assert.equal(evaluateSurvey([q('one',{logicRules:[{condition:'equals',conditionValue:'A',action:'jump_to',targetQuestionId:target}]}),q('two')],{one:'a'}).outcome,outcome);
 }
 assert.ok(evaluateSurvey([q('one',{logicRules:[{condition:'equals',conditionValue:'A',action:'jump_to',targetQuestionId:'missing'}]})],{one:'a'}).errors.length);
});
test('callback attachment, matrix rows and selection bounds are validated',()=>{
 const callback=q('call',{options:[{id:'later',code:'3',label:'later',hasInput:true,outcome:'callback'}]});
 assert.ok(validateAnswer(callback,'later').length);
 assert.deepEqual(validateAnswer(callback,'later',{later:'明日 10:00'}),[]);
 const matrix=q('matrix',{type:'matrix',rows:[{id:'r1'},{id:'r2'}],columns:[{id:'c'}]});
 assert.ok(validateAnswer(matrix,{r1:'c'}).length);
 assert.deepEqual(validateAnswer(matrix,{r1:'c',r2:'c'}),[]);
 assert.ok(validateAnswer(q('multi',{type:'multiple_choice',maxSelect:1}),['a','b']).length);
 assert.ok(validateAnswer(q('multi',{type:'multiple_choice',minSelect:2}),['a']).length);
 assert.ok(validateAnswer(q('num',{type:'number_input',maxValue:10}),11).length);
});
