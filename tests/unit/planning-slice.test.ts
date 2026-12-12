import assert from'node:assert/strict';
import test from'node:test';
import{resolve}from'node:path';
import{loadConfig}from'@cader/config';
import{createLiveRuntime,planningOwner,sameUnwrittenPlanningOwner,planningRejectionKey}from'@cader/dsh-adapter';
import type{StreamChunk}from'@cader/dsh-adapter';

const facts=()=>({frozen:false,session_counts:{unknown:0},local_connection_id:'owned',scratch:'scratch.dwg',native_target:{instance_id:'instance',document_id:'document'},operations:[{operation_id:'baseline',outcome:'committed',dispatched:true}]});
test('planning continuity proves no program writes and preserves the exact owner, never Native approval',()=>{
 const f=facts(),before=planningOwner(f);assert(sameUnwrittenPlanningOwner(before,f));
 f.operations.push({operation_id:'refusal',outcome:'failed_before_dispatch',dispatched:false});assert(sameUnwrittenPlanningOwner(before,f));
 for(const change of [(x:any)=>x.operations.push({operation_id:'written',outcome:'committed',dispatched:true}),(x:any)=>x.operations[0].outcome='unknown',(x:any)=>x.operations[0].outcome='prepared',(x:any)=>{x.operations[0].outcome='failed_before_dispatch';x.operations[0].dispatched=true;},(x:any)=>x.operations[0].operation_id='',(x:any)=>x.frozen=true,(x:any)=>x.session_counts.unknown++,(x:any)=>x.local_connection_id='other',(x:any)=>x.scratch='other.dwg',(x:any)=>x.native_target.document_id='other',(x:any)=>x.native_target.instance_id='other']){const n=structuredClone(f);change(n);assert.equal(sameUnwrittenPlanningOwner(before,n),false);}
 assert.equal(sameUnwrittenPlanningOwner(null,f),false);
});
test('only explicit non-dispatched source preflight refusals qualify, with canonical argument identity',()=>{
 const error={message:JSON.stringify({code:'SOURCE_GEOMETRY_TARGET_OUTSIDE_SCOPE',dispatched:false})};
 assert.equal(planningRejectionKey('cader_apply_source_batch',{b:2,a:1},error),planningRejectionKey('cader_apply_source_batch',{a:1,b:2},error));
 const limit=(dispatched:boolean)=>({message:JSON.stringify({code:'SOURCE_GEOMETRY_PRESERVE_CAPACITY',dispatched})});
 assert.notEqual(planningRejectionKey('cader_apply_source_batch',{},limit(false)),null);
 assert.equal(planningRejectionKey('cader_apply_source_batch',{},limit(true)),null);
 for(const code of ['QUOTA','OUTCOME_UNKNOWN_FROZEN','SOURCE_LABEL_OBSERVATION_REJECTED','MALFORMED_RESPONSE'])assert.equal(planningRejectionKey('cader_apply_source_batch',{}, {message:JSON.stringify({code,dispatched:false})}),null);
 assert.equal(planningRejectionKey('cader_shell',{},error),null);assert.equal(planningRejectionKey('cader_apply_source_batch',{}, {message:JSON.stringify({code:'TOOL_ARGUMENTS_INVALID'})}),null);
});
test('planning continuation is restricted to a trusted Main CAD source invocation before any model call',async()=>{
 const old=process.env.CADER_PLANNING_SCOPE_FIXTURE;process.env.CADER_PLANNING_SCOPE_FIXTURE='offline-only';const config=await loadConfig(process.cwd());config.profiles=config.profiles.map(p=>({...p,api_key_env:'CADER_PLANNING_SCOPE_FIXTURE'}));let called=0;
 const runtime=await createLiveRuntime({...config,root:process.cwd(),runDirectory:resolve('.cader/tests/planning-scope'),executionState:facts});runtime.ctx.on('llm/stream',async function*():AsyncGenerator<StreamChunk>{called++;yield{type:'finish',reason:{kind:'stop'}};});
 const base:any={harnessTask:true,cadAction:true,schedulerStepSlice:8,sourceBatch:{compile:async()=>({operations:[]}),settled:async()=>{}},schedulerPlanningContinuation:{maxRenewals:1,review:async()=>({allowed:true,reason:'FIXTURE'})}};
 try{for(const change of [{harnessTask:false},{cadAction:false},{sourceBatch:undefined},{schedulerStepSlice:0},{schedulerPlanningContinuation:{...base.schedulerPlanningContinuation,maxRenewals:2}},{schedulerPlanningContinuation:{maxRenewals:1,review:null}}])await assert.rejects(runtime.run('MainAgent','Invalid scope fixture',{...base,...change}),/PLANNING_SLICE_SCOPE_INVALID/);await assert.rejects(runtime.run('VisionAgent','Invalid evidence role',base),/PLANNING_SLICE_SCOPE_INVALID/);assert.equal(called,0);}finally{await runtime.dispose();if(old===undefined)delete process.env.CADER_PLANNING_SCOPE_FIXTURE;else process.env.CADER_PLANNING_SCOPE_FIXTURE=old;}
});

for(const scenario of ['continue','renewal-limit','duplicate','native-write','unknown','target','pending','resource','task-limit','review-race','legacy']as const)test('actual DSH planning slice retains the open conversation and guards boundaries: '+scenario,async()=>{
 const old=process.env.CADER_PLANNING_SLICE_FIXTURE;process.env.CADER_PLANNING_SLICE_FIXTURE='offline-only';
 const config=await loadConfig(process.cwd());config.profiles=config.profiles.map(p=>({...p,api_key_env:'CADER_PLANNING_SLICE_FIXTURE'}));
 if(scenario==='task-limit')config.runtime={...config.runtime,max_model_steps:8,max_task_model_steps:8};
 const state=facts(),events:any[]=[],messages:string[]=[];let attempts=0,reviews=0;
 const runtime=await createLiveRuntime({...config,root:process.cwd(),runDirectory:resolve('.cader/tests/planning-slice-'+scenario),executionState:()=>state,onEvent:e=>events.push(e)});
 runtime.ctx.on('llm/stream',async function*(request):AsyncGenerator<StreamChunk>{
  messages.push(JSON.stringify(request.messages));const id=('planning-'+messages.length)as Extract<StreamChunk,{type:'tool-call-delta'}>['id'],args=JSON.stringify({attempt:scenario==='duplicate'?1:messages.length});
  yield{type:'block-start',index:0,blockType:'tool-call'};yield{type:'tool-call-delta',index:0,id,name:'cader_source_geometry_group',argumentsDelta:args};yield{type:'block-end',index:0,block:{type:'tool-call',id,name:'cader_source_geometry_group',arguments:args}};yield{type:'finish',reason:{kind:'tool-calls'}};
 });
 try{
  const result=await runtime.run('MainAgent','Offline source planning boundary fixture; no CAD/model I/O.',{
   harnessTask:true,progressiveStep:true,cadAction:true,keepExecutionRound:true,schedulerStepSlice:8,maxImageViews:0,
   ...(scenario==='legacy'?{}:{schedulerPlanningContinuation:{maxRenewals:1 as const,review:async()=>{reviews++;if(scenario==='review-race')state.native_target.document_id='changed-during-review';return{allowed:scenario!=='pending',reason:scenario==='pending'?'PENDING_TRANSACTION':'FIXTURE_SCHEDULER_ALLOWED'};}}}),
   sourceBatch:{compile:async()=>{throw Error('No native batch may run in this fixture');},settled:async()=>{}},
   onlyTools:['cader_source_geometry_group'],extraTools:[{name:'cader_source_geometry_group',description:'Controlled readonly proposal fixture.',parameters:{type:'object',properties:{attempt:{type:'integer'}},required:['attempt'],additionalProperties:false},output:{schema:{type:'string'},render:(_a,v)=>[{type:'text',text:String(v)}]},execute:async(_args,exec)=>{
    attempts++;
    if(attempts===8){if(scenario==='native-write')state.operations.push({operation_id:'external-write',outcome:'committed',dispatched:true});if(scenario==='unknown'){state.frozen=true;state.session_counts.unknown=1;}if(scenario==='target')state.native_target.document_id='other';}
    if(scenario==='continue'&&attempts===9){exec.concludeTurn();return'Final source proposal inspected; zero CAD operations.';}
    throw Error(JSON.stringify({code:scenario==='resource'?'QUOTA':'SOURCE_GEOMETRY_GROUP_SCOPE',dispatched:false,stage:'preflight',attempt:attempts}));
   }}],
  });
  const renewed=events.filter(e=>e.type==='budget.planning_slice_continued');
  if(scenario==='continue'){
   assert.equal(attempts,9);assert.equal(reviews,1);assert.equal(renewed.length,1);assert(messages[8]!.includes('planning-1'),'original failed tool turn remains in the SAME conversation');assert(messages[8]!.includes('scheduler_planning_slice'));assert(messages[8]!.includes('remaining_image_views'));assert.equal(new Set(events.filter(e=>e.type==='agent.started').map(e=>e.agentId)).size,1);assert.equal(runtime.budgetState().model_steps,9);assert.equal(runtime.budgetState().cad_reservations,0);
  }else if(scenario==='renewal-limit'){
   assert.equal(attempts,16);assert.equal(reviews,1);assert.equal(renewed.length,1);assert.deepEqual(result.handoff,{kind:'verification',code:'MODEL_SLICE_COMPLETE'});assert.equal(runtime.budgetState().model_steps,16);
  }else{
   assert.equal(attempts,8);assert.equal(renewed.length,0);assert.equal(reviews,scenario==='pending'||scenario==='review-race'?1:0);assert.equal(runtime.budgetState().model_steps,8);
  }
 }finally{await runtime.dispose();if(old===undefined)delete process.env.CADER_PLANNING_SLICE_FIXTURE;else process.env.CADER_PLANNING_SLICE_FIXTURE=old;}
});
