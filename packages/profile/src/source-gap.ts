import {readFile,writeFile,mkdir,stat} from 'node:fs/promises';
import {join} from 'node:path';
import {parseReferenceIndex} from '@cader/dsh-adapter';
import type {ReferenceIndex,createLiveRuntime,ImageView} from '@cader/dsh-adapter';
import {assertSourceWorklist,sourceDigest,verifySourceCheckpoint,sourceWindowReviewScope,sourceBatchReviewAccepted,sourceItemOwner} from './source-worklist.js';
import type {SourceWorklist} from './source-worklist.js';
import {scopedNativeWindowContainsTargets} from './cad-review-scope.js';
type Runtime=Awaited<ReturnType<typeof createLiveRuntime>>;
export interface SourceBatchRepairInput {
 contract:'cader-source-batch-repair-input/1';quality_accepted:false;
 source_sha256:string;source_index_sha256:string;native_snapshot_sha256:string;item_ids:string[];
 parts:{scope:Omit<ReturnType<typeof sourceWindowReviewScope>['binding'],'mode'>&{mode:string};review:Awaited<ReturnType<Runtime['reviewCadView']>>}[];
}
/** Failed Native-only observation is repair input, never a paired-window pass. */
export interface SourceNativeNegativeRepairInput {
 contract:'cader-source-native-negative-repair-input/1';quality_accepted:false;
 source_sha256:string;source_index_sha256:string;native_snapshot_sha256:string;item_ids:string[];
 parts:{scope:Record<string,unknown>;review:Awaited<ReturnType<Runtime['reviewCadView']>>}[];
}

type Gaps=Awaited<ReturnType<Runtime['proposeSourceGaps']>>;

/** Pending evidence is never a visual pass. Only a NEW complete paired source
 * window can release these items; Native/source checks stay mandatory. */
export function sourceGapMayAwaitWindow(index:ReferenceIndex,work:SourceWorklist,item:ReferenceIndex['items'][number],document:string){
 const s=work.items[item.id]!,d=s.visual_deferred,e=s.source_evidence as any;
 return Boolean(s.status==='committed'&&s.gap_origin&&s.entity_ids.length&&s.operation_ids.length&&d?.accepted===false&&d.reason==='gap_pattern_uncertain'&&d.source_sha256===index.source.sha256&&d.source_item_sha256===sourceDigest(item)&&/^[a-f0-9]{64}$/.test(d.index_sha256)&&d.document===document&&d.entity_ids_sha256===sourceDigest(s.entity_ids)&&e?.kind==='independent-raster-source-support'&&e.source_sha256===index.source.sha256&&e.check?.source_supported===true&&s.native_checks?.length&&s.native_checks.every(c=>c.status==='pass'));
}

/** Exclusive ownership is independent of the overlapping perception/grid.
 * Never let glyph-group expansion add an ID belonging to another owner. */
function groupGapItems(index:ReferenceIndex,items:ReferenceIndex['items']){
 const buckets=new Map<string,number>(),salt=sourceDigest(items.map(i=>i.id)).slice(0,8);
 return items.map(item=>{const key='t'+sourceItemOwner(index,item)+'_'+Math.floor(item.bounds[0]/512)+'_'+Math.floor(item.bounds[1]/512),n=buckets.get(key)??0;buckets.set(key,n+1);return {...item,group_id:'gap_'+key+'_'+Math.floor(n/32)+'_'+salt};});
}
const unexecuted=(s:SourceWorklist['items'][string])=>Boolean(s.gap_origin)&&['pending','accepted','uncertain'].includes(s.status)&&!s.entity_ids.length&&!s.operation_ids.length;
export function pendingGapOwnershipNeedsRepair(index:ReferenceIndex,work:SourceWorklist){
 const groups=new Map<string,{owners:Set<number>;count:number;pending:boolean}>();
 for(const item of index.items){const state=work.items[item.id]!;if(!state.gap_origin)continue;const g=groups.get(item.group_id??'')??{owners:new Set<number>(),count:0,pending:false};g.owners.add(sourceItemOwner(index,item));g.count++;g.pending||=unexecuted(state);groups.set(item.group_id??'',g);}
 return [...groups].some(([key,g])=>g.pending&&(!key||g.owners.size!==1||g.count>32));
}
export async function normalizePendingGapOwnership(index:ReferenceIndex,work:SourceWorklist,entities:Record<string,any>[],directory:string){
 assertSourceWorklist(index,work);if(!pendingGapOwnershipNeedsRepair(index,work))return null;
 if(work.active_batch||Object.values(work.items).some(s=>s.status==='unknown')||!verifySourceCheckpoint(index,work,entities).ok)throw Error('SOURCE_GAP_REGROUP_NATIVE_REQUIRED');
 const pending=index.items.filter(i=>unexecuted(work.items[i.id]!)),grouped=new Map(groupGapItems(index,pending).map(i=>[i.id,i]));
 const next=parseReferenceIndex({...index,engine:{...index.engine,source_gap_group_parent:{path:work.index_path,sha256:work.index_sha256}},items:index.items.map(i=>grouped.get(i.id)??i)},index.source),sha=sourceDigest(next),folder=join(directory,'source-index-group-migrations'),path=join(folder,sha+'.json');await mkdir(folder,{recursive:true});await writeFile(path,JSON.stringify(next),{flag:'wx'});
 const migration={parent_index_sha256:work.index_sha256,index_sha256:sha,index_path:path,snapshot_sha256:sourceDigest(entities),changed_ids:pending.map(i=>i.id),cad_operations:0,quality_accepted:false};
 for(const item of pending){const state=work.items[item.id]!;(state.history??=[]).push({reason:'unexecuted_gap_group_ownership_migration',prior_index_sha256:work.index_sha256,prior_group_id:item.group_id??null,source_evidence_sha256:sourceDigest(state.source_evidence??null)});state.status='pending';}
 (work.gap_group_migrations??=[]).push(migration);work.index_path=path;work.index_sha256=sha;Object.assign(index,next);return migration;
}

export async function readFrozenSourceIndex(work:SourceWorklist,source:ReferenceIndex['source']){
 const info=await stat(work.index_path);if(!info.isFile()||info.size>32*1024*1024)throw Error('SOURCE_FROZEN_INDEX_SIZE_INVALID');
 const index=parseReferenceIndex(JSON.parse(await readFile(work.index_path,'utf8')),source);assertSourceWorklist(index,work);return index;
}

/** Add-only migration: original index and all committed source states remain
 * immutable evidence. Proposals receive NO acceptance or execution authority. */
export async function extendSourceGapIndex(index:ReferenceIndex,work:SourceWorklist,gaps:Gaps,entities:Record<string,any>[],document:unknown,directory:string){
 assertSourceWorklist(index,work);
 const r=gaps.report,hash=sourceDigest(entities);
 if(work.active_batch||Object.values(work.items).some(s=>!['committed','verified'].includes(s.status))||r.source_sha256!==index.source.sha256||r.snapshot_sha256!==hash||sourceDigest(r.document)!==sourceDigest(document)||r.quality_accepted!==false||r.semantics!=='not_verified'||!verifySourceCheckpoint(index,work,entities).ok)throw Error('SOURCE_GAP_EXTENSION_BINDING_INVALID');
 if(!r.proposals.length)return null;
 const oldIds=new Set(index.items.map(i=>i.id));if(r.proposals.some(i=>i.kind!=='path'||oldIds.has(i.id)))throw Error('SOURCE_GAP_NOT_ADDITIVE');
 const additions=groupGapItems(index,r.proposals);
 const next=parseReferenceIndex({...index,engine:{...index.engine,source_gap_parent:{path:work.index_path,sha256:work.index_sha256},source_gap_evidence:{path:gaps.path,input_sha256:r.input_sha256,snapshot_sha256:hash}},items:[...index.items,...additions]},index.source);
 const sha=sourceDigest(next),folder=join(directory,'source-index-extensions'),path=join(folder,sha+'.json');await mkdir(folder,{recursive:true});await writeFile(path,JSON.stringify(next),{flag:'wx'});
 for(const item of additions)work.items[item.id]={status:'pending',entity_ids:[],operation_ids:[],gap_origin:{report_path:gaps.path,input_sha256:r.input_sha256,snapshot_sha256:hash}};
 (work.gap_discoveries??=[]).push({parent_index_sha256:work.index_sha256,index_sha256:sha,index_path:path,report_path:gaps.path,source_sha256:index.source.sha256,snapshot_sha256:hash,added_ids:additions.map(i=>i.id),quality_accepted:false});
 work.index_path=path;work.index_sha256=sha;Object.assign(index,next);return {added_ids:additions.map(i=>i.id),index_path:path,index_sha256:sha};
}

/** A gap batch has fresh exact Native checks for EVERY new entity, and a
 * source/CAD comparison of the local pattern. Never claim per-dot pixel IDs. */
export async function reviewSourceGapBatch(options:{runtime:Runtime;index:ReferenceIndex;items:ReferenceIndex['items'];entities:Record<string,any>[];document:string;sourcePath:string;task:string;signal?:AbortSignal}){
 const {index,items,entities}=options;const x=Math.max(0,Math.floor(Math.min(...items.map(i=>i.bounds[0])))-16),y=Math.max(0,Math.floor(Math.min(...items.map(i=>i.bounds[1])))-16),a=Math.min(index.source.width,Math.ceil(Math.max(...items.map(i=>i.bounds[2])))+16),b=Math.min(index.source.height,Math.ceil(Math.max(...items.map(i=>i.bounds[3])))+16);
 const local={...index,tiles:index.tiles.map((t,i)=>i===0?{...t,view:[x,y,a,b]as[number,number,number,number]}:t)};
 const scoped=sourceWindowReviewScope(local,0,entities,options.document,sourceDigest(entities),false);
 (scoped.view.sourceView as ImageView).display_scale=Math.min(8,Math.max(1,Math.ceil(256/Math.max(a-x,b-y))));
 const {id:_id,...prior}=scoped.binding;const body={...prior,view:scoped.view,native_window_catalog:{...prior.native_window_catalog,binding:'Exact affected-batch Native subset before/after, not a full-document snapshot. All surrounding source content is visually compared; full Native/window/global acceptance remains mandatory.'},source_gap_batch:{item_ids:items.map(i=>i.id),entity_ids:entities.map(e=>e.object_id),index_sha256:sourceDigest(index)}};
 const typed={...body,mode:'source-gap-batch',pending_source_attributes:['complete_source_coverage','complete_source_fidelity','global_topology'],source_gap_batch:{...body.source_gap_batch,source_targets:items.map(i=>({id:i.id,bounds:[[(i.bounds[0]-x)/(a-x),(i.bounds[1]-y)/(b-y)],[(i.bounds[2]-x)/(a-x),(i.bounds[3]-y)/(b-y)]]}))}};
 const binding={...typed,id:sourceDigest(typed)};options.runtime.setVerificationScope('source-gap-batch:'+binding.id);
 const review=await options.runtime.reviewCadView(JSON.stringify({review_scope:binding,entity_snapshot:[],requirements:[{id:'indexed_gap_batch_fidelity',description:'只核对本批source_targets新增笔画对实际局部图案的影响：补充内容与源图协调，无明显错位、粗点、伪线或其它可见破坏。邻近未提交的细小残差不属于本批缺陷；整图源覆盖与所有文字/连接在后续强制完整窗口验收。不能声称逐微点像素/实体对应。'}],original_request:options.task,note:'Exact Native geometry and independent source-pixel support of EVERY submitted entity are separately checked. Image A also contains unsubmitted source remnants: their absence is not this batch requirement. Assess the admitted changes as a local rendered pattern; full-source fidelity remains mandatory after all groups exist.'}),options.signal,options.sourcePath,undefined,scoped.view);
 const current=(after:Record<string,any>[])=>{const e=review.evidence as any;return review.review_valid===true&&e.reference?.sha256===index.source.sha256&&e.document===options.document&&sourceDigest(entities)===sourceDigest(after)&&sourceDigest(e.review_scope)===sourceDigest(binding)&&/^[a-f0-9]{64}$/.test(e.sha256??'')&&Math.max(e.width??0,e.height??0)>=2048&&e.capture_receipt?.stage==='complete'&&e.capture_receipt?.restoration_verified===true&&e.capture_receipt?.cleanup_verified===true&&e.capture_receipt?.mutation_uncertain===false&&scopedNativeWindowContainsTargets(e);};
 const repairInput=(after:Record<string,any>[]):SourceBatchRepairInput|null=>{
  const located=review.structured?.defects.some(d=>{const b=d.source_bounds;return b&&b.length===2&&b.every(p=>p.length===2&&p.every(n=>Number.isFinite(n)&&n>=0&&n<=1))&&b[0][0]<b[1][0]&&b[0][1]<b[1][1];});
  if(!current(after)||review.structured?.verdict!=='fail'||!located)return null;
  return {contract:'cader-source-batch-repair-input/1',quality_accepted:false,source_sha256:index.source.sha256,source_index_sha256:sourceDigest(index),native_snapshot_sha256:sourceDigest(after),item_ids:items.map(i=>i.id),parts:[{scope:binding,review}]};
 };
 return {review,binding,repairInput,accepted:(after:Record<string,any>[])=>current(after)&&sourceBatchReviewAccepted(review,index.source.sha256,options.document,sourceDigest(entities),sourceDigest(after),'indexed_gap_batch_fidelity'),
  canDefer:(after:Record<string,any>[])=>current(after)&&review.structured?.verdict==='uncertain'&&Array.isArray(review.structured.defects)&&review.structured.defects.length===0&&Boolean(review.structured.uncertainties?.length)&&review.structured.checklist.length===1&&review.structured.checklist[0]?.requirement_id==='indexed_gap_batch_fidelity'&&review.structured.checklist[0].status==='uncertain'};
}
