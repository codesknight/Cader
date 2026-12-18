import test from 'node:test';import assert from 'node:assert/strict';
import {createSourceWorklist,sourceDigest,sourceItemOperation,runIndexedRegions} from '@cader/profile';
import {mkdtemp} from 'node:fs/promises';
import {fixtureWindowEvidence} from './source-window-fixture.js';
import {resolve} from 'node:path';import {pathToFileURL} from 'node:url';
const {sourceQueryOwnerHandoff,scheduleSourceQueryOwnerHandoff}=await import(pathToFileURL(resolve('packages/profile/dist/source-query-owner.js')).href);
const {sourcePathRepairContext}=await import(pathToFileURL(resolve('packages/profile/dist/source-path-refinement.js')).href);

function fixture(){
 const glyphs=[{id:'one',points:[[90,58],[90,72]],bounds:[90,58,90,72],pixel_length:14},{id:'two',points:[[96,58],[96,72]],bounds:[96,58,96,72],pixel_length:14},{id:'border',points:[[70,65],[170,65]],bounds:[70,65,170,65],pixel_length:100,owner_point:[150,65]}].map(x=>({...x,kind:'path',status:'proposal',closed:false,stroke_width:1}));
 const index:any={version:1,source:{sha256:'a'.repeat(64),width:200,height:200},engine:{coordinate_system:'original-pixels-top-left-y-down'},coverage:{},semantics:'not_verified',quality_accepted:false,tiles:[{owner:[0,0,100,200],view:[0,0,150,200]},{owner:[100,0,200,200],view:[80,0,200,200]}],items:glyphs};
 const work=createSourceWorklist(index,'frozen');for(const [n,i]of index.items.entries())Object.assign(work.items[i.id]!,{status:'committed',entity_ids:[n+1],operation_ids:['old-'+n]});
 const defect={type:'visible local difference',source_bounds:[[.25,.36],[.55,.64]]};
 const report:any={contract:'cader-source-window-pairs/1',parts:[{scope:{source_sha256:index.source.sha256,view:{sourceView:{crop:{left:80,top:40,width:40,height:50}}}},review:{review_valid:true,structured:{verdict:'fail',defects:[defect]}}}]};
 const group=sourcePathRepairContext(index,work,1,report).group_scopes[0]!;
 const owners=[{id:'source_tile_0'},{id:'source_tile_1'}];return {index,work,group,report,owners};
}

test('the same host crop is handed to an owner with complete readonly membership; nothing is approved or changed',()=>{
 const f=fixture(),before=sourceDigest(f),result=sourceQueryOwnerHandoff(f.index,f.work,1,f.group,f.report,f.owners,3)!;
 assert(result);assert.equal(result.owner,0);assert.equal(result.proof.query_kind,'label');assert.deepEqual(result.proof.crop,f.group.crop);assert.deepEqual(result.proof.source_ids,['one','two']);assert.equal(result.proof.quality_accepted,false);assert.equal(result.already_delegated,false);assert.equal(sourceDigest(f),before);
});
test('an already legal current query keeps its original owner',()=>{const f=fixture(),group=sourcePathRepairContext(f.index,f.work,0,f.report).group_scopes[0]!;assert.equal(sourceQueryOwnerHandoff(f.index,f.work,0,group,f.report,f.owners,3),undefined);});
test('a prior identical handoff is reported, never treated as acceptance or new authorization',()=>{const f=fixture(),first=sourceQueryOwnerHandoff(f.index,f.work,1,f.group,f.report,f.owners,3)!;f.work.query_owner_handoffs=[first.proof];const result=sourceQueryOwnerHandoff(f.index,f.work,1,f.group,f.report,f.owners,3)!;assert.equal(result.already_delegated,true);assert.equal(result.proof.quality_accepted,false);});
for(const prefix of ['active_batch','pending_source_label','pending_source_geometry','unknown','pending_path_revision'])test('no owner handoff can interrupt '+prefix,()=>{const f=fixture();if(prefix==='unknown')f.work.items.one!.status='unknown';else if(prefix==='pending_path_revision')(f.work.items.one as any).pending_path_revision={};else(f.work as any)[prefix]={};assert.equal(sourceQueryOwnerHandoff(f.index,f.work,1,f.group,f.report,f.owners,3),undefined);});
test('a recipient with another active report is preserved',()=>{const f=fixture();assert.equal(sourceQueryOwnerHandoff(f.index,f.work,1,f.group,f.report,[{id:'source_tile_0',source_path_repair_requested:true,source_path_pending_review:{another:true}},{id:'source_tile_1'}],3),undefined);});
test('recipient attempt limit is not reset',()=>{const f=fixture();assert.equal(sourceQueryOwnerHandoff(f.index,f.work,1,f.group,f.report,[{id:'source_tile_0',source_path_repair_attempts:3},{id:'source_tile_1'}],3),undefined);});
test('an unavailable capability cannot create a handoff',()=>{const f=fixture();assert.equal(sourceQueryOwnerHandoff(f.index,f.work,1,f.group,f.report,f.owners,3,{label:false,geometry:false}),undefined);});
test('a geometry-only runtime never advertises a label handoff',()=>{const f=fixture(),r=sourceQueryOwnerHandoff(f.index,f.work,1,f.group,f.report,f.owners,3,{label:false,geometry:true})!;assert(r);assert.equal(r.proof.query_kind,'geometry');});
test('foreign report source cannot create a planning route',()=>{const f=fixture();f.report.parts[0].scope.source_sha256='b'.repeat(64);assert.equal(sourceQueryOwnerHandoff(f.index,f.work,1,f.group,f.report,f.owners,3),undefined);});
test('an unrelated crop is never broadened to a neighbor',()=>{const f=fixture();f.group={...f.group,crop:{left:150,top:50,width:20,height:30}};assert.equal(sourceQueryOwnerHandoff(f.index,f.work,1,f.group,f.report,f.owners,3),undefined);});
test('a neighbor that sees only a clipped portion cannot receive the original crop',()=>{const f=fixture();f.index.tiles[0].view=[0,0,105,200];f.work.index_sha256=sourceDigest(f.index);assert.equal(sourceQueryOwnerHandoff(f.index,f.work,1,f.group,f.report,f.owners,3),undefined);});
test('a previous entity mapping cannot renew the current handoff identity',()=>{const f=fixture(),first=sourceQueryOwnerHandoff(f.index,f.work,1,f.group,f.report,f.owners,3)!;f.work.query_owner_handoffs=[first.proof];f.work.items.one!.entity_ids=[1000];const next=sourceQueryOwnerHandoff(f.index,f.work,1,f.group,f.report,f.owners,3)!;assert.notEqual(next.proof.key,first.proof.key);assert.equal(next.already_delegated,false);assert.equal(next.proof.quality_accepted,false);});
test('a region without an actual reported defect cannot acquire a handoff',()=>{const f=fixture();assert.equal(sourceQueryOwnerHandoff(f.index,f.work,1,{...f.group,defect:null},f.report,f.owners,3),undefined);});

test('Scheduler queues the exact recipient group while retaining old queues, failures and counters',()=>{
 const f=fixture(),regions:any[]=f.owners.map(o=>({...o,status:'blocked',failure:'SOURCE_FULL_REGION_VISUAL_PENDING',checks:[],entity_ids:[],batches:[],source_path_repair_requested:o.id==='source_tile_1',source_path_pending_review:o.id==='source_tile_1'?f.report:undefined}));
 const from=regions[1],target=regions[0];target.source_path_repair_attempts=2;target.source_path_group_state={evidence_sha256:'old',round:7,cursor:0,attempted:[0],groups:[{key:'old',crop:{left:1,top:1,width:2,height:2},source_ids:['one'],defect:{old:true}}]};
 const context=sourcePathRepairContext(f.index,f.work,1,f.report),items=sourceDigest(f.work.items),originalReport=sourceDigest(f.report);
 const result=scheduleSourceQueryOwnerHandoff(f.index,f.work,regions,from,1,context,f.report,8,3)!;
 assert(result);assert.equal(target.source_path_repair_requested,true);assert.equal(target.source_path_group_state.round,8);assert.equal(target.source_path_repair_attempts,2);
 assert.equal(sourceDigest(target.source_path_group_state.groups[target.source_path_group_state.cursor].crop),sourceDigest(context.crop));
 assert.equal(target.source_path_review_history[0].previous_group.round,7);assert.equal(from.status,'awaiting_region_review');assert.equal(target.status,'blocked');assert.equal(sourceDigest(f.work.items),items);assert.equal(sourceDigest(f.report),originalReport);assert.equal(f.work.query_owner_handoffs!.length,1);assert.equal(f.work.repair_owner_cursor,'source_tile_1');
});

test('repeated delegation retains the blocked condition without resetting the recipient queue',()=>{
 const f=fixture(),regions:any[]=f.owners.map(o=>({...o,status:'blocked',checks:[],entity_ids:[],batches:[]})),context=sourcePathRepairContext(f.index,f.work,1,f.report);
 scheduleSourceQueryOwnerHandoff(f.index,f.work,regions,regions[1],1,context,f.report,8,3);
 const target=sourceDigest(regions[0]);const again=scheduleSourceQueryOwnerHandoff(f.index,f.work,regions,regions[1],1,context,f.report,8,3)!;
 assert.equal(again.already_delegated,true);assert.equal(sourceDigest(regions[0]),target);assert.equal(f.work.query_owner_handoffs!.length,1);assert.notEqual(regions[1].status,'verified');
});

for(const activeRound of [false,true])test('Harness reassembles the admissible owner view without a CAD write; active round='+activeRound,async()=>{
 const f=fixture(),directory=await mkdtemp(resolve('.cader/tests/query-owner-')),operations:any[]=[],events:any[]=[],rounds:number[]=[];
 const entities=f.index.items.map((item:any,j:number)=>{const state=f.work.items[item.id]!;state.status='verified';const a:any=sourceItemOperation(f.index,item,state).arguments;return{object_id:j+1,type:'AcDb2dPolyline',coordinates:a.points.flat(),coordinate_dimension:3,constant_width:a.width,normal:[0,0,1],elevation:0,closed:false,bulges:[0,0]};});
 f.work.repair_owner_cursor='source_tile_0';
 const p:any={source_worklist:f.work,document:'owned',regions:f.owners.map((o,j)=>({...o,status:j?'blocked':'verified',entity_ids:j?[3]:[1,2],batches:[],repairs:0,...j?{source_path_repair_requested:true,source_path_pending_review:f.report}:{}})),plan:{regions:f.owners.map(o=>({id:o.id}))}};
 const runtime:any={executionStop(){},setVerificationScope(){},async checkSourcePaths(){return{report:{checks:[]}};},async reviewIndexedSource(){return{};},async observeSourceLabel(){throw Error('Source reader must not run before Main selects a proposal');},async reviewCadView(question:string){const q=JSON.parse(question),s=q.review_scope;return{image_ref:'fixture-only',review_valid:true,evidence:{document:'owned',reference:{sha256:f.index.source.sha256},review_scope:s,...fixtureWindowEvidence(s)},structured:{verdict:'fail',defects:[{source_bounds:[[.25,.36],[.55,.64]]}],checklist:q.requirements.map((r:any)=>({requirement_id:r.id,status:'fail'}))}};}};
 let models=0;
 const c:any={index:f.index,progressive:p,textRepairCycle:activeRound?2:0,pathRepairPassActive:activeRound,sourcePath:'fixture',task:'generic drawing in overlapping source views',runtime,owner:{runDirectory:directory,definitions:()=>['draw_polyline','draw_text','delete_entity'].map(n=>({name:'mcp__autocad__'+n})),facts:()=>({frozen:false,scratch:'owned',local_connection_id:'fixture',native_target:{document_id:'doc'},operations})},async observe(){return{entities,document:'owned',scope:'full_document'};},async assertSource(){},async enter(){},async persist(){},async checkpoint(){},onVisual(){},onEvidenceError(){},onRepairRound(n:number){rounds.push(n);},emit(e:any){events.push(e);},async model(instruction:string,request:any){models++;assert.equal(p.active_region,'source_tile_0');assert.equal(request.sourceBatch.canRefineLabel,true);assert.match(instruction,/"left":82,"top":50,"width":28,"height":30/);assert.notEqual(p.regions[1].status,'verified');throw Error('FIXTURE_MAIN_CORRECT_OWNER_NO_WRITE');}};
 await assert.rejects(runIndexedRegions(c),/FIXTURE_MAIN_CORRECT_OWNER_NO_WRITE/);
 assert.equal(models,1);assert.deepEqual(rounds,activeRound?[]:[1]);assert.equal(p.regions[0].source_path_repair_attempts,1);assert.equal(operations.length,0);assert(events.some(e=>e.type==='task.source_review_handoff'&&e.reason==='SOURCE_QUERY_OWNER_HANDOFF'&&e.from_owner===1&&e.owner===0&&e.quality_accepted===false));assert.equal(f.work.query_owner_handoffs!.length,1);
});
