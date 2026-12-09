import type {ReferenceIndex,createLiveRuntime} from '@cader/dsh-adapter';
import {sourceDigest,verifySourceCheckpoint,sourceWindowReviewScope} from './source-worklist.js';
import type {SourceWorklist} from './source-worklist.js';
import {currentSourceRepairReports} from './source-path-refinement.js';
import {scopedSourceUserFacts,sourceFidelityRequirements} from './source-user-facts.js';
import {sourceFrameVisualRequirements} from './source-frame-target.js';

type Runtime=Awaited<ReturnType<typeof createLiveRuntime>>;
type Review=Awaited<ReturnType<Runtime['reviewCadView']>>;
type Crop={left:number;top:number;width:number;height:number};
export interface SourceRepairInspection {
 contract:'cader-source-repair-inspection/1';crop:Crop;before_sha256:string;after_sha256?:string;
 target_crop?:Crop;
 review:Review;usable_for_replanning:boolean;quality_accepted:false;
 requested_scope?:ReturnType<typeof sourceWindowReviewScope>['binding'];
 reassessment?:{epoch_sha256:string;question_sha256:string;basis_image_sha256:string;request_status:'requested'|'completed'|'failed'|'deferred_budget';failure_code?:string};
}

/** Images for Main planning use the SAME observed window as the review.
 * Never ask Main to guess raw PNG offsets or apply a source crop to CAD pixels. */
export function sourceRepairPlanningViews(review:Review,crop:Crop){
 const e=review.evidence as any,source=e?.review_scope?.view?.sourceView?.crop,frame=e?.plot_frame;
 const valid=(c:any)=>c&&[c.left,c.top,c.width,c.height].every(Number.isSafeInteger)&&c.left>=0&&c.top>=0&&c.width>0&&c.height>0;
 if(!review.review_valid||!valid(crop)||!Number.isSafeInteger(e?.width)||!Number.isSafeInteger(e?.height)||e.width<=0||e.height<=0||!Array.isArray(frame?.world_window)||frame.world_window.length!==4||!frame.world_window.every(Number.isFinite)||!valid(source)||source.left>crop.left||source.top>crop.top||source.left+source.width<crop.left+crop.width||source.top+source.height<crop.top+crop.height||typeof e?.capture_receipt?.file_path!=='string'||!e.capture_receipt.file_path||!valid(frame?.crop)||frame.crop.left+frame.crop.width>e.width||frame.crop.top+frame.crop.height>e.height||sourceDigest(frame.world_window)!==sourceDigest(e.review_scope.view.world_window))throw Error('SOURCE_REPAIR_PLANNING_IMAGES_UNBOUND');
 return {imageView:{crop:structuredClone(source),display_scale:Math.min(8,Math.max(1,Math.ceil(768/Math.max(source.width,source.height))))},comparisonImage:e.capture_receipt.file_path as string,comparisonImageView:{crop:structuredClone(frame.crop)}};
}

/** One controlled entry: reuse eligible actual pixels or capture a fresh local
 * source/CAD pair. A valid failed verdict is useful repair evidence, never task
 * acceptance. The final original-window definitions are not changed. */
export async function inspectSourceRepair(options:{
 index:ReferenceIndex;work:SourceWorklist;tile:number;crop:Crop;document:string;sourcePath:string;task:string;signal?:AbortSignal;
 runtime:Pick<Runtime,'setVerificationScope'|'reviewCadView'|'isCadReviewCurrent'>;
 reports:Review[];history:SourceRepairInspection[];
 observe:()=>Promise<{entities:Record<string,any>[]}>;
 assertSource:()=>Promise<void>;guard:()=>()=>void;onReview:(review:Review,snapshot:string)=>void;
}){
 const {index,work,crop,tile,runtime,document}=options,view=index.tiles[tile]?.view;
 if(!view||![crop.left,crop.top,crop.width,crop.height].every(Number.isSafeInteger)||crop.width<=0||crop.height<=0||crop.left<view[0]||crop.top<view[1]||crop.left+crop.width>view[2]||crop.top+crop.height>view[3])throw Error('SOURCE_REPAIR_INSPECTION_SCOPE_INVALID');
 // Small clipped fragments need visible neighbours for interpretation. This
 // changes observation pixels only, never the candidate write box or final gate.
 const padding=Math.max(crop.width,crop.height)<128?Math.min(64,Math.max(32,crop.width,crop.height)):0;
 const left=Math.max(view[0],crop.left-padding),top=Math.max(view[1],crop.top-padding);
 const context={left,top,width:Math.min(view[2],crop.left+crop.width+padding)-left,height:Math.min(view[3],crop.top+crop.height+padding)-top};
 await options.assertSource();const before=await options.observe(),guard=options.guard(),beforeSha=sourceDigest(before.entities);
 if(!verifySourceCheckpoint(index,work,before.entities).ok)throw Error('SOURCE_REPAIR_INSPECTION_NATIVE_CHANGED');
 const covers=(r:Review)=>{const e=r.evidence as any,c=e?.review_scope?.view?.sourceView?.crop,required=Math.min(8,Math.max(1,Math.ceil(768/Math.max(crop.width,crop.height))));
  if(!c||c.left>context.left||c.top>context.top||c.left+c.width<context.left+context.width||c.top+c.height<context.top+context.height||Math.max(e.width??0,e.height??0)/Math.max(c.width,c.height)<required)return false;
  let target;try{target=typeof r.requirements==='string'?JSON.parse(r.requirements).observation_target_source_crop:undefined;}catch{return false;}
  if(target!==undefined&&(!target||![target.left,target.top,target.width,target.height].every(Number.isSafeInteger)||target.width<=0||target.height<=0||target.left<c.left||target.top<c.top||target.left+target.width>c.left+c.width||target.top+target.height>c.top+c.height||target.left>crop.left||target.top>crop.top||target.left+target.width<crop.left+crop.width||target.top+target.height<crop.top+crop.height))return false;
  return true;};
 const reports=[...options.history.filter(h=>h.usable_for_replanning).slice().reverse().map(h=>h.review),...options.reports];
 for(const review of currentSourceRepairReports(index,document,before.entities,reports)){
  // A render-only primitive check cannot replace source comparison for a
  // semantic graphic repair. Its original result remains in its own batch.
  let priorFacts:string|undefined,priorRequirements:{id:string;description:string}[]=[];try{const q=typeof(review as any).requirements==='string'?JSON.parse((review as any).requirements):(review as any).requirements;priorFacts=q?.source_user_facts?.sha256;priorRequirements=q?.requirements??[];}catch{}
  const priorCrop=(review.evidence as any)?.review_scope?.view?.sourceView?.crop;
  if((review.evidence as any)?.reference?.sha256!==index.source.sha256||!priorCrop||scopedSourceUserFacts(work,index.source.sha256,priorCrop)?.sha256!==priorFacts||!covers(review)||!await runtime.isCadReviewCurrent(review))continue;
  const priorUserFacts=scopedSourceUserFacts(work,index.source.sha256,priorCrop),expected=[...sourceFrameVisualRequirements(priorUserFacts),...sourceFidelityRequirements(priorUserFacts)];
  if(expected.some(r=>!priorRequirements.some(p=>p.id===r.id&&p.description===r.description)||!review.structured?.checklist?.some((c:{requirement_id:string})=>c.requirement_id===r.id)))continue;
  guard();await options.assertSource();return {review,reused:true,before_sha256:beforeSha};
 }
 const local={...index,tiles:index.tiles.map((t,i)=>i===tile?{...t,view:[context.left,context.top,context.left+context.width,context.top+context.height]as[number,number,number,number]}:t)};
 const baseScope=sourceWindowReviewScope(local,tile,before.entities,document,beforeSha,false);
 const observedView={...baseScope.view,sourceView:{...baseScope.view.sourceView,display_scale:Math.min(8,Math.max(1,Math.ceil(768/Math.max(context.width,context.height))))}};
 const {id:_baseId,...body}=baseScope.binding,binding={...body,view:observedView};
 const scoped={...baseScope,view:observedView,binding:{...binding,id:sourceDigest(binding)}};
 const userFacts=scopedSourceUserFacts(work,index.source.sha256,context);
 runtime.setVerificationScope('source-repair-inspection:'+sourceDigest({scope:scoped.binding.id,target:crop,source_user_facts_sha256:userFacts?.sha256??null}));
 const normalizedTarget=[[(crop.left-context.left)/context.width,(crop.top-context.top)/context.height],[(crop.left+crop.width-context.left)/context.width,(crop.top+crop.height-context.top)/context.height]];
 const review=await runtime.reviewCadView(JSON.stringify({review_scope:scoped.binding,observation_target_source_crop:crop,source_user_facts:userFacts,requirements:[{id:'indexed_repair_observation',description:'只观察候选修复范围内的原图/CAD可见差异，给出明确缺陷、位置、依据、修正建议和不确定性。图像带有父窗口内的周围上下文，用于辨认被裁断的图形；当前Image A中的候选范围0..1框为'+JSON.stringify(normalizedTarget)+'。周围内容不扩大修改权限或最终验收，不把裁断或放大插值本身当作图元缺陷，不推断不可见内容，不验收整个窗口或任务。'},...sourceFrameVisualRequirements(userFacts),...sourceFidelityRequirements(userFacts)],original_request:options.task,entity_snapshot:[],native_snapshot_summary:scoped.binding.native_window_catalog,verification_scope:'independent-source-window-pair',purpose:'bounded-repair-observation-only',note:'The source/CAD pair shares the declared context window. Candidate edits remain restricted to observation_target_source_crop and their existing tool guards. Context is not a new acceptance scope or higher-resolution source. No individual pixel/entity mapping is claimed; checked_entity_ids and defect entity_ids must be empty. Return real differences and uncertainty honestly.'}),options.signal,options.sourcePath,undefined,scoped.view);
 const entry:SourceRepairInspection={contract:'cader-source-repair-inspection/1',crop:structuredClone(context),target_crop:structuredClone(crop),before_sha256:beforeSha,requested_scope:scoped.binding,review,usable_for_replanning:false,quality_accepted:false};options.history.push(entry);
 options.onReview(review,beforeSha);
 if(!review.review_valid)throw Error('SOURCE_REPAIR_INSPECTION_INVALID');
 const after=await options.observe();entry.after_sha256=sourceDigest(after.entities);await options.assertSource();guard();
 if(entry.after_sha256!==beforeSha||!verifySourceCheckpoint(index,work,after.entities).ok)throw Error('SOURCE_REPAIR_INSPECTION_NATIVE_CHANGED');
 if(sourceDigest((review.evidence as any)?.review_scope)!==sourceDigest(scoped.binding)||currentSourceRepairReports(index,document,after.entities,[review]).length!==1||!await runtime.isCadReviewCurrent(review))throw Error('SOURCE_REPAIR_INSPECTION_EVIDENCE_INVALID');
 entry.usable_for_replanning=true;
 return {review,reused:false,before_sha256:beforeSha,after_sha256:entry.after_sha256};
}
