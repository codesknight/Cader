import test from'node:test';import assert from'node:assert/strict';import{resolve}from'node:path';
import{loadConfig}from'@cader/config';import{createLiveRuntime,estimateModelRequest,ExecutionBudget}from'@cader/dsh-adapter';import type{StreamChunk,PublicEvent}from'@cader/dsh-adapter';
async function fixture(){process.env.CADER_REQUEST_BUDGET_FIXTURE='offline-request-budget';const c=await loadConfig(process.cwd());c.profiles=c.profiles.map(p=>({...p,api_key_env:'CADER_REQUEST_BUDGET_FIXTURE'}));return c;}
async function* done():AsyncGenerator<StreamChunk>{yield{type:'block-start',index:0,blockType:'text'};yield{type:'text-delta',index:0,text:'Readonly fixture.'};yield{type:'block-end',index:0,block:{type:'text',text:'Readonly fixture.'}};yield{type:'usage',usage:{inputTokens:10,outputTokens:10,totalTokens:20}};yield{type:'finish',reason:{kind:'stop'}};}

test('request estimate includes UTF8 tool/history text, explicit output and image occurrences',()=>{
 const input:any={provider:'fixture',model:'fixture',maxTokens:100,messages:[{role:'user',content:[{type:'text',text:'原图只读'}, {type:'image',attachment:{width:100,height:80,bytes:20,id:'fixture'}}]}],tools:[{name:'fixture_tool',description:'Tool schema contributes to request',parameters:{type:'object'}}]};
 const a=estimateModelRequest(input,1);assert.equal(a.output_reserve,100);assert.equal(a.images,1);assert.equal(a.image_reserve,4596);assert(a.input_estimate>Buffer.byteLength('原图只读','utf8')+4596);assert.equal(a.reserved_tokens,a.input_estimate+100);
 const off=structuredClone(input);off.messages[0].content[1].offloaded=true;assert.equal(estimateModelRequest(off,1).image_reserve,0);assert(!JSON.stringify(a).includes('原图'));assert(!JSON.stringify(a).includes('fixture_tool'));
});
for(const fault of ['dimensions','output']as const)test('unknown or invalid request cost is refused: '+fault,()=>{const request:any={provider:'fixture',model:'fixture',messages:[{role:'user',content:[{type:'image',attachment:{width:10,height:10}}]}]};if(fault==='dimensions')request.messages[0].content[0].attachment.width=NaN;assert.throws(()=>estimateModelRequest(request,fault==='output'?0:100),/MODEL_REQUEST_ESTIMATE_INVALID/);});

test('shared reservations cover concurrent requests without resetting actual usage',async()=>{
 const c=await fixture(),b=new ExecutionBudget({...c.runtime,max_task_tokens:100});b.recordTokens(10);const a=b.reserveModelTokens(60);assert('id'in a);assert.equal(b.snapshot().remaining_task_tokens,30);assert.deepEqual(b.reserveModelTokens(40),{stop:'TASK_TOKEN_REQUEST_BUDGET_INSUFFICIENT'});assert.equal(b.snapshot().reported_tokens,10);b.recordTokens(20);b.releaseModelTokens(a.id);assert.equal(b.snapshot().reported_tokens,30);assert.equal(b.snapshot().model_token_reservations,0);assert.equal(b.snapshot().remaining_task_tokens,70);assert.throws(()=>b.releaseModelTokens(a.id),/RESERVATION_INVALID/);
});

test('an in-flight model reservation cannot be restored as a settled checkpoint',async()=>{
 const c=await fixture(),saved={execution_round:1,tool_reservations:2,cad_reservations:0,reported_tokens:100,round_tool_reservations:2,round_cad_reservations:0};
 const b=new ExecutionBudget(c.runtime);assert.throws(()=>b.restore({...saved,model_token_reservations:1}),/CHECKPOINT_INVALID/);assert.equal(b.snapshot().reported_tokens,0);b.restore({...saved,model_token_reservations:0});assert.equal(b.snapshot().reported_tokens,100);
 const active=new ExecutionBudget(c.runtime);assert('id'in active.reserveModelTokens(100));assert.throws(()=>active.restore(saved),/ALREADY_STARTED/);
});

test('actual DSH refuses an unaffordable request before provider or tools and preserves the checkpoint floor',async()=>{
 const c=await fixture();c.runtime.max_task_tokens=100000;let calls=0,writes=0;const events:PublicEvent[]=[];
 const runtime=await createLiveRuntime({...c,root:process.cwd(),runDirectory:resolve('.cader/tests/request-budget-refused'),onEvent:e=>events.push(e)});
 runtime.ctx.on('llm/stream',async function*():AsyncGenerator<StreamChunk>{calls++;yield*done();});
 try{runtime.restoreTaskBudget({execution_round:1,tool_reservations:0,cad_reservations:0,reported_tokens:99900,round_tool_reservations:0,round_cad_reservations:0,model_steps:0,started_at:new Date().toISOString()});const result=await runtime.run('MainAgent','Read current fixture only.',{harnessTask:true,keepExecutionRound:true,onlyTools:['fixture_never_dispatch'],extraTools:[{name:'fixture_never_dispatch',description:'Must remain undispatched.',parameters:{type:'object',properties:{}},output:{schema:{type:'string'},render:(_a,v)=>[{type:'text',text:String(v)}]},async execute(){writes++;return'not allowed';}}]});assert.equal(result.errorCode,'TASK_TOKEN_REQUEST_BUDGET_INSUFFICIENT');assert.equal(calls,0);assert.equal(writes,0);assert.equal(runtime.budgetState().reported_tokens,99900);assert.equal(runtime.budgetState().pending.length,0);assert(events.some(e=>e.type==='budget.model_request_blocked'&&e.dispatched===false));assert(!JSON.stringify(events).includes('offline-request-budget'));}finally{await runtime.dispose();}
});

test('actual DSH releases admitted request reservations and settles provider usage once',async()=>{
 const c=await fixture(),events:PublicEvent[]=[];let calls=0;const runtime=await createLiveRuntime({...c,root:process.cwd(),runDirectory:resolve('.cader/tests/request-budget-release'),onEvent:e=>events.push(e)});
 runtime.ctx.on('llm/stream',async function*():AsyncGenerator<StreamChunk>{calls++;yield*done();});
 try{assert.equal((await runtime.run('MainAgent','Readonly fixture.',{harnessTask:true})).status,'succeeded');assert.equal(calls,1);assert.equal(runtime.budgetState().reported_tokens,20);assert.equal(runtime.budgetState().model_token_reservations,0);assert(events.some(e=>e.type==='budget.model_request_reserved'));assert(events.some(e=>e.type==='budget.model_request_released'&&e.model_token_reservations===0));}finally{await runtime.dispose();}
});

test('actual parallel DSH readers cannot both spend the same remaining allowance',async()=>{
 const c=await fixture();c.runtime.max_task_tokens=110000;let enter!:()=>void,release!:()=>void;const entered=new Promise<void>(r=>enter=r),held=new Promise<void>(r=>release=r);let calls=0;
 const runtime=await createLiveRuntime({...c,root:process.cwd(),runDirectory:resolve('.cader/tests/request-budget-parallel'),onEvent:e=>{if(e.type==='budget.model_request_blocked')release();}});
 runtime.ctx.on('llm/stream',async function*():AsyncGenerator<StreamChunk>{calls++;enter();await held;yield*done();});
 try{const first=runtime.run('MainAgent','Readonly fixture '+'x'.repeat(60000),{harnessTask:true});await entered;const second=runtime.run('VisionAgent','Readonly fixture '+'y'.repeat(60000),{harnessTask:true,keepExecutionRound:true,independentEvidence:true});const results=await Promise.all([first,second]);assert.equal(calls,1);assert.equal(results.filter(r=>r.errorCode==='TASK_TOKEN_REQUEST_BUDGET_INSUFFICIENT').length,1);assert.equal(runtime.budgetState().reported_tokens,20);}finally{release();await runtime.dispose();}
});

test('a failed actual DSH request releases its reservation without inventing provider usage',async()=>{
 const c=await fixture(),events:PublicEvent[]=[];const runtime=await createLiveRuntime({...c,root:process.cwd(),runDirectory:resolve('.cader/tests/request-budget-error'),onEvent:e=>events.push(e)});
 runtime.ctx.on('llm/stream',async function*():AsyncGenerator<StreamChunk>{throw Error('Deliberate offline reader failure');});
 try{const result=await runtime.run('MainAgent','Readonly failure fixture.',{harnessTask:true});assert.equal(result.status,'failed');assert.equal(runtime.budgetState().reported_tokens,0);assert.equal(runtime.budgetState().model_token_reservations,0);assert(events.some(e=>e.type==='budget.model_request_released'&&e.model_token_reservations===0));}finally{await runtime.dispose();}
});
