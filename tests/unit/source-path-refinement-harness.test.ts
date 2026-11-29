import test from 'node:test';
import assert from 'node:assert/strict';
import {resolve} from 'node:path';
import {loadConfig} from '@cader/config';
import {createLiveRuntime} from '@cader/dsh-adapter';
import type {StreamChunk,ToolDefinition} from '@cader/dsh-adapter';
import {createSourceWorklist,sourceItemOperation,runIndexedRegions,cadRequestDigest,sourcePathCandidate,prepareSourcePathRefinement,reconcileSourceBatch,sourceDigest} from '@cader/profile';
import {fixtureWindowEvidence} from './source-window-fixture.js';

// Real DSH dispatch and Scheduler, deterministic source/model/Native fixtures.
// This never calls a paid provider or claims an actual AutoCAD drawing.
for(const scenario of ['accepted','bypass','source_rejected','budget_preflight','auto_route','known_prefix_final_round','two_paths_one_round','unchanged_before_paid','source_feedback_retry','inspection_then_repair','inspection_stale'])test('DSH routes one local path replacement through source proofs and serial Patch: '+scenario,async()=>{
 const bypass=scenario==='bypass';
 const prior=process.env.CADER_PATH_FIXTURE;process.env.CADER_PATH_FIXTURE='offline-path-fixture';
 const item:any={id:'stroke',kind:'path',status:'proposal',bounds:[10,20,70,60],points:[[10,20],[70,20],[70,60]],closed:false,pixel_length:100,stroke_width:1};
 const index:any={source:{sha256:'a'.repeat(64),width:100,height:100},tiles:[{owner:[0,0,100,100],view:[0,0,100,100]}],items:[item]};
 const work=createSourceWorklist(index,'frozen'),s=work.items.stroke!;Object.assign(s,{status:'verified',entity_ids:[1],operation_ids:['original']});
 const native=(id:number,a:any)=>({object_id:id,type:'AcDb2dPolyline',coordinates:a.points.flat(),coordinate_dimension:3,closed:a.closed,constant_width:a.width,normal:[0,0,1],elevation:0,bulges:a.points.map(()=>0),bounding_box:{min:[100,400,0],max:[700,800,0]}});
 let entities=[native(1,sourceItemOperation(index,item,s).arguments)],writes=0,models=0,sourceReads=0,visuals=0,captures=0;
 const inspection=scenario.startsWith('inspection_');
 const operations:any[]=[],facts=()=>({operations,local_connection_id:'owner',scratch:'owned',frozen:false,native_target:{instance_id:'mcp',document_id:'doc'}});
 const definitions:ToolDefinition[]=['draw_polyline','delete_entity'].map(name=>({name:'mcp__autocad__'+name,description:'Fixture native '+name,parameters:{type:'object'},output:{schema:{type:'string'},render:(_a,v)=>[{type:'text',text:String(v)}]},async execute(args,exec){
  writes++;const a=args as any,created=name==='draw_polyline'?[entities.some(e=>e.object_id===2)?4:2]:[],deleted=name==='delete_entity'?[a.object_id]:[];
  if(created.length)entities.push(native(created[0]!,a));else{assert.ok([1,3].includes(a.object_id));entities=entities.filter(e=>e.object_id!==a.object_id);}
  const op={operation_id:'op'+writes,tool_call_id:String(exec.callId),tool:name,outcome:'committed',created_entity_ids:created,request_arguments_sha256:cadRequestDigest(name,a),execution_receipt:{native_acknowledged:true,status:'succeeded',affected_entities:{created:created.map(String),deleted:deleted.map(String),modified:[]}}};operations.push(op);return JSON.stringify({operation:op,observed:entities});
 }}));
 const config=await loadConfig(process.cwd());config.profiles=config.profiles.map(p=>({...p,api_key_env:'CADER_PATH_FIXTURE'}));if(scenario==='budget_preflight')config.runtime.max_cad_operations_per_round=1;
 const runtime=await createLiveRuntime({...config,root:process.cwd(),runDirectory:resolve('.cader/tests/source-path-'+scenario),executionTools:definitions,executionState:facts,captureCadView:async()=>{captures++;throw Error('Cached repair inspection must not recapture');}});
 const path={points:[[10,20],[69,20],[70,60]],closed:false,stroke_width:1.5};
 if(scenario==='two_paths_one_round'){
  const second={...item,id:'stroke2',points:item.points.map(([x,y]:number[])=>[x!,y!+10]),bounds:[10,30,70,70]};index.items.push(second);work.index_sha256=sourceDigest(index);work.items.stroke2={status:'verified',entity_ids:[3],operation_ids:['original2']};entities.push(native(3,sourceItemOperation(index,second,work.items.stroke2).arguments));
 }
 if(scenario==='known_prefix_final_round'){
  const target=sourcePathCandidate(index,item,path as any),evidence:any={support:{source_sha256:index.source.sha256,method:'independent-source-raster-support/1',checks:[{id:'stroke',source_supported:true}]},reading:{source_sha256:index.source.sha256,complete_source_accepted:false,index_item_ids:['stroke'],items:[{id:'stroke',status:'clear'}],attempts:[{id:'fixture-prior-source'}]}};
  const compiled=prepareSourcePathRefinement(index,work,'stroke',target,evidence,entities,'prior-prefix',0,2),create:any={operation_id:'prefix-created',tool_call_id:'prior-prefix:patch:0',tool:'draw_polyline',outcome:'committed',created_entity_ids:[2],request_arguments_sha256:cadRequestDigest(compiled.operations[0]!.tool,compiled.operations[0]!.arguments),execution_receipt:{status:'succeeded',native_acknowledged:true,affected_entities:{created:['2'],modified:[],deleted:[]}}};
  operations.push(create);entities.push(native(2,compiled.operations[0]!.arguments));reconcileSourceBatch(work,operations);s.pending_path_revision!.repair_round=3;work.active_batch=null;
 }
 runtime.ctx.on('llm/stream',async function*(request):AsyncGenerator<StreamChunk>{
  if(++models>(scenario==='two_paths_one_round'||scenario==='source_feedback_retry'||inspection?2:1)){yield {type:'finish',reason:{kind:'stop'}};return;}
  if(scenario==='source_feedback_retry'&&models===2)assert.ok(JSON.stringify(request.messages).includes('SOURCE_FEEDBACK_RETRY_STAMP'),'Actual independent feedback must reach MainAgent tool context');
  if(inspection&&models===1)assert.ok(request.tools?.some(t=>t.name==='cader_review_cad_view'));
  const second=scenario==='two_paths_one_round'&&models===2,p=scenario==='unchanged_before_paid'?{points:item.points,closed:false,stroke_width:1}:second?{...path,points:path.points.map(([x,y])=>[x!,y!+10])}:path;
  const name=inspection&&models===1?'cader_review_cad_view':bypass?'mcp__autocad__delete_entity':'cader_apply_source_batch',args=JSON.stringify(inspection&&models===1?{question:'Inspect current failure as evidence for local repair'}:bypass?{object_id:1}:{ids:[second?'stroke2':'stroke'],mode:'refine-source-path',path:p}),id=('path-refinement-'+models) as Extract<StreamChunk,{type:'tool-call-delta'}>['id'];
  yield {type:'block-start',index:0,blockType:'tool-call'};yield {type:'tool-call-delta',index:0,id,name,argumentsDelta:args};yield {type:'block-end',index:0,block:{type:'tool-call',id,name,arguments:args}};yield {type:'finish',reason:{kind:'tool-calls'}};
 });
 Object.assign(runtime,{proposeSourceGaps:undefined,inspectSourceTypography:undefined,isCadReviewCurrent:async()=>scenario!=='inspection_stale',checkSourcePaths:async(_p:unknown,_i:unknown,items:any[])=>({path:'fixture-proof',report:{source_sha256:index.source.sha256,method:'independent-source-raster-support/1',checks:[{id:items[0].id,source_supported:scenario!=='source_rejected'}]}}),reviewIndexedSource:async(_p:unknown,_i:unknown,items:any[])=>{sourceReads++;return {source_sha256:index.source.sha256,complete_source_accepted:false,view:{crop:{left:0,top:0,width:100,height:100}},index_item_ids:[items[0].id],items:[{id:items[0].id,status:scenario==='source_feedback_retry'&&sourceReads===1?'reject':'clear',evidence:'SOURCE_FEEDBACK_RETRY_STAMP: observed source stroke differs; inspect the actual crop.'}],attempts:[{id:'source-reader'}]};},reviewCadView:async(question:string)=>{
  visuals++;const q=JSON.parse(question),scope=q.review_scope;
  const status=(scenario==='auto_route'||inspection)&&visuals===1?'fail':'pass';
  return {review_valid:true,image_ref:'fixture-'+visuals,evidence:{document:'owned',reference:scope.geometry_only?null:{sha256:index.source.sha256},review_scope:scope,...fixtureWindowEvidence(scope)},structured:{verdict:status,checklist:q.requirements.map((r:any)=>({requirement_id:r.id,status}))},scope_report:{scope_id:scope.id,checked_entity_ids:scope.entity_ids,geometry_checks:scope.entity_ids.map((id:number)=>({entity_id:id,check:'primitive_visibility',status,evidence:'fixture'}))}};
 }});
 const region:any={id:'source_tile_0',status:scenario==='auto_route'||inspection?'partial_verified':'blocked',source_path_repair_requested:scenario!=='auto_route'&&!inspection,entity_ids:[1],batches:[],repairs:0},p:any={source_worklist:work,document:'owned',regions:[region],plan:{regions:[{id:region.id}]}};
 if(scenario==='known_prefix_final_round')region.source_path_repair_attempts=3;
 const snapshot=async()=>({document:'owned',scope:'full_document',entities:structuredClone(entities)});
 const rounds:number[]=[];
 try{
  await runIndexedRegions({textRepairCycle:scenario==='known_prefix_final_round'?3:scenario==='two_paths_one_round'?2:0,onRepairRound:(r:number)=>rounds.push(r),index,progressive:p,runtime,owner:{facts,definitions:()=>definitions} as any,sourcePath:'fixture-not-uploaded',task:'generic drawing',model:(instruction:string,request:any)=>runtime.run('MainAgent',instruction,{...request,image:undefined,imageView:undefined,harnessTask:true}),observe:snapshot,observeTargets:snapshot,enter:async()=>{},persist:async()=>{},checkpoint:async()=>{},assertSource:async()=>{},emit(){},onVisual(){},onEvidenceError(){}} as any);
  if(['bypass','source_rejected','budget_preflight','unchanged_before_paid','inspection_stale'].includes(scenario)){assert.equal(writes,0);assert.equal(sourceReads,0,'Reject unsupported/over-budget/stale work before a paid source review');assert.equal(region.failure,'SOURCE_PATH_REFINEMENT_NO_PROGRESS');assert.deepEqual(s.entity_ids,[1]);}
  else{const prefix=scenario==='known_prefix_final_round',two=scenario==='two_paths_one_round',retry=scenario==='source_feedback_retry';assert.equal(writes,prefix?1:two?4:2);assert.equal(models,two||retry||inspection?3:2,'Inspection and rejection feedback may be followed by a new repair decision');assert.equal(sourceReads,prefix?0:two||retry?2:1);assert.equal(visuals,scenario==='auto_route'||two||inspection?3:2,'Every changed batch and NEW complete source window remain required');assert.deepEqual(s.entity_ids,[2]);assert.equal(s.path_revision!.quality_accepted,false);assert.equal(region.status,'verified');assert.equal(runtime.budgetState().cad_reservations,prefix?1:two?4:2);if(two){assert.deepEqual(work.items.stroke2!.entity_ids,[4]);assert.deepEqual(rounds,[3]);}if(prefix)assert.deepEqual(rounds,[]);}
  assert.equal(captures,0,'Current repair observations reuse bound evidence, never an extra screenshot');
 }finally{await runtime.dispose();if(prior===undefined)delete process.env.CADER_PATH_FIXTURE;else process.env.CADER_PATH_FIXTURE=prior;}
});
