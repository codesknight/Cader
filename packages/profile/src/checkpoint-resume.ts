import {rebindReviewedSourceWindowVisit} from './source-window-visit.js';
import{createHash}from'node:crypto';import{SOURCE_LABEL_REPORT_REVISION,parseExecutionEnvelope}from'@cader/dsh-adapter';import type{CheckpointFork,ReferenceIndex}from'@cader/dsh-adapter';import{sourceDigest,assertSourceWorklist,verifySourceItem,verifySourceCheckpoint,sourceTextBounds}from'./source-worklist.js';
import{importReferenceImage}from'./reference-input.js';
import{sourceDetailTargetsByRegion}from'./source-detail-obligations.js';
import {filePathKey} from './file-artifacts.js';

/** Copies the already authorized reference into the new workspace. No broader
 * file access, CAD mutation or historical visual acceptance is granted. */
export async function stageCheckpointReference(state:any,workspace:string){
 const task=state.reference_task,expected=state.progressive?.source_worklist?.source_sha256;
 if(state.recovery_origin?.baseline!=='explicitly_user_reviewed_new_observation'||state.quality_accepted||!task?.image||!expected||task.image.sha256!==expected||state.request_sha256!==createHash('sha256').update(state.original_request).digest('hex'))throw Error('CHECKPOINT_REFERENCE_BINDING_REQUIRED');
 const image=await importReferenceImage(workspace,task.image.path);
 if(image.sha256!==expected||image.width!==task.image.width||image.height!==task.image.height)throw Error('CHECKPOINT_REFERENCE_CHANGED');
 const next=structuredClone(state);next.reference_task.image={path:image.path,sha256:image.sha256,width:image.width,height:image.height};
 next.recovery_origin.reference_import={original_path:task.image.path,local_path:image.path,sha256:image.sha256,old_visual_evidence_reused:false};return next;
}


export interface OperatorCaptureBaselineReview {
 contract:'cader-operator-capture-baseline/1';origin:'explicit_user_review';review_receipt_sha256:string;
 original_manifest_sha256:string;source_dwg_sha256:string;snapshot_sha256:string;
 original_request:import('@cader/dsh-adapter').ObservedRequest;original_terminal_receipt:unknown;
 native_and_layout_reviewed:true;saved_native_before_after_equal:true;
}
/** Trusted local reviewer input only, never an Agent tool. This authorizes a
 * NEW verified saved baseline; it never clears or rewrites the old barrier. */
function reviewedCaptureBaseline(original:any,review:OperatorCaptureBaselineReview|undefined,expected:{original_manifest_sha256:string;source_dwg_sha256:string;snapshot_sha256:string}){
 if(!review)return false;
 const fail=():never=>{throw Error('CHECKPOINT_RESUME_OPERATOR_CAPTURE_REVIEW_INVALID');};
 if(review.contract!=='cader-operator-capture-baseline/1'||review.origin!=='explicit_user_review'||!/^[a-f0-9]{64}$/.test(review.review_receipt_sha256)||review.original_manifest_sha256!==expected.original_manifest_sha256||review.source_dwg_sha256!==expected.source_dwg_sha256||review.snapshot_sha256!==expected.snapshot_sha256||review.native_and_layout_reviewed!==true||review.saved_native_before_after_equal!==true)fail();
 const work=original.progressive?.source_worklist;if(!work||work.active_batch||work.pending_source_label||work.pending_source_geometry||Object.values(work.items??{}).some((s:any)=>s.pending_path_revision||s.status==='unknown'))fail();
 const operations=[...original.execution.operations,...original.execution.file_operations??[]],bad=operations.filter((op:any)=>op.outcome!=='committed');
 const op=bad[0],request=review.original_request,target=original.execution.native_target;
 if(!original.execution.frozen||bad.length!==1||op?.outcome!=='unknown'||op.tool!=='export_current_view'||op.dispatched!==true||!String(op.stage).startsWith('capture')||original.execution.freeze?.operation_id!==op.operation_id||!target||request?.operation!=='export_current_view'||request.request_id!==op.operation_id||request.instance_id!==target.instance_id||request.document_id!==target.document_id)fail();
 let receipt:import('@cader/dsh-adapter').ExecutionReceipt;
 try{receipt=parseExecutionEnvelope({receipt:review.original_terminal_receipt},request).receipt;}catch{fail();}
 const effects=receipt!.affected_entities,actions=receipt!.native_actions;
 if(receipt!.status!=='succeeded'||receipt!.stage!=='completed'||!receipt!.native_acknowledged||receipt!.observation!=='succeeded'||!effects.complete||effects.created.length||effects.modified.length||effects.deleted.length||!actions.length||actions.some(a=>!a.acknowledged)||['restore_layout','restore_background','restore_quiet','delete_backup'].some(name=>!actions.some(a=>a.name===name)))fail();
 return true;
}

export interface SavedObservationBaselineReview {
 contract:'cader-saved-observation-baseline/1';
 original_manifest_sha256:string;
 snapshot_sha256:string;
 independent_review_sha256:string;
 original_request:import('@cader/dsh-adapter').ObservedRequest;
 saved_readonly_reopen_strict_native_equal:true;
}

/** A local reviewer can admit a verified saved file as a new baseline while
 * the original observation failure and owner barrier remain sealed. */
function reviewedSavedObservation(original:any,review:SavedObservationBaselineReview|undefined,originalManifestSha:string,fork:CheckpointFork){
 if(!review)return false;
 const fail=():never=>{throw Error('CHECKPOINT_RESUME_SAVED_OBSERVATION_REVIEW_INVALID');};
 if(review.contract!=='cader-saved-observation-baseline/1'||review.original_manifest_sha256!==originalManifestSha||
    review.snapshot_sha256!==fork.snapshot_sha256||!/^[a-f0-9]{64}$/.test(review.independent_review_sha256)||
    review.saved_readonly_reopen_strict_native_equal!==true)fail();
 const work=original.progressive?.source_worklist;
 if(!work||work.active_batch||work.pending_source_label||work.pending_source_geometry||
    Object.values(work.items??{}).some((state:any)=>state.pending_path_revision||state.status==='unknown'))fail();
 const execution=original.execution;
 const exceptions=[...execution.operations,...execution.file_operations??[]].filter((op:any)=>op.outcome!=='committed');
 const op=exceptions[0],request=review.original_request,target=execution.native_target;
 if(!execution.frozen||exceptions.length!==1||op.tool!=='save_drawing'||op.stage!=='file_observation_failed'||
    op.outcome!=='committed_observation_failed'||op.dispatched!==true||op.error?.code!=='CAD_OBSERVATION_TIMEOUT'||
    execution.freeze?.operation_id!==op.operation_id||execution.freeze?.outcome!==op.outcome||
    !target||request?.operation!=='save_document_artifact'||request.request_id!==op.operation_id||
    request.instance_id!==target.instance_id||request.document_id!==target.document_id)fail();
 const receipt=(()=>{
  try{return parseExecutionEnvelope({receipt:op.execution_receipt},request).receipt;}
  catch{return fail();}
 })();
 const saved=receipt.file_result as import('@cader/dsh-adapter').ComFileArtifact|undefined;
 if(receipt.stage!=='completed'||receipt.native_actions.length!==1||receipt.native_actions[0]?.name!=='SaveAs'||
    !saved||saved.sha256!==fork.source.sha256||saved.byte_size!==fork.source.byte_size||
    filePathKey(saved.path)!==filePathKey(fork.source.path))fail();
 return true;
}

/** Trusted Harness migration after explicit NEW-baseline approval and verified
 * MCP fork. Historical Native/visual evidence remains in the old run, unchanged. */
export function prepareCheckpointResume(original:any,input:{task_id:string;approval:{approved:true;source_dwg_sha256:string;new_snapshot_sha256:string;operator_capture_review?:OperatorCaptureBaselineReview;saved_observation_review?:SavedObservationBaselineReview};bridge:{projection_bijective:boolean;unique_projection_candidates:{legacy_object_id:string;observed_handle:string;observed_object_id:string;type:string}[]};fork:CheckpointFork;execution:any;entities:Record<string,any>[];index:ReferenceIndex;original_manifest_sha256:string}){
 const fail=(code:string):never=>{throw Error('CHECKPOINT_RESUME_'+code);};const {fork,execution,index}=input;
 const operatorCapture=reviewedCaptureBaseline(original,input.approval.operator_capture_review,{original_manifest_sha256:input.original_manifest_sha256,source_dwg_sha256:fork.source.sha256,snapshot_sha256:fork.snapshot_sha256});
 const savedObservation=reviewedSavedObservation(original,input.approval.saved_observation_review,input.original_manifest_sha256,fork);
 const unsettled=[...original.execution.operations,...original.execution.file_operations??[]].some((op:any)=>op.outcome==='unknown'||op.outcome==='committed_observation_failed'&&!(op.tool==='export_current_view'&&['capture_restored','entity_capture_restored'].includes(op.stage)&&!original.execution.frozen));
 if(input.approval.approved!==true||input.approval.source_dwg_sha256!==fork.source.sha256||input.approval.new_snapshot_sha256!==fork.snapshot_sha256||!input.bridge.projection_bijective||original.quality_accepted||!operatorCapture&&!savedObservation&&(original.execution.frozen||unsettled))fail('REVIEW_OR_HISTORY');
 if(!input.task_id||input.task_id===original.task_id||!execution.local_connection_id||execution.local_connection_id===original.execution.local_connection_id||execution.frozen||execution.native_target?.document_id!==fork.document_id||execution.native_target?.instance_id!==fork.instance_id)fail('NEW_OWNER_REQUIRED');
 const restore=execution.operations.find((op:any)=>op.tool==='fork_checkpoint'&&op.outcome==='committed');if(!restore||execution.operations.length!==1||restore.execution_receipt?.result_document_id!==fork.document_id)fail('RESTORE_RECEIPT_REQUIRED');
 const q=structuredClone(original),work=q.progressive?.source_worklist;if(!work)fail('SOURCE_INDEX_REQUIRED');assertSourceWorklist(index,work);
 if(work.pending_source_label)fail('SOURCE_LABEL_MIGRATION_PENDING');
 if(work.pending_source_geometry)fail('SOURCE_GEOMETRY_MIGRATION_PENDING');
 for(const revision of work.source_label_revisions??[]){
  if(revision.evidence?.report_schema_revision!==SOURCE_LABEL_REPORT_REVISION&&revision.evidence?.report_schema_revision!=='clear-without-relocation/2')continue;
  try{if(!revision.target_state?.initial_typography)fail('SOURCE_LABEL_ISOLATION_UNVERIFIED');sourceTextBounds(index,revision.target,revision.target_state);}catch{fail('SOURCE_LABEL_ISOLATION_UNVERIFIED');}
 }
 const byHandle=new Map(fork.mapping.map(r=>[r.handle,r])),byOld=new Map(input.bridge.unique_projection_candidates.map(r=>[r.legacy_object_id,r]));
 if(byOld.size!==fork.mapping.length||byOld.size!==input.bridge.unique_projection_candidates.length)fail('BRIDGE_NOT_BIJECTIVE');
 const used=new Set<number>();for(const [sourceItemId,state] of Object.entries(work.items)as [string,any][]){
  if(state.status==='unknown')fail('UNKNOWN_SOURCE_ITEM');if(!['verified','committed'].includes(state.status)){if(state.entity_ids.length||state.operation_ids.length)fail('UNEXECUTED_ITEM_HAS_NATIVE_HISTORY');continue;}
  // The sealed original manifest retains the COMPLETE state and history.
  // Embedding it in its own history doubles every prior generation per fork.
  const historical={state_sha256:sourceDigest(state),history_sha256:sourceDigest(state.history??[]),entity_ids:[...state.entity_ids],operation_ids:[...state.operation_ids],status:state.status};
  state.entity_ids=state.entity_ids.map((id:number)=>{const bridge=byOld.get(String(id)),row=bridge?byHandle.get(bridge.observed_handle):undefined;if(!bridge||!row||row.old_object_id!==bridge.observed_object_id||row.type!==bridge.type)fail('MAPPING_MISMATCH');const next=Number(row!.new_object_id);if(!Number.isSafeInteger(next)||next<=0||used.has(next))fail('MAPPING_AMBIGUOUS');used.add(next);return next;});
  state.history=[{reason:'reviewed_new_baseline',original_manifest_sha256:input.original_manifest_sha256,source_item_id:sourceItemId,old_native_visual_state:historical,evidence_location:'Immutable original manifest source_worklist.items[source_item_id]; prior history is referenced, not discarded'}];state.operation_ids=[restore.operation_id];state.status='committed';if(state.typography)state.typography={...state.typography,restored_by:restore.operation_id};delete state.visual_evidence;delete state.visual_deferred;
 }
 if(used.size!==fork.mapping.length||input.entities.length!==used.size||input.entities.some(e=>!used.has(e.object_id)))fail('NATIVE_SET_MISMATCH');
 const proof=verifySourceCheckpoint(index,work,input.entities);if(!proof.ok)fail('SOURCE_NATIVE_MISMATCH');
 for(const item of index.items)if(work.items[item.id].status==='committed')work.items[item.id].native_checks=verifySourceItem(index,item,work.items[item.id],input.entities);
 work.active_batch=null;work.observation_rounds={};
 q.task_id=input.task_id;q.phase='pending_verification';q.quality_accepted=false;q.failure=null;q.artifact=null;q.execution=structuredClone(execution);q.checks=[];q.visual=null;q.visual_calls=[];q.reviews=[];q.visual_error=null;q.visual_attempt_count=0;q.visual_model_call_count=0;q.model_runs=[];q.transitions=[];q.checkpoints=[];delete q.budget;
 q.recovery_origin={original_task_id:original.task_id,original_manifest_sha256:input.original_manifest_sha256,original_budget:original.budget,original_quality_accepted:false,baseline:'explicitly_user_reviewed_new_observation',snapshot_sha256:fork.snapshot_sha256,grant_sha256:fork.grant_sha256,native_proof:proof,old_visual_evidence_reused:false};
 if(operatorCapture)q.recovery_origin.operator_capture_baseline={review:structuredClone(input.approval.operator_capture_review),original_unknown_and_barrier_retained:true,old_image_accepted:false,authority:'explicit local reviewer, not machine proof from arbitrary JSONL'};
 if(savedObservation)q.recovery_origin.saved_observation_baseline={review:structuredClone(input.approval.saved_observation_review),original_observation_failure_and_barrier_retained:true};
 const p=q.progressive;p.connection=execution.local_connection_id;p.document=execution.scratch;p.observed_sha256=sourceDigest(input.entities);p.confirmed_operation_ids=[restore.operation_id];p.resume_count=0;p.active_region=null;p.recovered_checkpoint={original_task_id:original.task_id,original_manifest_sha256:input.original_manifest_sha256};delete p.last_tool_error;
 const detailTargets=sourceDetailTargetsByRegion(index,p.regions);
 for(const region of p.regions){
  // Preserve negative/pending source obligations BEFORE removing old-owner
  // windows. Neither old passes nor local Native IDs are recovery evidence.
  const targets=detailTargets.find(r=>r.region===region.id)!.targets;
  if(targets.length)region.source_detail_targets=targets;
  delete region.source_detail_resolutions;
  const previous=original.progressive.regions.find((r:any)=>r.id===region.id),view=index.tiles[Number(region.id.replace('source_tile_',''))]?.view;
  const visit=rebindReviewedSourceWindowVisit(previous?.source_window_visit,{region:region.id,view,source:index.source.sha256,request:original.original_request,connection:original.execution.local_connection_id,native_target:original.execution.native_target,document:original.progressive.document},{region:region.id,view,source:index.source.sha256,request:q.original_request,connection:execution.local_connection_id,native_target:execution.native_target,document:p.document},input.original_manifest_sha256);
  region.status='pending';region.entity_ids=[];region.batches=[];region.failure=null;region.repairs=0;delete region.last_review;delete region.window_review;delete region.source_window_visit;delete region.final_sha256;delete region.checks;
  if(visit)region.source_window_visit=visit;
 }
 // Original request/hash/plan and all source IDs remain unchanged.
 if(q.request_sha256!==createHash('sha256').update(q.original_request).digest('hex'))fail('ORIGINAL_REQUEST_CHANGED');return q;
}
