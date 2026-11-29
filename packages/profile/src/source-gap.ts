import {readFile,writeFile,mkdir,stat} from 'node:fs/promises';
import {join} from 'node:path';
import {parseReferenceIndex} from '@cader/dsh-adapter';
import type {ReferenceIndex,createLiveRuntime,ImageView} from '@cader/dsh-adapter';
import {assertSourceWorklist,sourceDigest,verifySourceCheckpoint,sourceWindowReviewScope,sourceBatchReviewAccepted} from './source-worklist.js';
import type {SourceWorklist} from './source-worklist.js';
import {scopedNativeWindowContainsTargets} from './cad-review-scope.js';
type Runtime=Awaited<ReturnType<typeof createLiveRuntime>>;
type Gaps=Awaited<ReturnType<Runtime['proposeSourceGaps']>>;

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
 const buckets=new Map<string,number>();
 const additions=r.proposals.map(item=>{const key=Math.floor(item.bounds[0]/512)+'_'+Math.floor(item.bounds[1]/512),n=buckets.get(key)??0;buckets.set(key,n+1);return {...item,group_id:'gap_'+key+'_'+Math.floor(n/32)};});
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
 return {review,binding,accepted:(after:Record<string,any>[])=>{const e=review.evidence as any;return sourceDigest(e.review_scope)===sourceDigest(binding)&&/^[a-f0-9]{64}$/.test(e.sha256??'')&&Math.max(e.width??0,e.height??0)>=2048&&e.capture_receipt?.stage==='complete'&&e.capture_receipt?.restoration_verified===true&&e.capture_receipt?.cleanup_verified===true&&e.capture_receipt?.mutation_uncertain===false&&scopedNativeWindowContainsTargets(e)&&sourceBatchReviewAccepted(review,index.source.sha256,options.document,sourceDigest(entities),sourceDigest(after),'indexed_gap_batch_fidelity');}};
}
