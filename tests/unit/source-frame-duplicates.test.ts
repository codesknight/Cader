import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtemp} from 'node:fs/promises';
import {resolve} from 'node:path';
import {loadConfig} from '@cader/config';
import {createLiveRuntime} from '@cader/dsh-adapter';
import type {SourceItem,StreamChunk} from '@cader/dsh-adapter';
import {assertSourceFrameCandidate,sourceFrameTarget} from '@cader/profile';
import {geometryFixture} from './source-geometry-fixture.js';
import {frameFact} from './source-user-fact-fixture.js';

function fixture(){
 const {index}=geometryFixture(),fact=frameFact(index.source.sha256,[45,45,95,95],4);
 const boxes=[[52,52,60,60],[63,52,71,60],[63,52,71,60],[52,65,60,73]];
 const targets:SourceItem[]=boxes.map(([x,y,a,b],i)=>({id:'frame-'+i,kind:'path',status:'proposal',closed:true,
  bounds:[x!,y!,a!,b!],points:[[x!,y!],[a!,y!],[a!,b!],[x!,b!]],stroke_width:1.5,pixel_length:2*(a!-x!+b!-y!)}));
 const box:[number,number,number,number]=[50,50,90,90];
 return{index,fact,targets,box};
}
function refusal(action:()=>unknown){
 let result:any;
 assert.throws(action,(error:Error)=>{result=JSON.parse(error.message);return result.code==='SOURCE_FRAME_TARGET_DUPLICATE';});
 assert.equal(result.dispatched,false);assert.equal(result.proposal_not_modified,true);
 return result;
}

test('four declared frames with only three unique outlines are refused with actual counts',()=>{
 const f=fixture(),before=structuredClone(f);
 const error=refusal(()=>sourceFrameTarget(f.index,f.box,f.targets,[f.fact]));
 assert.equal(error.candidate_frame_count,4);assert.equal(error.unique_frame_count,3);assert.equal(error.duplicate_frame_count,1);
 assert.deepEqual(error.source_bounds,f.box);
 assert.deepEqual(error.duplicate_groups,[{bounds:[63,52,71,60],frame_indices:[1,2],item_ids:['frame-1','frame-2']}]);
 assert.deepEqual(f,before,'no candidate is silently removed, rewritten or admitted');
});

test('partial frame queries receive duplicate feedback before source-helper admission',()=>{
 const f=fixture();
 const error=refusal(()=>assertSourceFrameCandidate(f.index,f.box,f.targets,[f.fact]));
 assert.equal(error.unique_frame_count,3);
});

test('opposite winding, repeated closing point and another width cannot hide the same outline',()=>{
 const f=fixture(),second=f.targets[2];assert(second?.kind==='path');
 second.points=[[71,60],[71,52],[63,52],[63,60],[71,60]];second.stroke_width=2;
 const error=refusal(()=>sourceFrameTarget(f.index,f.box,f.targets,[f.fact]));
 assert.equal(error.duplicate_frame_count,1);assert.deepEqual(error.duplicate_groups[0].bounds,[63,52,71,60]);
});

test('four distinct frame declarations retain all targets and the original count gate',()=>{
 const f=fixture(),last=f.targets[2];assert(last?.kind==='path');last.points=[[63,65],[71,65],[71,73],[63,73]];last.bounds=[63,65,71,73];
 const before=structuredClone(f),result=sourceFrameTarget(f.index,f.box,f.targets,[f.fact]);
 assert.equal(result?.frames.length,4);assert.deepEqual(result?.frames.map(r=>r.item_id),f.targets.map(t=>t.id));
 assert.deepEqual(f,before);
 assert.throws(()=>sourceFrameTarget(f.index,f.box,f.targets,[frameFact(f.index.source.sha256,[45,45,95,95],3)]),/SOURCE_FRAME_TARGET_COUNT/);
});

test('actual DSH lets Main read again after duplicate-frame refusal without CAD dispatch or a technical handoff',async()=>{
 const key='CADER_FRAME_DUPLICATE_FIXTURE',prior=process.env[key];process.env[key]='offline-fixture';
 const config=await loadConfig(process.cwd());config.profiles=config.profiles.map(p=>({...p,api_key_env:key}));
 let models=0,compiles=0,queries=0,native=0,helperEntries=0;const events:any[]=[],f=fixture();
 const runtime=await createLiveRuntime({...config,root:process.cwd(),onEvent:e=>events.push(e),runDirectory:await mkdtemp(resolve('.cader/tests/frame-duplicate-')),
  executionTools:[{name:'mcp__autocad__draw_polyline',description:'Offline negative control; no Native dispatch',parameters:{type:'object'},
   output:{schema:{type:'string'},render:()=>[]},async execute(){native++;throw Error('Unexpected Native dispatch');}}]});
 runtime.ctx.on('llm/stream',async function*(request):AsyncGenerator<StreamChunk>{
  models++;
  if(models===3){assert.equal(queries,1);yield{type:'finish',reason:{kind:'stop'}};return;}
  if(models===2){
   assert.match(JSON.stringify(request.messages),/SOURCE_FRAME_TARGET_DUPLICATE/);
   assert.match(JSON.stringify(request.messages),/unique_frame_count/);
   assert.equal(compiles,1);
  }
  const id=('frame-duplicate-'+models)as any,name=models===1?'cader_apply_source_batch':'cader_source_geometry_group';
  const args=JSON.stringify(models===1?{ids:['old'],mode:'refine-source-geometry',geometry:{group_ref:'a'.repeat(64),bounds:f.box,
   shapes:f.targets.map(t=>({kind:'rectangle',bounds:t.bounds,width:t.kind==='path'?t.stroke_width:1.5}))}}:{bounds:f.box});
  yield{type:'block-start',index:0,blockType:'tool-call'};
  yield{type:'tool-call-delta',index:0,id,name,argumentsDelta:args};
  yield{type:'block-end',index:0,block:{type:'tool-call',id,name,arguments:args}};
  yield{type:'finish',reason:{kind:'tool-calls'}};
 });
 try{
  const result=await runtime.run('MainAgent','Offline duplicate-frame correction fixture; no real image/model/CAD acceptance',{
   harnessTask:true,cadAction:true,onlyTools:['mcp__autocad__draw_polyline','cader_apply_cad_patch','cader_apply_source_batch','cader_source_geometry_group'],
   extraTools:[{name:'cader_source_geometry_group',description:'Offline readonly query fixture',parameters:{type:'object'},
    output:{schema:{type:'string'},render:()=>[]},async execute(){queries++;return'complete readonly membership';}}],
   sourceBatch:{canRefineGeometry:true,async compile(){compiles++;assertSourceFrameCandidate(f.index,f.box,f.targets,[f.fact]);helperEntries++;throw Error('SOURCE_RESIDUAL_HELPER_FAILED');}}as any,
  });
  assert.equal(models,3,JSON.stringify({models,compiles,queries,status:result.status,errorCode:result.errorCode,handoff:result.handoff,tools:events.filter(e=>e.type==='tool.result').map(e=>({tool:e.tool,error:e.error}))}));assert.equal(compiles,1);assert.equal(queries,1);assert.equal(native,0);
  assert.equal(result.handoff,undefined);
  assert.equal(helperEntries,0,'the actual frame preflight rejects before entering the fixture source worker');
  assert.equal(events.filter(e=>e.type==='task.source_geometry_preflight_handoff').length,0,'duplicate arguments are not explicit source-support rejections');
 }finally{await runtime.dispose();if(prior===undefined)delete process.env[key];else process.env[key]=prior;}
});
