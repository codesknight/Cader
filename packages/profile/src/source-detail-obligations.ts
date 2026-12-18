import type {ReferenceIndex} from '@cader/dsh-adapter';
import type {SourceRepairInspection} from './source-repair-inspection.js';
import {sourceDigest,sourceWindowReviewScope} from './source-worklist.js';
import {scopedSourceUserFacts} from './source-user-facts.js';
import type {SourceUserFacts} from './source-user-facts.js';
import {sourceDetailObservationCrop} from './source-detail-groups.js';

export type SourceDetailCrop={left:number;top:number;width:number;height:number};
export interface RetainedSourceDetailTarget {
 key:string;source_sha256:string;crop:SourceDetailCrop;
 claims:{report_sha256:string;captured_at?:string;defects:unknown[];uncertainties:unknown[]}[];
}
export interface SourceDetailResolution {
 key:string;claims_sha256:string;document:string;native_detail_sha256:string;review_bundle_sha256:string;source_user_facts_sha256?:string;observation_crop?:SourceDetailCrop;
}
export type SourceDetailObservation=Pick<SourceRepairInspection,'crop'|'target_crop'|'review'|'before_sha256'|'after_sha256'|'usable_for_replanning'>&{requested_scope?:any;disputed_defects?:unknown[]};
/** Preserve actual reports. A requested but failed detail becomes a pending
 * observation, never a fabricated model verdict or Native bracket. */
export function sourceDetailHistory(region:{source_path_inspection_history?:SourceRepairInspection[];window_review?:unknown;source_path_pending_review?:unknown;source_path_review_history?:any[]}){
 const observations:SourceDetailObservation[]=[...(region.source_path_inspection_history??[])],seen=new Set(observations.map(h=>sourceDigest({crop:h.crop,review:h.review})));
 const collect=(bundle:any,depth=0)=>{
  if(bundle?.contract!=='cader-source-window-pairs/1'||!Array.isArray(bundle.parts))return;
  for(const part of bundle.parts)for(const detail of [...part.local_reviews??[],...(part.pending_local_scopes??[]).map((p:any)=>({...p,review:part.initial_review??part.review,pending:true}))]){
   const crop=detail.scope?.view?.sourceView?.crop;if(!crop||!detail.review)continue;
   const key=sourceDigest({crop,review:detail.review});if(seen.has(key))continue;seen.add(key);
   observations.push({crop,review:detail.review,before_sha256:detail.scope.snapshot_hash,usable_for_replanning:false,requested_scope:detail.scope,...detail.pending?{disputed_defects:[(part.initial_review??part.review).structured?.defects?.[detail.defect_index]].filter(Boolean)}:{}});
  }
  if(depth===0)for(const detail of [...bundle.required_details??[],...bundle.detail_groups??[]])collect(detail?.bundle,1);
 };
 for(const h of region.source_path_review_history??[]){collect(h.window);collect(h.review);collect(h.pending);}
 collect(region.source_path_pending_review);collect(region.window_review);
 return observations.sort((a,b)=>{const at=Date.parse((a.review.evidence as any)?.captured_at??''),bt=Date.parse((b.review.evidence as any)?.captured_at??'');return Number.isFinite(at)&&Number.isFinite(bt)?at-bt:0;});
}
// The shared visual checklist Schema caps IDs at64. The complete256-bit key
// remains in the scope/target binding; this is only its report-field identifier.
export const sourceDetailCheckId=(target:RetainedSourceDetailTarget)=>'retained_detail_'+target.key.slice(0,48);
export function assertRetainedSourceDetail(target:RetainedSourceDetailTarget,source:string,view:readonly number[]){
 const c=target?.crop;
 if(target?.source_sha256!==source||!c||![c.left,c.top,c.width,c.height].every(Number.isSafeInteger)||c.width<=0||c.height<=0||c.left<view[0]!||c.top<view[1]!||c.left+c.width>view[2]!||c.top+c.height>view[3]!||target.key!==sourceDigest({source,crop:c})||!Array.isArray(target.claims)||!target.claims.length||new Set(target.claims.map(r=>r.report_sha256)).size!==target.claims.length||target.claims.some(r=>!r||!Array.isArray(r.defects)||!Array.isArray(r.uncertainties)||!/^[a-f0-9]{64}$/.test(r.report_sha256)))throw Error('SOURCE_RETAINED_DETAIL_INVALID');
}
export function sourceDetailNativeScope(index:ReferenceIndex,tile:number,crop:SourceDetailCrop,entities:Record<string,any>[],document:string,snapshot:string){
 const local={...index,tiles:index.tiles.map((t,n)=>n===tile?{...t,view:[crop.left,crop.top,crop.left+crop.width,crop.top+crop.height] as [number,number,number,number]}:t)};
 return {index:local,scope:sourceWindowReviewScope(local,tile,entities,document,snapshot,false)};
}

/** Use the existing calibrated window selection, but hash complete Native
 * records. A spatial catalog alone misses endpoint/width/style changes inside
 * an unchanged bounding box. Order-independent readback is not an edit. */
export function sourceDetailNativeHash(index:ReferenceIndex,tile:number,crop:SourceDetailCrop,entities:Record<string,any>[],document:string){
 const scoped=sourceDetailNativeScope(index,tile,crop,entities,document,sourceDigest(entities));
 const ids=new Set(scoped.scope.entities.map(e=>e.object_id));
 return sourceDigest(entities.filter(e=>ids.has(e.object_id)).map(e=>sourceDigest(e)).sort());
}

/** Neither a broad pass nor historical generic resampling closes an unresolved
 * finer observation. Resolution requires the explicit focused check and its
 * current full local Native projection, not a spatial catalog comparison. */
export function sourceDetailTargets(index:ReferenceIndex,tile:number,history:readonly SourceDetailObservation[],remembered:readonly RetainedSourceDetailTarget[]=[]){
 if(!history.length&&!remembered.length)return [];
 if(!index.tiles[tile])throw Error('SOURCE_RETAINED_DETAIL_OWNER_REQUIRED');
 const pending=new Map<string,{target:RetainedSourceDetailTarget}>(),source=index.source.sha256,view=index.tiles[tile]!.view;
 for(const target of remembered){assertRetainedSourceDetail(target,source,view);pending.set(target.key,{target:structuredClone(target)});}
 for(const h of history){
  const r=h.review,e=r?.evidence as any,c=h.target_crop??h.crop;
  const scope=h.requested_scope??e?.review_scope;
  if(!r||scope?.source_sha256!==source||(!h.requested_scope&&e?.reference?.sha256!==source))continue;
  if(h.target_crop){
   let target;try{target=JSON.parse(r.requirements).observation_target_source_crop;}catch{}
   const context=h.crop;
   if(!c||![c.left,c.top,c.width,c.height].every(Number.isSafeInteger)||c.width<=0||c.height<=0||c.left<context.left||c.top<context.top||c.left+c.width>context.left+context.width||c.top+c.height>context.top+context.height||sourceDigest(scope.view?.sourceView?.crop)!==sourceDigest(context)||sourceDigest(target??null)!==sourceDigest(c))throw Error('SOURCE_RETAINED_DETAIL_TARGET_INVALID');
  }else if(sourceDigest(scope.view?.sourceView?.crop)!==sourceDigest(c))continue;
  const key=sourceDigest({source,crop:c});
  if(r.review_valid&&r.structured?.verdict==='pass')continue;
  if(r.review_valid&&!['fail','uncertain'].includes(r.structured?.verdict??''))continue;
  // A history container may archive a neighboring window's actual bundle.
  // Respect its bound owner, not the container that happened to retain it.
  const declared=/^source_tile_(\d+)(?::|$)/.exec(scope.region??'');
  const contains=(v:readonly number[],box=c)=>box.left>=v[0]!&&box.top>=v[1]!&&box.left+box.width<=v[2]!&&box.top+box.height<=v[3]!;
  if(declared){const owner=Number(declared[1]);if(!index.tiles[owner])throw Error('SOURCE_RETAINED_DETAIL_OWNER_REQUIRED');if(!contains(index.tiles[owner]!.view)||h.target_crop&&!contains(index.tiles[owner]!.view,h.crop))throw Error('SOURCE_RETAINED_DETAIL_INVALID');if(owner!==tile)continue;}
  else if(!contains(view)||h.target_crop&&!contains(view,h.crop)){if(!index.tiles.some(t=>contains(t.view)&&(!h.target_crop||contains(t.view,h.crop))))throw Error('SOURCE_RETAINED_DETAIL_OWNER_REQUIRED');continue;}
  const target=pending.get(key)?.target??{key,source_sha256:source,crop:structuredClone(c),claims:[]};
  const claim={report_sha256:sourceDigest(r),...e?.captured_at?{captured_at:e.captured_at as string}:{},defects:structuredClone(h.disputed_defects??r.structured?.defects??[]),uncertainties:structuredClone(r.structured?.uncertainties??[])};
  if(!target.claims.some(p=>p.report_sha256===claim.report_sha256))target.claims.push(claim);
  assertRetainedSourceDetail(target,source,view);
  pending.set(key,{target});
 }
 return [...pending.values()].map(entry=>entry.target);
}
type DetailRegion=Parameters<typeof sourceDetailHistory>[0]&{id:string;source_detail_targets?:RetainedSourceDetailTarget[]};
/** Redistribute bound negative observations before their old containers are
 * removed; a foreign archive is neither a new owner's scope nor discarded. */
export function sourceDetailTargetsByRegion(index:ReferenceIndex,regions:readonly DetailRegion[]){
 const history=regions.flatMap(sourceDetailHistory);
 return regions.map(region=>({region:region.id,targets:sourceDetailTargets(index,Number(region.id.replace('source_tile_','')),history,region.source_detail_targets??[])}));
}
export function sourceDetailState(index:ReferenceIndex,tile:number,history:readonly SourceDetailObservation[],resolutions:readonly SourceDetailResolution[],entities:Record<string,any>[],document:string,remembered:readonly RetainedSourceDetailTarget[]=[],sourceUserFacts?:SourceUserFacts){
 const targets=sourceDetailTargets(index,tile,history,remembered);
 const open=targets.filter(target=>{
  const expected=sourceDetailObservationCrop(target.crop,index.tiles[tile]!.view);
  return !resolutions.some(r=>{
   if(r.key!==target.key||r.claims_sha256!==sourceDigest(target.claims)||r.document!==document||!/^[a-f0-9]{64}$/.test(r.review_bundle_sha256))return false;
   const observed=r.observation_crop??target.crop;
   if(!r.observation_crop&&sourceDigest(expected)!==sourceDigest(target.crop))return false;
   try{sourceDetailObservationCrop(observed,index.tiles[tile]!.view);}catch{return false;}
   if(observed.left>expected.left||observed.top>expected.top||observed.left+observed.width<expected.left+expected.width||observed.top+observed.height<expected.top+expected.height||Math.max(observed.width,observed.height)>Math.max(256,expected.width,expected.height))return false;
   const native=sourceDetailNativeHash(index,tile,observed,entities,document),facts=scopedSourceUserFacts(sourceUserFacts,index.source.sha256,observed)?.sha256;
   return r.native_detail_sha256===native&&r.source_user_facts_sha256===facts;
  });
 });
 return {targets,pending:open};
}
export function retainedSourceDetails(...args:Parameters<typeof sourceDetailState>){return sourceDetailState(...args).pending;}
