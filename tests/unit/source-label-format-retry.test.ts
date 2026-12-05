import test from 'node:test';import assert from 'node:assert/strict';
import {createHash}from'node:crypto';import{mkdtemp,writeFile}from'node:fs/promises';import{resolve}from'node:path';
import{readReferenceImage,loadConfig}from'@cader/config';
import{observeSourceLabel,createLiveRuntime,LlmError}from'@cader/dsh-adapter';
import type{ReferenceIndex,SourceItem,StreamChunk}from'@cader/dsh-adapter';

async function input(){const file='benchmark/fixtures/vision-calibration.png',image=await readReferenceImage(process.cwd(),file),sha=createHash('sha256').update(image.data).digest('hex');return{file,image,sha,index:{source:{sha256:sha,width:image.width,height:image.height}}as ReferenceIndex,proposal:{ids:['a'],bounds:[10,10,40,25]as [number,number,number,number],text:'SECRET_PRODUCER_LITERAL',rotation:0 as const},paths:[{id:'a',kind:'path',status:'proposal',bounds:[10,10,20,20],points:[[10,10],[20,20]],closed:false,pixel_length:14,stroke_width:1}]as SourceItem[]};}
for(const mode of ['malformed','length','persistent','reject','disagree','quota','tools-used','reading-submitted','abort','source-change','budget']as const)test('source-only report retry preserves semantic and execution boundaries: '+mode,async()=>{
 const f=await input(),controller=new AbortController(),events:any[]=[],results:any[]=[],views:any[]=[];let calls=0,reservations=0,file=f.file;
 if(mode==='source-change'){const dir=await mkdtemp(resolve('.cader/tests/format-source-'));file=resolve(dir,'source.png');await writeFile(file,f.image.data);}
 const submit=async(request:any,text:string,status='clear')=>request.extraTools[0].execute({status,text,rotation:0,exclusively_label:status==='clear',evidence:'Explicit source-only fixture'}, {concludeTurn(){}});
 const run=async(_profile:string,instruction:string,request:any)=>{
  calls++;assert.doesNotMatch(instruction,/SECRET_PRODUCER_LITERAL/);assert.ok(request.onlyTools.every((n:string)=>!/(mcp|shell|patch|write)/.test(n)));assert.equal(request.independentEvidence,true);views.push(structuredClone(request.imageView));
  const failed=mode==='persistent'||calls===1&&!['reject'].includes(mode),result:any={id:'source-run-'+calls,status:failed?'failed':'succeeded',tools:[],modelSteps:1,text:'',errorCode:failed?mode==='quota'?'QUOTA':mode==='length'?'OUTPUT_TRUNCATED':'MALFORMED_RESPONSE':undefined};results.push(result);
  if(failed){if(mode==='tools-used')result.tools=['cader_submit_source_label_observation'];if(mode==='reading-submitted')await submit(request,'PRIOR');if(mode==='abort')controller.abort();if(mode==='source-change')await writeFile(file,Buffer.concat([f.image.data,Buffer.from([0])]));return result;}
  await submit(request,mode==='disagree'&&calls===3?'B':'A',mode==='reject'?'reject':'clear');result.tools=['cader_submit_source_label_observation'];return result;
 };
 const reserve=()=>{reservations++;if(mode==='budget'&&reservations===2)throw Error('TASK_TOKEN_BUDGET_EXCEEDED');};
 const action=()=>observeSourceLabel(run,'fixture',process.cwd(),file,f.index,f.proposal,f.paths,controller.signal,reserve,{onFormatRetry:e=>events.push(e)});
 if(['persistent','quota','tools-used','reading-submitted','abort','source-change','budget'].includes(mode)){
  await assert.rejects(action());assert.equal(calls,mode==='persistent'?2:1);assert.equal(results[0].recovered_by,undefined);assert.ok(events.every(e=>e.quality_accepted===false&&e.native_writes_dispatched===0));return;
 }
 const evidence=await action();assert.equal(evidence.quality_accepted,false);assert.equal(evidence.attempts.length,2);
 if(mode==='reject'){assert.equal(calls,2);assert.equal(evidence.format_retries,undefined);assert.ok(evidence.attempts.every(a=>a.reading.status==='reject'));return;}
 assert.equal(calls,3);assert.equal(reservations,3);assert.equal(results[0].status,'failed');assert.equal(results[0].recovered_by,'source-run-2');assert.equal(results[0].recovery_kind,'source_readonly_format_retry');assert.deepEqual(views[0],views[1]);assert.notDeepEqual(views[1],views[2]);
 assert.deepEqual(evidence.attempts.map(a=>a.id),['source-run-2','source-run-3']);assert.equal(evidence.format_retries!.length,1);assert.equal(evidence.format_retries![0]!.source_sha256,f.sha);assert.deepEqual(events.map(e=>e.state),['started','recovered_report_only']);
 if(mode==='disagree')assert.notEqual(evidence.attempts[0]!.reading.text,evidence.attempts[1]!.reading.text);
});

test('modern pure-region reader retries absent JSON once without numeric/producer priming',async()=>{
 const f=await input(),directory=await mkdtemp(resolve('.cader/tests/source-format-modern-'));let calls=0;
 const run=async(_profile:string,instruction:string,request:any)=>{
  calls++;assert.doesNotMatch(instruction,/SECRET_PRODUCER_LITERAL/);assert.deepEqual(request.onlyTools,['cader_submit_source_label_observation']);assert.equal(request.maxImageViews,0);assert.ok(request.sourceDetails.every((d:any)=>!d.label.includes('NUMERIC')));
  if(calls===1)return{id:'modern-invalid',status:'failed',tools:[],errorCode:'MALFORMED_RESPONSE'}as any;
  await request.extraTools[0].execute({status:'clear',text:'A',pure_text_region:true,orientation_view:'BASE',baseline_direction:'right',evidence:'Explicitly deterministic actual-source fixture'}, {concludeTurn(){}});
  return{id:'modern-reader-'+calls,status:'succeeded',tools:['cader_submit_source_label_observation']}as any;
 };
 const evidence=await observeSourceLabel(run,'fixture',process.cwd(),f.file,f.index,f.proposal,f.paths,undefined,()=>{},{pathPreviewDirectory:directory});
 assert.equal(calls,3);assert.equal(evidence.method,'source-label-source-region/5');assert.equal(evidence.format_retries!.length,1);assert.ok(evidence.attempts.every(a=>a.reading.text==='A'&&a.reading.rotation===0&&a.numeric_preview?.supplied_to_reader===false));assert.equal(evidence.quality_accepted,false);
});

test('real DSH readonly source retry retains failed run and usage; no CAD tools or blanket error recovery',async()=>{
 const f=await input(),directory=await mkdtemp(resolve('.cader/tests/source-format-dsh-')),env='CADER_SOURCE_FORMAT_FIXTURE',prior=process.env[env];process.env[env]='offline-only';const config=await loadConfig(process.cwd());config.profiles=config.profiles.map(p=>({...p,api_key_env:env}));
 const events:any[]=[],runtime=await createLiveRuntime({...config,root:process.cwd(),runDirectory:directory,onEvent:e=>events.push(e)});let calls=0;
 runtime.ctx.on('llm/stream',async function*(request):AsyncGenerator<StreamChunk>{calls++;yield{type:'usage',usage:{inputTokens:10,outputTokens:3,totalTokens:13}};if(calls===1)throw new LlmError('UNTRUSTED_FAILED_FRAGMENT_ONLY','MALFORMED_RESPONSE');assert.doesNotMatch(JSON.stringify(request.messages),/UNTRUSTED_FAILED_FRAGMENT_ONLY|SECRET_PRODUCER_LITERAL/);assert.ok(request.tools?.every(t=>['cader_submit_source_label_observation','cader_view_image','cader_load_skill'].includes(t.name)));const args=JSON.stringify({status:'clear',text:'A',rotation:0,exclusively_label:true,evidence:'Deterministic source fixture'}),id=('source-format-'+calls)as any,name='cader_submit_source_label_observation';yield{type:'block-start',index:0,blockType:'tool-call'};yield{type:'tool-call-delta',index:0,id,name,argumentsDelta:args};yield{type:'block-end',index:0,block:{type:'tool-call',id,name,arguments:args}};yield{type:'finish',reason:{kind:'tool-calls'}};});
 try{
  const profile=config.profiles.find(p=>p.role==='vision')!.id,evidence=await observeSourceLabel(runtime.run,profile,process.cwd(),f.file,f.index,f.proposal,f.paths);
  const runs=runtime.completed();assert.equal(calls,3);assert.equal(runs.length,3);assert.equal(runs[0]!.status,'failed');assert.equal(runs[0]!.errorCode,'MALFORMED_RESPONSE');assert.equal(runs[0]!.recovered_by,runs[1]!.id);assert.equal(evidence.attempts.length,2);assert.equal(events.filter(e=>e.type==='model.usage').length,3);assert.ok(events.filter(e=>e.type==='tool.dispatch').every(e=>e.tool==='cader_submit_source_label_observation'));assert.equal(runtime.executionStop(),undefined);
 }finally{await runtime.dispose();if(prior===undefined)delete process.env[env];else process.env[env]=prior;}
});
