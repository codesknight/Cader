import test from'node:test';import assert from'node:assert/strict';import{mkdtemp}from'node:fs/promises';import{resolve}from'node:path';import{loadConfig}from'@cader/config';import{createLiveRuntime}from'@cader/dsh-adapter';import type{StreamChunk,ToolDefinition}from'@cader/dsh-adapter';

for(const sameGroup of [true,false]){
 test(`actual DSH bounds pre-dispatch source rejection for ${sameGroup?'the same':'different'} geometry groups`,async()=>{
  const config=await loadConfig(process.cwd());
  const prior=process.env.CADER_SOURCE_SUPPORT_FIXTURE;
  process.env.CADER_SOURCE_SUPPORT_FIXTURE='offline-fixture';
  config.profiles=config.profiles.map(p=>({...p,api_key_env:'CADER_SOURCE_SUPPORT_FIXTURE'}));
  const events:any[]=[];
  let models=0,proposals=0,writes=0;
  const runtime=await createLiveRuntime({...config,root:process.cwd(),
   runDirectory:await mkdtemp(resolve('.cader/tests/source-support-handoff-')),onEvent:e=>events.push(e),
   executionTools:[{name:'mcp__autocad__draw_polyline',description:'Offline fixture',parameters:{type:'object'},
    output:{schema:{type:'string'},render:()=>[]},async execute(){writes++;return 'unexpected write';}}]});
  runtime.ctx.on('llm/stream',async function*():AsyncGenerator<StreamChunk>{
   models++;
   if(models===3){yield{type:'finish',reason:{kind:'stop'}};return;}
   const name='cader_apply_source_batch',id=('candidate-'+models) as any;
   const args=JSON.stringify({ids:['old'],mode:'refine-source-geometry',geometry:{
    group_ref:(sameGroup?'a':models===1?'a':'b').repeat(64),bounds:[0,0,20,20],
    shapes:[{kind:'line',start:[0,10],end:[20,10+models]}]}});
   yield{type:'block-start',index:0,blockType:'tool-call'};
   yield{type:'tool-call-delta',index:0,id,name,argumentsDelta:args};
   yield{type:'block-end',index:0,block:{type:'tool-call',id,name,arguments:args}};
   yield{type:'finish',reason:{kind:'tool-calls'}};
  });
  try{
   const result=await runtime.run('MainAgent','Offline repeated preflight fixture',{
    harnessTask:true,cadAction:true,schedulerStepSlice:8,
    schedulerPlanningContinuation:{maxRenewals:1,review:async()=>({allowed:false,reason:'unexpected renewal'})},
    onlyTools:['mcp__autocad__draw_polyline','cader_apply_cad_patch','cader_apply_source_batch'],
    sourceBatch:{canRefineGeometry:true,async compile(){proposals++;throw Error(JSON.stringify({
     code:'SOURCE_GEOMETRY_SOURCE_SUPPORT_REQUIRED',dispatched:false,source_feedback:{geometry_supported:false}}));},
     async settled(){assert.fail('A rejected proposal must not create a Native patch');}},
   });
   assert.equal(proposals,2);
   assert.equal(writes,0);
   assert.equal(models,sameGroup?2:3);
   const handoffs=events.filter(e=>e.type==='task.source_geometry_preflight_handoff');
   if(sameGroup){
    assert.deepEqual(result.handoff,{kind:'verification',code:'SOURCE_GEOMETRY_GROUP_SOURCE_REJECTIONS'});
    assert.equal(handoffs.length,1);
    assert.equal(handoffs[0].dispatched,false);
    assert.equal(handoffs[0].quality_accepted,false);
   }else{
    assert.equal(result.handoff,undefined);
    assert.equal(handoffs.length,0);
   }
  }finally{
   await runtime.dispose();
   if(prior===undefined)delete process.env.CADER_SOURCE_SUPPORT_FIXTURE;
   else process.env.CADER_SOURCE_SUPPORT_FIXTURE=prior;
  }
 });
}
test('DSH hands a geometry index implementation error back immediately instead of paid group retries',async()=>{
 const old=process.env.CADER_GEOMETRY_ERROR_FIXTURE;process.env.CADER_GEOMETRY_ERROR_FIXTURE='offline-fixture';const config=await loadConfig(process.cwd());config.profiles=config.profiles.map(p=>({...p,api_key_env:'CADER_GEOMETRY_ERROR_FIXTURE'}));const runDirectory=await mkdtemp(resolve('.cader/tests/geometry-handoff-')),runtime=await createLiveRuntime({...config,root:process.cwd(),runDirectory});let calls=0;
 const tool:ToolDefinition={name:'cader_source_geometry_group',description:'Explicitly deterministic failure fixture',parameters:{type:'object'},output:{schema:{type:'string'},render:(_a,v)=>[{type:'text',text:String(v)}]},async execute(){throw Error('SOURCE_GEOMETRY_PATH_INVALID');}};
 runtime.ctx.on('llm/stream',async function*():AsyncGenerator<StreamChunk>{calls++;if(calls>1)throw Error('Must yield before another model step');const args='{}',name=tool.name,id='geometry-error' as any;yield{type:'block-start',index:0,blockType:'tool-call'};yield{type:'tool-call-delta',index:0,id,name,argumentsDelta:args};yield{type:'block-end',index:0,block:{type:'tool-call',id,name,arguments:args}};yield{type:'finish',reason:{kind:'tool-calls'}};});
 try{const result=await runtime.run('MainAgent','Offline error handoff fixture',{harnessTask:true,onlyTools:[tool.name],extraTools:[tool]});assert.equal(calls,1);assert.equal(result.handoff?.kind,'verification');assert.equal(result.handoff?.code,'SOURCE_GEOMETRY_PATH_INVALID');}finally{await runtime.dispose();if(old===undefined)delete process.env.CADER_GEOMETRY_ERROR_FIXTURE;else process.env.CADER_GEOMETRY_ERROR_FIXTURE=old;}
});

test('DSH returns an exact exterior-port proposal refusal for correction without ending the turn',async()=>{
 const old=process.env.CADER_GEOMETRY_RETRY_FIXTURE;process.env.CADER_GEOMETRY_RETRY_FIXTURE='offline-fixture';
 const config=await loadConfig(process.cwd());config.profiles=config.profiles.map(p=>({...p,api_key_env:'CADER_GEOMETRY_RETRY_FIXTURE'}));
 const events:any[]=[];const runtime=await createLiveRuntime({...config,root:process.cwd(),runDirectory:await mkdtemp(resolve('.cader/tests/geometry-retry-')),executionTools:[{name:'mcp__autocad__draw_polyline',description:'Offline fixture; no dispatch allowed',parameters:{type:'object'},output:{schema:{type:'string'},render:()=>[]},async execute(){throw Error('Unexpected Native dispatch');}}],onEvent:e=>events.push(e)});let models=0,compiles=0;
 runtime.ctx.on('llm/stream',async function*(request):AsyncGenerator<StreamChunk>{
  models++;if(models===3){yield{type:'finish',reason:{kind:'stop'}};return;}
  if(models===2)assert.match(JSON.stringify(request.messages),/SOURCE_GEOMETRY_EXTERIOR_CONNECTION_REQUIRED/);
  const name='cader_apply_source_batch',id=('retry-'+models)as any,args=JSON.stringify({ids:['old'],mode:'refine-source-geometry',geometry:{group_ref:'a'.repeat(64),bounds:[0,0,20,20],shapes:[{kind:'line',start:[0,10],end:[20,10]}]}});
  yield{type:'block-start',index:0,blockType:'tool-call'};yield{type:'tool-call-delta',index:0,id,name,argumentsDelta:args};yield{type:'block-end',index:0,block:{type:'tool-call',id,name,arguments:args}};yield{type:'finish',reason:{kind:'tool-calls'}};
 });
 try{const result=await runtime.run('MainAgent','Explicitly offline proposal correction fixture',{harnessTask:true,cadAction:true,onlyTools:['mcp__autocad__draw_polyline','cader_apply_cad_patch','cader_apply_source_batch'],sourceBatch:{canRefineGeometry:true,async compile(){compiles++;if(compiles===1)throw Error('SOURCE_GEOMETRY_EXTERIOR_CONNECTION_REQUIRED');throw Error(JSON.stringify({code:'SOURCE_GEOMETRY_SOURCE_SUPPORT_REQUIRED',dispatched:false,source_feedback:'Further source evidence is required'}));}}as any});assert.equal(models,3,JSON.stringify({compiles,result,events:events.filter(e=>e.type==='tool.result')}));assert.equal(compiles,2);assert.equal(result.handoff,undefined);}
 finally{await runtime.dispose();if(old===undefined)delete process.env.CADER_GEOMETRY_RETRY_FIXTURE;else process.env.CADER_GEOMETRY_RETRY_FIXTURE=old;}
});
