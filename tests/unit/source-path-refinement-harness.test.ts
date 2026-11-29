import test from 'node:test';
import assert from 'node:assert/strict';
import {resolve} from 'node:path';
import {loadConfig} from '@cader/config';
import {createLiveRuntime} from '@cader/dsh-adapter';
import type {StreamChunk,ToolDefinition} from '@cader/dsh-adapter';
import {createSourceWorklist,sourceItemOperation,runIndexedRegions,cadRequestDigest,sourcePathCandidate,prepareSourcePathRefinement,reconcileSourceBatch,sourceDigest} from '@cader/profile';
import {fixtureWindowEvidence} from './source-window-fixture.js';

function candidateReference(value:unknown):string|undefined{
 if(typeof value==='string')return value.replaceAll('\\"','"').match(/"candidate_ref"\s*:\s*"([a-f0-9]{64})"/)?.[1];
 if(value&&typeof value==='object')for(const child of Object.values(value)){const ref=candidateReference(child);if(ref)return ref;}
 return undefined;
}

// Real DSH dispatch and Scheduler, deterministic source/model/Native fixtures.
// This never calls a paid provider or claims an actual AutoCAD drawing.
for(const scenario of ['accepted','bypass','source_rejected','budget_preflight','auto_route','known_prefix_final_round','two_paths_one_round','unchanged_before_paid','source_feedback_retry','inspection_then_repair','inspection_stale','fit_then_repair','fit_foreign','configured_fourth_round','fit_helper_failed','fit_unknown_ref','known_prefix_candidate_ref'])test('DSH routes one local path replacement through source proofs and serial Patch: '+scenario,async()=>{
 const bypass=scenario==='bypass';
 const prior=process.env.CADER_PATH_FIXTURE;process.env.CADER_PATH_FIXTURE='offline-path-fixture';
 const item:any={id:'stroke',kind:'path',status:'proposal',bounds:[10,20,70,60],points:[[10,20],[70,20],[70,60]],closed:false,pixel_length:100,stroke_width:1};
 const index:any={source:{sha256:'a'.repeat(64),width:100,height:100},tiles:[{owner:[0,0,100,100],view:[0,0,100,100]}],items:[item]};
 const work=createSourceWorklist(index,'frozen'),s=work.items.stroke!;Object.assign(s,{status:'verified',entity_ids:[1],operation_ids:['original']});
 const native=(id:number,a:any)=>({object_id:id,type:'AcDb2dPolyline',coordinates:a.points.flat(),coordinate_dimension:3,closed:a.closed,constant_width:a.width,normal:[0,0,1],elevation:0,bulges:a.points.map(()=>0),bounding_box:{min:[100,400,0],max:[700,800,0]}});
 let entities=[native(1,sourceItemOperation(index,item,s).arguments)],writes=0,models=0,sourceReads=0,visuals=0,captures=0;
 const inspection=scenario.startsWith('inspection_'),fit=scenario.startsWith('fit_');let fitReads=0;
 const operations:any[]=[],facts=()=>({operations,local_connection_id:'owner',scratch:'owned',frozen:false,native_target:{instance_id:'mcp',document_id:'doc'}});
 const definitions:ToolDefinition[]=['draw_polyline','delete_entity'].map(name=>({name:'mcp__autocad__'+name,description:'Fixture native '+name,parameters:{type:'object'},output:{schema:{type:'string'},render:(_a,v)=>[{type:'text',text:String(v)}]},async execute(args,exec){
  writes++;const a=args as any,created=name==='draw_polyline'?[entities.some(e=>e.object_id===2)?4:2]:[],deleted=name==='delete_entity'?[a.object_id]:[];
  if(created.length)entities.push(native(created[0]!,a));else{assert.ok([1,3].includes(a.object_id));entities=entities.filter(e=>e.object_id!==a.object_id);}
  const op={operation_id:'op'+writes,tool_call_id:String(exec.callId),tool:name,outcome:'committed',created_entity_ids:created,request_arguments_sha256:cadRequestDigest(name,a),execution_receipt:{native_acknowledged:true,status:'succeeded',affected_entities:{created:created.map(String),deleted:deleted.map(String),modified:[]}}};operations.push(op);return JSON.stringify({operation:op,observed:entities});
 }}));
 const config=await loadConfig(process.cwd());config.profiles=config.profiles.map(p=>({...p,api_key_env:'CADER_PATH_FIXTURE'}));if(scenario==='budget_preflight')config.runtime.max_cad_operations_per_round=1;if(scenario==='configured_fourth_round')config.runtime.max_correction_rounds=4;
 const runtime=await createLiveRuntime({...config,root:process.cwd(),runDirectory:resolve('.cader/tests/source-path-'+scenario),executionTools:definitions,executionState:facts,captureCadView:async()=>{captures++;throw Error('Cached repair inspection must not recapture');}});
 const path={points:[[10,20],[69,20],[70,60]],closed:false,stroke_width:1.5};
 if(scenario==='two_paths_one_round'){
  const second={...item,id:'stroke2',points:item.points.map(([x,y]:number[])=>[x!,y!+10]),bounds:[10,30,70,70]};index.items.push(second);work.index_sha256=sourceDigest(index);work.items.stroke2={status:'verified',entity_ids:[3],operation_ids:['original2']};entities.push(native(3,sourceItemOperation(index,second,work.items.stroke2).arguments));
 }
 if(scenario.startsWith('known_prefix_')){
  const target=sourcePathCandidate(index,item,path as any),evidence:any={support:{source_sha256:index.source.sha256,method:'independent-source-raster-support/1',checks:[{id:'stroke',source_supported:true}]},reading:{source_sha256:index.source.sha256,complete_source_accepted:false,index_item_ids:['stroke'],items:[{id:'stroke',status:'clear'}],attempts:[{id:'fixture-prior-source'}]}};
  const compiled=prepareSourcePathRefinement(index,work,'stroke',target,evidence,entities,'prior-prefix',0,2),create:any={operation_id:'prefix-created',tool_call_id:'prior-prefix:patch:0',tool:'draw_polyline',outcome:'committed',created_entity_ids:[2],request_arguments_sha256:cadRequestDigest(compiled.operations[0]!.tool,compiled.operations[0]!.arguments),execution_receipt:{status:'succeeded',native_acknowledged:true,affected_entities:{created:['2'],modified:[],deleted:[]}}};
  operations.push(create);entities.push(native(2,compiled.operations[0]!.arguments));reconcileSourceBatch(work,operations);s.pending_path_revision!.repair_round=3;work.active_batch=null;
 }
 runtime.ctx.on('llm/stream',async function*(request):AsyncGenerator<StreamChunk>{
  if(++models>(scenario==='two_paths_one_round'||scenario==='source_feedback_retry'||inspection||fit?2:1)){yield {type:'finish',reason:{kind:'stop'}};return;}
  if(scenario==='source_feedback_retry'&&models===2)assert.ok(JSON.stringify(request.messages).includes('SOURCE_FEEDBACK_RETRY_STAMP'),'Actual independent feedback must reach MainAgent tool context');
  if(inspection&&models===1)assert.ok(request.tools?.some(t=>t.name==='cader_review_cad_view'));
  const second=scenario==='two_paths_one_round'&&models===2,p=scenario==='unchanged_before_paid'?{points:item.points,closed:false,stroke_width:1}:second?{...path,points:path.points.map(([x,y])=>[x!,y!+10])}:path;
  const name=fit&&models===1?'cader_fit_source_path':inspection&&models===1?'cader_review_cad_view':bypass?'mcp__autocad__delete_entity':'cader_apply_source_batch',args=JSON.stringify(fit&&models===1?{id:scenario==='fit_foreign'?'outside-local-context':'stroke'}:inspection&&models===1?{question:'Inspect current failure as evidence for local repair'}:bypass?{object_id:1}:{ids:[second?'stroke2':'stroke'],mode:'refine-source-path',...scenario==='fit_then_repair'||scenario==='fit_unknown_ref'||scenario==='known_prefix_candidate_ref'?{candidate_ref:scenario==='fit_unknown_ref'?'f'.repeat(64):candidateReference(request.messages)}:{path:p}}),id=('path-refinement-'+models) as Extract<StreamChunk,{type:'tool-call-delta'}>['id'];
  yield {type:'block-start',index:0,blockType:'tool-call'};yield {type:'tool-call-delta',index:0,id,name,argumentsDelta:args};yield {type:'block-end',index:0,block:{type:'tool-call',id,name,arguments:args}};yield {type:'finish',reason:{kind:'tool-calls'}};
 });
 Object.assign(runtime,{fitSourcePaths:async(_p:unknown,_i:unknown,items:any[])=>{fitReads++;if(scenario==='fit_helper_failed')throw Error('SOURCE_HELPER_RESOURCE_EXHAUSTED');assert.equal(writes,0);assert.deepEqual(items[0].points,item.points);return {path:'fixture-curve-report',report:{source_sha256:index.source.sha256,proposals:[{id:'stroke',path}],unavailable:[],quality_accepted:false}};},proposeSourceGaps:undefined,inspectSourceTypography:undefined,isCadReviewCurrent:async()=>scenario!=='inspection_stale',checkSourcePaths:async(_p:unknown,_i:unknown,items:any[])=>({path:'fixture-proof',report:{source_sha256:index.source.sha256,method:'independent-source-raster-support/1',checks:[{id:items[0].id,source_supported:scenario!=='source_rejected'}]}}),reviewIndexedSource:async(_p:unknown,_i:unknown,items:any[])=>{sourceReads++;return {source_sha256:index.source.sha256,complete_source_accepted:false,view:{crop:{left:0,top:0,width:100,height:100}},index_item_ids:[items[0].id],items:[{id:items[0].id,status:scenario==='source_feedback_retry'&&sourceReads===1?'reject':'clear',evidence:'SOURCE_FEEDBACK_RETRY_STAMP: observed source stroke differs; inspect the actual crop.'}],attempts:[{id:'source-reader'}]};},reviewCadView:async(question:string)=>{
  visuals++;const q=JSON.parse(question),scope=q.review_scope;
  const status=(scenario==='auto_route'||inspection)&&visuals===1?'fail':'pass';
  return {review_valid:true,image_ref:'fixture-'+visuals,evidence:{document:'owned',reference:scope.geometry_only?null:{sha256:index.source.sha256},review_scope:scope,...fixtureWindowEvidence(scope)},structured:{verdict:status,checklist:q.requirements.map((r:any)=>({requirement_id:r.id,status}))},scope_report:{scope_id:scope.id,checked_entity_ids:scope.entity_ids,geometry_checks:scope.entity_ids.map((id:number)=>({entity_id:id,check:'primitive_visibility',status,evidence:'fixture'}))}};
 }});
 const region:any={id:'source_tile_0',status:scenario==='auto_route'||inspection?'partial_verified':'blocked',source_path_repair_requested:scenario!=='auto_route'&&!inspection,entity_ids:[1],batches:[],repairs:0},p:any={source_worklist:work,document:'owned',regions:[region],plan:{regions:[{id:region.id}]}};
 if(scenario.startsWith('known_prefix_')||scenario==='configured_fourth_round')region.source_path_repair_attempts=3;
 const snapshot=async()=>({document:'owned',scope:'full_document',entities:structuredClone(entities)});
 const rounds:number[]=[];
 try{
  await runIndexedRegions({textRepairCycle:scenario.startsWith('known_prefix_')||scenario==='configured_fourth_round'?3:scenario==='two_paths_one_round'?2:0,onRepairRound:(r:number)=>rounds.push(r),index,progressive:p,runtime,owner:{facts,definitions:()=>definitions} as any,sourcePath:'fixture-not-uploaded',task:'generic drawing',model:(instruction:string,request:any)=>runtime.run('MainAgent',instruction,{...request,image:undefined,imageView:undefined,harnessTask:true}),observe:snapshot,observeTargets:snapshot,enter:async()=>{},persist:async()=>{},checkpoint:async()=>{},assertSource:async()=>{},emit(){},onVisual(){},onEvidenceError(){}} as any);
  if(['bypass','source_rejected','budget_preflight','unchanged_before_paid','inspection_stale','fit_helper_failed','fit_unknown_ref'].includes(scenario)){assert.equal(writes,0);assert.equal(sourceReads,0,'Reject unsupported/over-budget/stale work before a paid source review');assert.equal(region.failure,'SOURCE_PATH_REFINEMENT_NO_PROGRESS');assert.deepEqual(s.entity_ids,[1]);}
  else{const prefix=scenario.startsWith('known_prefix_'),two=scenario==='two_paths_one_round',retry=scenario==='source_feedback_retry';assert.equal(writes,prefix?1:two?4:2);assert.equal(models,two||retry||inspection||fit?3:2,'Inspection and rejection feedback may be followed by a new repair decision');assert.equal(sourceReads,prefix?0:two||retry?2:1);assert.equal(visuals,scenario==='auto_route'||two||inspection?3:2,'Every changed batch and NEW complete source window remain required');assert.deepEqual(s.entity_ids,[2]);assert.equal(s.path_revision!.quality_accepted,false);assert.equal(region.status,'verified');assert.equal(runtime.budgetState().cad_reservations,prefix?1:two?4:2);if(two){assert.deepEqual(work.items.stroke2!.entity_ids,[4]);assert.deepEqual(rounds,[3]);}if(prefix)assert.deepEqual(rounds,[]);if(scenario==='configured_fourth_round')assert.deepEqual(rounds,[4],'New allowance continues cumulative round3 rather than resetting it');}
  assert.equal(fitReads,scenario==='fit_then_repair'||scenario==='fit_helper_failed'||scenario==='fit_unknown_ref'?1:0,'Scoped curve suggestions never bypass source reapproval or admit foreign IDs');
  assert.equal(captures,0,'Current repair observations reuse bound evidence, never an extra screenshot');
 }finally{await runtime.dispose();if(prior===undefined)delete process.env.CADER_PATH_FIXTURE;else process.env.CADER_PATH_FIXTURE=prior;}
});
