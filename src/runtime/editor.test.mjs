import {test} from 'node:test';
import assert from 'node:assert/strict';
import {changeRuleAction,parseConditionValue,placeContentBlock,contentBlockToQuestion} from './editor.ts';
import {evaluateSurvey,validateAnswer} from './survey.ts';
test('changing terminal rule to a jump clears terminal state and stale target',()=>{
 const original={action:'terminate',outcome:'screenout',targetQuestionId:'SCREENOUT',when:{op:'eq',questionId:'q1',value:'a',children:[]}};
 const changed=changeRuleAction(original,'jump_to');
 assert.equal(changed.outcome,null);assert.equal(changed.targetQuestionId,'');assert.equal(original.outcome,'screenout');
 changed.targetQuestionId='q3';
 const questions=[{id:'q1',type:'single_choice',options:[{id:'a',code:'a',label:'A'}],logicRules:[changed]},{id:'q2',type:'text'},{id:'q3',type:'text'}];
 const result=evaluateSurvey(questions,{q1:'a'});assert.equal(result.outcome,null);assert.deepEqual(result.active.map(q=>q.id),['q1','q3']);
 for(const action of ['show','hide','terminate']){const next=changeRuleAction(original,action);assert.equal(next.outcome,null);assert.equal(next.targetQuestionId,'');}
});
test('numeric in/not_in values remain a list, preserving input without NaN or silent null',()=>{
 const valid=parseConditionValue('1,2.00',true,true);assert.deepEqual(valid.value,['1','2.00']);assert.equal(valid.error,'');assert.equal(JSON.stringify(valid.value),'["1","2.00"]');
 const invalid=parseConditionValue('1,nope',true,true);assert.deepEqual(invalid.value,['1','nope']);assert.ok(invalid.error);assert.ok(!JSON.stringify(invalid).includes('null'));
 assert.ok(parseConditionValue('1,,2',true,true).error);
 assert.deepEqual(parseConditionValue('a,b',false,true).value,['a','b']);
 assert.equal(parseConditionValue('2.5',true,false).value,2.5);
});
test('matrix multiple selection limits apply separately to every row',()=>{
 const matrix={id:'m',type:'matrix',matrixType:'multiple',isRequired:true,minSelect:1,maxSelect:1,rows:[{id:'r1',label:'第一行'},{id:'r2',label:'第二行'}],columns:[{id:'a'},{id:'b'}]};
 assert.ok(validateAnswer(matrix,{r1:['a','b'],r2:['a']}).some(e=>e.includes('第一行')&&e.includes('最多')));
 assert.ok(validateAnswer({...matrix,minSelect:2,maxSelect:2},{r1:['a'],r2:['a','b']}).some(e=>e.includes('第一行')&&e.includes('至少')));
 assert.deepEqual(validateAnswer(matrix,{r1:['a'],r2:['b']}),[]);
});
test('optional matrices permit unanswered rows and cells but enforce answered row limits',()=>{
 const matrix={id:'m',type:'matrix',isRequired:false,rows:[{id:'r1',label:'第一行'},{id:'r2',label:'第二行'}],columns:[{id:'a'},{id:'b'}]};
 assert.deepEqual(validateAnswer({...matrix,matrixType:'single'},{r1:'a'}),[]);
 assert.deepEqual(validateAnswer({...matrix,matrixType:'multiple',minSelect:1,maxSelect:1},{r1:['a']}),[]);
 assert.ok(validateAnswer({...matrix,matrixType:'multiple',minSelect:2},{r1:['a']}).length);
 assert.deepEqual(validateAnswer({...matrix,matrixType:'text'},{r1:{a:'已有内容'}}),[]);
 assert.ok(validateAnswer({...matrix,matrixType:'text',isRequired:true},{r1:{a:'已有内容'}}).length);
});
test('runtime blocks stale outcomes even for an externally edited rule',()=>{
 const q={id:'q1',type:'single_choice',options:[{id:'a',code:'a'}],logicRules:[{action:'jump_to',targetQuestionId:'q2',outcome:'screenout',condition:'equals',conditionValue:'a'}]};
 assert.ok(evaluateSurvey([q,{id:'q2',type:'text'}],{q1:'a'}).errors.length);
 q.logicRules[0]={action:'show',targetQuestionId:'SCREENOUT',outcome:'screenout',condition:'equals',conditionValue:'a'};
 assert.ok(evaluateSurvey([q],{q1:'a'}).errors.some(e=>e.includes('显示')));
});
test('explicit content placement preserves previous text and source links without duplicate wording',()=>{
 const survey={title:'原稿',questions:[],totalQuestions:0,welcomeText:'已有开场',contentBlocks:[{id:'b',kind:'unclassified',text:'新增介绍',audience:'interviewer',sourceIds:['p3']}]};
 const first=placeContentBlock(survey,'b','introduction');
 assert.equal(first.welcomeText,'已有开场\n\n新增介绍');assert.deepEqual(first.contentBlocks[0].sourceIds,['p3']);assert.equal(first.contentBlocks[0].kind,'introduction');
 assert.equal(placeContentBlock(first,'b','introduction').welcomeText,first.welcomeText);
 assert.equal(survey.welcomeText,'已有开场');assert.equal(survey.contentBlocks[0].kind,'unclassified');
 assert.equal(placeContentBlock(survey,'b','closing').endText,'新增介绍');
 const converted=contentBlockToQuestion(first,'b','instruction');assert.equal(converted.welcomeText,'已有开场');assert.equal(converted.questions[0].title,'新增介绍');
});
test('content conversion keeps all wording and source IDs and removes duplicate block',()=>{
 const survey={title:'原稿',questions:[],totalQuestions:0,contentBlocks:[{id:'b',kind:'unclassified',text:'原文第一行\n第二行',audience:'interviewer',sourceIds:['p3','cell7']}]};
 const next=contentBlockToQuestion(survey,'b','new-description');
 assert.equal(next.questions[0].title,survey.contentBlocks[0].text);assert.equal(next.questions[0].rawText,survey.contentBlocks[0].text);assert.deepEqual(next.questions[0].sourceIds,['p3','cell7']);assert.equal(next.questions[0].audience,'interviewer');assert.equal(next.questions[0].type,'description');assert.equal(next.contentBlocks.length,0);assert.equal(next.totalQuestions,1);assert.equal(survey.contentBlocks.length,1);
});
