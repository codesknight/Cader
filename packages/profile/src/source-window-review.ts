import {SOURCE_GROUNDING_REVISION,sourceGroundingBounds,groundingClaim}from'@cader/dsh-adapter';
import {sourceFrameVisualRequirements} from './source-frame-target.js';
import type{SourceGroundingEvidence}from'@cader/dsh-adapter';
import type {ReferenceIndex,createLiveRuntime} from '@cader/dsh-adapter';
import {sourceWindowReviewScope,sourceDigest,sourceBatchReviewAccepted} from './source-worklist.js';
import {scopedNativeWindowContainsTargets} from './cad-review-scope.js';
import {assertRetainedSourceDetail,sourceDetailCheckId,sourceDetailNativeScope} from './source-detail-obligations.js';
import type {RetainedSourceDetailTarget} from './source-detail-obligations.js';
import {sourceDetailReviewGroups,sourceDetailGroupImageResolved,sourceDetailObservationCrop} from './source-detail-groups.js';
import type {SourceDetailReviewGroup} from './source-detail-groups.js';
import {scopedSourceUserFacts,sourceFidelityRequirements} from './source-user-facts.js';
import type {SourceUserFacts} from './source-user-facts.js';

type Runtime=Awaited<ReturnType<typeof createLiveRuntime>>;
type Review=Awaited<ReturnType<Runtime['reviewCadView']>>;
type WindowScope=ReturnType<typeof sourceWindowReviewScope>;
type PairPart={scope:WindowScope['binding'];review:Review;initial_review?:Review;initial_context_review?:Review;context_reconciliation?:{version:1;neighbors:{part:number;scope_id:string;review_sha256:string}[]};source_groundings?:{defect_index:number;evidence:SourceGroundingEvidence}[];local_reviews?:{defect_index:number;scope:WindowScope['binding'];review:Review}[];pending_local_scopes?:{defect_index:number;scope:WindowScope['binding']}[]};
function detailRequirements(targets:readonly RetainedSourceDetailTarget[],crop:{left:number;top:number;width:number;height:number},facts?:ReturnType<typeof scopedSourceUserFacts>){
 return targets.flatMap(target=>{
  const left=Math.max(target.crop.left,crop.left),top=Math.max(target.crop.top,crop.top),right=Math.min(target.crop.left+target.crop.width,crop.left+crop.width),bottom=Math.min(target.crop.top+target.crop.height,crop.top+crop.height);
  if(right<=left||bottom<=top)return [];
  const claims=target.claims.map(c=>({...c,defects:c.defects.map(raw=>{const d=raw as any;return{type:d?.type,evidence:d?.evidence,reference_target:d?.reference_target};})}));
  return[{id:sourceDetailCheckId(target),description:'独立复核指定高清细节。旧主张只是待证假设，不是标准答案；用本次真实A/B像素确认或否定。'+(facts?.acceptance_criteria?.mode==='engineering'?'pass表示当前必须条件均可核验且满足；用户允许的未指定轻微样式差异可记录建议，不能仅为符合旧主张而改图。漏线/错连/错字/压线/不可读及显式条件仍不得豁免；不明须uncertain。':'pass表示本片段实际差异不存在且可核验，不是已看过；不清楚应uncertain。')+'只核验目标框的当前可见交集，不为不可见部分作结论；其它片段另验。周围真实像素只用于辨认被裁断的字形/符号，不增加编辑权限或本次细节验收范围；不要把共同裁切或放大本身当作图元缺陷。历史目标框可能只含对象局部，并不证明旧猜测字面值。必须复核的原图目标框：'+JSON.stringify(target.crop)+'；本次Image A目标可见交集的0..1框：'+JSON.stringify([[(left-crop.left)/crop.width,(top-crop.top)/crop.height],[(right-crop.left)/crop.width,(bottom-crop.top)/crop.height]])+'。已移除旧猜测坐标与实体ID，勿把旧说法当作像素事实：'+JSON.stringify(claims)}];
 });
}
function windowRequirements(focus:readonly RetainedSourceDetailTarget[],crop:{left:number;top:number;width:number;height:number},facts:ReturnType<typeof scopedSourceUserFacts>){
 return [{id:'indexed_region_fidelity',description:(focus.length?'本次是保留细节核验：核对下列明确目标框的当前可见交集，周围上下文仅帮助辨认，不增加本次目标。原完整窗口的全部内容由各完整图对另行独立核验。':'核对当前原图A与CAD图B全部可见内容：')+'符号含义、文字/数值/小数点、必要线宽、相对布局和窗口内连接一致，无遗漏或新增。允许未指定的字体、抗锯齿和源像素矢量近似差异，不能以近似为由豁免文字错误、缺线、错误连接或不可读内容。同窗边界的共同截断是预期取景，跨窗完整性及全图连接另验。每项缺陷提供本次Image A局部0..1的source_bounds。'},...detailRequirements(focus,crop,facts),...sourceFrameVisualRequirements(facts),...sourceFidelityRequirements(facts)];
}
export interface SourceWindowPairBundle {
 contract:'cader-source-window-pairs/1';grounding_revision?:typeof SOURCE_GROUNDING_REVISION;parent_scope:WindowScope['binding'];
 parts:PairPart[];
 scheduler_handoff?:{reason:'GROUNDED_LOCAL_DEFECT';window_scope_id:string;local_scope_id:string;part_index:number;defect_index:number;detail_group_key?:string;quality_accepted:false};
 required_details?:{target:RetainedSourceDetailTarget;bundle?:SourceWindowPairBundle;group_key?:string}[];
 detail_groups?:{group:SourceDetailReviewGroup;bundle?:SourceWindowPairBundle}[];
 focus_target_keys?:string[];
 source_user_facts_sha256?:string;
 provenance:'Harness conjunction of independent real model reports; no synthesized model verdict or screenshot';
}

/** Boxes belong to the supplied SOURCE crop, never to CAD printer pixels.
 * Fresh local plots use the existing declared source-to-WCS transform. */
export function sourceDefectScope(index:ReferenceIndex,tile:number,entities:Record<string,any>[],document:string,snapshot:string,parent:WindowScope['binding'],box:unknown,defect:number){
 if(!Array.isArray(box)||box.length!==2||box.some(p=>!Array.isArray(p)||p.length!==2||p.some(v=>typeof v!=='number'||!Number.isFinite(v)||v<0||v>1))||box[0][0]>=box[1][0]||box[0][1]>=box[1][1])throw Error('SOURCE_DEFECT_BOUNDS_INVALID');
 const crop=parent.view.sourceView.crop;
 const left=Math.max(crop.left,Math.floor(crop.left+box[0][0]*crop.width)-4),top=Math.max(crop.top,Math.floor(crop.top+box[0][1]*crop.height)-4);
 const right=Math.min(crop.left+crop.width,Math.ceil(crop.left+box[1][0]*crop.width)+4),bottom=Math.min(crop.top+crop.height,Math.ceil(crop.top+box[1][1]*crop.height)+4);
 if(right-left<2||bottom-top<2)throw Error('SOURCE_DEFECT_CROP_TOO_SMALL');
 const tiles=index.tiles.map((t,j)=>j===tile?{...t,view:[left,top,right,bottom]as[number,number,number,number]}:t);
 const local=sourceWindowReviewScope({...index,tiles},tile,entities,document,snapshot,false);
 // Enlarge original pixels for display only. Crop edges and WCS stay fixed;
 // prepareImageView records the inverse scale and never invents source detail.
 const display_scale=Math.min(8,Math.max(1,Math.ceil(768/Math.max(right-left,bottom-top))));
 const view={...local.view,sourceView:{...local.view.sourceView,display_scale}};
 const {id:_id,...body}=local.binding;
 const binding={...body,view,region:parent.region+':defect:'+defect,source_window:{...body.source_window,parent_scope_id:parent.id,defect_index:defect,source_bounds:box}};
 return {...local,view,binding:{...binding,id:sourceDigest(binding)}};
}

/** Each model sees exactly ONE source/CAD pair. The caller owns the fresh
 * Native before/after bracket, including for retained-image reassessment. */
function focusedScope(scope:WindowScope,keys:readonly string[]):WindowScope{
 if(!keys.length)return scope;
 const crop=scope.view.sourceView.crop,view={...scope.view,sourceView:{...scope.view.sourceView,display_scale:Math.min(8,Math.max(1,Math.ceil(768/Math.max(crop.width,crop.height))))}},body={...scope.binding,view,retained_detail_keys:[...keys]};
 const {id:_id,...bound}=body;return {...scope,view,binding:{...bound,id:sourceDigest(bound)}};
}
export function sourceWindowPairScopes(index:ReferenceIndex,tile:number,entities:Record<string,any>[],document:string,snapshot:string,focusKeys:readonly string[]=[]){
 if(focusKeys.length>24||new Set(focusKeys).size!==focusKeys.length||focusKeys.some(k=>!/^[a-f0-9]{64}$/.test(k)))throw Error('SOURCE_DETAIL_FOCUS_KEYS_INVALID');
 const parent=focusedScope(sourceWindowReviewScope(index,tile,entities,document,snapshot),focusKeys);
 const crops=parent.view.details?.map(d=>d.sourceView.crop)??[parent.view.sourceView.crop];
 const parts=crops.map((crop,i)=>{
  const tiles=index.tiles.map((t,j)=>j===tile?{...t,view:[crop.left,crop.top,crop.left+crop.width,crop.top+crop.height] as [number,number,number,number]}:t);
  const part=focusedScope(sourceWindowReviewScope({...index,tiles},tile,entities,document,snapshot,false),focusKeys);
  const {id:_id,...body}=part.binding;
  const binding={...body,region:body.region+':pair:'+i,source_window:{...body.source_window,parent_scope_id:parent.binding.id,part_index:i,part_count:crops.length}};
  return {...part,binding:{...binding,id:sourceDigest(binding)}};
 });
 return {parent,parts};
}

function acceptedPairReview(review:Review,scope:WindowScope['binding'],index:ReferenceIndex,document:string,before:string,after:string,sourceUserFacts?:SourceUserFacts){
 const evidence=review.evidence as any;
 const facts=scopedSourceUserFacts(sourceUserFacts,index.source.sha256,scope.view.sourceView.crop);
 return sourceDigest(evidence?.review_scope)===sourceDigest(scope)&&scopedNativeWindowContainsTargets(evidence)&&/^[a-f0-9]{64}$/.test(evidence?.sha256??'')&&Math.max(evidence?.width??0,evidence?.height??0)>=2048&&evidence?.capture_receipt?.stage==='complete'&&evidence?.capture_receipt?.mutation_uncertain===false&&evidence?.capture_receipt?.restoration_verified===true&&evidence?.capture_receipt?.cleanup_verified===true&&sourceBatchReviewAccepted(review,index.source.sha256,document,before,after,'indexed_region_fidelity')&&[...sourceFrameVisualRequirements(facts),...sourceFidelityRequirements(facts)].every(r=>review.structured?.checklist.some(c=>c.requirement_id===r.id&&c.status==='pass'));
}
/** Only original, already passing adjacent pairs may supply context. Never
 * chain reconsiderations or use a stale/failed/foreign report as a vote. */
function contextNeighbors(parts:PairPart[],i:number,index:ReferenceIndex,document:string,before:string,after:string,facts?:SourceUserFacts){
 const crop=parts[i]!.scope.view.sourceView.crop;
 return [i-1,i+1].filter(j=>{
  const p=parts[j];if(!p||p.initial_review||p.initial_context_review||p.local_reviews?.length||p.pending_local_scopes?.length)return false;
  const other=p.scope.view.sourceView.crop;
  return Math.max(crop.left,other.left)<=Math.min(crop.left+crop.width,other.left+other.width)&&Math.max(crop.top,other.top)<=Math.min(crop.top+crop.height,other.top+other.height)&&acceptedPairReview(p.review,p.scope,index,document,before,after,facts);
 }).map(j=>({part:j,scope_id:parts[j]!.scope.id,review_sha256:sourceDigest(parts[j]!.review)}));
}

export async function reviewSourceWindowPairs(options:{runtime:Pick<Runtime,'setVerificationScope'|'reviewCadView'>&Partial<Pick<Runtime,'reassessCadView'|'locateSourceDefect'|'invalidateSourceGrounding'>>;index:ReferenceIndex;tile:number;entities:Record<string,any>[];document:string;snapshot:string;sourcePath:string;task:string;signal?:AbortSignal;yieldOnGroundedFailure?:boolean;requiredDetails?:readonly RetainedSourceDetailTarget[];focusTarget?:RetainedSourceDetailTarget;focusTargets?:readonly RetainedSourceDetailTarget[];sourceUserFacts?:SourceUserFacts;onReview?:(review:Review,part:number,bundle:SourceWindowPairBundle,retainedKey?:string)=>Promise<void>|void}):Promise<SourceWindowPairBundle>{
 const focus=options.focusTargets??(options.focusTarget?[options.focusTarget]:[]),keys=focus.map(t=>t.key).sort();
 const {parent,parts}=sourceWindowPairScopes(options.index,options.tile,options.entities,options.document,options.snapshot,keys);
 const result:SourceWindowPairBundle={contract:'cader-source-window-pairs/1',...options.runtime.locateSourceDefect?{grounding_revision:SOURCE_GROUNDING_REVISION}:{},parent_scope:parent.binding,parts:[],provenance:'Harness conjunction of independent real model reports; no synthesized model verdict or screenshot'};
 if(keys.length)result.focus_target_keys=keys;
 const userFacts=scopedSourceUserFacts(options.sourceUserFacts,options.index.source.sha256,parent.view.sourceView.crop);if(userFacts)result.source_user_facts_sha256=userFacts.sha256;
 if(options.requiredDetails?.length){if(focus.length)throw Error('SOURCE_RETAINED_DETAIL_NESTING');for(const target of options.requiredDetails)assertRetainedSourceDetail(target,options.index.source.sha256,options.index.tiles[options.tile]!.view);result.required_details=options.requiredDetails.map(target=>({target:structuredClone(target)}));}
 for(let i=0;i<parts.length;i++){
  // A corrected Native epoch needs fresh evidence. Reusing a region/index key
  // spends its old retry allowance even when the actual drawing has changed.
  // The stable evidence binding preserves same-epoch limits across resumes.
  const part=parts[i]!,partFacts=scopedSourceUserFacts(options.sourceUserFacts,options.index.source.sha256,part.view.sourceView.crop);
  options.runtime.setVerificationScope('source-region-full:'+(partFacts?sourceDigest({scope:part.binding.id,source_user_facts_sha256:partFacts.sha256}):part.binding.id));
  const requirements=windowRequirements(focus,part.view.sourceView.crop,partFacts);
  const question={review_scope:part.binding,source_user_facts:partFacts,requirements,original_request:options.task,entity_snapshot:[],native_snapshot_summary:part.binding.native_window_catalog,verification_scope:'independent-source-window-pair',note:'Only this single A/B pair is supplied. Inspect every visible source detail, including content without matching Native geometry. checked_entity_ids and defect entity_ids must be empty. No individual pixel/entity mapping is claimed; every other part must independently pass before the whole window can pass.'};
  const review=await options.runtime.reviewCadView(JSON.stringify(question),options.signal,options.sourcePath,undefined,part.view);
  const entry:PairPart={scope:part.binding,review};result.parts.push(entry);await options.onReview?.(review,i,result);
  const defects=review.structured?.defects??[];
  if(review.review_valid&&review.structured?.verdict!=='pass'&&defects.length&&defects.every(d=>d.source_bounds)&&options.runtime.reassessCadView){
   entry.initial_review=review;entry.local_reviews=[];
   for(let d=0;d<defects.length;d++){
    options.signal?.throwIfAborted();let box=defects[d]!.source_bounds;
    if(options.runtime.locateSourceDefect){options.runtime.setVerificationScope('source-grounding:'+sourceDigest({source:options.index.source.sha256,crop:part.binding.view.sourceView.crop,claim:groundingClaim(defects[d]!)}));const evidence=await options.runtime.locateSourceDefect(options.sourcePath,options.index.source.sha256,part.binding.view.sourceView.crop,defects[d]!,options.signal);(entry.source_groundings??=[]).push({defect_index:d,evidence});const grounded=sourceGroundingBounds(evidence,options.index.source.sha256,part.binding.view.sourceView.crop,defects[d]!);await options.onReview?.(review,i,result);if(!grounded)continue;box=grounded;}
    const local=sourceDefectScope(options.index,options.tile,options.entities,options.document,options.snapshot,part.binding,box,d);
    (entry.pending_local_scopes??=[]).push({defect_index:d,scope:local.binding});
    await options.onReview?.(entry.review,i,result);
    const localFacts=scopedSourceUserFacts(options.sourceUserFacts,options.index.source.sha256,local.view.sourceView.crop);
    options.runtime.setVerificationScope('source-defect:'+(localFacts?sourceDigest({scope:local.binding.id,source_user_facts_sha256:localFacts.sha256}):local.binding.id));
    const scopedRequirements=windowRequirements(focus,local.view.sourceView.crop,localFacts);
    const localRequirements=entry.source_groundings?[...scopedRequirements,{id:'localized_source_target',description:'只核对原图A中是否确实包含被指称的参考对象/位置：'+JSON.stringify(groundingClaim(defects[d]!))+'。这里不是判断CAD好坏。若该源裁片实际是另一对象，或不能确认指定参考位置，标fail/uncertain，不把无关对象当成原缺陷。'}]:scopedRequirements;
    const checked=await options.runtime.reviewCadView(JSON.stringify({review_scope:local.binding,source_user_facts:scopedSourceUserFacts(options.sourceUserFacts,options.index.source.sha256,local.view.sourceView.crop),requirements:localRequirements,original_request:options.task,entity_snapshot:[],native_snapshot_summary:local.binding.native_window_catalog,verification_scope:'source-defect-closeup',disputed_claim:{type:defects[d]!.type,evidence:defects[d]!.evidence,authoritative:false},note:'Inspect this exact local source/CAD pair independently. The prior claim is unverified. Compare actual source strokes and meaning, not an idealized symbol or font. Keep real differences fail and unresolved evidence uncertain; no CAD edits are authorized by this observation.'}),options.signal,options.sourcePath,undefined,local.view);
    entry.pending_local_scopes=entry.pending_local_scopes.filter(p=>p.defect_index!==d);
    if(entry.source_groundings&&!checked.structured?.checklist.some(c=>c.requirement_id==='localized_source_target'&&c.status==='pass')){const g=entry.source_groundings.find(g=>g.defect_index===d);if(g)options.runtime.invalidateSourceGrounding?.(g.evidence);}
    entry.local_reviews.push({defect_index:d,scope:local.binding,review:checked});
    // A complete, independently grounded failing closeup is enough repair
    // input. Do not spend the rest of a failed window before Scheduler can act.
    // This never grants acceptance: every unobserved part/detail stays pending.
    const e=checked.evidence as any;
    const actionable=options.yieldOnGroundedFailure&&result.grounding_revision===SOURCE_GROUNDING_REVISION&&checked.review_valid===true&&checked.structured?.verdict==='fail'&&checked.structured.defects.length>0&&checked.structured.checklist.some(c=>c.requirement_id!=='localized_source_target'&&c.status==='fail')&&
      e?.reference?.sha256===options.index.source.sha256&&e.document===options.document&&sourceDigest(e.review_scope)===sourceDigest(local.binding)&&local.binding.snapshot_hash===options.snapshot&&scopedNativeWindowContainsTargets(e)&&/^[a-f0-9]{64}$/.test(e.sha256??'')&&Math.max(e.width??0,e.height??0)>=2048&&e.capture_receipt?.stage==='complete'&&e.capture_receipt.mutation_uncertain===false&&e.capture_receipt.restoration_verified===true&&e.capture_receipt.cleanup_verified===true&&
      groundedSourceRepairReports(entry,options.index.source.sha256).some((r:{scope:WindowScope['binding']})=>r.scope.id===local.binding.id);
    if(actionable)result.scheduler_handoff={reason:'GROUNDED_LOCAL_DEFECT',window_scope_id:parent.binding.id,local_scope_id:local.binding.id,part_index:i,defect_index:d,quality_accepted:false};
    await options.onReview?.(checked,i,result);
    if(result.scheduler_handoff)return result;
   }
   options.runtime.setVerificationScope('source-reconciliation:'+part.binding.id);
   entry.review=await options.runtime.reassessCadView(JSON.stringify({...question,source_localization:entry.source_groundings?.map(g=>({defect_index:g.defect_index,status:g.evidence.bounds?'source-grid-bound':'unresolved',bounds:g.evidence.bounds,claim_sha256:g.evidence.claim_sha256,not_CAD_approval:true})),local_evidence:entry.local_reviews.map(l=>({defect_index:l.defect_index,scope_id:l.scope.id,image_ref:l.review.image_ref,source_crop:l.scope.view.sourceView.crop,valid:l.review.review_valid,report:l.review.structured})),reconciliation_rule:'Reinspect the full original A/B pair, considering these actual separately captured closeups. They do not prove unreviewed content or override a real defect. Keep unresolved required conditions fail/uncertain. The program independently requires every local report and this whole pair to pass; do not force pass.'}),review.image_ref,options.signal,options.sourcePath,undefined,part.view);
   await options.onReview?.(entry.review,i,result);
  }
 }
 // Uncertainty without a localized defect is not an edit target. Reuse an
 // actually reviewed adjacent pair to clarify common crop boundaries, then
 // independently reconsider the SAME original capture once. No new screenshot,
 // synthesized pass or weaker original requirement is introduced.
 if(options.runtime.reassessCadView)for(let i=0;i<result.parts.length;i++){
  const entry=result.parts[i]!,first=entry.review;
  if(!first.review_valid||first.structured?.verdict!=='uncertain'||first.structured.defects.length||entry.initial_review)continue;
  const neighbors=contextNeighbors(result.parts,i,options.index,options.document,options.snapshot,options.snapshot,options.sourceUserFacts);if(!neighbors.length)continue;
  entry.initial_context_review=first;entry.context_reconciliation={version:1,neighbors};await options.onReview?.(first,i,result);
  const part=parts[i]!,partFacts=scopedSourceUserFacts(options.sourceUserFacts,options.index.source.sha256,part.view.sourceView.crop);
  options.runtime.setVerificationScope('source-context-reconciliation:'+sourceDigest({scope:part.binding.id,source_user_facts_sha256:partFacts?.sha256}));
  entry.review=await options.runtime.reassessCadView(JSON.stringify({review_scope:part.binding,source_user_facts:partFacts,original_request:options.task,requirements:windowRequirements(focus,part.view.sourceView.crop,partFacts),entity_snapshot:[],native_snapshot_summary:part.binding.native_window_catalog,verification_scope:'independent-source-window-context-reconciliation',previous_uncertainties:first.structured.uncertainties,adjacent_evidence:neighbors.map(n=>{const p=result.parts[n.part]!;return{...n,source_crop:p.scope.view.sourceView.crop,image_ref:p.review.image_ref,image_sha256:(p.review.evidence as any).sha256,report:p.review.structured,authority:'Independent current adjacent A/B report; context only, not approval of this original pair'};}),note:'Reinspect the SAME original A/B capture. Adjacent current paired reports can explain a boundary-cut remainder; they cannot replace visible evidence or approve this pair. Do not inherit their verdict or invent pixels. Keep any unresolved required content uncertain. Every original pair and retained detail must independently pass.'}),first.image_ref,options.signal,options.sourcePath,undefined,part.view);
  await options.onReview?.(entry.review,i,result);
 }
 // Current overview passes cannot erase unresolved, finer evidence. Reuse the
 // same real capture/grounding/reconciliation path for fresh focused pairs.
 if(result.required_details?.length&&result.parts.every(p=>p.review.review_valid&&p.review.structured?.verdict==='pass'&&(p.local_reviews??[]).every(l=>l.review.review_valid&&l.review.structured?.verdict==='pass'))){
  for(const [n,group] of sourceDetailReviewGroups(result.required_details.map(d=>d.target),options.index.tiles[options.tile]!.view).entries()){
   const details=group.target_keys.map(k=>result.required_details!.find(d=>d.target.key===k)!);
   const local=sourceDetailNativeScope(options.index,options.tile,group.crop,options.entities,options.document,options.snapshot);
   const shared=details.length>1?{group}:undefined;if(shared){(result.detail_groups??=[]).push(shared);for(const d of details)d.group_key=group.key;}
   const store=(bundle:SourceWindowPairBundle)=>{if(shared)(shared as NonNullable<SourceWindowPairBundle['detail_groups']>[number]).bundle=bundle;else details[0]!.bundle=bundle;};
   const focused=await reviewSourceWindowPairs({...options,index:local.index,requiredDetails:undefined,focusTarget:undefined,focusTargets:details.map(d=>d.target),onReview:async(review,_part,bundle)=>{store(bundle);await options.onReview?.(review,parts.length+n,result,group.key);}});store(focused);
   if(focused.scheduler_handoff){result.scheduler_handoff={...focused.scheduler_handoff,window_scope_id:parent.binding.id,detail_group_key:group.key};return result;}
  }
 }
 return result;
}

export function sourceWindowPairsAccepted(bundle:SourceWindowPairBundle,index:ReferenceIndex,tile:number,entities:Record<string,any>[],document:string,before:string,after:string,requiredDetails:readonly RetainedSourceDetailTarget[]=[],sourceUserFacts?:SourceUserFacts){
 if(bundle?.contract!=='cader-source-window-pairs/1'||bundle.scheduler_handoff||before!==after)return false;
 try{const facts=scopedSourceUserFacts(sourceUserFacts,index.source.sha256,sourceWindowReviewScope(index,tile,entities,document,before).view.sourceView.crop);if(bundle.source_user_facts_sha256!==facts?.sha256)return false;}catch{return false;}
 let expected:ReturnType<typeof sourceWindowPairScopes>;try{expected=sourceWindowPairScopes(index,tile,entities,document,before,bundle.focus_target_keys??[]);}catch{return false;}
 if(sourceDigest(bundle.parent_scope)!==sourceDigest(expected.parent.binding)||bundle.parts.length!==expected.parts.length)return false;
 const accepted=(review:Review,scope:WindowScope['binding'])=>acceptedPairReview(review,scope,index,document,before,after,sourceUserFacts);
 if(requiredDetails.some(target=>!bundle.required_details?.some(d=>sourceDigest(d.target)===sourceDigest(target))))return false;
 if(bundle.required_details){
  if(new Set(bundle.required_details.map(d=>d.target?.key)).size!==bundle.required_details.length)return false;
  if(bundle.required_details.some(detail=>!sourceRetainedDetailAccepted(detail,index,tile,entities,document,before,after,bundle,sourceUserFacts)))return false;
 }
 if(bundle.detail_groups&&(new Set(bundle.detail_groups.map(g=>g.group.key)).size!==bundle.detail_groups.length||bundle.detail_groups.some(g=>!bundle.required_details?.some(d=>d.group_key===g.group.key))))return false;
 return bundle.parts.every((part,i)=>{
  if(sourceDigest(part.scope)!==sourceDigest(expected.parts[i]!.binding)||part.pending_local_scopes?.length||!accepted(part.review,part.scope))return false;
  if(part.initial_context_review){
   const initial=part.initial_context_review,neighbors=contextNeighbors(bundle.parts,i,index,document,before,after,sourceUserFacts);
   if(part.initial_review||!initial.review_valid||initial.structured?.verdict!=='uncertain'||initial.structured.defects.length||initial.image_ref!==part.review.image_ref||(initial.evidence as any).sha256!==(part.review.evidence as any).sha256||sourceDigest((initial.evidence as any).review_scope)!==sourceDigest(part.scope)||!neighbors.length||sourceDigest(part.context_reconciliation)!==sourceDigest({version:1,neighbors}))return false;
  }else if(part.context_reconciliation)return false;
  if(!part.initial_review)return !part.local_reviews?.length;
  const initial=part.initial_review,defects=initial.structured?.defects;
  if(!initial.review_valid||initial.structured?.verdict==='pass'||!defects?.length||part.local_reviews?.length!==defects.length||initial.image_ref!==part.review.image_ref||(initial.evidence as any).sha256!==(part.review.evidence as any).sha256||sourceDigest((initial.evidence as any).review_scope)!==sourceDigest(part.scope))return false;
  return part.local_reviews.every((local,d)=>{
   try{let box=defects[d]!.source_bounds;if(bundle.grounding_revision===SOURCE_GROUNDING_REVISION){if(part.source_groundings?.length!==defects.length)return false;const g=part.source_groundings[d];if(!g||g.defect_index!==d)return false;const grounded=sourceGroundingBounds(g.evidence,index.source.sha256,part.scope.view.sourceView.crop,defects[d]!);if(!grounded||!local.review.structured?.checklist.some(c=>c.requirement_id==='localized_source_target'&&c.status==='pass'))return false;box=grounded;}const wanted=sourceDefectScope(index,tile,entities,document,before,part.scope,box,d);return local.defect_index===d&&sourceDigest(local.scope)===sourceDigest(wanted.binding)&&accepted(local.review,local.scope);}catch{return false;}
  });
 });
}

export function sourceRetainedDetailAccepted(detail:NonNullable<SourceWindowPairBundle['required_details']>[number],index:ReferenceIndex,tile:number,entities:Record<string,any>[],document:string,before:string,after:string,parent?:SourceWindowPairBundle,sourceUserFacts?:SourceUserFacts){
 try{
  assertRetainedSourceDetail(detail.target,index.source.sha256,index.tiles[tile]!.view);
  let observed=detail.bundle,crop=sourceDetailObservationCrop(detail.target.crop,index.tiles[tile]!.view),targets=[detail.target];
  if(detail.group_key){
   if(detail.bundle||!parent?.required_details)return false;
   const actual=parent.detail_groups?.find(g=>g.group.key===detail.group_key),planned=sourceDetailReviewGroups(parent.required_details.map(d=>d.target),index.tiles[tile]!.view).find(g=>g.key===detail.group_key);
   if(!actual||!planned||sourceDigest(actual.group)!==sourceDigest(planned)||!planned.target_keys.includes(detail.target.key))return false;
   targets=planned.target_keys.map(k=>parent.required_details!.find(d=>d.target.key===k)!.target);crop=planned.crop;observed=actual.bundle;
   if(sourceDigest(observed?.focus_target_keys)!==sourceDigest(planned.target_keys)||observed?.parts.some(p=>!sourceDetailGroupImageResolved(p.review.evidence,p.scope.view.sourceView.crop)))return false;
  }
  if(!observed||observed.required_details?.length||observed.detail_groups?.length)return false;
  if(sourceDigest(observed.focus_target_keys)!==sourceDigest(targets.map(t=>t.key).sort()))return false;
  const local=sourceDetailNativeScope(index,tile,crop,entities,document,before);
  return sourceWindowPairsAccepted(observed,local.index,tile,entities,document,before,after,[],sourceUserFacts)&&observed.parts.every(p=>targets.every(t=>p.review.structured?.checklist.some(c=>c.requirement_id===sourceDetailCheckId(t)&&c.status==='pass')));
 }catch{return false;}
}

/** Required closeups are repair INPUT, never substitutes for original windows. */
export function sourceWindowRepairParts(bundle:any){
 const parts=Array.isArray(bundle?.parts)?[...bundle.parts]:[];
 for(const detail of bundle?.required_details??[]){
  const local=detail?.bundle,source=bundle?.parent_scope?.source_sha256,view=bundle?.parent_scope?.view?.sourceView?.crop;
  try{const owner=[view.left,view.top,view.left+view.width,view.top+view.height];assertRetainedSourceDetail(detail.target,source,owner);if(local?.contract==='cader-source-window-pairs/1'&&!local.required_details?.length&&local.parent_scope?.source_sha256===source&&sourceDigest(local.parent_scope.view?.sourceView?.crop)===sourceDigest(sourceDetailObservationCrop(detail.target.crop,owner)))parts.push(...local.parts);}catch{}
 }
 for(const shared of bundle?.detail_groups??[]){
  const view=bundle?.parent_scope?.view?.sourceView?.crop;
  const planned=view&&sourceDetailReviewGroups((bundle.required_details??[]).map((d:any)=>d.target),[view.left,view.top,view.left+view.width,view.top+view.height]).find(g=>g.key===shared?.group?.key);
  if(planned&&sourceDigest(planned)===sourceDigest(shared.group)&&shared.bundle?.contract==='cader-source-window-pairs/1'&&!shared.bundle.required_details?.length&&!shared.bundle.detail_groups?.length)parts.push(...shared.bundle.parts);
 }
 return parts;
}

/** A parent model box is an untrusted search hint. Only independently source-
 * grounded closeups may nominate CAD repair targets in the new format. */
export function groundedSourceRepairReports(part:any,source:string){
 const defects=part.initial_review?.structured?.defects??[];
 return(part.local_reviews??[]).filter((local:any)=>{try{const d=local.defect_index,g=part.source_groundings?.find((g:any)=>g.defect_index===d);if(!Number.isSafeInteger(d)||!defects[d]||!g)return false;const bounds=sourceGroundingBounds(g.evidence,source,part.scope.view.sourceView.crop,defects[d]);return bounds&&local.review?.structured?.checklist?.some((c:any)=>c.requirement_id==='localized_source_target'&&c.status==='pass')&&local.scope?.source_window?.parent_scope_id===part.scope.id&&local.scope.source_window.defect_index===d&&sourceDigest(local.scope.source_window.source_bounds)===sourceDigest(bounds);}catch{return false;}}).map((local:any)=>({scope:local.scope,review:local.review}));
}
