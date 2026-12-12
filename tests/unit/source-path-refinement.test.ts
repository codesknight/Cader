import test from 'node:test';
import assert from 'node:assert/strict';
import {createSourceWorklist,sourceItemOperation,sourceDigest,sourcePathCandidate,sourcePathRejectionKey,sourcePathRepairEvidenceKey,sourceRepairOwnerOrder,prepareSourcePathRefinement,reconcileSourceBatch,verifySourceCheckpoint,reconcileKnownSourceCheckpoint,cadRequestDigest,sourcePathRepairContext,currentSourceRepairReports} from '@cader/profile';

function fixture(){
  const item:any={id:'stroke',kind:'path',status:'proposal',points:[[10,20],[70,20],[70,60]],closed:false,bounds:[10,20,70,60],stroke_width:1,pixel_length:100};
  const index:any={source:{sha256:'a'.repeat(64),width:100,height:100},items:[item],tiles:[{owner:[0,0,100,100],view:[0,0,100,100]}]};
  const work=createSourceWorklist(index,'immutable-index'),s=work.items.stroke!;Object.assign(s,{status:'verified',entity_ids:[1],operation_ids:['original'],visual_evidence:{old:true}});
  const candidate={points:[[10,20],[69,20],[70,60]] as [number,number][],closed:false,stroke_width:1.5},target=sourcePathCandidate(index,item,candidate);
  const native=(id:number,targetItem=item)=>{const a:any=sourceItemOperation(index,targetItem,{...s,path_revision:undefined}).arguments;return {object_id:id,type:'AcDbPolyline',coordinates:a.points.flat(),coordinate_dimension:3,closed:a.closed,constant_width:a.width,normal:[0,0,1],elevation:0,bulges:a.points.map(()=>0)};};
  const evidence:any={support:{source_sha256:index.source.sha256,method:'independent-source-raster-support/1',checks:[{id:item.id,source_supported:true}]},reading:{source_sha256:index.source.sha256,complete_source_accepted:false,index_item_ids:[item.id],items:[{id:item.id,status:'clear'}],attempts:[{id:'independent-source-reader'}]}};
  const prepare=(entities=[native(1)],capacity=2,root='root')=>prepareSourcePathRefinement(index,work,item.id,target,evidence,entities,root,1,capacity);
  const ack=(i:number,id:string,created:number[]=[],deleted:number[]=[])=>({operation_id:id,tool_call_id:work.active_batch!.root_call_id+':patch:'+i,tool:work.active_batch!.path_operations![i]!.tool,outcome:'committed',created_entity_ids:created,request_arguments_sha256:work.active_batch!.arguments_sha256[i],execution_receipt:{status:'succeeded',native_acknowledged:true,affected_entities:{created:created.map(String),deleted:deleted.map(String),modified:[]}}} as any);
  return {index,work,s,item,candidate,target,native,evidence,prepare,ack};
}

test('repair owner quanta rotate without renaming regions or starving an adjacent owner',()=>{
 const regions=[{id:'source_tile_0'},{id:'source_tile_1'},{id:'source_tile_2'}],before=sourceDigest(regions);
 assert.deepEqual(sourceRepairOwnerOrder(regions).map(r=>r.id),['source_tile_0','source_tile_1','source_tile_2']);
 assert.deepEqual(sourceRepairOwnerOrder(regions,'source_tile_0').map(r=>r.id),['source_tile_1','source_tile_2','source_tile_0']);
 assert.deepEqual(sourceRepairOwnerOrder(regions,'source_tile_2').map(r=>r.id),['source_tile_0','source_tile_1','source_tile_2']);assert.equal(sourceDigest(regions),before);
 assert.equal(sourceRepairOwnerOrder(regions,'source_tile_0')[0],regions[1],'Keep the same region/state objects');
});
test('known pending Native prefixes take priority over a fair owner cursor',()=>{
 const regions=[{id:'source_tile_0'},{id:'source_tile_1'},{id:'source_tile_2'}];
 assert.deepEqual(sourceRepairOwnerOrder(regions,'source_tile_1','source_tile_2').map(r=>r.id),['source_tile_2','source_tile_0','source_tile_1']);
 assert.deepEqual(sourceRepairOwnerOrder(regions,'stale').map(r=>r.id),regions.map(r=>r.id));assert.throws(()=>sourceRepairOwnerOrder(regions,'source_tile_1','missing'),/PREFIX_OWNER_MISSING/);
});

test('new measurement queues a completed legacy refusal once while retaining a new refusal identity',()=>{
 const f=fixture(),report={actual_failed_source_report:true},legacy=sourceDigest(report);
 assert.equal(sourcePathRepairEvidenceKey(f.index,f.work,0,report),legacy);
 f.s.source_path_rejections=[{key:sourcePathRejectionKey(f.index,f.target,'numeric-source-path-review/3'),contract:'source-path-rejection/1',observation_contract:'numeric-source-path-review/3',source_sha256:f.index.source.sha256,target_sha256:sourceDigest(f.target),evidence_sha256:'b'.repeat(64),source_crop:{},source_feedback:[]}];
 const before=sourceDigest(f.work),upgraded=sourcePathRepairEvidenceKey(f.index,f.work,0,report,legacy);assert.notEqual(upgraded,legacy);assert.equal(sourceDigest(f.work),before,'Only the scheduling evidence key is computed; no Native/ledger edits');
 f.s.source_path_rejections.push({...f.s.source_path_rejections[0]!,key:sourcePathRejectionKey(f.index,f.target),observation_contract:'numeric-source-path-review/4'});
 assert.equal(sourcePathRepairEvidenceKey(f.index,f.work,0,report,upgraded),upgraded,'Do not flip back and repeatedly reopen a refused upgraded queue');
 assert.equal(sourcePathRepairEvidenceKey(f.index,f.work,0,{different_actual_report:true}),sourceDigest({different_actual_report:true}));
 assert.equal(f.s.source_path_rejections.length,2);assert.deepEqual(f.s.entity_ids,[1]);
});

for(const fault of ['other-source','exhausted','unknown','pending']as const)test('measurement upgrade cannot reset limits or pending Native transactions: '+fault,()=>{
 const f=fixture(),report={actual_report:true},legacy=sourceDigest(report);
 f.s.source_path_rejections=[{key:'old',contract:'source-path-rejection/1',observation_contract:'numeric-source-path-review/3',source_sha256:fault==='other-source'?'c'.repeat(64):f.index.source.sha256,target_sha256:sourceDigest(f.target),evidence_sha256:'b'.repeat(64),source_crop:{},source_feedback:[]}];
 if(fault==='exhausted')f.s.path_revision_history=Array.from({length:3},()=>({complete:true}as any));if(fault==='unknown')f.s.status='unknown';if(fault==='pending')f.prepare();
 const before=sourceDigest(f.work);assert.equal(sourcePathRepairEvidenceKey(f.index,f.work,0,report,legacy),legacy);assert.equal(sourceDigest(f.work),before);
});

test('owned local path replacement retains immutable hypothesis and invalidates all previous acceptance',()=>{
  const f=fixture(),original=sourceDigest(f.index),compiled=f.prepare();
  assert.equal(compiled.operations[0]!.tool,'mcp__autocad__draw_polyline');assert.equal(compiled.operations[1]!.tool,'mcp__autocad__delete_entity');
  assert.deepEqual(f.s.entity_ids,[1]);const ops=[f.ack(0,'new',[2]),f.ack(1,'delete',[],[1])];
  reconcileSourceBatch(f.work,ops);reconcileSourceBatch(f.work,ops);
  assert.deepEqual(f.s.entity_ids,[2]);assert.equal(f.s.path_revision!.complete,true);assert.equal(f.s.status,'committed');assert.equal(f.s.visual_evidence,undefined);assert.equal(f.s.path_revision!.quality_accepted,false);assert.equal(f.s.path_revision!.prior.state.status,'verified');assert.equal(sourceDigest(f.index),original);
  assert.equal(verifySourceCheckpoint(f.index,f.work,[f.native(2,f.target)]).ok,true);assert.equal(verifySourceCheckpoint(f.index,f.work,[f.native(1)]).ok,false);
  assert.equal(reconcileKnownSourceCheckpoint(f.index,f.work,[],ops,[f.native(2,f.target)]).native.ok,true);
});

test('known create prefix resumes only old-ID deletion; never recreates confirmed replacement',()=>{
  const f=fixture();f.prepare();const create=f.ack(0,'new',[2]);reconcileSourceBatch(f.work,[create]);
  assert.deepEqual(f.s.entity_ids,[1,2]);assert.equal(f.s.pending_path_revision!.created_entity_id,2);assert.equal(verifySourceCheckpoint(f.index,f.work,[f.native(1),f.native(2,f.target)]).ok,false);
  f.work.active_batch=null;const resumed=f.prepare([f.native(1),f.native(2,f.target)],1,'resume');assert.deepEqual(resumed.operations,[{tool:'mcp__autocad__delete_entity',arguments:{object_id:1}}]);
  const deletion=f.ack(0,'delete',[],[1]);reconcileSourceBatch(f.work,[create,deletion]);assert.deepEqual(f.s.entity_ids,[2]);assert.equal(f.s.status,'committed');
});

test('reconciling a path replacement adds its pending review without discarding another queued source item',()=>{
 const f=fixture(),other={...f.item,id:'other'};f.index.items.push(other);f.work.items.other={status:'committed',entity_ids:[9],operation_ids:['other-original']};f.work.index_sha256=sourceDigest(f.index);f.work.pending_review_ids=['other'];
 f.prepare([f.native(1),f.native(9)]);const operations=[f.ack(0,'new',[2]),f.ack(1,'delete',[],[1])];reconcileSourceBatch(f.work,operations);reconcileSourceBatch(f.work,operations);
 assert.deepEqual(f.work.pending_review_ids,['other','stroke']);assert.deepEqual(f.work.items.other.entity_ids,[9]);assert.deepEqual(f.s.entity_ids,[2]);
});

for(const defect of ['native','foreign_entity','source','unsupported','uncertain','capacity','unchanged','outside','nan','width','already_unknown'] as const)test('entire path patch rejects '+defect+' before source/Native mutation',()=>{
  const f=fixture(),entities=[f.native(1)];let capacity=2;
  if(defect==='native')entities[0]!.coordinates[0]++;
  if(defect==='foreign_entity')entities.push(f.native(9));
  if(defect==='source')f.evidence.support.source_sha256='b'.repeat(64);
  if(defect==='unsupported')f.evidence.support.checks[0].source_supported=false;
  if(defect==='uncertain')f.evidence.reading.items[0].status='uncertain';
  if(defect==='capacity')capacity=1;
  if(defect==='unchanged')Object.assign(f.target,f.item);
  if(defect==='outside')f.target.points[0]![0]=90;
  if(defect==='nan')f.target.points[0]![0]=NaN;
  if(defect==='width')f.target.stroke_width=100;
  if(defect==='already_unknown')f.s.status='unknown';
  const before=sourceDigest(f.work);assert.throws(()=>f.prepare(entities,capacity),/SOURCE_PATH_/);assert.equal(sourceDigest(f.work),before);
});

for(const stage of [0,1])test('unknown leaf '+stage+' preserves original evidence and cannot be replayed',()=>{
  const f=fixture();f.prepare();const ops=stage?[f.ack(0,'new',[2])]:[];ops.push({...f.ack(stage,'unknown'),outcome:'unknown'});
  reconcileSourceBatch(f.work,ops);assert.equal(f.s.status,'unknown');assert.equal(f.s.path_revision,undefined);assert.ok(f.s.pending_path_revision);f.work.active_batch=null;assert.throws(()=>f.prepare(),/TARGET_INVALID/);
});

test('pending candidate, source and Native prefix cannot silently change on resume',()=>{
  for(const kind of ['candidate','source','old','new']){const f=fixture();f.prepare();reconcileSourceBatch(f.work,[f.ack(0,'new',[2])]);f.work.active_batch=null;
    const entities=[f.native(1),f.native(2,f.target)];if(kind==='candidate')f.target.stroke_width=2;if(kind==='source')f.s.pending_path_revision!.source_sha256='b'.repeat(64);if(kind==='old')entities[0]!.coordinates[0]++;if(kind==='new')entities[1]!.coordinates[0]++;
    const before=sourceDigest(f.work);assert.throws(()=>f.prepare(entities),/SOURCE_PATH_/);assert.equal(sourceDigest(f.work),before);
  }
});

test('forged or mismatched deletion receipt cannot complete replacement',()=>{
  const f=fixture();f.prepare();const create=f.ack(0,'new',[2]),bad=f.ack(1,'bad',[],[8]);assert.throws(()=>reconcileSourceBatch(f.work,[create,bad]),/DELETE_RECEIPT/);assert.equal(f.s.path_revision,undefined);assert.ok(f.s.pending_path_revision);
  assert.throws(()=>reconcileKnownSourceCheckpoint(f.index,f.work,[],[{...create,request_arguments_sha256:cadRequestDigest('draw_polyline',{})}],[f.native(2,f.target)]));
});

test('repair crop uses the report source frame; enclosing path bbox does not prove segment intersection',()=>{
  const f=fixture();f.index.items.push({...f.item,id:'cross',points:[[30,50],[65,50]],bounds:[30,50,65,50]});const work=createSourceWorklist(f.index,'frozen');for(const s of Object.values(work.items))s.status='verified';
  const bundle={parts:[{scope:{view:{sourceView:{crop:{left:10,top:10,width:80,height:80}}}},review:{review_valid:true,structured:{verdict:'fail',defects:[{type:'visible geometry',source_bounds:[[.5,.5],[.6,.6]]}]}}}]};
  const page=sourcePathRepairContext(f.index,work,0,bundle);assert.deepEqual(page.crop,{left:42,top:42,width:24,height:24});assert.deepEqual(page.paths.map(p=>p.item.id),['cross']);
});

test('resume accounts for original creation retired by a subsequent acknowledged path revision',()=>{
 const f=fixture(),a=sourceItemOperation(f.index,f.item,f.s),original:any={operation_id:'original',tool:'draw_polyline',outcome:'committed',created_entity_ids:[1],request_arguments_sha256:cadRequestDigest(a.tool,a.arguments)};
 f.prepare();const patch=[f.ack(0,'new',[2]),f.ack(1,'delete',[],[1])];reconcileSourceBatch(f.work,patch);const entities=[f.native(2,f.target)];
 assert.equal(reconcileKnownSourceCheckpoint(f.index,f.work,[],[original,...patch],entities).native.ok,true);
 assert.throws(()=>reconcileKnownSourceCheckpoint(f.index,f.work,[],[{...original,request_arguments_sha256:'b'.repeat(64)},...patch],entities),/RETIRED_CREATE_BINDING/);
 assert.throws(()=>reconcileKnownSourceCheckpoint(f.index,f.work,[],[original,{...patch[0],tool:'copy_entity'},patch[1]],entities),/REVISION_BINDING/);
});

test('repair context is bounded and pending known prefix is prioritized on continuation',()=>{
  const f=fixture();f.index.items=Array.from({length:40},(_,i)=>({...f.item,id:'stroke_'+i}));const work=createSourceWorklist(f.index,'frozen');for(const s of Object.values(work.items))s.status='verified';
  assert.equal(sourcePathRepairContext(f.index,work,0,null).paths.length,16);
  assert.equal(sourcePathRepairContext(f.index,work,0,null,0,['stroke_38']).paths[0]!.item.id,'stroke_38','Failed batch IDs precede other local paths');
  work.items.stroke_39!.pending_path_revision={target:f.index.items[39]} as any;
  const page=sourcePathRepairContext(f.index,work,0,null);assert.equal(page.paths[0]!.item.id,'stroke_39');assert.ok(page.paths.length<=16);
});

for(const fault of ['none','index','subset','native','document']as const)test('gap repair inspection uses its exact affected Native subset: '+fault,()=>{
 const f=fixture(),subset=[f.native(1)],entities=[...subset,f.native(9)],report:any={review_valid:true,structured:{verdict:'fail'},evidence:{document:fault==='document'?'foreign':'owned',reference:{sha256:f.index.source.sha256},review_scope:{source_sha256:f.index.source.sha256,snapshot_hash:sourceDigest(subset),entity_ids:[],source_gap_batch:{index_sha256:fault==='index'?'bad':sourceDigest(f.index),entity_ids:fault==='subset'?[9]:[1]}},capture_receipt:{stage:'complete',restoration_verified:true,cleanup_verified:true,mutation_uncertain:false}}};
 if(fault==='native')entities[0]!.constant_width++;
 assert.equal(currentSourceRepairReports(f.index,'owned',entities,[report]).length,fault==='none'?1:0);assert.equal(report.structured.verdict,'fail');
});

test('repair selection continues past a defect with no owned path rather than spending an empty Agent turn',()=>{
 const f=fixture(),part={scope:{view:{sourceView:{crop:{left:0,top:0,width:100,height:100}}}},review:{review_valid:true,structured:{verdict:'fail',defects:[{marker:'no-local-target',source_bounds:[[0,.8],[.1,.9]]},{marker:'local-target',source_bounds:[[.42,.42],[.66,.66]]}]}}};
 const page=sourcePathRepairContext(f.index,f.work,0,{parts:[part]});assert.equal((page.defect as any).marker,'local-target');assert.deepEqual(page.paths.map(p=>p.item.id),['stroke']);
 const empty=sourcePathRepairContext(f.index,f.work,0,{parts:[{...part,review:{...part.review,structured:{...part.review.structured,defects:[part.review.structured.defects[0]]}}}]});assert.equal(empty.paths.length,0);
});

test('frozen report groups retain cursor identity after a label retires source paths',()=>{
 const f=fixture();f.index.items=[{...f.item,id:'left',bounds:[10,10,15,15],points:[[10,10],[15,15]]},{...f.item,id:'right',bounds:[70,70,75,75],points:[[70,70],[75,75]]}];const work=createSourceWorklist(f.index,'original');for(const [i,s]of Object.values(work.items).entries())Object.assign(s,{status:'verified',entity_ids:[i+1],operation_ids:['known-'+i]});
 const bundle={parts:[{scope:{view:{sourceView:{crop:{left:0,top:0,width:100,height:100}}}},review:{review_valid:true,structured:{verdict:'fail',defects:[{source_bounds:[[.08,.08],[.17,.17]]},{source_bounds:[[.68,.68],[.77,.77]]}]}}}]},first=sourcePathRepairContext(f.index,work,0,bundle),groups=first.group_scopes,sha=sourceDigest(groups);assert.equal(groups.length,2);
 f.index.items=f.index.items.filter((i:any)=>i.id!=='left');delete work.items.left;work.index_sha256=sourceDigest(f.index);
 const next=sourcePathRepairContext(f.index,work,0,bundle,1,[],groups),retired=sourcePathRepairContext(f.index,work,0,bundle,0,[],groups);assert.deepEqual(next.paths.map(p=>p.item.id),['right']);assert.equal(next.cursor,1);assert.equal(next.key,groups[1]!.key);assert.equal(retired.paths.length,0);assert.equal(sourceDigest(groups),sha);
 const changed=structuredClone(groups);changed[1]!.source_ids=['left'];assert.throws(()=>sourcePathRepairContext(f.index,work,0,bundle,1,[],changed),/SOURCE_REPAIR_GROUP_CHECKPOINT_INVALID/);
});

for(const fault of ['none','native','document','source','restore','cleanup','unknown_capture','foreign_id']as const)test('repair observations reuse only current bound Native/source/capture evidence: '+fault,()=>{
 const f=fixture(),entities=[f.native(1)],report:any={review_valid:true,structured:{verdict:'fail'},evidence:{document:'owned',reference:{sha256:f.index.source.sha256},review_scope:{source_sha256:f.index.source.sha256,snapshot_hash:sourceDigest(entities),entity_ids:[1]},capture_receipt:{stage:'complete',restoration_verified:true,cleanup_verified:true,mutation_uncertain:false}}};
 if(fault==='native')entities[0]!.coordinates[0]++;if(fault==='document')report.evidence.document='foreign';if(fault==='source')report.evidence.reference.sha256='b'.repeat(64);if(fault==='restore')report.evidence.capture_receipt.restoration_verified=false;if(fault==='cleanup')report.evidence.capture_receipt.cleanup_verified=false;if(fault==='unknown_capture')report.evidence.capture_receipt.mutation_uncertain=true;if(fault==='foreign_id')report.evidence.review_scope.entity_ids=[9];
 const admitted=currentSourceRepairReports(f.index,'owned',entities,[report]);assert.equal(admitted.length,fault==='none'?1:0);assert.equal(report.structured.verdict,'fail','Inspection never changes a failed report into acceptance');
});

test('deduplicated inherited path history still enforces the original three-revision gate before dispatch',()=>{const f=fixture();f.s.path_revision_history=[];f.s.path_revision_history_duplicate_count=3;assert.throws(()=>f.prepare(),/SOURCE_PATH_REFINEMENT_LIMIT/);assert.equal(f.work.active_batch,undefined);assert.equal(f.s.pending_path_revision,undefined);});
