import test from 'node:test';
import assert from 'node:assert/strict';
import { pipeQuestion } from './piping.ts';
import { runFlow } from './flow.ts';
const option=(id,code,label,hasInput=false)=>({id,code,label,hasInput});
const source=(extra={})=>({id:'stable',code:'AS4',type:'text',title:'Source',...extra});
const target=(extra={})=>({id:'target',type:'text',title:'Hello 【插入AS4题答案】',...extra});
const run=(s,t=target(),answers={stable:'World'},attached={})=>pipeQuestion(t,[s,t],answers,attached);
test('legacy placeholders render all display fields without modifying question',()=>{
 const t=target({description:'（插入 AS4 答案）',options:[option('o','1','[插入AS4答案]')]});
 const r=run(source(),t);assert.equal(r.question.title,'Hello World');assert.equal(r.question.description,'World');assert.equal(r.question.options[0].label,'World');assert.match(t.title,/插入/);
});
test('empty active answers do not expose stale attached input',()=>{
 const r=run(source({type:'single_choice',options:[option('o','1','Other',true)]}),target(),{}, {stable:{o:'stale'}});
 assert.equal(r.question.title,'Hello ');assert.ok(r.warnings.length);
});
test('single option labels and attached input use selected aliases',()=>{
 const s=source({type:'single_choice',options:[option('o','1','Other',true)]});
 assert.equal(run(s,target(),{stable:'1'},{stable:{o:'Paris'}}).question.title,'Hello Paris');
});
test('explicit option input is empty when not selected',()=>{
 const t=target({title:'{value}',textBindings:[{placeholder:'{value}',sourceQuestionId:'AS4',valueType:'option_input',optionCode:'1'}]});
 assert.equal(run(source({type:'multiple_choice',options:[option('o','1','Other',true)]}),t,{stable:[]},{stable:{o:'stale'}}).question.title,'');
});
test('reject ambiguous, later, unsupported and conflicting references',()=>{
 for(const s of [source({type:'multiple_choice'}),source({type:'single_choice',options:[option('o','1','A'),option('1','2','B')]})]) assert.ok(run(s,target(),{stable:'1'}).warnings.length);
 const s=source(),t=target();assert.equal(pipeQuestion(t,[t,s],{stable:'x'}).question.title,t.title);
 assert.equal(pipeQuestion(t,[s,source({id:'second'}),t],{stable:'x'}).question.title,t.title);
 const c=target({textBindings:[{placeholder:'【插入AS4题答案】',sourceQuestionId:'AS4'},{placeholder:'【插入AS4题答案】',sourceQuestionId:'missing'}]});assert.equal(run(s,c).question.title,c.title);
});
test('matrix single row uses stable row and column IDs',()=>{
 const s=source({type:'matrix',matrixType:'single',rows:[option('row-id','R','Row')],columns:[option('col-id','C','Yes')]});
 const t=target({title:'{r}',textBindings:[{placeholder:'{r}',sourceQuestionId:'stable',valueType:'row_answer',rowCode:'R'}]});
 assert.equal(run(s,t,{stable:{'row-id':'col-id'}}).question.title,'Yes');
});
test('score labels and zero match exported labels',()=>assert.equal(run(source({type:'nps'}),target(),{stable:0}).question.title,'Hello 0分'));
test('literal one-pass insertion does not recursively evaluate user text',()=>{
 assert.equal(run(source(),target(),{stable:'【插入AS4题答案】<script>x</script>'}).question.title,'Hello 【插入AS4题答案】<script>x</script>');
});
test('explicit option label is static even when no active answer exists',()=>{
 const t=target({title:'{o}',textBindings:[{placeholder:'{o}',sourceQuestionId:'AS4',valueType:'option_label',optionCode:'1'}]});
 assert.equal(run(source({type:'multiple_choice',options:[option('o','1','Label')]}),t,{}).question.title,'Label');
});
test('irrelevant selectors and overlapping placeholders retain original text',()=>{
 const t=target({title:'{x}',textBindings:[{placeholder:'{x}',sourceQuestionId:'AS4',optionCode:'1'}]});
 assert.equal(run(source(),t).question.title,'{x}');
 const overlap=target({title:'{x}',textBindings:[{placeholder:'{x}',sourceQuestionId:'AS4'},{placeholder:'x',sourceQuestionId:'AS4'}]});
 assert.equal(run(source(),overlap).question.title,'{x}');
});
test('source labels with nested placeholders stay unresolved',()=>{
 const t=target(),s=source({type:'single_choice',options:[option('o','1','【插入AS4题答案】')]});
 const r=run(s,t,{stable:'o'});assert.equal(r.question.title,t.title);assert.ok(r.warnings.length);
});
test('flow sanitized answers prevent hidden answer and open input disclosure',()=>{
 const s=source({isHidden:true,type:'single_choice',options:[option('o','1','Other',true)]}),t=target();
 const state=runFlow([s,t],{stable:'o'},'cati');
 assert.equal(pipeQuestion(t,[s,t],state.answers,{stable:{o:'secret'}}).question.title,'Hello ');
});
test('rows and columns interpolate and unsupported matrix variants retain markers',()=>{
 const t=target({rows:[option('r','R','【插入AS4题答案】')],columns:[option('c','C','【插入AS4题答案】')]});
 const r=run(source(),t);assert.equal(r.question.rows[0].label,'World');assert.equal(r.question.columns[0].label,'World');
 for(const matrixType of ['multiple','text']) {
  const bound=target({title:'{r}',textBindings:[{placeholder:'{r}',sourceQuestionId:'AS4',valueType:'row_answer',rowCode:'R'}]});
  assert.equal(run(source({type:'matrix',matrixType,rows:[option('r','R','Row')]}),bound).question.title,'{r}');
 }
});
test('unselected or unanswered dynamic source labels block whole bindings',()=>{
 const s=source({type:'single_choice',options:[option('a','1','Static'),option('b','2','【插入AS4题答案】')]});
 for (const answer of [undefined,'a']) {
  const r=run(s,target(),{stable:answer});assert.equal(r.question.title,target().title);assert.ok(r.blockingErrors.length);
 }
 const matrix=source({type:'matrix',rows:[option('r','R','Row')],columns:[option('a','1','Static'),option('b','2','【插入AS4题答案】')]});
 const t=target({title:'{r}',textBindings:[{placeholder:'{r}',sourceQuestionId:'AS4',valueType:'row_answer',rowCode:'R'}]});
 assert.ok(run(matrix,t,{}).blockingErrors.length);
});
test('empty answers warn without blocking; invalid and empty-selector conflicts block',()=>{
 const r=run(source(),target(),{});assert.ok(r.warnings.length);assert.deepEqual(r.blockingErrors,[]);
 const t=target({title:'{x}',textBindings:[{placeholder:'{x}',sourceQuestionId:'AS4'},{placeholder:'{x}',sourceQuestionId:'AS4',optionCode:''}]});
 const invalid=run(source(),t);assert.equal(invalid.question.title,'{x}');assert.ok(invalid.blockingErrors.length);
});
