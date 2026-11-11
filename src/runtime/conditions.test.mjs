import {test} from 'node:test';
import assert from 'node:assert/strict';
import {evaluateCondition} from './conditions.ts';
import {evaluateSurvey,validateAnswer} from './survey.ts';
import {readFileSync} from 'node:fs';
const q=(id,extra={})=>({id,code:id.toUpperCase(),number:1,title:id,type:'single_choice',isRequired:true,options:[{id:'a',code:'1',sourceCode:'A',label:'是'},{id:'b',code:'2',label:'否'}],...extra});
const leaf=(op,questionId,value=null)=>({op,questionId,value,children:[]});
test('compound expressions use three values and typed numeric/source aliases',()=>{
 const questions=[q('one'),q('age',{type:'number_input'})];
 const expression={op:'all',children:[leaf('eq','ONE','A'),leaf('gte','age',18)]};
 assert.equal(evaluateCondition(expression,questions,{one:'a',age:20}),true);
 assert.equal(evaluateCondition(expression,questions,{one:'a'}),null);
 assert.equal(evaluateCondition({op:'not',children:[leaf('eq','one','1')]},questions,{}),null);
 assert.equal(evaluateCondition(leaf('not_answered','one'),questions,{}),true);
 assert.equal(evaluateCondition({op:'any',children:[leaf('eq','one','1'),leaf('gte','age',18)]},questions,{one:'a'}),true);
});
test('compound displays evaluate before target and when replaces legacy condition',()=>{
 const questions=[q('one',{logicRules:[{action:'show',targetQuestionId:'three',condition:'equals',conditionValue:'never',when:{op:'all',children:[leaf('eq','one','1'),leaf('gte','age',18)]}}]}),q('age',{type:'number_input'}),q('three')];
 assert.deepEqual(evaluateSurvey(questions,{one:'a',age:20}).active.map(q=>q.id),['one','age','three']);
 assert.deepEqual(evaluateSurvey(questions,{one:'a',age:17}).active.map(q=>q.id),['one','age']);
});
test('different matching destinations and forward dependencies block execution',()=>{
 const questions=[q('one',{logicRules:[{action:'jump_to',targetQuestionId:'two',when:leaf('eq','one','1')},{action:'terminate',targetQuestionId:'SUCCESS',when:leaf('answered','one')}]}),q('two')];
 assert.ok(evaluateSurvey(questions,{one:'a'}).errors.length);
 questions[0].logicRules=[{action:'jump_to',targetQuestionId:'two',when:leaf('eq','two','1')}];
 assert.deepEqual(evaluateSurvey(questions,{one:'a'}).active,[]);
});
test('matrix subtypes validate complete per-cell answers without conflation',()=>{
 const matrix=q('m',{type:'matrix',rows:[{id:'r',code:'R',label:'行'}],columns:[{id:'c',code:'C',label:'列'}]});
 assert.deepEqual(validateAnswer({...matrix,matrixType:'multiple'},{r:['c']}),[]);
 assert.ok(validateAnswer({...matrix,matrixType:'multiple'},{r:'c'}).length);
 assert.deepEqual(validateAnswer({...matrix,matrixType:'text'},{r:{c:'原话'}}),[]);
 assert.ok(validateAnswer({...matrix,matrixType:'text'},{r:{c:'  '}}).length);
});
test('shared Python/TS flow conformance fixtures',()=>{
 const fixture=JSON.parse(readFileSync(new URL('../../tests/fixtures/flow-contract.json',import.meta.url),'utf8'));
 for(const item of fixture.cases){const result=evaluateSurvey(fixture.questions,item.answers);assert.deepEqual(result.errors,[],item.name);assert.deepEqual(result.active.map(q=>q.id),item.activeIds,item.name);assert.equal(result.outcome,item.outcome,item.name);}
});
test('display owner is storage only: conditions on active earlier answers still apply',()=>{
 const questions=[q('first',{logicRules:[{action:'jump_to',targetQuestionId:'target',when:leaf('eq','first','1')}]}),q('skipped',{logicRules:[{action:'show',targetQuestionId:'target',when:leaf('eq','first','1')}]}),q('target')];
 assert.deepEqual(evaluateSurvey(questions,{first:'a'}).active.map(q=>q.id),['first','target']);
});
test('explicit unanswered routes and description-owned routes run without owner answers',()=>{
 const empty=q('one',{isRequired:false,logicRules:[{action:'terminate',targetQuestionId:'SCREENOUT',when:leaf('not_answered','one')}]});
 assert.equal(evaluateSurvey([empty,q('two')],{}).outcome,'screenout');
 const description=q('info',{type:'description',logicRules:[{action:'terminate',targetQuestionId:'SUCCESS',when:leaf('eq','one','1')}]});
 assert.equal(evaluateSurvey([q('one'),description,q('two')],{one:'a'}).outcome,'success');
});
