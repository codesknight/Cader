import {matchingSourceLabelConfirmation,sourceLabelConfirmationMemberships} from './source-label-confirmation.js';
import type {SourceLabelConfirmation} from './source-label-confirmation.js';
import {assertSourceGeometryConfirmation} from './source-geometry-confirmation.js';
import {mkdir,readFile,writeFile} from 'node:fs/promises';
import {join} from 'node:path';
import {parseReferenceIndex,sourceLabelRegionBinding,sourceLabelOrientation,sameObservedSourceLiteral,SOURCE_LABEL_REPORT_REVISION,SOURCE_LABEL_ORIENTATION_REVISION,SOURCE_LABEL_CONTEXT_REVISION,sourceLabelOrientationContext} from '@cader/dsh-adapter';
import type {ReferenceIndex,SourceItem,SourceLabelProposal,SourceLabelEvidence} from '@cader/dsh-adapter';
import {sourceDigest,assertSourceWorklist,sourceItemOwner,sourceItemOperation,verifySourceCheckpoint,cadRequestDigest} from './source-worklist.js';
import type {SourceState,SourceWorklist,SourceTextInkProof} from './source-worklist.js';
import {effectiveSourcePath} from './source-path-refinement.js';
import type {CadOperationRecord} from './execution.js';

type Text=Extract<SourceItem,{kind:'text'}>;
type Leaf={tool:string;arguments:Record<string,unknown>};
type LabelRepairScope={tile:number;crop:{left:number;top:number;width:number;height:number};source_ids:readonly string[]};
/** Bounded rejection facts, never a smaller group's membership or source approval. */
export function sourceLabelQueryFeedback(error:unknown,canLocate:boolean){
 if(!(error instanceof Error)||error.message!=='SOURCE_LABEL_GROUP_CAPACITY_OR_INCOMPLETE')return undefined;
 const cause=error.cause as {path_count?:unknown;vertex_count?:unknown}|undefined;
 const paths=cause?.path_count,vertices=cause?.vertex_count;
 if(typeof paths!=='number'||typeof vertices!=='number'||!Number.isSafeInteger(paths)||!Number.isSafeInteger(vertices)||paths<0||vertices<0)return undefined;
 const reason=paths===0?'no-contained-paths':paths>63?'path-capacity':vertices>4096?'vertex-capacity':undefined;
 if(!reason)return undefined;
 return {membership_diagnostic:{contained_path_count:paths,contained_vertex_count:vertices,path_limit:63,vertex_limit:4096,reason,not_source_approval:true},
  ...canLocate?{next_readonly_action:{tool:'cader_locate_source_labels',arguments:{},purpose:'Inspect numeric ink/row hypotheses in the CURRENT repair area, then query ONE observed complete object again. Empty membership does not prove blank source; a capacity failure does not permit dropping paths, slicing a glyph or raising limits. Each child still needs complete membership, independent source readings and all original execution/acceptance gates.'}}:{}};
}
export function assertSourceLabelRepairScope(index:ReferenceIndex,b:number[],ids:readonly string[],scope:LabelRepairScope){
 const v=index.tiles[scope.tile]?.view,c=scope.crop;
 if(!v||b.length!==4||!b.every(Number.isFinite))throw Error('SOURCE_LABEL_OUTSIDE_REPAIR_SCOPE');
 const [left,top,right,bottom]=b as [number,number,number,number];
 if(left<0||top<0||right>=index.source.width||bottom>=index.source.height||right<=left||bottom<=top||Math.max(right-left,bottom-top)>512||left<v[0]||top<v[1]||right>v[2]||bottom>v[3]||left>=c.left+c.width||right<=c.left||top>=c.top+c.height||bottom<=c.top||!ids.some(id=>scope.source_ids.includes(id))||!ids.length||ids.some((id,n)=>{const item=index.items.find(i=>i.id===id);return !item||!['path','text'].includes(item.kind)||n===0&&sourceItemOwner(index,item)!==scope.tile;}))throw Error('SOURCE_LABEL_OUTSIDE_REPAIR_SCOPE');
}

/** Only a previously machine-generated, acknowledged label may be reread and
 * replaced. User-resolved ancestors and unrelated legacy Native text stay protected. */
function machineLabelHistory(work:SourceWorklist,id:string){
 const ids=new Set([id]),history:NonNullable<SourceWorklist['source_label_revisions']>=[];
 for(const r of [...work.source_label_revisions??[]].reverse())if(ids.has(r.target.id)){
  if(!r.complete||r.unknown||r.evidence.user_resolution)return;
  history.push(r);for(const p of r.prior)ids.add(p.item.id);
 }
 return history.length?history:undefined;
}

/** Query and dispatch share complete membership. Neighbor fragments are never
 * silently omitted: a cross-owner label must fit EVERY original owner view. */
export function sourceLabelGroup(index:ReferenceIndex,work:SourceWorklist,b:number[],scope:LabelRepairScope){
 assertSourceWorklist(index,work);
 if(b.length!==4||!b.every(Number.isFinite)||b[2]!<=b[0]!||b[3]!<=b[1]!)throw Error('SOURCE_LABEL_OUTSIDE_REPAIR_SCOPE');
 let items:SourceItem[]=index.items.filter((i):i is Extract<SourceItem,{kind:'path'}>=>i.kind==='path').map(i=>effectiveSourcePath(index,i,work.items[i.id]!)).filter(i=>i.points.every(([x,y])=>x>=b[0]!-1&&y>=b[1]!-1&&x<=b[2]!+1&&y<=b[3]!+1));
 if(!items.length){const texts=index.items.filter(i=>i.kind==='text'&&i.bounds[0]>=b[0]!-1&&i.bounds[1]>=b[1]!-1&&i.bounds[2]<=b[2]!+1&&i.bounds[3]<=b[3]!+1&&machineLabelHistory(work,i.id));if(texts.length===1)items=texts;}
 if(items.some(i=>!['committed','verified'].includes(work.items[i.id]!.status)||work.items[i.id]!.pending_path_revision))throw Error('SOURCE_LABEL_OWNED_PATH_REQUIRED');
 items.sort((a,z)=>Number(sourceItemOwner(index,z)===scope.tile)-Number(sourceItemOwner(index,a)===scope.tile));
 if(items.length<1||items.length>63||items.reduce((n,i)=>n+(i.kind==='path'?i.points.length:0),0)>4096)throw Error('SOURCE_LABEL_GROUP_CAPACITY_OR_INCOMPLETE',{cause:{path_count:items.length,vertex_count:items.reduce((n,i)=>n+(i.kind==='path'?i.points.length:0),0)}});
 // The same canonical validator also checks pending revisions, exact ownership,
 // complete membership and perception bounds; this is NOT a source reading.
 sourceLabelCandidate(index,work,{ids:items.map(i=>i.id),bounds:b as [number,number,number,number],text:'?',rotation:0},scope);
 return items;
}
export interface SourceLabelRevision {
 contract:'cader-source-label-revision/1';source_sha256:string;parent_index_sha256:string;parent_index_path:string;
 proposal:SourceLabelProposal;target:Text;target_state:SourceState;evidence:SourceLabelEvidence;
 prior:{item:SourceItem;state:SourceState}[];created_entity_id?:number;deleted_entity_ids:number[];
 operations:{operation_id:string;tool:string;request_arguments_sha256:string}[];
 complete:boolean;unknown?:boolean;quality_accepted:false;
 repair_round?:number;
}

/** A hypothesis about ONE source label, not permission or an OCR verdict. */
export function sourceLabelCandidate(index:ReferenceIndex,work:SourceWorklist,proposal:SourceLabelProposal,repairScope?:LabelRepairScope){
 assertSourceWorklist(index,work);const b=proposal?.bounds,ids=proposal?.ids;
 if(!b||b.length!==4||!b.every(Number.isFinite)||b[0]<0||b[1]<0||b[2]>=index.source.width||b[3]>=index.source.height||b[2]<=b[0]||b[3]<=b[1]||Math.max(b[2]-b[0],b[3]-b[1])>512||!Array.isArray(ids)||ids.length<1||ids.length>63||new Set(ids).size!==ids.length||typeof proposal.text!=='string'||!proposal.text.trim()||proposal.text.length>256||/[\r\n\u0000]/u.test(proposal.text)||![0,90,180,270].includes(proposal.rotation))throw Error('SOURCE_LABEL_CANDIDATE_INVALID');
 const paths=ids.map(id=>{const item=index.items.find(i=>i.id===id),s=work.items[id];if(!item||!s||!['committed','verified'].includes(s.status)||s.entity_ids.length!==1||s.pending_path_revision)throw Error('SOURCE_LABEL_OWNED_PATH_REQUIRED');if(item.kind==='text'){const history=ids.length===1&&machineLabelHistory(work,item.id);if(!history)throw Error('SOURCE_LABEL_OWNED_PATH_REQUIRED');if(history.length>=3)throw Error('SOURCE_LABEL_MIGRATION_LIMIT');if(item.bounds[0]<b[0]-1||item.bounds[1]<b[1]-1||item.bounds[2]>b[2]+1||item.bounds[3]>b[3]+1)throw Error('SOURCE_LABEL_PATH_OUTSIDE_BOX');return item;}if(item.kind!=='path')throw Error('SOURCE_LABEL_OWNED_PATH_REQUIRED');const path=effectiveSourcePath(index,item,s);if(path.points.some(([x,y])=>x<b[0]-1||y<b[1]-1||x>b[2]+1||y>b[3]+1))throw Error('SOURCE_LABEL_PATH_OUTSIDE_BOX');return path;});
 if(paths.reduce((n,p)=>n+(p.kind==='path'?p.points.length:0),0)>4096)throw Error('SOURCE_LABEL_SCOPE_INVALID');
 // Protect confirmed graphic members, not neighboring overlapping boxes.
 // This shared gate runs on both read-only proposals and Native dispatch.
 for(const fact of work.source_geometry_confirmations??[]){
  assertSourceGeometryConfirmation(fact);
  if(fact.source_sha256!==index.source.sha256)throw Error('SOURCE_GEOMETRY_CONFIRMATION_SOURCE_CHANGED');
  if(fact.classification==='frame-outline-intent')continue;
  if(paths.some(p=>p.kind==='path'?p.points.every(([x,y])=>x>=fact.bounds[0]-1&&x<=fact.bounds[2]+1&&y>=fact.bounds[1]-1&&y<=fact.bounds[3]+1):p.bounds[0]>=fact.bounds[0]-1&&p.bounds[1]>=fact.bounds[1]-1&&p.bounds[2]<=fact.bounds[2]+1&&p.bounds[3]<=fact.bounds[3]+1))throw Error('SOURCE_LABEL_EXPLICIT_GRAPHIC_PROTECTED');
 }
 const owner=sourceItemOwner(index,paths[0]!);
 const owners=new Set(paths.map(i=>sourceItemOwner(index,i)));
 if(owners.size>1&&[...owners].some(o=>{const v=index.tiles[o]!.view;return b[0]<v[0]||b[1]<v[1]||b[2]>v[2]||b[3]>v[3];}))throw Error('SOURCE_LABEL_CROSS_OWNER_VIEW_REQUIRED');
 if(repairScope)assertSourceLabelRepairScope(index,b,ids,repairScope);
 if(paths[0]?.kind==='text'&&index.items.some(i=>!ids.includes(i.id)&&['committed','verified'].includes(work.items[i.id]!.status)&&i.bounds[0]>=b[0]-1&&i.bounds[1]>=b[1]-1&&i.bounds[2]<=b[2]+1&&i.bounds[3]<=b[3]+1))throw Error('SOURCE_LABEL_GROUP_INCOMPLETE');
 const omitted=index.items.filter(i=>i.kind==='path'&&!ids.includes(i.id)&&['committed','verified'].includes(work.items[i.id]!.status)).some(i=>effectiveSourcePath(index,i as Extract<SourceItem,{kind:'path'}>,work.items[i.id]!).points.every(([x,y])=>x>=b[0]-1&&y>=b[1]-1&&x<=b[2]+1&&y<=b[3]+1));
 if(omitted)throw Error('SOURCE_LABEL_GROUP_INCOMPLETE');
 const target:Text={id:'label_'+sourceDigest({source:index.source.sha256,proposal}).slice(0,32),kind:'text',status:'proposal',bounds:[...b],text:proposal.text,quad:[[b[0],b[1]],[b[2],b[1]],[b[2],b[3]],[b[0],b[3]]],score:0,alternatives:[]};
 const view=index.tiles[owner]!.view;
 if(b[0]<view[0]||b[1]<view[1]||b[2]>view[2]||b[3]>view[3])throw Error('SOURCE_LABEL_TARGET_OUTSIDE_OWNER_VIEW');
 // Imported fragments may carry their component's explicit administrative
 // owner point in an overlapping view. A new text box must preserve that
 // ownership, rather than silently reallocating it by its own centre.
 // Leave legacy same-owner targets byte-identical for prefix recovery.
 if(sourceItemOwner(index,target)!==owner){
  const first=paths[0]!;target.owner_point=first.owner_point?[...first.owner_point]:[(first.bounds[0]+first.bounds[2])/2,(first.bounds[1]+first.bounds[3])/2];
 }
 if(index.items.some(i=>i.id===target.id)||sourceItemOwner(index,target)!==owner)throw Error('SOURCE_LABEL_TARGET_OWNER_INVALID');
 return {target,paths};
}

export function sourceLabelSpacingRecheck(index:ReferenceIndex,proposal:SourceLabelProposal,e:SourceLabelEvidence,paths:SourceItem[],confirmations:SourceLabelConfirmation[]=[]){
 if(e?.user_resolution||!Array.isArray(e?.attempts)||!e.attempts.some(a=>a.reading?.text!==proposal.text)||e.attempts.some(a=>a.reading?.status!=='clear'||!sameObservedSourceLiteral(a.reading.text,proposal.text)))return false;
 try{assertSourceLabelEvidence(index,proposal,e,paths,confirmations);return true;}catch{return false;}
}
export function assertSourceLabelEvidence(index:ReferenceIndex,proposal:SourceLabelProposal,e:SourceLabelEvidence,paths?:SourceItem[],confirmations:SourceLabelConfirmation[]=[]){
 const confirmation=matchingSourceLabelConfirmation(confirmations,index.source.sha256,proposal.bounds,{ids:proposal.ids,memberships:sourceLabelConfirmationMemberships(index,confirmations),index_sha256:sourceDigest(index)});
 const confirmed=Boolean(confirmation&&e.user_resolution?.source==='explicit_user_confirmation'&&confirmation.receipt_id===e.user_resolution.confirmation_id&&confirmation.text===proposal.text&&confirmation.rotation===proposal.rotation);
 const literalMatches=(reading:{text:unknown;pure_text_region?:boolean})=>reading.text===proposal.text||e.method==='source-label-source-region/5'&&e.report_schema_revision===SOURCE_LABEL_REPORT_REVISION&&e.orientation_revision===SOURCE_LABEL_ORIENTATION_REVISION&&reading.pure_text_region===true&&sameObservedSourceLiteral(reading.text,proposal.text);
 if((e?.user_resolution||confirmation)&&!confirmed)throw Error('SOURCE_LABEL_USER_CONFIRMATION_REQUIRED');
 if(confirmed&&(e.method!=='source-label-source-region/5'||e.report_schema_revision!==SOURCE_LABEL_REPORT_REVISION||e.orientation_revision!==SOURCE_LABEL_ORIENTATION_REVISION))throw Error('SOURCE_LABEL_USER_MEMBERSHIP_PROOF_REQUIRED');
 if(e?.context_revision!==undefined&&e.context_revision!==SOURCE_LABEL_CONTEXT_REVISION)throw Error('SOURCE_LABEL_REGION_PROOF_REQUIRED');
 if(e?.orientation_revision!==undefined&&(e.orientation_revision!==SOURCE_LABEL_ORIENTATION_REVISION||e.method!=='source-label-source-region/5'||e.report_schema_revision!==SOURCE_LABEL_REPORT_REVISION))throw Error('SOURCE_LABEL_REGION_PROOF_REQUIRED');
 if(e?.report_schema_revision!==undefined&&(e.report_schema_revision!==SOURCE_LABEL_REPORT_REVISION||!Array.isArray(e.attempts)||e.attempts.some(a=>a.reading.candidates?.length)))throw Error('SOURCE_LABEL_INDEPENDENT_PROOF_REQUIRED');
 if(e?.contract!=='cader-source-label-observation/1'||e.source_sha256!==index.source.sha256||e.proposal_sha256!==sourceDigest(proposal)||e.quality_accepted!==false||e.method!==undefined&&!['source-label-context/2','source-label-path-preview/3','source-label-pure-region/4','source-label-source-region/5'].includes(e.method)||!Array.isArray(e.attempts)||e.attempts.length!==2||new Set(e.attempts.map(a=>a.id)).size!==2||e.attempts.some(a=>!a.id||a.reading.exclusively_label!==true||(confirmed?(a.reading.status==='reject'||a.reading.pure_text_region!==true):(a.reading.status!=='clear'||!literalMatches(a.reading)||a.reading.rotation!==proposal.rotation))))throw Error('SOURCE_LABEL_INDEPENDENT_PROOF_REQUIRED');
 if(e.method==='source-label-pure-region/4'||e.method==='source-label-source-region/5'){
  let valid=false;
  try{
   const binding=paths&&sourceLabelRegionBinding(index.source.sha256,proposal,paths);
   valid=Boolean(binding&&e.region_binding&&sourceDigest(e.region_binding)===sourceDigest(binding)&&e.attempts.every((a,i)=>{
    const r=a.reading,preview=a.numeric_preview,b=proposal.bounds,pad=i===0?3:1,left=Math.max(0,Math.floor(b[0])-pad),top=Math.max(0,Math.floor(b[1])-pad),crop={left,top,width:Math.min(index.source.width,Math.ceil(b[2])+pad)-left,height:Math.min(index.source.height,Math.ceil(b[3])+pad)-top};
    const nativeText=paths!.length===1&&paths![0]!.kind==='text';
    const orientationContext=sourceLabelOrientationContext(index.source,b);
    if(e.context_revision===SOURCE_LABEL_CONTEXT_REVISION&&sourceDigest(a.orientation_context_view??null)!==sourceDigest(orientationContext??null))return false;
    if(nativeText){if(e.method!=='source-label-source-region/5'||e.orientation_revision!==SOURCE_LABEL_ORIENTATION_REVISION||e.context_revision!==SOURCE_LABEL_CONTEXT_REVISION||preview!==undefined)return false;}
    else if(e.method==='source-label-source-region/5'&&preview?.supplied_to_reader!==false)return false;
    if(!r.pure_text_region||!r.orientation_view||(!r.baseline_direction?!confirmed:r.rotation!==sourceLabelOrientation(r.baseline_direction,r.orientation_view))||sourceDigest(a.view.crop)!==sourceDigest(crop)||a.view.display_scale!==Math.min(8,Math.max(1,Math.ceil(768/Math.max(crop.width,crop.height))))||!nativeText&&(preview?.source_sha256!==index.source.sha256||preview.paths_sha256!==binding!.paths_sha256||sourceDigest(preview.path_ids)!==sourceDigest(paths!.map(p=>p.id))))return false;
    if(e.orientation_revision===SOURCE_LABEL_ORIENTATION_REVISION){const vertical=b[3]-b[1]>b[2]-b[0];if(r.orientation_view!==(vertical?'READING_90':'BASE')||(a.reading_views?.length??0)!==(vertical?1:0))return false;}
    if(r.orientation_view==='BASE')return true;
    const v=a.reading_views?.find(v=>v.id===r.orientation_view),rotation=r.orientation_view==='READING_90'?90:270;
    return Boolean(v&&v.source_sha256===index.source.sha256&&/^[a-f0-9]{64}$/.test(v.view_sha256)&&v.view.rotation===rotation&&sourceDigest(v.view.crop)===sourceDigest(crop)&&v.view.display_scale===a.view.display_scale&&v.width===crop.height*a.view.display_scale&&v.height===crop.width*a.view.display_scale);
   }));
  }catch{valid=false;}
  if(!valid)throw Error('SOURCE_LABEL_REGION_PROOF_REQUIRED');
 }
}

/** Intermediate projection is only exact Native consistency. It removes ONLY
 * ACK-deleted IDs and adds ONLY the acknowledged new target. No source facts
 * or visual verdicts are silently promoted while the Patch is incomplete. */
export function sourceLabelProjection(index:ReferenceIndex,work:SourceWorklist){
 const r=work.pending_source_label;
 if(!r||r.unknown||r.source_sha256!==index.source.sha256||r.parent_index_sha256!==work.index_sha256||r.parent_index_path!==work.index_path)throw Error('SOURCE_LABEL_PENDING_BINDING_INVALID');
 const candidate=sourceLabelCandidate(index,work,r.proposal);assertSourceLabelEvidence(index,r.proposal,r.evidence,candidate.paths,work.source_label_confirmations);
 const oldIds=r.prior.map(p=>p.state.entity_ids[0]!);
 if(sourceDigest(candidate.target)!==sourceDigest(r.target)||r.target_state.text!==r.proposal.text||r.target_state.rotation!==r.proposal.rotation||sourceDigest(r.prior.map(p=>p.item.id))!==sourceDigest(r.proposal.ids)||r.prior.some(p=>sourceDigest(work.items[p.item.id])!==sourceDigest(p.state)||sourceDigest(index.items.find(i=>i.id===p.item.id))!==sourceDigest(p.item))||new Set(r.deleted_entity_ids).size!==r.deleted_entity_ids.length||r.deleted_entity_ids.some(id=>!oldIds.includes(id))||r.created_entity_id!==undefined&&(!Number.isSafeInteger(r.created_entity_id)||r.created_entity_id<=0||Object.values(work.items).some(s=>s.entity_ids.includes(r.created_entity_id!))))throw Error('SOURCE_LABEL_PENDING_TARGET_CHANGED');
 const retired=new Set(r.prior.filter(p=>r.deleted_entity_ids.includes(p.state.entity_ids[0]!)).map(p=>p.item.id));
 const projected={...index,items:[...index.items.filter(i=>!retired.has(i.id)),...r.created_entity_id?[r.target]:[]]},states={...work.items};for(const id of retired)delete states[id];
 if(r.created_entity_id)states[r.target.id]={...r.target_state,entity_ids:[r.created_entity_id],status:'committed'};
 const {pending_source_label:_pending,...plain}=work;
 return {index:projected,work:{...plain,index_sha256:sourceDigest(projected),items:states} as SourceWorklist};
}

export function prepareSourceLabelRevision(index:ReferenceIndex,work:SourceWorklist,proposal:SourceLabelProposal,evidence:SourceLabelEvidence,ink:SourceTextInkProof|undefined,entities:Record<string,any>[],root:string,mark:number,capacity:number){
 assertSourceWorklist(index,work);if(work.active_batch||!root||Object.values(work.items).some(s=>s.status==='unknown'))throw Error('SOURCE_LABEL_EXECUTION_STATE_INVALID');
 let r=work.pending_source_label;
 if(r){
  if(r.complete||r.unknown||sourceDigest(r.proposal)!==sourceDigest(proposal))throw Error('SOURCE_LABEL_PENDING_TARGET_CHANGED');
  const projection=sourceLabelProjection(index,work);if(!verifySourceCheckpoint(projection.index,projection.work,entities).ok)throw Error('SOURCE_LABEL_PREFIX_NATIVE_MISMATCH');
 }else{
  const {target,paths}=sourceLabelCandidate(index,work,proposal);if(paths[0]?.kind==='text'&&(evidence.method!=='source-label-source-region/5'||evidence.orientation_revision!==SOURCE_LABEL_ORIENTATION_REVISION||evidence.context_revision!==SOURCE_LABEL_CONTEXT_REVISION))throw Error('SOURCE_LABEL_REGION_PROOF_REQUIRED');if(paths[0]?.kind==='text'&&proposal.text===(work.items[paths[0].id]!.text??paths[0].text)&&proposal.rotation===(work.items[paths[0].id]!.rotation??0))throw Error('SOURCE_LABEL_LITERAL_ALREADY_MATCHES');assertSourceLabelEvidence(index,proposal,evidence,paths,work.source_label_confirmations);
  if(evidence.report_schema_revision===SOURCE_LABEL_REPORT_REVISION&&(!ink||ink.proposal.status!=='clear'))throw Error('SOURCE_LABEL_REGION_INK_PROOF_REQUIRED');
  if(!verifySourceCheckpoint(index,work,entities).ok||Object.values(work.items).some(s=>s.pending_path_revision))throw Error('SOURCE_LABEL_NATIVE_PRECONDITION');
  const target_state:SourceState={status:'accepted',entity_ids:[],operation_ids:[],rotation:proposal.rotation,text:proposal.text,...ink?{initial_typography:ink}:{},source_evidence:{kind:'independent-source-label-revision',source_sha256:index.source.sha256,evidence_sha256:sourceDigest(evidence),quality_accepted:false}};
  // Validate the existing ink proof/fit-box implementation before dispatch.
  sourceItemOperation(index,target,target_state);
  r={contract:'cader-source-label-revision/1',source_sha256:index.source.sha256,parent_index_sha256:work.index_sha256,parent_index_path:work.index_path,proposal:structuredClone(proposal),target,target_state,evidence:structuredClone(evidence),prior:proposal.ids.map(id=>({item:structuredClone(index.items.find(i=>i.id===id)!),state:structuredClone(work.items[id]!)})),deleted_entity_ids:[],operations:[],complete:false,quality_accepted:false};
 }
 const operations:Leaf[]=[...r.created_entity_id?[]:[sourceItemOperation(index,r.target,r.target_state)],...r.prior.filter(p=>!r!.deleted_entity_ids.includes(p.state.entity_ids[0]!)).map(p=>({tool:'mcp__autocad__delete_entity',arguments:{object_id:p.state.entity_ids[0]!}}))];
 if(operations.length>capacity)throw Error('SOURCE_LABEL_PATCH_CAPACITY');
 work.pending_source_label=r;work.active_batch={root_call_id:root,ids:[...proposal.ids],operation_mark:mark,mode:'refine-source-label',arguments_sha256:operations.map(o=>cadRequestDigest(o.tool,o.arguments)),label_operations:operations};
 return {operations};
}

export function reconcileSourceLabelRevision(work:SourceWorklist,operations:CadOperationRecord[]){
 const b=work.active_batch,r=work.pending_source_label;if(b?.mode!=='refine-source-label'||!b.label_operations||!r)throw Error('SOURCE_LABEL_PENDING_STATE_MISSING');
 const fail=(code:string):never=>{r.unknown=true;for(const p of r.prior)work.items[p.item.id]!.status='unknown';throw Error(code);};
 for(const [i,leaf]of b.label_operations.entries()){
  const rows=operations.filter(o=>o.tool_call_id===`${b.root_call_id}:patch:${i}`);if(rows.length>1)fail('SOURCE_LABEL_DUPLICATE_LEAF');const op=rows[0];if(!op)break;
  if(op.request_arguments_sha256!==b.arguments_sha256[i]||op.tool.split('__').at(-1)!==leaf.tool.split('__').at(-1))fail('SOURCE_LABEL_ARGUMENT_BINDING_INVALID');
  if(r.operations.some(p=>p.operation_id===op.operation_id))continue;
  if(['unknown','committed_observation_failed'].includes(op.outcome)){r.unknown=true;for(const p of r.prior)work.items[p.item.id]!.status='unknown';return;}
  if(op.outcome!=='committed')break;
  const receipt=op.execution_receipt,a=receipt?.affected_entities;if(receipt?.native_acknowledged!==true||receipt.status!=='succeeded'||!a||a.complete!==true)fail('SOURCE_LABEL_ACK_REQUIRED');
  if(leaf.tool.endsWith('__draw_text')){
   if(r.created_entity_id||op.created_entity_ids?.length!==1||!Number.isSafeInteger(op.created_entity_ids[0])||op.created_entity_ids[0]!<=0||Object.values(work.items).some(s=>s.entity_ids.includes(op.created_entity_ids![0]!))||sourceDigest(a!.created.map(Number))!==sourceDigest(op.created_entity_ids)||a!.deleted.length||a!.modified.length)fail('SOURCE_LABEL_CREATE_RECEIPT_INVALID');
   r.created_entity_id=op.created_entity_ids![0]!;
  }else{
   const id=leaf.arguments.object_id as number;if(!r.created_entity_id||!r.prior.some(p=>p.state.entity_ids[0]===id)||r.deleted_entity_ids.includes(id)||sourceDigest(a!.deleted.map(Number))!==sourceDigest([id])||a!.created.length||a!.modified.length)fail('SOURCE_LABEL_DELETE_RECEIPT_INVALID');r.deleted_entity_ids.push(id);
  }
  r.operations.push({operation_id:op.operation_id,tool:leaf.tool,request_arguments_sha256:op.request_arguments_sha256!});
 }
 r.complete=Boolean(r.created_entity_id)&&r.deleted_entity_ids.length===r.prior.length;
}

/** Commit a NEW immutable hypothesis index only after every real receipt and
 * full Native read agree. Retired source states remain explicit provenance. */
export async function finalizeSourceLabelRevision(index:ReferenceIndex,work:SourceWorklist,entities:Record<string,any>[],directory:string){
 const r=work.pending_source_label;if(!r||!r.complete||r.unknown)throw Error('SOURCE_LABEL_COMPLETE_ACK_REQUIRED');
 const projected=sourceLabelProjection(index,work);if(!verifySourceCheckpoint(projected.index,projected.work,entities).ok)throw Error('SOURCE_LABEL_FINAL_NATIVE_MISMATCH');
 const oldIds=new Set(r.prior.map(p=>p.item.id)),next=parseReferenceIndex({...index,engine:{...index.engine,source_label_parent:{path:work.index_path,sha256:work.index_sha256},source_label_revision_sha256:sourceDigest(r),annotation_blocks:[...((index.engine.annotation_blocks??[])as any[]),{bounds:r.target.bounds}]},items:[...index.items.filter(i=>!oldIds.has(i.id)),r.target]},index.source),sha=sourceDigest(next),folder=join(directory,'source-label-index-migrations'),path=join(folder,sha+'.json');await mkdir(folder,{recursive:true});
 try{await writeFile(path,JSON.stringify(next),{flag:'wx'});}catch(error){if((error as NodeJS.ErrnoException).code!=='EEXIST'||sourceDigest(JSON.parse(await readFile(path,'utf8')))!==sha)throw error;}
 const migration={...structuredClone(r),index_path:path,index_sha256:sha,native_snapshot_sha256:sourceDigest(entities)};
 for(const id of oldIds)delete work.items[id];work.items[r.target.id]={...structuredClone(r.target_state),entity_ids:[r.created_entity_id!],operation_ids:r.operations.map(o=>o.operation_id),status:'committed'};
 (work.source_label_revisions??=[]).push(migration);work.index_path=path;work.index_sha256=sha;delete work.pending_source_label;work.active_batch=null;
 work.pending_review_ids=[...new Set([...(work.pending_review_ids??[]).filter(id=>!oldIds.has(id)),r.target.id])];Object.assign(index,next);return migration;
}
