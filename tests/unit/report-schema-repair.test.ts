import test from 'node:test';
import assert from 'node:assert/strict';
import {resolve} from 'node:path';
import {createHash} from 'node:crypto';
import {loadConfig,readReferenceImage} from '@cader/config';
import {createLiveRuntime,assertToolArguments} from '@cader/dsh-adapter';
import type {StreamChunk,ToolDefinition,ReferenceIndex,SourceItem} from '@cader/dsh-adapter';

function* call(name:string,args:unknown,n:number):Generator<StreamChunk>{
 const id=('schema-'+n)as Extract<StreamChunk,{type:'tool-call-delta'}>['id'],argumentsText=JSON.stringify(args);
 yield {type:'block-start',index:0,blockType:'tool-call'};yield {type:'tool-call-delta',index:0,id,name,argumentsDelta:argumentsText};yield {type:'block-end',index:0,block:{type:'tool-call',id,name,arguments:argumentsText}};yield {type:'finish',reason:{kind:'tool-calls'}};
}

for(const mode of ['absent','present','added','removed','changed']as const)test('format repair preserves optional field presence and value: '+mode,async()=>{
 const config=await loadConfig(process.cwd());process.env.CADER_OPTIONAL_SCHEMA_FIXTURE='offline-fixture';const runtime=await createLiveRuntime({...config,root:process.cwd(),runDirectory:resolve('.cader/tests/optional-report-'+mode),profiles:config.profiles.map(p=>({...p,api_key_env:'CADER_OPTIONAL_SCHEMA_FIXTURE'}))});let models=0,submitted=false;
 const report:ToolDefinition={name:'cader_submit_optional_report',description:'Readonly optional-format fixture',parameters:{type:'object',additionalProperties:false,properties:{status:{type:'string'},evidence:{type:'string',maxLength:10},candidates:{type:'array',items:{type:'number'}}},required:['status','evidence']},output:{schema:{type:'string'},render:(_a,v)=>[{type:'text',text:String(v)}]},async execute(args,exec){assertToolArguments(report,args);submitted=true;exec.concludeTurn();return 'submitted';}};
 runtime.ctx.on('llm/stream',async function*():AsyncGenerator<StreamChunk>{models++;const present=models===1?['present','removed','changed'].includes(mode):['present','added','changed'].includes(mode);yield* call(report.name,{status:'uncertain',evidence:models===1?'x'.repeat(11):'brief',...present?{candidates:[mode==='changed'&&models===2?2:1]}:{}},models);});
 try{const result=await runtime.run(config.profiles.find(p=>p.role==='vision')!.id,'Readonly fixture',{maxModelSteps:1,schemaRepair:{tool:report.name,maxSteps:1,preserveFields:['status','candidates']},onlyTools:[report.name],extraTools:[report],resultText:()=>submitted?'submitted':undefined});assert.equal(models,2);assert.equal(submitted,['absent','present'].includes(mode));assert.equal(result.status,submitted?'succeeded':'failed');}finally{await runtime.dispose();delete process.env.CADER_OPTIONAL_SCHEMA_FIXTURE;}
});

// Actual DSH invocation/validation/budget hooks, deterministic provider only.
// No paid model, image interpretation or CAD result is claimed here.
for(const mode of ['repair','exhausted','other-tool','semantic-drift','semantic','valid','global-budget','invalid-role']as const)test('report schema repair is bounded and readonly: '+mode,async()=>{
 const config=await loadConfig(process.cwd());process.env.CADER_REPORT_SCHEMA_FIXTURE='offline-fixture';const events:any[]=[];
 const runtime=await createLiveRuntime({...config,root:process.cwd(),runDirectory:resolve('.cader/tests/report-schema-'+mode),runtime:{...config.runtime,max_task_model_steps:mode==='global-budget'?4:20},profiles:config.profiles.map(p=>({...p,api_key_env:'CADER_REPORT_SCHEMA_FIXTURE'})),onEvent:e=>events.push(e)});
 let models=0,submissions=0,otherCalls=0,reading:unknown;
 const report:ToolDefinition={name:'cader_submit_schema_report',description:'Deterministic readonly report',parameters:{type:'object',additionalProperties:false,properties:{status:{type:'string',enum:['uncertain','clear']},evidence:{type:'string',minLength:1,maxLength:600}},required:['status','evidence']},output:{schema:{type:'string'},render:(_a,v)=>[{type:'text',text:String(v)}]},async execute(args,exec){assertToolArguments(report,args);submissions++;if(mode==='semantic')throw Error('SOURCE_LABEL_OBSERVATION_INCOMPLETE');reading=args;exec.concludeTurn();return JSON.stringify(args);}};
 const other:ToolDefinition={name:'cader_extra_readonly_probe',description:'Must not run during format repair',parameters:{},output:{schema:{type:'string'},render:(_a,v)=>[{type:'text',text:String(v)}]},async execute(){otherCalls++;return 'fixture';}};
 runtime.ctx.on('llm/stream',async function*():AsyncGenerator<StreamChunk>{models++;const invalid=mode!=='valid'&&mode!=='semantic'&&(models===1||mode==='exhausted');yield* call(mode==='other-tool'&&models===2?other.name:report.name,mode==='other-tool'&&models===2?{}:{status:mode==='semantic-drift'&&models===2?'clear':'uncertain',evidence:invalid?'x'.repeat(601):'Brief actual fixture evidence'},models);});
 try{
  runtime.enableTaskBudget();const start=new Date(Date.now()-1000).toISOString();runtime.restoreTaskBudget({...runtime.budgetState(),model_steps:3,reported_tokens:12345,started_at:start});
  const profile=config.profiles.find(p=>p.role===(mode==='invalid-role'?'main':'vision'))!.id;
  const action=()=>runtime.run(profile,'Readonly fixture report; uncertainty must stay uncertain',{maxModelSteps:1,schemaRepair:{tool:report.name,maxSteps:1,preserveFields:['status']},onlyTools:[report.name,other.name],extraTools:[report,other],resultText:()=>reading?JSON.stringify(reading):undefined});
  if(mode==='invalid-role'){await assert.rejects(action(),/REPORT_SCHEMA_REPAIR_SCOPE_INVALID/);assert.equal(models,0);return;}
  const result=await action(),repairs=events.filter(e=>e.type==='agent.schema_repair');
  assert.equal(otherCalls,0);assert.equal(runtime.budgetState().reported_tokens,12345);assert.equal(runtime.budgetState().started_at,start);
  if(mode==='repair'||mode==='valid'){assert.equal(result.status,'succeeded',JSON.stringify(result));assert.deepEqual(reading,{status:'uncertain',evidence:'Brief actual fixture evidence'});assert.equal(models,mode==='repair'?2:1);assert.equal(submissions,1);assert.equal(repairs.length,mode==='repair'?1:0);assert.equal(runtime.budgetState().model_steps,3+models);}
  else{assert.equal(result.status,'failed');assert.equal(models,mode==='semantic'||mode==='global-budget'?1:2);assert.equal(repairs.length,mode==='semantic'||mode==='global-budget'?0:1);assert.equal(reading,undefined);if(mode==='global-budget')assert.equal(result.errorCode,'MODEL_STEP_BUDGET_EXCEEDED');}
 }finally{await runtime.dispose();delete process.env.CADER_REPORT_SCHEMA_FIXTURE;}
});

test('two actual DSH source-label readers each repair a late schema error without agreeing away uncertainty',async()=>{
 const config=await loadConfig(process.cwd());process.env.CADER_LABEL_SCHEMA_FIXTURE='offline-fixture';const events:any[]=[];
 const runtime=await createLiveRuntime({...config,root:process.cwd(),runDirectory:resolve('.cader/tests/label-schema-two-readers'),runtime:{...config.runtime,max_task_model_steps:20},profiles:config.profiles.map(p=>({...p,api_key_env:'CADER_LABEL_SCHEMA_FIXTURE'})),onEvent:e=>events.push(e)});
 const path='benchmark/fixtures/vision-calibration.png',image=await readReferenceImage(process.cwd(),path),sha=createHash('sha256').update(image.data).digest('hex'),index={source:{sha256:sha,width:image.width,height:image.height}}as ReferenceIndex;
 const proposal={ids:['a','b'],bounds:[10,10,40,25]as[number,number,number,number],text:'SECRET_PRODUCER_LITERAL',rotation:0 as const},paths:SourceItem[]=['a','b'].map((id,j)=>({id,kind:'path',status:'proposal',bounds:[10+j*10,10,15+j*10,20],points:[[10+j*10,10],[15+j*10,20]],closed:false,pixel_length:12}));let models=0;
 runtime.ctx.on('llm/stream',async function*(request):AsyncGenerator<StreamChunk>{models++;assert.doesNotMatch(JSON.stringify(request),/SECRET_PRODUCER_LITERAL/);yield* call('cader_submit_source_label_observation',{status:'uncertain',text:'10kΩ',orientation_view:'BASE',baseline_direction:'right',pure_text_region:true,evidence:models%5===0?'Source remains uncertain':'x'.repeat(601)},models);});
 try{runtime.enableTaskBudget();const result=await runtime.observeSourceLabel(path,index,proposal,paths);assert.equal(models,10);assert.equal(runtime.budgetState().model_steps,10);assert.equal(result.attempts.length,2);assert.notEqual(result.attempts[0]!.id,result.attempts[1]!.id);assert.ok(result.attempts.every(a=>a.reading.status==='uncertain'));assert.equal(events.filter(e=>e.type==='agent.schema_repair').length,2);assert.equal(result.quality_accepted,false);}finally{await runtime.dispose();delete process.env.CADER_LABEL_SCHEMA_FIXTURE;}
});

for(const drift of [false,true])test('source-label clear report excludes relocation and actual DSH allows only bounded format repair: '+drift,async()=>{
 const config=await loadConfig(process.cwd());const key='CADER_CANONICAL_LABEL_FIXTURE';process.env[key]='offline-fixture';const events:any[]=[];
 const runtime=await createLiveRuntime({...config,root:process.cwd(),runDirectory:resolve('.cader/tests/label-canonical-'+drift),runtime:{...config.runtime,max_task_model_steps:20},profiles:config.profiles.map(p=>({...p,api_key_env:key})),onEvent:e=>events.push(e)});
 const path='benchmark/fixtures/vision-calibration.png',image=await readReferenceImage(process.cwd(),path),sha=createHash('sha256').update(image.data).digest('hex'),index={source:{sha256:sha,width:image.width,height:image.height}}as ReferenceIndex;
 const proposal={ids:['a'],bounds:[10,10,40,25]as[number,number,number,number],text:'SECRET_PRODUCER_LITERAL',rotation:0 as const},paths:SourceItem[]=[{id:'a',kind:'path',status:'proposal',bounds:[11,11,30,20],points:[[11,11],[30,20]],closed:false,pixel_length:20}];let models=0;
 runtime.ctx.on('llm/stream',async function*(request):AsyncGenerator<StreamChunk>{
  models++;assert.deepEqual(request.tools?.map(t=>t.name),['cader_submit_source_label_observation']);
  const messages=JSON.stringify(request.messages);assert.doesNotMatch(messages,/SECRET_PRODUCER_LITERAL/);
  const available=(request.messages as any[]).flatMap(m=>m.content).filter(b=>b.type==='text').flatMap(b=>b.text.split('\n')).flatMap((line:string)=>{try{return[JSON.parse(line)]}catch{return[]}}).find(v=>v.image_catalog);
  assert.ok(available?.image_catalog.length>0);assert.ok(available.image_catalog.every((i:any)=>i.crop_allowed===false));assert.equal(available.remaining_image_views,0);
  yield* call('cader_submit_source_label_observation',{status:'clear',text:drift&&models%5===0?'CHANGED':'X7',pure_text_region:true,orientation_view:'BASE',baseline_direction:'right',evidence:'Canonical independent source fixture',...models%5?{candidates:[{bounds:[.2,.2,.3,.3],text:'X7',rotation:0}]}:{}},models);
 });
 try{
  runtime.enableTaskBudget();const action=()=>runtime.observeSourceLabel(path,index,proposal,paths);
  if(drift){await assert.rejects(action());assert.equal(models,5);assert.ok(events.some(e=>e.type==='tool.result'&&e.error?.info?.code==='REPORT_SCHEMA_REPAIR_SEMANTIC_DRIFT'));return;}
  const evidence=await action();assert.equal(models,10);assert.equal(evidence.report_schema_revision,'clear-without-relocation/2');assert.equal(evidence.attempts.length,2);assert.notEqual(evidence.attempts[0]!.id,evidence.attempts[1]!.id);assert.ok(evidence.attempts.every(a=>a.reading.status==='clear'&&!a.reading.candidates?.length));assert.equal(events.filter(e=>e.type==='agent.schema_repair').length,2);assert.equal(evidence.quality_accepted,false);
 }finally{await runtime.dispose();delete process.env[key];}
});
