import type {ReferenceIndex} from '@cader/dsh-adapter';
import {sourceDigest,assertSourceWorklist} from './source-worklist.js';
import type {SourceWorklist} from './source-worklist.js';
import {sourceLabelGroup} from './source-label-revision.js';
import {sourceGeometryGroup} from './source-geometry-group.js';
import {effectiveSourcePath,sourcePathRepairContext,sourceRepairQueryScope} from './source-path-refinement.js';
import type {SourceRepairGroupScope} from './source-path-refinement.js';
import {sourcePathRepairEvidenceKey} from './source-path-refinement.js';
import type {ProgressiveRegion} from './progressive.js';

export interface SourceQueryOwnerHandoff {
 key:string;source_sha256:string;index_sha256:string;
 from_owner:number;owner:number;crop:SourceRepairGroupScope['crop'];
 query_kind:'label'|'geometry';source_ids:string[];entity_binding_sha256:string;
 quality_accepted:false;
}
type Owner={id:string;source_path_repair_attempts?:number;source_path_repair_requested?:boolean;source_path_pending_review?:unknown};
type Query={kind:'label'|'geometry';ids:string[]};
type Capabilities={label:boolean;geometry:boolean};

/** A successful query is complete *readonly membership*, never a source reading,
 * Native check, permission or approval. Use the existing gates without relaxing
 * ownership, clipping, text protection, halo or transaction requirements. */
function queries(index:ReferenceIndex,work:SourceWorklist,tile:number,group:SourceRepairGroupScope,capabilities:Capabilities):Query[]{
 let scope:ReturnType<typeof sourceRepairQueryScope>;
 try{scope=sourceRepairQueryScope(index,work,tile,group);}catch(e){if((e as Error).message==='SOURCE_REPAIR_QUERY_ANCHOR_INVALID')return [];throw e;}
 const c=group.crop,b=[c.left,c.top,c.left+c.width,c.top+c.height];
 const results:Query[]=[];
 if(capabilities.label)try{results.push({kind:'label',ids:sourceLabelGroup(index,work,b,scope).map(p=>p.id)});}catch(e){if(!/^SOURCE_LABEL_/.test((e as Error).message))throw e;}
 if(capabilities.geometry)try{results.push({kind:'geometry',ids:sourceGeometryGroup(index,work,b as [number,number,number,number],scope).prior.map(p=>p.item.id)});}catch(e){if(!/^SOURCE_GEOMETRY_/.test((e as Error).message))throw e;}
 return results;
}

/** Choose a better planning owner only for the EXACT already reported crop and
 * claim. No geometry is generated. The recipient must independently query, read
 * and execute through its original gates in a newly assembled perception view.
 * A repeated proof is returned as already_delegated so Scheduler can retain the
 * unresolved condition without spending another model turn in the wrong view. */
export function sourceQueryOwnerHandoff(index:ReferenceIndex,work:SourceWorklist,tile:number,group:SourceRepairGroupScope,report:unknown,owners:readonly Owner[],maxAttempts:number,capabilities:Capabilities={label:true,geometry:true}){
 if(work.active_batch||work.pending_source_label||work.pending_source_geometry||Object.values(work.items).some(s=>s.status==='unknown'||s.pending_path_revision))return undefined;
 assertSourceWorklist(index,work);
 const bundle=report as {contract?:string;parts?:{scope?:{source_sha256?:string}}[]}|undefined;
 if(bundle?.contract!=='cader-source-window-pairs/1'||!Array.isArray(bundle.parts)||!bundle.parts.length||bundle.parts.some(p=>p.scope?.source_sha256!==index.source.sha256))return undefined;
 if(!capabilities.label&&!capabilities.geometry||!group.defect||!group.source_ids.length||queries(index,work,tile,group,capabilities).length)return undefined;
 const candidates:{owner:number;groups:SourceRepairGroupScope[];group_index:number;query:Query}[]=[];
 for(const target of owners){
  const match=/^source_tile_(\d+)$/.exec(target.id),owner=match?Number(match[1]):-1;
  if(owner===tile||!index.tiles[owner]||(target.source_path_repair_attempts??0)>=maxAttempts)continue;
  const v=index.tiles[owner]!.view,c=group.crop;
  if(c.left<v[0]||c.top<v[1]||c.left+c.width>v[2]||c.top+c.height>v[3])continue;
  if(target.source_path_repair_requested&&sourceDigest(target.source_path_pending_review??null)!==sourceDigest(report??null))continue;
  const context=sourcePathRepairContext(index,work,owner,report);
  for(const [group_index,other]of context.group_scopes.entries()){
   if(sourceDigest(other.crop)!==sourceDigest(group.crop)||sourceDigest(other.defect)!==sourceDigest(group.defect)||!other.source_ids.length)continue;
   const valid=queries(index,work,owner,other,capabilities);
   if(valid.length)candidates.push({owner,groups:context.group_scopes,group_index,query:valid[0]!});
  }
 }
 candidates.sort((a,b)=>Number(a.query.kind!=='label')-Number(b.query.kind!=='label')||a.owner-b.owner);
 const selected=candidates[0];if(!selected)return undefined;
 const bindings=selected.query.ids.map(id=>{
  const item=index.items.find(i=>i.id===id)!,state=work.items[id]!;
  if(item.kind!=='path')throw Error('SOURCE_QUERY_HANDOFF_PATH_MEMBERSHIP_REQUIRED');
  return {id,entity_ids:state.entity_ids,path:effectiveSourcePath(index,item,state)};
 });
 const body={source_sha256:index.source.sha256,index_sha256:work.index_sha256,from_owner:tile,owner:selected.owner,
  crop:{...group.crop},query_kind:selected.query.kind,source_ids:[...selected.query.ids],entity_binding_sha256:sourceDigest(bindings),quality_accepted:false as const};
 const proof:SourceQueryOwnerHandoff={key:sourceDigest({contract:'source-query-owner-handoff/1',...body}),...body};
 return {proof,owner:selected.owner,groups:selected.groups,group_index:selected.group_index,
  already_delegated:Boolean(work.query_owner_handoffs?.some(p=>p.key===proof.key))};
}

/** Scheduler metadata only. Preserve every old queue/report and Native prefix;
 * only choose which already authorized source view will plan next. */
export function scheduleSourceQueryOwnerHandoff(index:ReferenceIndex,work:SourceWorklist,regions:ProgressiveRegion[],from:ProgressiveRegion,tile:number,context:ReturnType<typeof sourcePathRepairContext>,report:unknown,round:number,maxAttempts:number,capabilities?:Capabilities){
 const route=sourceQueryOwnerHandoff(index,work,tile,context,report,regions,maxAttempts,capabilities);if(!route)return undefined;
 const target=regions.find(r=>r.id==='source_tile_'+route.owner);if(!target)return undefined;
 const before=from.source_path_group_state,same=before?.evidence_sha256===sourcePathRepairEvidenceKey(index,work,tile,report,before?.evidence_sha256);
 (from.source_path_review_history??=[]).push({reason:'readonly_query_owner_handoff',previous_group:structuredClone(before??null),proof:route.proof,already_delegated:route.already_delegated,quality_accepted:false});
 const attempted=same?[...before!.attempted]:[];if(!attempted.includes(context.cursor))attempted.push(context.cursor);
 const remaining=context.group_scopes.findIndex((_,i)=>!attempted.includes(i));
 from.source_path_group_state={evidence_sha256:sourcePathRepairEvidenceKey(index,work,tile,report,before?.evidence_sha256),round:before?.round??round,cursor:remaining<0?context.cursor:remaining,attempted,groups:structuredClone(context.group_scopes),pass_attempts:0,native_progress:before?.native_progress??0};
 from.source_path_repair_requested=remaining>=0;from.status=remaining>=0?'blocked':'awaiting_region_review';from.failure=remaining>=0?'SOURCE_REPAIR_GROUP_PENDING':null;
 if(!route.already_delegated){
  const old=target.source_path_group_state;
  (target.source_path_review_history??=[]).push({reason:'readonly_query_owner_target',previous_group:structuredClone(old??null),previous_pending_review_sha256:sourceDigest(target.source_path_pending_review??null),proof:route.proof,quality_accepted:false});
  const sameQueue=sourceDigest(target.source_path_pending_review??null)===sourceDigest(report??null)&&sourceDigest(old?.groups??null)===sourceDigest(route.groups);
  target.source_path_pending_review=structuredClone(report) as typeof target.source_path_pending_review;
  target.source_path_repair_requested=true;target.status='blocked';target.failure='SOURCE_QUERY_OWNER_HANDOFF_PENDING';
  target.source_path_group_state={evidence_sha256:sourcePathRepairEvidenceKey(index,work,route.owner,report,sameQueue?old?.evidence_sha256:undefined),round,cursor:route.group_index,attempted:sameQueue?old!.attempted.filter(i=>i!==route.group_index):[],groups:structuredClone(route.groups),pass_attempts:0,native_progress:sameQueue?old?.native_progress??0:0,query_owner_queued:true};
  (work.query_owner_handoffs??=[]).push(route.proof);
  const at=regions.indexOf(target);work.repair_owner_cursor=regions[(at+regions.length-1)%regions.length]!.id;
 }else work.repair_owner_cursor=from.id;
 return route;
}
