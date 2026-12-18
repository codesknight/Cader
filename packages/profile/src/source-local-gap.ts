import {readFile} from 'node:fs/promises';
import {createHash} from 'node:crypto';
import type {ReferenceIndex,PixelBox,createLiveRuntime} from '@cader/dsh-adapter';
import type {ExecutionSession} from './execution.js';
import type {ProgressiveState} from './progressive.js';
import {sourceDigest,verifySourceCheckpoint} from './source-worklist.js';
import {extendSourceGapIndex} from './source-gap.js';

type Runtime=Awaited<ReturnType<typeof createLiveRuntime>>;
type Snapshot=Awaited<ReturnType<ExecutionSession['snapshot']>>;

/** Restore unfinished SOURCE hints after additive IDs have been drawn. Archived
 * pictures locate work only: no window/pass/Native verdict is restored. A busy
 * current repair has priority; its older work remains queued in history. */
export async function restoreArchivedSourceRepairs(o:{index:ReferenceIndex;progressive:ProgressiveState;owner:Pick<ExecutionSession,'facts'>;persist:()=>Promise<void>;emit:(event:{type:string;[key:string]:unknown})=>void}){
 const {index,progressive:p}=o,work=p.source_worklist!;
 if(!p.regions.some(r=>r.source_path_review_history?.some((h:any)=>h?.reason==='additive_reported_gap_discovery'&&h.source_hint_requeued!==true)))return false;
 const facts=o.owner.facts();if(!Array.isArray(facts.operations))return false;
 if(facts.frozen||facts.operations.some(op=>['unknown','committed_observation_failed'].includes(op.outcome))||work.active_batch||work.pending_source_label||work.pending_source_geometry||Object.values(work.items).some(s=>!['committed','verified'].includes(s.status)||s.pending_path_revision))return false;
 let changed=false;
 for(const region of p.regions){
  if(region.source_path_repair_requested)continue;
  const history=region.source_path_review_history??[];
  for(let n=history.length-1;n>=0;n--){
   const entry=history[n] as any;
   if(entry?.reason!=='additive_reported_gap_discovery'||entry.source_hint_requeued===true||entry.quality_accepted!==false)continue;
   let hint:any;
   for(const report of [entry.pending,entry.window]){
    if(!report?.parts?.length)continue;
    const observed=/^source_tile_\d+/.exec(report.parts[0]?.scope?.region??report.parts[0]?.review?.evidence?.review_scope?.region??'')?.[0]??region.id;
    // Reuse the exact capture/hash/restore/source-ROI validator. Clear only a
    // COPY of discovery deduplication so a consumed ROI can locate old work;
    // it cannot cause another gap discovery or grant Native authority.
    let scopes;try{scopes=await reportedGapScopes(index,{...p,source_worklist:{...work,local_gap_discoveries:[]},regions:[{...region,id:observed,source_path_pending_review:report,window_review:undefined}]});}catch(error){const code=(error as NodeJS.ErrnoException).code??(error as Error).message;if(code!=='ENOENT'&&code!=='SOURCE_LOCAL_GAP_IMAGE_CHANGED')throw error;o.emit({type:'task.source_repair_hint_unavailable',region:region.id,history_index:n,reason:code,quality_accepted:false});continue;}
    if(scopes.length){hint=report;break;}
   }
   if(!hint)continue;
   (region.source_path_review_history??=[]).push({reason:'source_repair_hint_handoff',pending:region.source_path_pending_review,groups:region.source_path_group_state,quality_accepted:false});
   region.source_path_repair_requested=true;region.source_path_pending_review=structuredClone(hint);
   region.source_path_repair_item_ids=entry.repair_item_ids?structuredClone(entry.repair_item_ids):undefined;
   region.source_path_group_state=entry.groups?structuredClone(entry.groups):undefined;
   region.status='pending';region.failure=null;
   entry.source_hint_requeued=true;entry.requeued_source_sha256=index.source.sha256;entry.requeued_at_index_sha256=work.index_sha256;
   changed=true;o.emit({type:'task.source_repair_hint_requeued',region:region.id,history_index:n,source_sha256:index.source.sha256,groups_retained:Boolean(entry.groups),quality_accepted:false,native_replay:false});
   break;
  }
 }
 if(changed)await o.persist();return changed;
}
/** Retained failed pictures are SOURCE ROI hints, never a current CAD verdict.
 * The fresh full Native residual and all ordinary source/batch gates decide
 * whether anything may be added. No model supplies these scopes or pixels. */
export async function reportedGapScopes(index:ReferenceIndex,p:ProgressiveState){
 const work=p.source_worklist!,seen=new Set(work.local_gap_discoveries?.map(r=>r.key)),result:{key:string;box:PixelBox}[]=[];
 const checked=new Set<string>();
 for(const region of p.regions){
  const tile=Number(region.id.replace('source_tile_','')),view=index.tiles[tile]?.view;if(!view)continue;
  const bundle=region.source_path_pending_review??region.window_review;
  for(const part of (bundle?.parts??[])as {scope:unknown;review:any;local_reviews?:{scope:unknown;review:any}[]}[])for(const hit of [{scope:part.scope,review:part.review},...(part.local_reviews??[])]){
   const r=hit.review,e=r?.evidence as any,s=e?.review_scope,c=e?.capture_receipt,crop=s?.view?.sourceView?.crop;
   if(!r?.review_valid||r.structured?.verdict!=='fail'||e?.reference?.sha256!==index.source.sha256||s?.source_sha256!==index.source.sha256||sourceDigest(s)!==sourceDigest(hit.scope)||c?.stage!=='complete'||c.mutation_uncertain!==false||c.restoration_verified!==true||c.cleanup_verified!==true||!crop||!Array.isArray(r.structured.defects))continue;
   if(Object.values(crop).some(n=>!Number.isSafeInteger(n))||crop.left<view[0]||crop.top<view[1]||crop.width<=0||crop.height<=0||crop.left+crop.width>view[2]||crop.top+crop.height>view[3]||Math.max(e.width??0,e.height??0)<2048)continue;
   if(!/^[a-f0-9]{64}$/.test(e.sha256??'')||typeof c.file_path!=='string')continue;
   const picture=c.file_path+':'+e.sha256;
   if(!checked.has(picture)){if(createHash('sha256').update(await readFile(c.file_path)).digest('hex')!==e.sha256)throw Error('SOURCE_LOCAL_GAP_IMAGE_CHANGED');checked.add(picture);}
   for(const defect of r.structured.defects){
    const b=defect.source_bounds;
    if(!Array.isArray(b)||b.length!==2||b.some((p:any)=>!Array.isArray(p)||p.length!==2||p.some((n:any)=>!Number.isFinite(n)||n<0||n>1))||b[0][0]>=b[1][0]||b[0][1]>=b[1][1])continue;
    const left=Math.max(view[0],Math.floor(crop.left+b[0][0]*crop.width)-4),top=Math.max(view[1],Math.floor(crop.top+b[0][1]*crop.height)-4),right=Math.min(view[2],Math.ceil(crop.left+b[1][0]*crop.width)+4),bottom=Math.min(view[3],Math.ceil(crop.top+b[1][1]*crop.height)+4);
    for(let y=top;y<bottom;y+=512)for(let x=left;x<right;x+=512){
     const box:PixelBox=[x,y,Math.min(right,x+512),Math.min(bottom,y+512)];
     const key=sourceDigest({source:index.source.sha256,scope:s.id,image:e.sha256,box});
     if(!seen.has(key)){seen.add(key);result.push({key,box});}
    }
   }
  }
 }
 return result.slice(0,64);
}

export async function discoverReportedSourceGaps(o:{index:ReferenceIndex;progressive:ProgressiveState;runtime:Pick<Runtime,'proposeSourceGaps'|'executionStop'>;owner:Pick<ExecutionSession,'facts'|'runDirectory'>;sourcePath:string;signal?:AbortSignal;observe:()=>Promise<Snapshot>;assertSource:()=>Promise<void>;persist:()=>Promise<void>;emit:(event:{type:string;[key:string]:unknown})=>void}){
 const {index,progressive:p,runtime,owner}=o,work=p.source_worklist!;
 if(!runtime.proposeSourceGaps||!p.document||work.active_batch||work.pending_source_label||work.pending_source_geometry||Object.values(work.items).some(s=>!['committed','verified'].includes(s.status)||s.pending_path_revision))return false;
 const scopes=await reportedGapScopes(index,p);if(!scopes.length)return false;
 const stop=runtime.executionStop?.();if(stop)throw Error(stop);
 await o.assertSource();const before=await o.observe(),facts=owner.facts(),frontier=sourceDigest(facts.operations),hash=sourceDigest(before.entities);
 if(facts.frozen||facts.operations.some(op=>op.outcome==='unknown')||before.scope!=='full_document'||before.document!==p.document||!verifySourceCheckpoint(index,work,before.entities).ok)throw Error('SOURCE_LOCAL_GAP_NATIVE_INVALID');
 const gap_scope={boxes:scopes.map(s=>s.box),evidence_sha256:sourceDigest(scopes)};
 const gaps=await runtime.proposeSourceGaps(o.sourcePath,index,{source:index.source,entities:before.entities,snapshot_sha256:hash,document:facts.native_target,verified_text_entity_ids:index.items.filter(i=>i.kind==='text').flatMap(i=>work.items[i.id]!.entity_ids),gap_scope},o.signal);
 const after=await o.observe();await o.assertSource();
 if(owner.facts().frozen||after.scope!=='full_document'||after.document!==p.document||owner.facts().local_connection_id!==facts.local_connection_id||sourceDigest(owner.facts().native_target)!==sourceDigest(facts.native_target)||sourceDigest(owner.facts().operations)!==frontier||sourceDigest(after.entities)!==hash)throw Error('SOURCE_LOCAL_GAP_NATIVE_CHANGED');
 const ids=new Set(index.items.map(i=>i.id));gaps.report.proposals=gaps.report.proposals.filter(i=>!ids.has(i.id));
 const extension=await extendSourceGapIndex(index,work,gaps,after.entities,facts.native_target,owner.runDirectory);
 (work.local_gap_discoveries??=[]).push(...scopes.map(s=>({...s,report_path:gaps.path,snapshot_sha256:hash,added_ids:extension?.added_ids??[],quality_accepted:false as const})));
 if(extension){
  for(const region of p.regions){
   (region.source_path_review_history??=[]).push({reason:'additive_reported_gap_discovery',window:region.window_review,pending:region.source_path_pending_review,groups:region.source_path_group_state,repair_item_ids:region.source_path_repair_item_ids,failure:region.failure,repair_requested:region.source_path_repair_requested,quality_accepted:false});
   region.status='pending';region.failure=null;region.source_path_repair_requested=false;
   delete region.window_review;delete region.last_review;delete region.final_sha256;delete region.source_path_pending_review;delete region.source_path_repair_item_ids;delete region.source_path_group_state;
  }
 }
 await o.persist();o.emit({type:'task.source_local_gap_candidates',scopes:scopes.length,added_ids:extension?.added_ids??[],report_path:gaps.path,quality_accepted:false});
 return Boolean(extension);
}
