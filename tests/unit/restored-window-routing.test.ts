import {fixtureWindowEvidence} from './source-window-fixture.js';
import test from 'node:test';
import assert from 'node:assert/strict';
import { runIndexedRegions, createSourceWorklist, sourceItemOperation, sourceDigest,rebindReviewedSourceWindowVisit } from '@cader/profile';

function fixture(options: { twoRegions?: boolean; changedBefore?: boolean; changedAfter?: boolean; uncertain?: boolean; missing?: boolean; noReceipt?: boolean; newCommitted?: boolean; revision?:'complete'|'incomplete'|'foreign'|'hash'|'unmapped' } = {}) {
  const index: any = { source: { sha256: 'a'.repeat(64), width: 100, height: 100 }, tiles: [{ owner: [0,0,100,100], view: [0,0,100,100] }],
    items: Array.from({length:201}, (_,i) => ({id:'path'+i,kind:'path',bounds:[10,20,20,20],points:[[10,20],[20,20]],closed:false,stroke_width:1})) };
  if(options.twoRegions)index.tiles=[{owner:[0,0,50,100],view:[0,0,50,100]},{owner:[50,0,100,100],view:[50,0,100,100]}];
  if(options.missing){ index.tiles=[{owner:[0,0,50,100],view:[0,0,50,100]},{owner:[50,0,100,100],view:[50,0,100,100]}];index.items.push({id:'missing',kind:'path',bounds:[60,20,70,20],points:[[60,20],[70,20]],closed:false,stroke_width:1}); }
  const work=createSourceWorklist(index,'frozen'), entities=index.items.slice(0,201).map((item:any,i:number)=>{
    const state=work.items[item.id]!; Object.assign(state,{status:'committed',entity_ids:[i+1],operation_ids:['fork'],native_checks:[{id:'source_'+item.id,status:'pass',evidence:'historical Native only'}]});
    const args=sourceItemOperation(index,item,state).arguments as any;
    return {object_id:i+1,type:'AcDb2dPolyline',coordinates:args.points.flat(),coordinate_dimension:3,closed:false,normal:[0,0,1],elevation:0,constant_width:args.width,bulges:[0,0],bounding_box:{min:[100,800,0],max:[200,800,0]}};
  });
  if(options.revision){const target=structuredClone(index.items[0]);work.items.path0!.path_revision={source_sha256:options.revision==='foreign'?'b'.repeat(64):index.source.sha256,parent_index_sha256:sourceDigest(index),target,target_sha256:options.revision==='hash'?'c'.repeat(64):sourceDigest(target),evidence_sha256:'d'.repeat(64),prior:{entity_id:9000,item:structuredClone(target),state:{status:'verified',entity_ids:[9000],operation_ids:['historical']}},created_entity_id:9001,operations:[],complete:options.revision!=='incomplete',quality_accepted:false};}
  const regions=index.tiles.map((_:any,i:number)=>({id:'source_tile_'+i,status:'pending',entity_ids:[],batches:[],repairs:0,failure:null}));
  const p:any={recovered_checkpoint:{original_task_id:'old',original_manifest_sha256:'b'.repeat(64)},regions,plan:{regions:regions.map((r:any)=>({id:r.id}))},source_worklist:work,document:'owned'};
  const observed:{reads:number;models:number;questions:any[]}={reads:0,models:0,questions:[]};
  const facts=()=>({frozen:false,local_connection_id:'owner',scratch:'owned',native_target:{instance_id:'mcp',document_id:'doc'},operations:[{operation_id:'fork',tool:'fork_checkpoint',outcome:'committed',restored_entity_ids:entities.filter((_:any,i:number)=>!options.newCommitted&&options.revision!=='unmapped'||i>0).map((e:any)=>e.object_id),...(options.noReceipt?{}:{execution_receipt:{native_acknowledged:true,result_document_id:'doc'}})}]});
  const c:any={index,progressive:p,owner:{facts,definitions:()=>[]},task:'generic original drawing',sourcePath:'fixture',runtime:{executionStop(){},setVerificationScope(){},async reviewCadView(question:string){const q=JSON.parse(question);observed.questions.push(q);return {review_valid:true,image_ref:'new-current-image',evidence:{reference:{sha256:index.source.sha256},document:'owned',review_scope:q.review_scope,...fixtureWindowEvidence(q.review_scope)},structured:{verdict:options.uncertain?'uncertain':'pass',checklist:[{requirement_id:'indexed_region_fidelity',status:options.uncertain?'uncertain':'pass'}]}};}},
    async model(){observed.models++;throw Error('MODEL_REQUESTED_'+p.active_region);},async observe(){observed.reads++;const rows=structuredClone(entities);if(options.changedBefore||options.changedAfter&&observed.reads===3)rows[0].constant_width=0;return {entities:rows,document:'owned',scope:'full_document'};},async observeTargets(){throw Error('PER_PRIMITIVE_CENSUS_NOT_EXPECTED');},async enter(){},async persist(){},async checkpoint(){},async assertSource(){},emit(){},onVisual(){}};
  return {c,p,work,observed};
}

test('reviewed restore of 201 tiny paths requires NEW full-window comparison instead of 64-item visual censuses',async()=>{
  const {c,p,work,observed}=fixture();await runIndexedRegions(c);
  assert.equal(observed.models,0);assert.equal(observed.questions.length,1);assert.equal(observed.reads,3);
  assert.equal(observed.questions[0].review_scope.mode,'source-window');assert.equal(observed.questions[0].review_scope.geometry_only,false);
  assert.equal(p.regions[0].status,'verified');assert.ok(Object.values(work.items).every(s=>s.status==='verified'&&(s.visual_evidence as any)?.pair_image_refs?.[0]==='new-current-image'));
});
for(const options of [{uncertain:true},{changedAfter:true}])test('restored Native readiness never certifies an uncertain/stale fresh window: '+JSON.stringify(options),async()=>{
  const {c,p,work}=fixture(options);await runIndexedRegions(c);
  assert.equal(p.regions[0].status,'blocked');assert.ok(Object.values(work.items).every(s=>s.status==='committed'));
});
test('restored full Native mismatch stops before any visual or model request',async()=>{
  const {c,work,observed}=fixture({changedBefore:true});await assert.rejects(runIndexedRegions(c),/SOURCE_RESTORED_NATIVE_MISMATCH/);
  assert.equal(observed.questions.length,0);assert.equal(observed.models,0);assert.ok(Object.values(work.items).every(s=>s.status==='committed'));
});
test('missing region is scheduled before fully restored regions; no whole-window acceptance before missing Native content exists',async()=>{
  const {c,p,observed}=fixture({missing:true});await assert.rejects(runIndexedRegions(c),/MODEL_REQUESTED_source_tile_1/);
  assert.equal(p.active_region,'source_tile_1');assert.equal(observed.reads,0);assert.equal(observed.questions.length,0);
});
test('recovery metadata without original validated fork receipt does not enable full-window restore path',async()=>{
  const {c,observed}=fixture({noReceipt:true});await assert.rejects(runIndexedRegions(c),/PER_PRIMITIVE_CENSUS_NOT_EXPECTED/);
  assert.equal(observed.questions.length,0);assert.equal(observed.models,0);
});

test('newly committed IDs outside fork mapping cannot bypass their batch visual gate',async()=>{
 const {c,observed}=fixture({newCommitted:true});await assert.rejects(runIndexedRegions(c),/PER_PRIMITIVE_CENSUS_NOT_EXPECTED/);assert.equal(observed.questions.length,0);
});

for(const uncertain of [false,true])test('unavailable historical repair still receives a NEW complete readonly window: uncertain='+uncertain,async()=>{
 const {c,p,observed}=fixture({uncertain}),region=p.regions[0];
 const old={structured:{verdict:'fail',defects:[]},note:'Historical repair input, not a current verdict'};
 Object.assign(region,{source_path_repair_requested:true,source_path_pending_review:old,source_path_repair_attempts:3,source_path_group_state:{round:3,cursor:2,attempted:[0,1,2],groups:[],native_progress:0}});c.textRepairCycle=3;
 await runIndexedRegions(c);
 assert.equal(observed.models,0);assert.equal(observed.questions.length,1);assert.equal(observed.reads,2);
 assert.equal(region.status,uncertain?'blocked':'verified');assert.equal(region.source_path_repair_attempts,3);assert.deepEqual(region.source_path_group_state.attempted,[0,1,2]);
 if(uncertain){assert.equal(region.source_path_repair_requested,true);assert.deepEqual(region.source_path_pending_review,old);await runIndexedRegions(c);assert.equal(observed.questions.length,1,'An unchanged rejected snapshot is not resampled');assert.equal(observed.reads,3,'No redundant post-query when no new review ran');}
 else{assert.equal(region.source_path_repair_requested,false);assert.equal(region.source_path_pending_review,undefined);assert.equal(region.source_path_review_history.at(-1).reason,'superseded_by_current_complete_window');assert.equal(old.structured.verdict,'fail');}
});

for(const barrier of ['prefix','unknown','frozen']as const)test('readonly sweep cannot cross native transaction barrier: '+barrier,async()=>{
 const {c,p,work,observed}=fixture();Object.assign(p.regions[0],{source_path_repair_requested:true});
 if(barrier==='prefix')work.items.path0!.pending_path_revision={repair_round:3}as any;
 if(barrier==='unknown')work.items.path0!.status='unknown';
 if(barrier==='frozen'){const prior=c.owner.facts;c.owner.facts=()=>({...prior(),frozen:true});}
 await runIndexedRegions(c);assert.equal(observed.questions.length,0);assert.equal(observed.reads,0);assert.notEqual(p.regions[0].status,'verified');
});

for(const missingAck of [false,true])test('unrecovered Native items require actual current-owner ACK proof for a readonly sweep: '+missingAck,async()=>{
 const {c,p,work,observed}=fixture();delete p.recovered_checkpoint;
 let factCalls=0;const prior=c.owner.facts,ops=Object.values(work.items).map((state:any,i)=>{state.status='verified';state.operation_ids=['draw-'+i];return {operation_id:'draw-'+i,tool:'draw_polyline',outcome:'committed',execution_receipt:{native_acknowledged:!(missingAck&&i===0),status:'succeeded',result_document_id:'doc'}};});
 c.owner.facts=()=>{factCalls++;return {...prior(),operations:ops};};p.regions[0].source_path_repair_requested=true;c.textRepairCycle=3;
 await runIndexedRegions(c);assert.equal(observed.models,0);assert.equal(observed.questions.length,missingAck?0:1);assert.equal(p.regions[0].status,missingAck?'blocked':'verified');assert.ok(factCalls<100,'Do not clone the full execution ledger once per source item');
});

for(const uncertain of [false,true])test('completed source revision in actual fork receives NEW full window, not primitive census: '+uncertain,async()=>{
 const {c,p,work,observed}=fixture({revision:'complete',uncertain});await runIndexedRegions(c);
 assert.equal(observed.models,0);assert.equal(observed.questions.length,1);assert.equal(observed.reads,3);
 assert.equal(p.regions[0].status,uncertain?'blocked':'verified');assert.equal(work.items.path0!.path_revision!.created_entity_id,9001,'Historical create identity is never rewritten to current fork ID');assert.equal(work.items.path0!.path_revision!.quality_accepted,false);
});
for(const revision of ['incomplete','foreign','hash','unmapped']as const)test('unproven restored revision cannot defer its primitive gate: '+revision,async()=>{
 const {c,observed}=fixture({revision});await assert.rejects(runIndexedRegions(c),/PER_PRIMITIVE_CENSUS_NOT_EXPECTED/);assert.equal(observed.questions.length,0);
});
test('completed restored revision still rejects changed Native before visual',async()=>{
 const {c,observed}=fixture({revision:'complete',changedBefore:true});await assert.rejects(runIndexedRegions(c),/SOURCE_RESTORED_NATIVE_MISMATCH/);assert.equal(observed.questions.length,0);
});

test('completed revision without a validated fork receipt cannot defer primitive verification',async()=>{const {c,observed}=fixture({revision:'complete',noReceipt:true});await assert.rejects(runIndexedRegions(c),/PER_PRIMITIVE_CENSUS_NOT_EXPECTED/);assert.equal(observed.questions.length,0);});


test('an unchanged failed first window does not starve an unseen window or gain acceptance',async()=>{
 const {c,p,work,observed}=fixture({twoRegions:true}),original=c.runtime.reviewCadView;
 c.runtime.reviewCadView=async(question:string)=>({...await original(question),review_valid:false});
 await runIndexedRegions(c);assert.equal(observed.questions.length,1);assert.equal(p.regions[0].status,'blocked');assert.notEqual(p.regions[1].status,'verified');const failed=sourceDigest(p.regions[0].window_review);
 p.regions[0].failure='SOURCE_PATH_REFINEMENT_NO_PROGRESS'; // Repair status must not erase review scheduling history.
 c.runtime.reviewCadView=original;await runIndexedRegions(c);
 assert.equal(observed.questions.length,2,'Only the unseen second window is newly sampled');assert.equal(p.regions[0].status,'blocked');assert.equal(sourceDigest(p.regions[0].window_review),failed);assert.equal(p.regions[1].status,'verified');assert.equal(observed.models,0);assert.ok(Object.values(work.items).every(s=>s.status==='committed'),'A different empty window cannot approve failed owner content');
});

for(const reason of ['source_label_representation_revision','source_geometry_representation_revision'])test('retired '+reason+' evidence retains same-owner window scheduling, never acceptance',async()=>{
 const {c,p,work,observed}=fixture({twoRegions:true}),original=c.runtime.reviewCadView;
 c.runtime.reviewCadView=async(question:string)=>({...await original(question),review_valid:false});
 await runIndexedRegions(c);assert.equal(observed.questions.length,1);assert.equal(p.regions[0].status,'blocked');
 const marker=structuredClone(p.regions[0].source_window_visit);assert.equal(marker.purpose,'scheduling-only');assert.equal(marker.review_sha256,sourceDigest(p.regions[0].window_review));
 // Persisted transition after an index representation revision: old reports
 // remain history, but cannot supply current acceptance. A fresh Runtime has
 // no WeakMap epoch cache, as on an actual same-owner quality resume.
 for(const r of p.regions){(r.source_path_review_history??=[]).push({reason,window:r.window_review,quality_accepted:false});delete r.window_review;delete r.last_review;delete r.final_sha256;r.batches=[];r.status='pending';r.failure=null;}
 c.runtime={...c.runtime};await runIndexedRegions(c);
 assert.equal(observed.questions[1].review_scope.region,'source_tile_1:pair:0','The other original window must be inspected before resampling the retired first window');
 assert.ok(p.regions.every((r:any)=>r.status!=='verified'));assert.ok(Object.values(work.items).every(s=>s.status==='committed'));
 assert.deepEqual(p.regions[0].source_window_visit,marker,'No synthetic review is created for the unvisited-in-this-invocation window');
});

for(const changed of ['connection','target','source','view','request','forged-marker']as const)test('window scheduling hint cannot cross '+changed+' identity or approve a window',async()=>{
 const {c,p,work,observed}=fixture({twoRegions:true}),original=c.runtime.reviewCadView;
 c.runtime.reviewCadView=async(question:string)=>({...await original(question),review_valid:false});await runIndexedRegions(c);
 for(const r of p.regions){delete r.window_review;delete r.last_review;delete r.final_sha256;r.status='pending';r.failure=null;}
 const facts=c.owner.facts;
 if(changed==='connection')c.owner.facts=()=>({...facts(),local_connection_id:'another-owner'});
 if(changed==='target')c.owner.facts=()=>({...facts(),native_target:{instance_id:'another-instance',document_id:'doc'}});
 if(changed==='source'){c.index.source.sha256='c'.repeat(64);work.source_sha256=c.index.source.sha256;work.index_sha256=sourceDigest(c.index);}
 if(changed==='view')c.index.tiles[0].view=[0,0,49,100];
 if(changed==='request')c.task='different requested task';
 if(changed==='forged-marker')p.regions[0].source_window_visit.binding_sha256='f'.repeat(64);
 c.runtime={...c.runtime};await runIndexedRegions(c);
 assert.equal(observed.questions[1].review_scope.region,'source_tile_0:pair:0');assert.ok(p.regions.every((r:any)=>r.status!=='verified'));
});


for(const drift of [false,true])test('unchanged awaiting readiness avoids transient drawing persistence but still checks fresh Native: drift='+drift,async()=>{
 const {c,p,observed}=fixture();await runIndexedRegions(c);p.regions[0].status='awaiting_region_review';
 const initialReviews=observed.questions.length;let saves=0;c.persist=async()=>{saves++;};
 const previous=c.observe;c.observe=async()=>{const result=await previous();if(drift)result.entities[0].constant_width+=1;return result;};
 c.runtime.reviewCadView=async()=>{throw Error('FRESH_WINDOW_STILL_REQUIRED');};
 await assert.rejects(runIndexedRegions(c),drift?/SOURCE_RESTORED_NATIVE_MISMATCH/:/FRESH_WINDOW_STILL_REQUIRED/);
 assert.equal(saves,0,'No repeated transient drawing/ready writes for an unchanged pending window');
 assert.equal(observed.questions.length,initialReviews);assert.equal(observed.models,0);assert.notEqual(p.regions[0].status,'verified');
});


test('reviewed migrated scheduling metadata visits unseen window first on new owner and grants no window pass',async()=>{
 const {c,p,observed}=fixture({twoRegions:true}),review=c.runtime.reviewCadView;c.runtime.reviewCadView=async(q:string)=>({...await review(q),review_valid:false});await runIndexedRegions(c);const facts=c.owner.facts(),old={region:p.regions[0].id,view:c.index.tiles[0].view,source:c.index.source.sha256,request:c.task,connection:facts.local_connection_id,native_target:facts.native_target,document:p.document},target={...old,connection:'reviewed-new-owner',native_target:{instance_id:'new-mcp',document_id:'new-doc'}};const marker=rebindReviewedSourceWindowVisit(p.regions[0].source_window_visit,old,target,'c'.repeat(64));assert(marker);
 for(const r of p.regions){delete r.window_review;delete r.last_review;delete r.final_sha256;r.status='pending';r.failure=null;}p.regions[0].source_window_visit=marker;
 c.owner.facts=()=>({...facts,local_connection_id:target.connection,native_target:target.native_target,operations:facts.operations.map((op:any)=>({...op,execution_receipt:{...op.execution_receipt,result_document_id:'new-doc'}}))});c.runtime={...c.runtime};await runIndexedRegions(c);assert.equal(observed.questions[1].review_scope.region,'source_tile_1:pair:0');assert.ok(p.regions.every((r:any)=>r.status!=='verified'));assert.equal(p.regions[0].window_review,undefined);
});

function restoredOpening() {
  const f = fixture();
  f.c.observeRecentFull = async () => ({...await f.c.observe(), observed_at:new Date().toISOString()});
  return f;
}

for (const mode of ['current','old','targeted','drift','write','switched','frozen']) {
  test('recovery census opens only the first guarded full-window bracket: '+mode, async () => {
    const {c,p,observed} = restoredOpening();
    const census = c.observeRecentFull;
    c.observeRecentFull = async () => {
      const value = await census();
      if (mode==='old') value.observed_at='2020-01-01T00:00:00Z';
      if (mode==='targeted') value.scope='entity_set';
      return value;
    };
    const read = c.observe;
    c.observe = async () => {
      const result = await read();
      if (mode==='drift' && observed.questions.length) result.entities[0].constant_width=0;
      return result;
    };
    if (['write','switched','frozen'].includes(mode)) {
      const facts = c.owner.facts();
      c.owner.facts=()=>facts;
      c.persist=async()=>{
        if (mode==='write') facts.operations.push({outcome:'committed'});
        if (mode==='switched') facts.native_target.document_id='other';
        if (mode==='frozen') facts.frozen=true;
      };
      if (mode==='frozen') await runIndexedRegions(c);
      else await assert.rejects(runIndexedRegions(c),/SOURCE_READONLY_FRONTIER_CHANGED/);
      assert.notEqual(p.regions[0].status,'verified');
      assert.equal(observed.questions.length,0);
    } else {
      if (mode==='drift') await assert.rejects(runIndexedRegions(c),/SOURCE_RESTORED_NATIVE_MISMATCH/);
      else await runIndexedRegions(c);
      assert.equal(observed.reads,mode==='old'||mode==='targeted'?3:2);
      assert.equal(observed.questions.length,1);
      assert.equal(p.regions[0].status==='verified',mode!=='drift');
    }
  });
}

test('first repair inspection opens with the census and detects drift on independent post-read',async()=>{
  const {c,p,observed}=restoredOpening();
  c.onEvidenceError=()=>{};
  c.requireCurrentRepairObservation=true;
  c.owner.definitions=()=>[{name:'cad__delete_entity'}];
  c.runtime.checkSourcePaths=c.runtime.reviewIndexedSource=()=>{throw Error('unexpected proposal');};
  const region=p.regions[0];
  region.source_path_repair_requested=true;
  region.window_review={parts:[{scope:{view:{sourceView:{crop:{left:0,top:0,width:100,height:100}}}},
    review:{review_valid:true,structured:{verdict:'fail',defects:[{source_bounds:[[0,0],[1,1]]}]}}}]};
  const read=c.observe;
  c.observe=async()=>{
    const value=await read();
    if(observed.questions.length)value.entities[0].constant_width=0;
    return value;
  };
  await assert.rejects(runIndexedRegions(c),/SOURCE_REPAIR_INSPECTION_NATIVE_CHANGED/);
  assert.equal(observed.questions.length,1);
  assert.equal(observed.reads,2);
  assert.equal(observed.models,0);
});

for(const mode of ['valid','stale','native-drift','new-write'])test('historical group progress cannot retire a subsequently verified peer without checking it: '+mode, async()=>{
  const {c,p}=fixture({twoRegions:true});
  await runIndexedRegions(c);
  const [region,peer]=p.regions;
  assert.equal(peer.status,'verified');
  const original=peer.window_review;
  if(mode==='stale') original.parent_scope.snapshot_hash='f'.repeat(64);
  region.status='blocked';
  region.source_path_repair_requested=true;
  region.source_path_pending_review={parts:[{scope:{view:{sourceView:{crop:{left:0,top:0,width:50,height:100}}}},
    review:{review_valid:true,structured:{verdict:'fail',defects:[{source_bounds:[[0,0],[1,1]]}]}}}]};
  c.owner.definitions=()=>[{name:'cad__delete_entity'}];
  c.runtime.checkSourcePaths=c.runtime.reviewIndexedSource=()=>{throw Error('unexpected proposal');};
  const facts=c.owner.facts();
  c.owner.facts=()=>facts;
  let current:any;
  const observe=c.observe;
  c.model=async()=>{
    const group=region.source_path_group_state;
    group.native_progress=1;
    group.attempted=group.groups.map((_:unknown,i:number)=>i);
    if(mode==='new-write')facts.operations.push({outcome:'committed'});
    c.observe=async()=>{
      current=await observe();
      if(mode==='native-drift') current.entities[0].constant_width=0;
      return current;
    };
    return {status:'succeeded',text:''};
  };
  c.checkpoint=async(reason:string,snapshot:any)=>{
    assert.equal(reason,'source_path_refinement_observed');
    assert.equal(snapshot,current);
    throw Error('STOP_AT_CHECKPOINT');
  };
  await assert.rejects(runIndexedRegions(c),mode==='native-drift'?/SOURCE_RESTORED_NATIVE_MISMATCH/:/STOP_AT_CHECKPOINT/);
  assert.notEqual(region.status,'verified');
  if(mode==='native-drift')return;
  assert.equal(peer.status==='verified',mode==='valid');
  assert.equal(peer.window_review===original,mode==='valid');
  assert.equal(Boolean(current),mode!=='new-write');
});
