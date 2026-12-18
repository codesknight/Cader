import {SOURCE_LABEL_REPORT_REVISION} from '@cader/dsh-adapter';
import test from'node:test';import assert from'node:assert/strict';import{createHash}from'node:crypto';import{createSourceWorklist,prepareCheckpointResume,sourceDigest,sourceWindowVisitKey}from'@cader/profile';
import {resolve} from 'node:path';
function fixture(){const index:any={version:1,source:{sha256:'a'.repeat(64),width:100,height:100},items:[{id:'path',kind:'path',status:'proposal',bounds:[10,20,20,20],points:[[10,20],[20,20]],stroke_width:1,closed:false}],engine:{},tiles:[]},work=createSourceWorklist(index,'frozen');work.items.path = {status:'verified',entity_ids:[1],operation_ids:['old-draw'],visual_evidence:{old:'pass'}};
 const original:any={task_id:'old-task',original_request:'复现图纸',request_sha256:createHash('sha256').update('复现图纸').digest('hex'),phase:'pending_verification',quality_accepted:false,execution:{frozen:false,operations:[{tool:'draw_polyline',outcome:'committed'}]},progressive:{source_worklist:work,regions:[{id:'source_tile_0',status:'partial_verified',batches:[{old:'pass'}],last_review:{old:'pass'}}]},budget:{reported_tokens:123},visual_calls:[{old:'pass'}]};
 const fork:any={instance_id:'new-instance',document_id:'new-doc',source:{sha256:'b'.repeat(64)},snapshot_sha256:'c'.repeat(64),grant_sha256:'d'.repeat(64),mapping:[{handle:'A',old_object_id:'11',new_object_id:'22',type:'AcDb2dPolyline'}]};
 const input:any={task_id:'new-task',approval:{approved:true,source_dwg_sha256:fork.source.sha256,new_snapshot_sha256:fork.snapshot_sha256},bridge:{projection_bijective:true,unique_projection_candidates:[{legacy_object_id:'1',observed_object_id:'11',observed_handle:'A',type:'AcDb2dPolyline'}]},fork,execution:{local_connection_id:'new',scratch:'copy.dwg',native_target:{instance_id:fork.instance_id,document_id:fork.document_id},operations:[{operation_id:'fork-op',tool:'fork_checkpoint',outcome:'committed',execution_receipt:{result_document_id:fork.document_id}}]},entities:[{object_id:22,type:'AcDb2dPolyline',coordinates:[100,800,0,200,800,0],coordinate_dimension:3,constant_width:10,normal:[0,0,1],elevation:0,closed:false,bulges:[0,0]}],index,original_manifest_sha256:'e'.repeat(64)};return{original,input};}

function savedObservationFixture(){
 const {original,input}=fixture();
 const outputDirectory=resolve('test-artifacts');
 const request={instance_id:'old-instance',document_id:'old-doc',request_id:'save',
  operation:'save_document_artifact',arguments:{output_directory:outputDirectory,file_name:'sheet.dwg'}};
 const path=resolve(outputDirectory,'artifact-test','sheet.dwg');
 Object.assign(input.fork.source,{path,byte_size:100});
 const receipt={
  contract:'autocad-execution/1',backend:'com',instance_id:request.instance_id,
  request_instance_id:request.instance_id,request_id:request.request_id,operation:request.operation,
  request_document_id:request.document_id,result_document_id:request.document_id,
  status:'succeeded',stage:'completed',revision:null,revision_mode:'unsupported',
  native_actions:[{name:'SaveAs',acknowledged:true}],native_invoked:true,native_acknowledged:true,
  observation:'succeeded',error:null,affected_entities:{created:[],modified:[],deleted:[],complete:true},
  service_request_fingerprint:'f'.repeat(64),fingerprint_algorithm:'sha256-canonical-com-request-v1',
  retention:{scope:'python_backend_lifetime',terminal_ttl_seconds:600,capacity:2048},
  file_result:{contract:'autocad-file-artifact/1',artifact_id:'test',instance_id:request.instance_id,
   source_document_id:request.document_id,revision:null,revision_mode:'unsupported',output_directory:outputDirectory,
   path,sha256:input.fork.source.sha256,byte_size:100,state:'saved',saved_at:'2026-12-10T13:42:00Z',
   save_semantics:'save_as_renames_source',verification:'not_performed'},
  file_progress:{operation:request.operation,state:'saved'},
 };
 const saved={operation_id:request.request_id,tool:'save_drawing',stage:'file_observation_failed',
  outcome:'committed_observation_failed',dispatched:true,error:{code:'CAD_OBSERVATION_TIMEOUT'},execution_receipt:receipt};
 Object.assign(original.execution,{frozen:true,native_target:{instance_id:request.instance_id,document_id:request.document_id},
  freeze:{operation_id:saved.operation_id,outcome:saved.outcome}});
 original.execution.operations.push(saved);
 const review={
  contract:'cader-saved-observation-baseline/1',original_manifest_sha256:input.original_manifest_sha256,
  snapshot_sha256:input.fork.snapshot_sha256,independent_review_sha256:'a'.repeat(64),
  original_request:request,saved_readonly_reopen_strict_native_equal:true,
 };
 input.approval.saved_observation_review=review;
 return {original,input,saved,receipt,review};
}

test('a saved observation timeout can migrate only to a new baseline with the original history sealed',()=>{
 const {original,input}=savedObservationFixture();
 const digest=sourceDigest(original);
 const resumed=prepareCheckpointResume(original,input);
 assert.equal(sourceDigest(original),digest);
 assert.equal(resumed.recovery_origin.saved_observation_baseline.original_observation_failure_and_barrier_retained,true);
 assert.equal(resumed.recovery_origin.old_visual_evidence_reused,false);
 assert.equal(resumed.quality_accepted,false);
 assert.equal(resumed.progressive.regions[0].status,'pending');
 assert.deepEqual(resumed.progressive.source_worklist.items.path.entity_ids,[22]);
 assert.equal(resumed.recovery_origin.original_budget.reported_tokens,123);
});

const savedObservationFaults:Record<string,(f:ReturnType<typeof savedObservationFixture>)=>void>={
 'no independent review':({input})=>delete input.approval.saved_observation_review,
 'no equal reopened snapshot':({review})=>{review.saved_readonly_reopen_strict_native_equal=false;},
 'different reviewed snapshot':({review})=>{review.snapshot_sha256='0'.repeat(64);},
 'different manifest':({review})=>{review.original_manifest_sha256='0'.repeat(64);},
 'different barrier operation':({original})=>{original.execution.freeze.operation_id='foreign';},
 'different CAD document':({receipt})=>{receipt.result_document_id='foreign';},
 'different restored file':({input})=>{input.fork.source.path=resolve('foreign.dwg');},
 'different file bytes':({input})=>{input.fork.source.byte_size=101;},
 'different file hash':({receipt})=>{receipt.file_result.sha256='0'.repeat(64);},
 'no native save acknowledgement':({receipt})=>{receipt.native_actions[0]!.acknowledged=false;},
 'save status unknown':({saved})=>{saved.outcome='unknown';},
 'unrelated unknown file operation':({original})=>{original.execution.file_operations=[{outcome:'unknown'}];},
 'unfinished patch':({original})=>{original.progressive.source_worklist.active_batch={ids:['path']};},
};
for(const [fault,inject] of Object.entries(savedObservationFaults)){
 test('saved observation recovery rejects '+fault,()=>{
  const f=savedObservationFixture();
  inject(f);
  const digest=sourceDigest(f.original);
  assert.throws(()=>prepareCheckpointResume(f.original,f.input),/CHECKPOINT_RESUME_/);
  assert.equal(sourceDigest(f.original),digest);
 });
}

test('recovered source IDs bind only verified new Native IDs and old visual passes are historical',()=>{const {original,input}=fixture();original.progressive.source_worklist.items.path.visual_deferred={accepted:false,stale:'old-owner'};const before=sourceDigest(original),q=prepareCheckpointResume(original,input);assert.equal(sourceDigest(original),before);assert.equal(q.task_id,'new-task');assert.equal(q.quality_accepted,false);assert.equal(q.progressive.source_worklist.items.path.status,'committed');assert.deepEqual(q.progressive.source_worklist.items.path.entity_ids,[22]);assert.deepEqual(q.progressive.source_worklist.items.path.operation_ids,['fork-op']);assert.equal(q.progressive.source_worklist.items.path.visual_evidence,undefined);assert.equal(q.progressive.source_worklist.items.path.visual_deferred,undefined);assert.deepEqual(q.visual_calls,[]);assert.deepEqual(q.progressive.regions[0].batches,[]);assert.equal(q.progressive.regions[0].status,'pending');assert.equal(q.recovery_origin.original_budget.reported_tokens,123);assert.equal(q.budget,undefined);assert.equal(q.recovery_origin.old_visual_evidence_reused,false);});
test('owner fork clears same-owner scheduling hints without changing the sealed original',()=>{
 const {original,input}=fixture();original.progressive.regions[0].source_window_visit={binding_sha256:'a'.repeat(64),review_sha256:'b'.repeat(64),observed_at:'2026-12-02T00:00:00Z',purpose:'scheduling-only'};
 const before=sourceDigest(original),next=prepareCheckpointResume(original,input);assert.equal(next.progressive.regions[0].source_window_visit,undefined);assert.equal(sourceDigest(original),before);assert.equal(next.quality_accepted,false);
});

for(const kind of ['failed','cancelled','remembered','foreign-archive'] as const)test('owner fork preserves fine source obligation but drops old detail resolution: '+kind,()=>{
 const {original,input}=fixture(),source=input.index.source.sha256,crop={left:5,top:10,width:30,height:35};
 input.index.tiles=[{owner:[0,0,100,100],view:[0,0,100,100]}];original.progressive.source_worklist.index_sha256=sourceDigest(input.index);
 const scope={region:'source_tile_0:pair:0:defect:0',source_sha256:source,snapshot_hash:'old-snapshot',view:{sourceView:{crop}}},report={review_valid:true,image_ref:'old-fine-view',evidence:{document:'old-document',reference:{sha256:source},review_scope:scope},structured:{verdict:'fail',defects:[{type:'Synthetic fine difference'}],uncertainties:[]}},target={key:sourceDigest({source,crop}),source_sha256:source,crop,claims:[{report_sha256:sourceDigest(report),defects:report.structured.defects,uncertainties:[]}]};
 if(kind==='foreign-archive'){input.index.tiles.push({owner:[50,0,100,100],view:[0,0,100,100]});original.progressive.source_worklist.index_sha256=sourceDigest(input.index);original.progressive.regions.push({id:'source_tile_1',status:'pending',batches:[]});}
 const region=original.progressive.regions[kind==='foreign-archive'?1:0];region.source_detail_resolutions=[{key:target.key,document:'old-document'}];
 if(kind==='remembered')region.source_detail_targets=[target];
 else region.window_review={contract:'cader-source-window-pairs/1',parts:[{scope,review:report,...kind==='failed'||kind==='foreign-archive'?{local_reviews:[{defect_index:0,scope,review:report}]}:{pending_local_scopes:[{defect_index:0,scope}]}}]};
 const before=sourceDigest(original),next=prepareCheckpointResume(original,input),restored=next.progressive.regions[0];
 assert.equal(sourceDigest(original),before);assert.equal(restored.window_review,undefined);assert.equal(restored.source_detail_resolutions,undefined);
 assert.deepEqual(restored.source_detail_targets,[target]);assert.equal(restored.status,'pending');assert.equal(next.quality_accepted,false);assert.deepEqual(next.progressive.source_worklist.items.path.entity_ids,[22]);
 if(kind==='foreign-archive')assert.equal(next.progressive.regions[1].source_detail_targets,undefined);
});

test('source refusals persist through a verified owner fork without reusing visual passes',()=>{
 const {original,input}=fixture();const refusals=[{key:'refused-target',contract:'source-path-rejection/1',source_sha256:'a'.repeat(64),target_sha256:'b'.repeat(64),evidence_sha256:'c'.repeat(64),source_crop:{left:1,top:2,width:3,height:4},source_feedback:[{status:'reject',evidence:'Actual prior refusal'}]}];
 original.progressive.source_worklist.items.path.source_path_rejections=refusals;
 const next=prepareCheckpointResume(original,input);
 assert.deepEqual(next.progressive.source_worklist.items.path.source_path_rejections,refusals);assert.equal(next.quality_accepted,false);assert.equal(next.progressive.source_worklist.items.path.visual_evidence,undefined);
});

for(const complete of [false,true])test('a pending label transaction cannot be turned into a new checkpoint baseline: '+complete,()=>{
 const {original,input}=fixture();original.progressive.source_worklist.pending_source_label={complete};assert.throws(()=>prepareCheckpointResume(original,input),/SOURCE_LABEL_MIGRATION_PENDING/);
});

for(const version of ['clear-without-relocation/2',SOURCE_LABEL_REPORT_REVISION])test('Native ACK and clear model votes cannot recover a modern label created without isolated-ink proof: '+version,()=>{
 const {original,input}=fixture();original.progressive.source_worklist.source_label_revisions=[{complete:true,evidence:{report_schema_revision:version},target_state:{}}];const before=sourceDigest(original);
 assert.throws(()=>prepareCheckpointResume(original,input),/SOURCE_LABEL_ISOLATION_UNVERIFIED/);assert.equal(sourceDigest(original),before);assert.equal(original.quality_accepted,false);
});
test('repeated verified forks reference sealed history instead of recursively duplicating it',()=>{
 const f=fixture();let original=f.original;
 for(let n=0;n<20;n++){
  const input=structuredClone(f.input),old=original.progressive.source_worklist.items.path,before=sourceDigest(original);
  input.task_id='task-'+n;input.execution.local_connection_id='connection-'+n;input.execution.native_target={instance_id:'instance-'+n,document_id:'document-'+n};input.fork.instance_id='instance-'+n;input.fork.document_id='document-'+n;input.execution.operations[0].execution_receipt.result_document_id='document-'+n;
  input.bridge.unique_projection_candidates[0].legacy_object_id=String(old.entity_ids[0]);input.bridge.unique_projection_candidates[0].observed_object_id=String(old.entity_ids[0]);input.fork.mapping[0].old_object_id=String(old.entity_ids[0]);input.fork.mapping[0].new_object_id=String(100+n);input.entities[0].object_id=100+n;
  const q=prepareCheckpointResume(original,input),history=q.progressive.source_worklist.items.path.history;
  assert.equal(sourceDigest(original),before);assert.equal(history.length,1);assert.equal(history[0].source_item_id,'path');assert.equal(history[0].old_native_visual_state.state_sha256,sourceDigest(old));assert.equal(history[0].old_native_visual_state.history_sha256,sourceDigest(old.history??[]));assert.equal(history[0].old_native_visual_state.history,undefined);assert.ok(JSON.stringify(history).length<1400);assert.equal(q.quality_accepted,false);
  q.budget={reported_tokens:123};original=q;
 }
});
for(const fault of ['unapproved','unknown','foreign','mapping','native','receipt','request']as const)test('checkpoint task preparation rejects '+fault,()=>{const {original,input}=fixture();if(fault==='unapproved')input.approval.approved=false;if(fault==='unknown')original.execution.operations[0].outcome='unknown';if(fault==='foreign')input.execution.native_target.document_id='foreign';if(fault==='mapping')input.bridge.unique_projection_candidates[0].observed_object_id='other';if(fault==='native')input.entities[0].constant_width=0;if(fault==='receipt')input.execution.operations=[];if(fault==='request')original.original_request='changed';assert.throws(()=>prepareCheckpointResume(original,input),/CHECKPOINT_RESUME_/);});

function captureReviewFixture(){const f=fixture(),o=f.original;o.execution.frozen=true;o.execution.native_target={instance_id:'old-instance',document_id:'old-doc'};o.execution.freeze={operation_id:'capture'};o.execution.operations.push({operation_id:'capture',tool:'export_current_view',outcome:'unknown',stage:'capture_dispatch',dispatched:true});const request={instance_id:'old-instance',document_id:'old-doc',request_id:'capture',operation:'export_current_view',arguments:{file_path:'old.png'}},receipt={contract:'autocad-execution/1',backend:'com',instance_id:'old-instance',request_instance_id:'old-instance',request_id:'capture',operation:'export_current_view',request_document_id:'old-doc',result_document_id:'old-doc',status:'succeeded',stage:'completed',revision:null,revision_mode:'unsupported',native_actions:['plot_to_file','restore_layout','restore_background','restore_quiet','delete_backup'].map(name=>({name,acknowledged:true})),native_invoked:true,native_acknowledged:true,observation:'succeeded',error:null,affected_entities:{created:[],modified:[],deleted:[],complete:true},service_request_fingerprint:'f'.repeat(64),fingerprint_algorithm:'sha256-canonical-com-request-v1',retention:{scope:'python_backend_lifetime',terminal_ttl_seconds:600,capacity:2048}};f.input.approval.operator_capture_review={contract:'cader-operator-capture-baseline/1',origin:'explicit_user_review',review_receipt_sha256:'f'.repeat(64),original_manifest_sha256:f.input.original_manifest_sha256,source_dwg_sha256:f.input.fork.source.sha256,snapshot_sha256:f.input.fork.snapshot_sha256,original_request:request,original_terminal_receipt:receipt,native_and_layout_reviewed:true,saved_native_before_after_equal:true};return f;}
for(const fault of ['none','unapproved','manifest','source','snapshot','receipt-hash','native-review','saved-review','wrong-request','wrong-document','not-terminal','missing-cleanup','effect','other-unknown','drawing-unknown','native-mismatch','active-batch','pending-label','pending-path']as const)test('explicit reviewer can establish only a new strictly mapped capture baseline: '+fault,()=>{const f=captureReviewFixture(),r=f.input.approval.operator_capture_review,t=r.original_terminal_receipt;if(fault==='unapproved')delete f.input.approval.operator_capture_review;if(fault==='manifest')r.original_manifest_sha256='1'.repeat(64);if(fault==='source')r.source_dwg_sha256='1'.repeat(64);if(fault==='snapshot')r.snapshot_sha256='1'.repeat(64);if(fault==='receipt-hash')r.review_receipt_sha256='invalid';if(fault==='native-review')r.native_and_layout_reviewed=false;if(fault==='saved-review')r.saved_native_before_after_equal=false;if(fault==='wrong-request')t.request_id='other';if(fault==='wrong-document')t.result_document_id='other';if(fault==='not-terminal')t.stage='dispatching';if(fault==='missing-cleanup')t.native_actions.pop();if(fault==='effect')t.affected_entities.modified=['1'];if(fault==='other-unknown')f.original.execution.operations.push({tool:'draw_line',outcome:'unknown'});if(fault==='drawing-unknown')f.original.execution.operations[1].tool='draw_line';if(fault==='native-mismatch')f.input.entities[0].constant_width=0;if(fault==='active-batch')f.original.progressive.source_worklist.active_batch={ids:['path']};if(fault==='pending-label')f.original.progressive.source_worklist.pending_source_label={complete:true};if(fault==='pending-path')f.original.progressive.source_worklist.items.path.pending_path_revision={};const before=sourceDigest(f.original);if(fault==='none'){const q=prepareCheckpointResume(f.original,f.input);assert.equal(q.quality_accepted,false);assert.equal(q.recovery_origin.operator_capture_baseline.original_unknown_and_barrier_retained,true);assert.equal(q.execution.frozen,undefined);assert.deepEqual(q.visual_calls,[]);assert.equal(q.progressive.source_worklist.items.path.entity_ids[0],22);}else assert.throws(()=>prepareCheckpointResume(f.original,f.input),/CHECKPOINT_RESUME_/);assert.equal(sourceDigest(f.original),before);assert.equal(f.original.execution.operations[1].outcome,'unknown');});


test('reviewed checkpoint rebinds a validated previous window ordering hint but retires every old acceptance',()=>{
 const {original,input}=fixture();input.index.tiles=[{owner:[0,0,100,100],view:[0,0,100,100]}];original.progressive.source_worklist.index_sha256=sourceDigest(input.index);Object.assign(original.execution,{local_connection_id:'old-owner',native_target:{instance_id:'old-mcp',document_id:'old-doc'}});original.progressive.document='old.dwg';
 const region=original.progressive.regions[0],key=sourceWindowVisitKey({region:region.id,view:input.index.tiles[0].view,source:input.index.source.sha256,request:original.original_request,connection:original.execution.local_connection_id,native_target:original.execution.native_target,document:original.progressive.document});region.source_window_visit={binding_sha256:key,review_sha256:'b'.repeat(64),observed_at:'2026-12-07T00:00:00Z',purpose:'scheduling-only'};const before=sourceDigest(original),next=prepareCheckpointResume(original,input),r=next.progressive.regions[0];
 assert.equal(sourceDigest(original),before);assert.equal(r.source_window_visit.reviewed_fork_origin.original_binding_sha256,key);assert.equal(r.source_window_visit.reviewed_fork_origin.acceptance_reused,false);assert.equal(r.source_window_visit.binding_sha256,sourceWindowVisitKey({region:r.id,view:input.index.tiles[0].view,source:input.index.source.sha256,request:next.original_request,connection:input.execution.local_connection_id,native_target:input.execution.native_target,document:next.progressive.document}));assert.equal(r.status,'pending');assert.deepEqual(r.batches,[]);assert.equal(r.window_review,undefined);assert.equal(r.last_review,undefined);assert.equal(next.quality_accepted,false);assert.equal(next.recovery_origin.old_visual_evidence_reused,false);
});

for(const stage of ['capture_restored','entity_capture_restored','postflight'])test('checkpoint retains observation failure without inventing an unknown write: '+stage,()=>{
 const {original,input}=fixture();original.execution.operations.push({tool:'export_current_view',outcome:'committed_observation_failed',stage});const before=sourceDigest(original);
 if(stage==='postflight')assert.throws(()=>prepareCheckpointResume(original,input),/CHECKPOINT_RESUME_/);else{const next=prepareCheckpointResume(original,input);assert.equal(next.quality_accepted,false);assert.equal(next.recovery_origin.old_visual_evidence_reused,false);assert.deepEqual(next.visual_calls,[]);assert.equal(next.progressive.regions[0].status,'pending');}
 assert.equal(sourceDigest(original),before);assert.equal(original.execution.operations.at(-1).outcome,'committed_observation_failed');
});
