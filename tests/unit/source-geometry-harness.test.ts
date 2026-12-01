import test from 'node:test';import assert from 'node:assert/strict';import {mkdtemp}from'node:fs/promises';import{resolve}from'node:path';
import{loadConfig}from'@cader/config';import{createLiveRuntime}from'@cader/dsh-adapter';import type{StreamChunk,ToolDefinition}from'@cader/dsh-adapter';
import{runIndexedRegions,sourceGeometryGroup,sourceGeometryCandidate,sourceGeometrySupportInput,sourceDigest,cadRequestDigest,verifySourceCheckpoint}from'@cader/profile';
import{geometryFixture}from'./source-geometry-fixture.js';import{fixtureWindowEvidence}from'./source-window-fixture.js';

// Real DSH/Scheduler, explicitly deterministic model/source/Native fixtures.
// No fixture result is evidence of real AutoCAD or original-sheet acceptance.
for(const scenario of ['accepted','source-fail','literal','quota','native-drift','capacity','unknown','visual-fail']as const)test('DSH bounded geometry migration: '+scenario,async()=>{
 const f=geometryFixture(),directory=await mkdtemp(resolve('.cader/tests/geometry-harness-'));f.work.items.safe.status='verified';
 let entities=structuredClone(f.entities),models=0,readers=0,visuals=0,frozen=false;const operations:any[]=[],writes:string[]=[],events:any[]=[];
 const facts=()=>({operations,frozen,local_connection_id:'fixture-owned',scratch:'owned',native_target:{instance_id:'instance',document_id:'doc'}});
 const definitions:ToolDefinition[]=['draw_polyline','delete_entity'].map(name=>({name:'mcp__autocad__'+name,description:'Deterministic Native fixture',parameters:{type:'object'},output:{schema:{type:'string'},render:(_a,v)=>[{type:'text',text:String(v)}]},async execute(args,exec){
  const a=args as any,create=name==='draw_polyline',id=create?8:a.object_id;writes.push(create?'create:path':'delete:'+id);
  if(create)entities.push({object_id:id,type:'AcDb2dPolyline',coordinates:a.points.flat(),coordinate_dimension:3,constant_width:a.width,normal:[0,0,1],elevation:0,closed:a.closed,bulges:a.points.map(()=>0)});else entities=entities.filter((e:any)=>e.object_id!==id);
  const unknown=scenario==='unknown'&&create;if(unknown)frozen=true;
  const op={operation_id:'op-'+operations.length,tool_call_id:String(exec.callId),tool:name,outcome:unknown?'unknown':'committed',dispatched:true,created_entity_ids:create?[id]:[],request_arguments_sha256:cadRequestDigest(name,a),execution_receipt:{status:'succeeded',native_acknowledged:!unknown,affected_entities:{complete:true,created:create?[String(id)]:[],deleted:create?[]:[String(id)],modified:[]}}};operations.push(op);return JSON.stringify({operation:op});
 }}));
 const prior=process.env.CADER_GEOMETRY_FIXTURE;process.env.CADER_GEOMETRY_FIXTURE='offline-fixture';const config=await loadConfig(process.cwd());config.profiles=config.profiles.map(p=>({...p,api_key_env:'CADER_GEOMETRY_FIXTURE'}));if(scenario==='capacity')config.runtime.max_cad_operations_per_round=1;
 const runtime=await createLiveRuntime({...config,root:process.cwd(),runDirectory:directory,executionTools:definitions,executionState:facts,onEvent:e=>events.push(e)});
 runtime.ctx.on('llm/stream',async function*(request):AsyncGenerator<StreamChunk>{models++;if(models>2){yield{type:'finish',reason:{kind:'stop'}};return;}
  const name=models===1?'cader_source_geometry_group':'cader_apply_source_batch';assert.ok(request.tools?.some(t=>t.name===name));
  const tool=request.tools?.find(t=>t.name==='cader_apply_source_batch');assert.ok(JSON.stringify(tool).includes('refine-source-geometry'));
  const args=JSON.stringify(models===1?{bounds:f.proposal.bounds}:{ids:['old'],mode:'refine-source-geometry',geometry:f.proposal}),id=('geometry-'+models)as any;
  yield{type:'block-start',index:0,blockType:'tool-call'};yield{type:'tool-call-delta',index:0,id,name,argumentsDelta:args};yield{type:'block-end',index:0,block:{type:'tool-call',id,name,arguments:args}};yield{type:'finish',reason:{kind:'tool-calls'}};
 });
 Object.assign(runtime,{fitSourcePaths:undefined,proposeSourceGaps:undefined,observeSourceLabel:undefined,locateSourceLabels:undefined,checkSourceGeometry:async(_p:any,input:any)=>{assert.deepEqual(writes,[]);const support=structuredClone(f.support);support.input_sha256=sourceDigest(input);if(scenario==='source-fail')support.geometry_supported=false;return{path:'fixture-support',report:support};},observeSourceGeometry:async()=>{readers++;assert.deepEqual(writes,[]);if(scenario==='quota')throw Error('QUOTA');if(scenario==='native-drift')entities[1].constant_width++;const r=structuredClone(f.roles);if(scenario==='literal')r.attempts[0].reading.contains_literal_text=true;return r;},reviewCadView:async(question:string)=>{
  visuals++;const q=JSON.parse(question),scope=q.review_scope,status=scenario==='visual-fail'?'fail':'pass';
  return{image_ref:'fixture-'+visuals,review_valid:true,evidence:{document:'owned',reference:{sha256:f.index.source.sha256},review_scope:scope,...fixtureWindowEvidence(scope)},structured:{verdict:status,defects:[],checklist:q.requirements.map((r:any)=>({requirement_id:r.id,status}))},scope_report:{scope_id:scope.id,checked_entity_ids:scope.entity_ids,geometry_checks:scope.entity_ids.map((entity_id:number)=>({entity_id,check:'primitive_visibility',status,evidence:'fixture'}))}};
 }});
 const region:any={id:'source_tile_0',status:'blocked',source_path_repair_requested:true,batches:[],repairs:0,window_review:{parts:[{scope:{view:{sourceView:{crop:{left:40,top:40,width:60,height:60}}}},review:{review_valid:true,structured:{verdict:'fail',defects:[{source_bounds:[[0,0],[1,1]]}]}}}]}};
 const other:any={id:'source_tile_1',status:'partial_verified',batches:[],repairs:0},p:any={document:'owned',source_worklist:f.work,regions:[region,other],plan:{regions:[{id:region.id},{id:other.id}]}};
 const snapshot=async()=>({entities:structuredClone(entities),document:'owned',scope:'full_document'});
 const context:any={index:f.index,progressive:p,sourcePath:'offline-not-uploaded',task:'generic source redraw',runtime,owner:{runDirectory:directory,definitions:()=>definitions,facts},observe:snapshot,async enter(){},async persist(){},async checkpoint(){},async assertSource(){},emit:(e:any)=>events.push(e),onVisual(){},onEvidenceError(){},model:(instruction:string,request:any)=>runtime.run('MainAgent',instruction,{...request,image:undefined,imageView:undefined,harnessTask:true})};
 try{
  if(scenario==='unknown'){await assert.rejects(runIndexedRegions(context),/CAD_WRITE_FROZEN/);assert.deepEqual(writes,['create:path']);assert.equal(f.work.pending_source_geometry.unknown,true);return;}
  await runIndexedRegions(context);
  if(['source-fail','literal','quota','native-drift','capacity'].includes(scenario)){assert.deepEqual(writes,[]);assert.equal(f.work.pending_source_geometry,undefined);assert.equal(readers,['source-fail','capacity'].includes(scenario)?0:1);assert.ok(events.some(e=>e.type==='tool.result'&&e.tool==='cader_apply_source_batch'&&e.isError));return;}
  assert.deepEqual(writes,['create:path','delete:1']);assert.equal(f.work.source_geometry_revisions.length,1);assert.equal(f.work.pending_source_geometry,undefined);assert.equal(verifySourceCheckpoint(f.index,f.work,entities).ok,true);assert.equal(f.work.source_geometry_revisions[0].quality_accepted,false);assert.ok(visuals>=1);
  if(scenario==='visual-fail'){assert.equal(f.work.source_geometry_revisions[0].local_review.accepted,false);assert.ok(p.regions.some((r:any)=>r.status!=='verified'));assert.ok(events.some(e=>e.type==='tool.result'&&e.tool==='cader_apply_source_batch'&&e.isError));return;}
  assert.equal(events.find(e=>e.type==='tool.result'&&e.tool==='cader_apply_source_batch')?.isError,false);assert.equal(f.work.source_geometry_revisions[0].local_review.accepted,true);assert.ok(visuals>=3,'Local repair does not substitute for both complete original windows');assert.ok(p.regions.every((r:any)=>r.status==='verified'));assert.equal(readers,1);
 }finally{await runtime.dispose();if(prior===undefined)delete process.env.CADER_GEOMETRY_FIXTURE;else process.env.CADER_GEOMETRY_FIXTURE=prior;}
});
