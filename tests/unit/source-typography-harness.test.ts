import {fixtureWindowEvidence} from './source-window-fixture.js';
import test from 'node:test';
import assert from 'node:assert/strict';
import {resolve} from 'node:path';
import {loadConfig} from '@cader/config';
import {createLiveRuntime} from '@cader/dsh-adapter';
import type {StreamChunk,ToolDefinition} from '@cader/dsh-adapter';
import {createSourceWorklist,sourceItemOperation,runIndexedRegions,cadRequestDigest} from '@cader/profile';

// Real DSH dispatch/Scheduler with deterministic model/native fixtures, never a live CAD claim.
for(const scenario of ['layout','bypass','path-repair'])test('DSH typography mode keeps identity and cannot bypass source proof: '+scenario,async()=>{
 const rawBypass=scenario==='bypass',pathRepair=scenario==='path-repair';const prior=process.env.CADER_TYPO_FIXTURE;process.env.CADER_TYPO_FIXTURE='offline-typography-fixture';
 const index:any={source:{sha256:'a'.repeat(64),width:100,height:100},tiles:[{owner:[0,0,100,100],view:[0,0,100,100]}],items:[{id:'label',kind:'text',text:'LABEL',bounds:[10,10,60,30]}]};
 const work=createSourceWorklist(index,'frozen'),state=work.items.label!;Object.assign(state,{status:'committed',text:'LABEL',rotation:0,entity_ids:[1],operation_ids:['fork']});
 const old=(sourceItemOperation(index,index.items[0],state).arguments as any).fit_box;
 const entity:any={object_id:1,type:'AcDbText',text_string:'LABEL',rotation:0,bounding_box:{min:[old[0],old[1],0],max:[old[2],old[3],0]}};
 const operations:any[]=[{operation_id:'fork',tool:'fork_checkpoint',outcome:'committed',restored_entity_ids:[1],execution_receipt:{native_acknowledged:true,result_document_id:'doc'}}];
 const facts=()=>({operations,local_connection_id:'owner',scratch:'owned',frozen:false,native_target:{instance_id:'mcp',document_id:'doc'}});let writes=0,models=0,reviews=0;
 const tool:ToolDefinition={name:'mcp__autocad__refit_text',description:'Fixture observed text refit',parameters:{type:'object',properties:{object_id:{type:'integer'},fit_box:{type:'array',items:{type:'number'},minItems:4,maxItems:4},expected_text:{type:'string'}},required:['object_id','fit_box','expected_text'],additionalProperties:false},output:{schema:{type:'string'},render:(_a,v)=>[{type:'text',text:String(v)}]},async execute(args,exec){
  const a=args as any;writes++;assert.equal(a.object_id,1);assert.equal(a.expected_text,'LABEL');const b=a.fit_box;entity.bounding_box={min:[b[0],b[1],0],max:[b[2],b[3],0]};
  const op={operation_id:'fit',tool_call_id:String(exec.callId),tool:'refit_text',outcome:'committed',created_entity_ids:[],request_arguments_sha256:cadRequestDigest(tool.name,a),execution_receipt:{affected_entities:{modified:['1']}}};operations.push(op);return JSON.stringify({operation:op,observed:[entity]});
 }};
 const config=await loadConfig(process.cwd());config.profiles=config.profiles.map(p=>({...p,api_key_env:'CADER_TYPO_FIXTURE'}));
 const events:any[]=[];const runtime=await createLiveRuntime({...config,onEvent:e=>events.push(e),root:process.cwd(),runDirectory:resolve('.cader/tests/source-typography-'+scenario),executionTools:[tool],executionState:facts});
 runtime.ctx.on('llm/stream',async function*():AsyncGenerator<StreamChunk>{
  models++;if(models>(pathRepair?2:1)){yield {type:'finish',reason:{kind:'stop'}};return;}
  const query=pathRepair&&models===1,name=query?'cader_source_label_group':rawBypass?tool.name:'cader_apply_source_batch',args=JSON.stringify(query?{bounds:[11,11,59,29]}:rawBypass?{object_id:1,fit_box:[0,0,10,10],expected_text:'LABEL'}:{ids:['label'],mode:'refine-text-layout'}),id='fixture-refit-call' as Extract<StreamChunk,{type:'tool-call-delta'}>['id'];
  yield {type:'block-start',index:0,blockType:'tool-call'};yield {type:'tool-call-delta',index:0,id,name,argumentsDelta:args};yield {type:'block-end',index:0,block:{type:'tool-call',id,name,arguments:args}};yield {type:'finish',reason:{kind:'tool-calls'}};
 });
 Object.assign(runtime,{proposeSourceGaps:undefined,async inspectSourceTypography(){return {contract:'cader-source-typography/1',source_sha256:index.source.sha256,method:'isolated-ocr-ink-bounds/1',items:[{id:'label',original_bounds:[10,10,60,30],ink_bounds:[20,15,50,25],rotation:0,status:'clear',reason:'ISOLATED_SOURCE_INK',rectangle_sha256:'b'.repeat(64),foreground_pixels:100}]};},async isCadReviewCurrent(){return false;},async reviewCadView(question:string){reviews++;const q=JSON.parse(question),s=q.review_scope;return {review_valid:true,image_ref:'fresh-'+reviews,evidence:{document:'owned',reference:s.geometry_only?null:{sha256:index.source.sha256},review_scope:s,...fixtureWindowEvidence(s)},structured:{verdict:'pass',checklist:q.requirements.map((r:any)=>({requirement_id:r.id,status:'pass',evidence:'fixture'}))},scope_report:{scope_id:s.id,checked_entity_ids:s.entity_ids,geometry_checks:s.geometry_only?s.entity_ids.flatMap((id:number)=>[{entity_id:id,check:'primitive_visibility',status:'pass'},{entity_id:id,check:'text_readability',status:'pass'}]):[]}};}});
 const region:any={id:'source_tile_0',source_path_repair_requested:pathRepair,status:'pending',entity_ids:[],batches:[],repairs:0},p:any={source_worklist:work,document:'owned',recovered_checkpoint:{original_task_id:'old',original_manifest_sha256:'c'.repeat(64)},regions:[region],plan:{regions:[{id:region.id}]}};
 const snapshot=async()=>({document:'owned',scope:'full_document',entities:[structuredClone(entity)]});
 try{
  await runIndexedRegions({index,progressive:p,runtime,owner:{facts,definitions:()=>[tool]} as any,sourcePath:'no-image-in-fixture',task:'generic source reconstruction',model:(instruction:string,request:any)=>runtime.run('MainAgent',instruction,{...request,image:undefined,imageView:undefined,harnessTask:true}),observe:snapshot,observeTargets:snapshot,enter:async()=>{},persist:async()=>{},checkpoint:async()=>{},assertSource:async()=>{},emit(){},onVisual(){},onEvidenceError(){}} as any);
  if(rawBypass){assert.equal(writes,0);assert.equal(region.status,'blocked');assert.equal(region.failure,'SOURCE_TEXT_LAYOUT_NO_PROGRESS');assert.equal(state.typography,undefined);}
  else {assert.equal(writes,1,JSON.stringify({models,failure:region.failure,events:events.filter(e=>e.type==='tool.result')}));assert.equal(models,pathRepair?2:1,'accepted refit batch must hand control back before another main step');assert.equal(reviews,2);assert.equal(region.status,'verified');assert.equal(state.status,'verified');assert.deepEqual(state.entity_ids,[1]);assert.equal(state.text,'LABEL');assert.equal(region.batches[0].status,'pass');assert.equal(runtime.budgetState().cad_reservations,1);}
 }finally{await runtime.dispose();if(prior===undefined)delete process.env.CADER_TYPO_FIXTURE;else process.env.CADER_TYPO_FIXTURE=prior;}
});
