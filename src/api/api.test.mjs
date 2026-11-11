import {test} from 'node:test';
import assert from 'node:assert/strict';
import {api} from './index.ts';
test('HTTP 422 export detail is shown as an error instead of reporting download success',async()=>{
 const original=globalThis.fetch;
 globalThis.fetch=async()=>({ok:false,status:422,json:async()=>({detail:'回访语义无法无损导出'})});
 try {await assert.rejects(api.downloadQuestionnaire('id','sur2','survey'),/回访语义无法无损导出/);} finally {globalThis.fetch=original;}
});
test('validation reads the dedicated endpoint and keeps unresolved issues',async()=>{
 const original=globalThis.fetch;let url;
 globalThis.fetch=async(value)=>{url=value;return {ok:true,json:async()=>({issues:[{code:'missing',message:'缺少来源',blocking:true,sourceIds:[]}],canExportSur2:false})};};
 try {const result=await api.validateQuestionnaire('abc');assert.match(url,/questionnaire\/abc\/validation$/);assert.equal(result.canExportSur2,false);assert.equal(result.issues[0].code,'missing');}finally{globalThis.fetch=original;}
});
test('draft analysis posts data without saving and capabilities are discoverable',async()=>{
 const original=globalThis.fetch;const calls=[];
 globalThis.fetch=async(url,options)=>{calls.push({url,options});return {ok:true,json:async()=>({issues:[],canExportSur2:true,capabilities:[],flowVersion:'1',version:'1'})};};
 try {const draft={title:'未保存',questions:[]};await api.analyzeQuestionnaire(draft);await api.getCapabilities();assert.match(calls[0].url,/questionnaire\/analyze$/);assert.equal(calls[0].options.method,'POST');assert.deepEqual(JSON.parse(calls[0].options.body),draft);assert.match(calls[1].url,/questionnaire\/capabilities$/);}finally{globalThis.fetch=original;}
});
test('upload endpoints reject legacy DOC before making requests',async()=>{
 const original=globalThis.fetch;let calls=0;globalThis.fetch=async()=>{calls++;throw new Error('unexpected network');};
 try{await assert.rejects(api.uploadDocument({name:'old.doc'}),/DOCX/);await assert.rejects(api.startParseTask({name:'old.doc'}),/DOCX/);assert.equal(calls,0);}finally{globalThis.fetch=original;}
});
