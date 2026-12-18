import {sourcePathRevisionCount} from './source-path-history.js';
import{SOURCE_GROUNDING_REVISION}from'@cader/dsh-adapter';
import{groundedSourceRepairReports,sourceWindowRepairParts}from'./source-window-review.js';
import type { ReferenceIndex, SourceItem } from '@cader/dsh-adapter';
import type { CadOperationRecord } from './execution.js';
import type { SourceState, SourceWorklist } from './source-worklist.js';
import { assertSourceWorklist, cadRequestDigest, sourceDigest, sourceItemOperation, verifySourceItem,verifySourceCheckpoint,sourceItemOwner } from './source-worklist.js';

type Path = Extract<SourceItem, {kind:'path'}>;
export interface SourceRepairGroupScope {key:string;crop:{left:number;top:number;width:number;height:number};defect:unknown;source_ids:string[]}
type RepairCrop=SourceRepairGroupScope['crop'];
function pathIntersectsRepairCrop(path:Pick<Path,'points'|'closed'>,crop:RepairCrop){
 const xy=path.closed?[...path.points,path.points[0]!]:path.points;
 return xy.slice(1).some((q,j)=>{
  const p=xy[j]!;let lo=0,hi=1;const delta=[q[0]-p[0],q[1]-p[1]],min=[crop.left,crop.top],max=[crop.left+crop.width,crop.top+crop.height];
  for(let axis=0;axis<2;axis++){const d=delta[axis]!,a=p[axis]!;if(d===0){if(a<min[axis]!||a>max[axis]!)return false;continue;}const t=[(min[axis]!-a)/d,(max[axis]!-a)/d].sort((a,b)=>a-b);lo=Math.max(lo,t[0]!);hi=Math.min(hi,t[1]!);if(lo>hi)return false;}return true;
 });
}

/** The first16 paths are bounded planning hints, not a mutation allowlist.
 * Recompute complete OWNED acknowledged membership in the same host-grounded
 * defect crop for group queries AND dispatch. Source readers, complete child
 * membership, owner views, Native, permissions and visual gates remain separate.
 * The model cannot supply this scope or enlarge its crop/owner. */
export function sourceRepairQueryScope(index:ReferenceIndex,work:SourceWorklist,tile:number,repair:Pick<SourceRepairGroupScope,'crop'|'source_ids'>&{defect?:unknown}){
 assertSourceWorklist(index,work);const view=index.tiles[tile]?.view,c=repair.crop;
 if(!view||repair.source_ids.length>16||![c.left,c.top,c.width,c.height].every(Number.isFinite)||c.width<=0||c.height<=0||c.left<view[0]||c.top<view[1]||c.left+c.width>view[2]||c.top+c.height>view[3])throw Error('SOURCE_REPAIR_QUERY_SCOPE_INVALID');
 // Native TEXT-only inspection has no path anchor. Preserve its empty path
 // scope so the existing no-contained-path diagnostic still works; this can
 // never admit a path query or mutation through the unchanged group gates.
 if(!repair.source_ids.length||!repair.defect)return {tile,crop:{...c},source_ids:[...repair.source_ids]};
 const labels=repair.source_ids.map(id=>index.items.find(i=>i.id===id));
 if(labels.length===1&&labels[0]?.kind==='text'&&sourceItemOwner(index,labels[0])===tile&&['committed','verified'].includes(work.items[labels[0].id]?.status??'')&&work.items[labels[0].id]!.entity_ids.length===1&&work.source_label_revisions?.some(r=>r.complete&&!r.unknown&&r.target.id===labels[0]!.id)&&labels[0].bounds[0]>=c.left&&labels[0].bounds[1]>=c.top&&labels[0].bounds[2]<=c.left+c.width&&labels[0].bounds[3]<=c.top+c.height)return {tile,crop:{...c},source_ids:[labels[0].id]};
 const ids=index.items.filter((i):i is Path=>i.kind==='path'&&sourceItemOwner(index,i)===tile&&i.points.length<=256&&Boolean(work.items[i.id])&&['committed','verified'].includes(work.items[i.id]!.status))
  .filter(i=>pathIntersectsRepairCrop(work.items[i.id]!.pending_path_revision?.target??effectiveSourcePath(index,i,work.items[i.id]!),c)).map(i=>i.id);
 if(!ids.some(id=>repair.source_ids.includes(id)))throw Error('SOURCE_REPAIR_QUERY_ANCHOR_INVALID');
 return {tile,crop:{...c},source_ids:ids};
}
export interface SourcePathRevision {
  source_sha256: string;
  parent_index_sha256: string;
  target: Path;
  target_sha256: string;
  evidence_sha256: string;
  prior: { entity_id:number; item:Path; state:SourceState };
  created_entity_id?: number;
  operations: {operation_id:string;tool:string;request_arguments_sha256:string}[];
  complete: boolean;
  repair_round?:number;
  quality_accepted: false;
}
export type SourcePathCandidate = {points:[number,number][];closed:boolean;stroke_width:number};
export interface SourcePathRejection {
 key:string;contract:'source-path-rejection/1';observation_contract:'numeric-source-path-review/3'|'numeric-source-path-review/4';source_sha256:string;target_sha256:string;
 evidence_sha256:string;source_crop:unknown;source_feedback:unknown[];
}
/** CAD changes elsewhere cannot make an identical rejected source proposal new.
 * A different source or target has its own key; old refusals remain evidence. */
export function sourcePathRejectionKey(index:ReferenceIndex,target:Path,observation:'numeric-source-path-review/3'|'numeric-source-path-review/4'='numeric-source-path-review/4'){
 const operation=sourceItemOperation(index,target,{status:'accepted',entity_ids:[],operation_ids:[]});
 return sourceDigest({contract:'source-path-rejection/1',observation,source_sha256:index.source.sha256,id:target.id,operation});
}

/** A completed legacy review queue must not hide an available new measurement.
 * This changes review evidence only; Native IDs/ACKs, budgets and rounds stay.
 * Retain the upgraded identity after a new refusal so the queue cannot flip
 * back to the old version and repeatedly sample the same source proposal. */
export function sourcePathRepairEvidenceKey(index:ReferenceIndex,work:SourceWorklist,tile:number,report:unknown,previous?:string){
 const legacy=sourceDigest(report??null),upgraded=sourceDigest({contract:'numeric-source-path-review/4',report:report??null});
 if(work.active_batch||work.pending_source_label||Object.values(work.items).some(s=>s.pending_path_revision))return previous??legacy;
 if(previous===upgraded)return upgraded;
 const needs=index.items.some(item=>{
  const s=work.items[item.id];if(item.kind!=='path'||sourceItemOwner(index,item)!==tile||!s||!['committed','verified'].includes(s.status)||sourcePathRevisionCount(s)>=3)return false;
  return s.source_path_rejections?.some(r=>r.observation_contract==='numeric-source-path-review/3'&&r.source_sha256===index.source.sha256&&!s.source_path_rejections!.some(n=>n.observation_contract==='numeric-source-path-review/4'&&n.source_sha256===r.source_sha256&&n.target_sha256===r.target_sha256));
 });
 return needs?upgraded:legacy;
}

/** One reported repair group is one scheduling quantum. A known Native prefix
 * always runs first; otherwise another owner gets a turn before this owner
 * starts its next group. Copies preserve the plan's stable region identities. */
export function sourceRepairOwnerOrder<T extends {id:string}>(regions:readonly T[],cursor?:string,prefixOwner?:string){
 const list=[...regions],required=prefixOwner?list.find(r=>r.id===prefixOwner):undefined;
 if(prefixOwner&&!required)throw Error('SOURCE_REPAIR_PREFIX_OWNER_MISSING');
 if(required)return [required,...list.filter(r=>r!==required)];
 const last=cursor?list.findIndex(r=>r.id===cursor):-1;
 return last<0?list:[...list.slice(last+1),...list.slice(0,last+1)];
}

/** Reuse only an actual, still-bound report as repair INPUT, never acceptance.
 * The caller separately verifies the retained PNG bytes through Runtime. */
export function currentSourceRepairReports(index:ReferenceIndex,document:string,entities:Record<string,any>[],reports:any[]){
 const full=sourceDigest(entities);
 return reports.filter(r=>{
  const e=r?.evidence,s=e?.review_scope,c=e?.capture_receipt;
  if(!r?.review_valid||e?.document!==document||s?.source_sha256!==index.source.sha256||c?.stage!=='complete'||c.restoration_verified!==true||c.cleanup_verified!==true||c.mutation_uncertain!==false)return false;
  if(e.reference?.sha256!==index.source.sha256&&!(s.evidence_mode==='cad-render-only'&&s.source_verification?.source_sha256===index.source.sha256))return false;
  const gap=s.source_gap_batch;
  if(gap&&(gap.index_sha256!==sourceDigest(index)||!Array.isArray(gap.entity_ids)||!gap.entity_ids.length))return false;
  const ids=gap?gap.entity_ids:s.entity_ids??[];
  if(!Array.isArray(ids)||ids.some((id:unknown)=>!Number.isSafeInteger(id)||!entities.some(row=>row.object_id===id)))return false;
  return s.snapshot_hash===full||ids.length>0&&s.snapshot_hash===sourceDigest(entities.filter(row=>ids.includes(row.object_id)));
 });
}

/** Bound repair context to an actual reported source crop. A path's large
 * bounding box alone is not evidence that its segments intersect the defect. */
export function sourcePathRepairContext(index:ReferenceIndex,work:SourceWorklist,tile:number,bundle:any,cursor=0,preferredIds:readonly string[]=[],frozenGroups?:SourceRepairGroupScope[]){
  const view=index.tiles[tile]!.view;
  const nativeLabel=index.items.find(i=>i.kind==='text'&&preferredIds.includes(i.id)&&sourceItemOwner(index,i)===tile&&['committed','verified'].includes(work.items[i.id]?.status??'')&&work.items[i.id]!.entity_ids.length===1&&work.source_label_revisions?.some(r=>r.complete&&!r.unknown&&r.target.id===i.id));
  if(nativeLabel){const [x,y,a,b]=nativeLabel.bounds,crop={left:Math.max(view[0],x-8),top:Math.max(view[1],y-8),width:Math.min(view[2],a+8)-Math.max(view[0],x-8),height:Math.min(view[3],b+8)-Math.max(view[1],y-8)},ids=[nativeLabel.id],group={key:sourceDigest(ids),crop,defect:{type:'machine_native_label_visibility_pending',source_id:nativeLabel.id,current_native_literal_is_not_source_truth:true},source_ids:ids};
   return {...group,paths:[],native_labels:[nativeLabel],cursor:0,group_scopes:[group],group_count:1,alternatives:[],coordinate_system:'original image pixels, top-left origin, y down',scope:'One acknowledged machine-generated Native label; source inspection only, no literal, Native or quality approval'};
  }
  let crop={left:view[0],top:view[1],width:view[2]-view[0],height:view[3]-view[1]},defect:unknown=null;
  const crops:{crop:typeof crop;defect:unknown}[]=[];
  const pending=index.items.find(i=>work.items[i.id]?.pending_path_revision&&sourceItemOwner(index,i)===tile);
  if(pending){const [x,y,a,b]=pending.bounds;crop={left:Math.max(view[0],x-8),top:Math.max(view[1],y-8),width:Math.min(view[2],a+8)-Math.max(view[0],x-8),height:Math.min(view[3],b+8)-Math.max(view[1],y-8)};}
  for(const part of pending?[]:sourceWindowRepairParts(bundle)){
    const reports=bundle.grounding_revision===SOURCE_GROUNDING_REVISION?groundedSourceRepairReports(part,index.source.sha256):[...(part.local_reviews??[]).map((r:any)=>({scope:r.scope,review:r.review})),{scope:part.scope,review:part.review}];
    for(const hit of reports.filter((r:any)=>r.review?.review_valid&&r.review.structured?.verdict==='fail'))for(const d of hit.review.structured.defects??[]){
    const b=d?.source_bounds,c=hit.scope?.view?.sourceView?.crop;
    if(!Array.isArray(b)||b.length!==2)continue;
    if(!c||b.some((p:any)=>!Array.isArray(p)||p.length!==2||p.some((n:any)=>!Number.isFinite(n)||n<0||n>1))||b[0][0]>=b[1][0]||b[0][1]>=b[1][1])continue;
    const x=Math.max(view[0],Math.floor(c.left+b[0][0]*c.width)-8),y=Math.max(view[1],Math.floor(c.top+b[0][1]*c.height)-8),a=Math.min(view[2],Math.ceil(c.left+b[1][0]*c.width)+8),z=Math.min(view[3],Math.ceil(c.top+b[1][1]*c.height)+8);
    if(a>x&&z>y)crops.push({crop:{left:x,top:y,width:a-x,height:z-y},defect:d});
    }
  }
  const local=index.items.filter((i):i is Path=>i.kind==='path'&&sourceItemOwner(index,i)===tile&&i.points.length<=256&&Boolean(work.items[i.id])&&['committed','verified'].includes(work.items[i.id]!.status)).sort((a,b)=>Number(Boolean(work.items[b.id]!.pending_path_revision))-Number(Boolean(work.items[a.id]!.pending_path_revision))||Number(preferredIds.includes(b.id))-Number(preferredIds.includes(a.id)));
  const select=()=>local.filter(i=>{
    const path=work.items[i.id]!.pending_path_revision?.target??work.items[i.id]!.path_revision?.target??i;
    return pathIntersectsRepairCrop(path,crop);
  }).slice(0,16).map(item=>({item,current_revision:work.items[item.id]!.path_revision?.target,pending_path_revision:work.items[item.id]!.pending_path_revision?.target,entity_ids:work.items[item.id]!.entity_ids}));
  const groups:{key:string;crop:typeof crop;defect:unknown;paths:ReturnType<typeof select>;source_ids:string[]}[]=[],seen=new Set<string>();
  if(frozenGroups){
    if(!frozenGroups.length||frozenGroups.length>64||new Set(frozenGroups.map(g=>g.key)).size!==frozenGroups.length)throw Error('SOURCE_REPAIR_GROUP_CHECKPOINT_INVALID');
    for(const g of frozenGroups){const b=g.crop;if(!Array.isArray(g.source_ids)||g.source_ids.length>16||g.source_ids.some(id=>!/^\w{1,64}$/.test(id))||g.key!==sourceDigest(g.source_ids)||new Set(g.source_ids).size!==g.source_ids.length||![b.left,b.top,b.width,b.height].every(Number.isFinite)||b.left<view[0]||b.top<view[1]||b.width<=0||b.height<=0||b.left+b.width>view[2]||b.top+b.height>view[3])throw Error('SOURCE_REPAIR_GROUP_CHECKPOINT_INVALID');crop=b;groups.push({...g,paths:select().filter(p=>g.source_ids.includes(p.item.id))});}
  }
  for(const option of frozenGroups?[]:crops){
    crop=option.crop;defect=option.defect;const paths=select(),key=sourceDigest(paths.map(p=>p.item.id));
    if(paths.length&&!seen.has(key)){seen.add(key);groups.push({key,crop,defect,paths,source_ids:paths.map(p=>p.item.id)});}
    if(groups.length>=64)break;
  }
  if(!groups.length){const paths=!pending&&bundle?.grounding_revision===SOURCE_GROUNDING_REVISION?[]:select();groups.push({key:sourceDigest(paths.map(p=>p.item.id)),crop,defect,paths,source_ids:paths.map(p=>p.item.id)});}
  if(!Number.isSafeInteger(cursor)||cursor<0||cursor>=groups.length)throw Error('SOURCE_REPAIR_GROUP_CURSOR_INVALID');
  const chosen=groups[cursor]!;
  const alternatives=groups.map((g,i)=>({cursor:i,key:g.key,path_count:g.paths.length,score:Math.max(0,...g.paths.filter(p=>p.item.points.length>=8&&Math.max(p.item.bounds[2]-p.item.bounds[0],p.item.bounds[3]-p.item.bounds[1])<=503).map(p=>Math.min(p.item.bounds[2]-p.item.bounds[0],p.item.bounds[3]-p.item.bounds[1])))})).filter(g=>g.cursor!==cursor).sort((a,b)=>b.score-a.score||a.cursor-b.cursor);
  return {...chosen,cursor,group_scopes:groups.map(({key,crop,defect,source_ids})=>({key,crop,defect,source_ids})),group_count:groups.length,alternatives,coordinate_system:'original image pixels, top-left origin, y down',scope:'At most16 local hypotheses per group, at most64 distinct reported groups; ordering hints are not source approval or acceptance'};
}

/** Perception windows overlap; execution ownership does not. Route a failed
 * source report to the owners of intersecting acknowledged paths. The report
 * remains unaccepted and no owner anchor, entity or approval is changed. */
export function sourceRepairOwnerRoutes(index:ReferenceIndex,work:SourceWorklist,observed:{id:string;window_review?:unknown}[],owners:{id:string;source_path_repair_attempts?:number}[],maxAttempts:number){
 const seen=new Set<string>(),routes:{observed_region:string;owner_region:string;source_ids:string[]}[]=[];
 for(const source of observed){
  const bundle=source.window_review as any;
  if(bundle?.contract!=='cader-source-window-pairs/1'||!Array.isArray(bundle.parts)||!bundle.parts.length||bundle.parts.some((part:any)=>part.scope?.source_sha256!==index.source.sha256))continue;
  for(const owner of owners){
   const match=/^source_tile_(\d+)$/.exec(owner.id),tile=match?Number(match[1]):-1;
   if(seen.has(owner.id)||!index.tiles[tile]||(owner.source_path_repair_attempts??0)>=maxAttempts)continue;
   const context=sourcePathRepairContext(index,work,tile,source.window_review);
   if(!context.defect||!context.paths.length)continue;
   seen.add(owner.id);routes.push({observed_region:source.id,owner_region:owner.id,source_ids:context.paths.map(p=>p.item.id)});
  }
 }
 return routes;
}

/** A local hypothesis can change; the original index and its Native history
 * cannot. The producer supplies pixels, never CAD coordinates or approval. */
export function sourcePathCandidate(index:ReferenceIndex,item:SourceItem,candidate:SourcePathCandidate):Path {
  if(item.kind!=='path'||!candidate||!Array.isArray(candidate.points)||candidate.points.length<(candidate.closed?3:2)||candidate.points.length>256||typeof candidate.closed!=='boolean'||!Number.isFinite(candidate.stroke_width)||candidate.stroke_width<.25||candidate.stroke_width>20)throw Error('SOURCE_PATH_REFINEMENT_INVALID');
  // This entry repairs one owned local path. It is not a whole-block rewrite,
  // glyph recognition or authority to join unrelated components.
  const [x,y,a,b]=item.bounds,pad=4;
  if(candidate.points.some(p=>!Array.isArray(p)||p.length!==2||p.some((n,i)=>!Number.isFinite(n)||n<0||n>=(i?index.source.height:index.source.width))||p[0]<x-pad||p[0]>a+pad||p[1]<y-pad||p[1]>b+pad))throw Error('SOURCE_PATH_REFINEMENT_OUTSIDE_TARGET');
  const points=structuredClone(candidate.points),length=points.slice(1).reduce((n,p,i)=>n+Math.hypot(p[0]-points[i]![0],p[1]-points[i]![1]),0)+(candidate.closed?Math.hypot(points[0]![0]-points.at(-1)![0],points[0]![1]-points.at(-1)![1]):0);
  if(!length)throw Error('SOURCE_PATH_REFINEMENT_EMPTY');
  return {...item,points,closed:candidate.closed,stroke_width:candidate.stroke_width,pixel_length:length};
}

export function effectiveSourcePath(index:ReferenceIndex,item:Path,state:SourceState):Path {
  const r=state.path_revision;
  if(!r)return item;
  if(!r.complete||r.source_sha256!==index.source.sha256||r.target.id!==item.id||sourceDigest(r.target)!==r.target_sha256||r.quality_accepted!==false)throw Error('SOURCE_PATH_REVISION_PENDING_OR_INVALID');
  return r.target;
}

/** Compile a create-then-delete patch only AFTER independent source review.
 * The caller supplies host-produced reports, fresh Native data and owner guards.
 * No model argument may supply an approval flag or proof digest. */
export function prepareSourcePathRefinement(index:ReferenceIndex,work:SourceWorklist,id:string,target:Path,evidence:{support:any;reading:any},entities:Record<string,any>[],root:string,mark:number,capacity:number) {
  assertSourceWorklist(index,work);
  const item=index.items.find(i=>i.id===id),s=work.items[id];
  if(!item||item.kind!=='path'||target.id!==id||!s||s.status==='unknown'||work.active_batch||!root)throw Error('SOURCE_PATH_REFINEMENT_TARGET_INVALID');
  if(sourceDigest(target)!==sourceDigest(sourcePathCandidate(index,item,{...target,stroke_width:target.stroke_width??1})))throw Error('SOURCE_PATH_REFINEMENT_CANDIDATE_CHANGED');
  if(Object.values(work.items).some(s=>s.status==='unknown'))throw Error('SOURCE_PATH_REFINEMENT_UNKNOWN');
  const pending=s.pending_path_revision;
  let revision:SourcePathRevision,operations:{tool:string;arguments:Record<string,unknown>}[];
  if(pending){
    if(pending.complete||pending.source_sha256!==index.source.sha256||pending.parent_index_sha256!==work.index_sha256||sourceDigest(target)!==pending.target_sha256)throw Error('SOURCE_PATH_REFINEMENT_PENDING_TARGET_CHANGED');
    revision=pending;
    const oldState={...revision.prior.state,entity_ids:[revision.prior.entity_id]},newState={...oldState,path_revision:undefined,entity_ids:revision.created_entity_id?[revision.created_entity_id]:[]};
    if(verifySourceItem(index,revision.prior.item,oldState,entities).some(c=>c.status!=='pass')||revision.created_entity_id&&verifySourceItem(index,revision.target,newState,entities).some(c=>c.status!=='pass'))throw Error('SOURCE_PATH_REFINEMENT_PREFIX_NATIVE_MISMATCH');
    const prefixWork={...work,items:{...work.items,[id]:oldState}};
    if(!verifySourceCheckpoint(index,prefixWork,entities.filter(e=>e.object_id!==revision.created_entity_id)).ok)throw Error('SOURCE_PATH_REFINEMENT_PREFIX_NATIVE_MISMATCH');
  }else{
    if(!['committed','verified'].includes(s.status)||s.entity_ids.length!==1||!verifySourceCheckpoint(index,work,entities).ok||verifySourceItem(index,item,s,entities).some(c=>c.status!=='pass'))throw Error('SOURCE_PATH_REFINEMENT_NATIVE_PRECONDITION');
    const p=evidence.support,r=evidence.reading,row=r?.items?.find((v:any)=>v.id===id);
    if(p?.source_sha256!==index.source.sha256||p.method!=='independent-source-raster-support/1'||p.checks?.length!==1||p.checks[0]?.id!==id||p.checks[0]?.source_supported!==true||r?.source_sha256!==index.source.sha256||r.complete_source_accepted!==false||r.index_item_ids?.length!==1||r.index_item_ids[0]!==id||r.items?.length!==1||row?.status!=='clear'||!r.attempts?.length)throw Error('SOURCE_PATH_REFINEMENT_SOURCE_PROOF_REQUIRED');
    if(sourcePathRevisionCount(s)>=3)throw Error('SOURCE_PATH_REFINEMENT_LIMIT');
    if(sourceDigest(sourceItemOperation(index,item,s).arguments)===sourceDigest(sourceItemOperation(index,target,{...s,path_revision:undefined}).arguments))throw Error('SOURCE_PATH_REFINEMENT_UNCHANGED');
    revision={source_sha256:index.source.sha256,parent_index_sha256:work.index_sha256,target:structuredClone(target),target_sha256:sourceDigest(target),evidence_sha256:sourceDigest(evidence),prior:{entity_id:s.entity_ids[0]!,item:structuredClone(item),state:structuredClone(s)},operations:[],complete:false,quality_accepted:false};
  }
  const create=sourceItemOperation(index,revision.target,{...s,path_revision:undefined});
  operations=[...revision.created_entity_id?[]:[create],{tool:'mcp__autocad__delete_entity',arguments:{object_id:revision.prior.entity_id}}];
  if(operations.length>capacity)throw Error('SOURCE_PATH_REFINEMENT_PATCH_CAPACITY');
  s.pending_path_revision=revision;
  work.active_batch={root_call_id:root,ids:[id],operation_mark:mark,mode:'refine-source-path',arguments_sha256:operations.map(o=>cadRequestDigest(o.tool,o.arguments)),path_operations:operations};
  return {operations};
}

/** Known create prefixes are retained and resumed by deleting ONLY the old ID.
 * Unknown/malformed receipts freeze this source item, never replay creation. */
export function reconcileSourcePathRefinement(work:SourceWorklist,operations:CadOperationRecord[]) {
  const batch=work.active_batch,id=batch?.ids[0],s=id?work.items[id]:undefined,r=s?.pending_path_revision;
  const fail=(message:string):never=>{if(s)s.status='unknown';throw Error(message);};
  if(batch?.mode==='refine-source-path'&&s?.path_revision?.complete&&!r){
    if(!batch.path_operations?.every((_,i)=>operations.some(o=>o.tool_call_id===`${batch.root_call_id}:patch:${i}`&&o.request_arguments_sha256===batch.arguments_sha256[i]&&s.path_revision!.operations.some(p=>p.operation_id===o.operation_id))))throw Error('SOURCE_PATH_REFINEMENT_COMPLETED_BINDING');
    return;
  }
  if(!batch||batch.mode!=='refine-source-path'||!s||!r||!batch.path_operations)throw Error('SOURCE_PATH_REFINEMENT_STATE_MISSING');
  for(const [i,leaf]of batch.path_operations.entries()){
    const rows=operations.filter(o=>o.tool_call_id===`${batch.root_call_id}:patch:${i}`);
    if(rows.length>1)fail('SOURCE_PATH_REFINEMENT_DUPLICATE_LEAF');
    const op=rows[0];if(!op)break;
    if(op.request_arguments_sha256!==batch.arguments_sha256[i])fail('SOURCE_BATCH_ARGUMENT_BINDING_MISMATCH');
    if(r.operations.some(o=>o.operation_id===op.operation_id))continue;
    if(['unknown','committed_observation_failed'].includes(op.outcome)){if(!s.operation_ids.includes(op.operation_id))s.operation_ids.push(op.operation_id);s.status='unknown';return;}
    if(op.outcome!=='committed')break;
    const receipt=op.execution_receipt,affected=receipt?.affected_entities;
    if(receipt?.native_acknowledged!==true||receipt.status!=='succeeded'||!affected)fail('SOURCE_PATH_REFINEMENT_ACK_REQUIRED');
    if(leaf.tool.endsWith('__draw_polyline')){
      if(op.created_entity_ids?.length!==1||r.created_entity_id||op.created_entity_ids[0]===r.prior.entity_id||sourceDigest(affected!.created.map(Number))!==sourceDigest(op.created_entity_ids)||affected!.deleted.length||affected!.modified.length)fail('SOURCE_PATH_REFINEMENT_CREATE_RECEIPT');
      r.created_entity_id=op.created_entity_ids![0]!;s.entity_ids=[r.prior.entity_id,r.created_entity_id];
    }else{
      if(!r.created_entity_id||sourceDigest(affected!.deleted.map(Number))!==sourceDigest([r.prior.entity_id])||affected!.created.length||affected!.modified.length)fail('SOURCE_PATH_REFINEMENT_DELETE_RECEIPT');
      r.complete=true;s.entity_ids=[r.created_entity_id!];
    }
    r.operations.push({operation_id:op.operation_id,tool:leaf.tool,request_arguments_sha256:op.request_arguments_sha256!});
    s.operation_ids.push(op.operation_id);s.status='committed';
  }
  if(r.complete){
    if(s.path_revision)(s.path_revision_history??=[]).push(s.path_revision);
    s.path_revision=r;delete s.pending_path_revision;
    (s.history??=[]).push({reason:'source_path_hypothesis_revised',prior_native_checks:s.native_checks,prior_visual:s.visual_evidence,old_entity_id:r.prior.entity_id,new_entity_id:r.created_entity_id,evidence_sha256:r.evidence_sha256,quality_accepted:false});
    delete s.native_checks;delete s.visual_evidence;delete s.visual_deferred;
    s.source_evidence={kind:'independent-revised-source-path',source_sha256:r.source_sha256,parent_index_sha256:r.parent_index_sha256,target_sha256:r.target_sha256,evidence_sha256:r.evidence_sha256,semantic_pending:true,quality_accepted:false};
    work.pending_review_ids=[...new Set([...(work.pending_review_ids??[]),batch.ids[0]!])];
  }
}
