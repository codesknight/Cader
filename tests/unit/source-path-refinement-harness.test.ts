import test from 'node:test';
import assert from 'node:assert/strict';
import {resolve} from 'node:path';
import {loadConfig} from '@cader/config';
import {createLiveRuntime} from '@cader/dsh-adapter';
import type {StreamChunk,ToolDefinition} from '@cader/dsh-adapter';
import {createSourceWorklist,sourceItemOperation,runIndexedRegions,cadRequestDigest} from '@cader/profile';
import {fixtureWindowEvidence} from './source-window-fixture.js';

// Real DSH dispatch and Scheduler, deterministic source/model/Native fixtures.
// This never calls a paid provider or claims an actual AutoCAD drawing.
for(const scenario of ['accepted','bypass','source_rejected','budget_preflight','auto_route'])test('DSH routes one local path replacement through source proofs and serial Patch: '+scenario,async()=>{
 const bypass=scenario==='bypass';
 const prior=process.env.CADER_PATH_FIXTURE;process.env.CADER_PATH_FIXTURE='offline-path-fixture';
 const item:any={id:'stroke',kind:'path',status:'proposal',bounds:[10,20,70,60],points:[[10,20],[70,20],[70,60]],closed:false,pixel_length:100,stroke_width:1};
 const index:any={source:{sha256:'a'.repeat(64),width:100,height:100},tiles:[{owner:[0,0,100,100],view:[0,0,100,100]}],items:[item]};
 const work=createSourceWorklist(index,'frozen'),s=work.items.stroke!;Object.assign(s,{status:'verified',entity_ids:[1],operation_ids:['original']});
 const native=(id:number,a:any)=>({object_id:id,type:'AcDb2dPolyline',coordinates:a.points.flat(),coordinate_dimension:3,closed:a.closed,constant_width:a.width,normal:[0,0,1],elevation:0,bulges:a.points.map(()=>0),bounding_box:{min:[100,400,0],max:[700,800,0]}});
 let entities=[native(1,sourceItemOperation(index,item,s).arguments)],writes=0,models=0,sourceReads=0,visuals=0;
 const operations:any[]=[],facts=()=>({operations,local_connection_id:'owner',scratch:'owned',frozen:false,native_target:{instance_id:'mcp',document_id:'doc'}});
 const definitions:ToolDefinition[]=['draw_polyline','delete_entity'].map(name=>({name:'mcp__autocad__'+name,description:'Fixture native '+name,parameters:{type:'object'},output:{schema:{type:'string'},render:(_a,v)=>[{type:'text',text:String(v)}]},async execute(args,exec){
  writes++;const a=args as any,created=name==='draw_polyline'?[2]:[],deleted=name==='delete_entity'?[1]:[];
  if(created.length)entities.push(native(2,a));else{assert.equal(a.object_id,1);entities=entities.filter(e=>e.object_id!==1);}
  const op={operation_id:'op'+writes,tool_call_id:String(exec.callId),tool:name,outcome:'committed',created_entity_ids:created,request_arguments_sha256:cadRequestDigest(name,a),execution_receipt:{native_acknowledged:true,status:'succeeded',affected_entities:{created:created.map(String),deleted:deleted.map(String),modified:[]}}};operations.push(op);return JSON.stringify({operation:op,observed:entities});
 }}));
 const config=await loadConfig(process.cwd());config.profiles=config.profiles.map(p=>({...p,api_key_env:'CADER_PATH_FIXTURE'}));if(scenario==='budget_preflight')config.runtime.max_cad_operations_per_round=1;
 const runtime=await createLiveRuntime({...config,root:process.cwd(),runDirectory:resolve('.cader/tests/source-path-'+scenario),executionTools:definitions,executionState:facts});
 const path={points:[[10,20],[69,20],[70,60]],closed:false,stroke_width:1.5};
 runtime.ctx.on('llm/stream',async function*():AsyncGenerator<StreamChunk>{
  if(++models>1){yield {type:'finish',reason:{kind:'stop'}};return;}
  const name=bypass?'mcp__autocad__delete_entity':'cader_apply_source_batch',args=JSON.stringify(bypass?{object_id:1}:{ids:['stroke'],mode:'refine-source-path',path}),id='path-refinement' as Extract<StreamChunk,{type:'tool-call-delta'}>['id'];
  yield {type:'block-start',index:0,blockType:'tool-call'};yield {type:'tool-call-delta',index:0,id,name,argumentsDelta:args};yield {type:'block-end',index:0,block:{type:'tool-call',id,name,arguments:args}};yield {type:'finish',reason:{kind:'tool-calls'}};
 });
 Object.assign(runtime,{proposeSourceGaps:undefined,inspectSourceTypography:undefined,checkSourcePaths:async()=>({path:'fixture-proof',report:{source_sha256:index.source.sha256,method:'independent-source-raster-support/1',checks:[{id:'stroke',source_supported:scenario!=='source_rejected'}]}}),reviewIndexedSource:async()=>{sourceReads++;return {source_sha256:index.source.sha256,complete_source_accepted:false,index_item_ids:['stroke'],items:[{id:'stroke',status:'clear'}],attempts:[{id:'source-reader'}]};},reviewCadView:async(question:string)=>{
  visuals++;const q=JSON.parse(question),scope=q.review_scope;
  const status=scenario==='auto_route'&&visuals===1?'fail':'pass';
  return {review_valid:true,image_ref:'fixture-'+visuals,evidence:{document:'owned',reference:scope.geometry_only?null:{sha256:index.source.sha256},review_scope:scope,...fixtureWindowEvidence(scope)},structured:{verdict:status,checklist:q.requirements.map((r:any)=>({requirement_id:r.id,status}))},scope_report:{scope_id:scope.id,checked_entity_ids:scope.entity_ids,geometry_checks:scope.entity_ids.map((id:number)=>({entity_id:id,check:'primitive_visibility',status,evidence:'fixture'}))}};
 }});
 const region:any={id:'source_tile_0',status:scenario==='auto_route'?'partial_verified':'blocked',source_path_repair_requested:scenario!=='auto_route',entity_ids:[1],batches:[],repairs:0},p:any={source_worklist:work,document:'owned',regions:[region],plan:{regions:[{id:region.id}]}};
 const snapshot=async()=>({document:'owned',scope:'full_document',entities:structuredClone(entities)});
 try{
  await runIndexedRegions({index,progressive:p,runtime,owner:{facts,definitions:()=>definitions} as any,sourcePath:'fixture-not-uploaded',task:'generic drawing',model:(instruction:string,request:any)=>runtime.run('MainAgent',instruction,{...request,image:undefined,imageView:undefined,harnessTask:true}),observe:snapshot,observeTargets:snapshot,enter:async()=>{},persist:async()=>{},checkpoint:async()=>{},assertSource:async()=>{},emit(){},onVisual(){},onEvidenceError(){}} as any);
  if(['bypass','source_rejected','budget_preflight'].includes(scenario)){assert.equal(writes,0);assert.equal(sourceReads,0,'Reject unsupported/over-budget work before a paid source review');assert.equal(region.failure,'SOURCE_PATH_REFINEMENT_NO_PROGRESS');assert.deepEqual(s.entity_ids,[1]);}
  else{assert.equal(writes,2);assert.equal(models,1);assert.equal(sourceReads,1);assert.equal(visuals,scenario==='auto_route'?3:2,'Both affected-path rendering and NEW complete source window are required');assert.deepEqual(s.entity_ids,[2]);assert.equal(s.path_revision!.quality_accepted,false);assert.equal(region.status,'verified');assert.equal(runtime.budgetState().cad_reservations,2);}
 }finally{await runtime.dispose();if(prior===undefined)delete process.env.CADER_PATH_FIXTURE;else process.env.CADER_PATH_FIXTURE=prior;}
});
