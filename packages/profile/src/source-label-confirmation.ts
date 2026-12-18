import {createHash} from 'node:crypto';
import {readFile,writeFile,mkdir,readdir} from 'node:fs/promises';
import {dirname,join} from 'node:path';
import {z} from 'zod';
import {readReferenceImage} from '@cader/config';
import {sourceItemOwner} from './source-worklist.js';
import {sourcePathRepairEvidenceKey} from './source-path-refinement.js';
import {readQualityManifest} from './quality-store.js';
import type {ReferenceIndex} from '@cader/dsh-adapter';
import {sameObservedSourceLiteral,SOURCE_LABEL_REPORT_REVISION,SOURCE_LABEL_ORIENTATION_REVISION} from '@cader/dsh-adapter';

const inputSchema=z.object({bounds:z.tuple([z.number().int().nonnegative(),z.number().int().nonnegative(),z.number().int().positive(),z.number().int().positive()]),text:z.string().min(1).max(256),rotation:z.union([z.literal(0),z.literal(90),z.literal(180),z.literal(270)]),note:z.string().max(2000).optional(),supersedes:z.string().regex(/^[a-f0-9]{64}$/).optional()}).strict();
const hash=(v:unknown)=>createHash('sha256').update(JSON.stringify(v)).digest('hex');
export interface SourceLabelConfirmation {
 contract:'cader-source-label-confirmation/1';origin:'interactive-user-command';task_id:string;request_sha256:string;manifest_sha256:string;source_sha256:string;
 bounds:[number,number,number,number];text:string;rotation:0|90|180|270;raw_input:string;at:string;supersedes?:string;receipt_id:string;quality_accepted:false;not_ocr_success:true;
}
export interface SourceLabelConfirmationMembership {confirmation_id:string;source_sha256:string;index_sha256:string;ids:string[];kind:'current-source-index-observation';historical_membership_not_claimed:true;quality_accepted:false}
export function sourceLabelConfirmationMemberships(index:ReferenceIndex,facts:SourceLabelConfirmation[]):SourceLabelConfirmationMembership[]{
 const indexHash=hash(index);
 return facts.map(f=>{assertSourceLabelConfirmation(f);if(f.source_sha256!==index.source.sha256)throw Error('SOURCE_LABEL_CONFIRMATION_SOURCE_CHANGED');const paths=index.items.filter(i=>i.kind==='path'&&i.points.every(([x,y])=>x>=f.bounds[0]-1&&y>=f.bounds[1]-1&&x<=f.bounds[2]+1&&y<=f.bounds[3]+1));
 // Preserve path groups exactly. A Native-only observation must identify ONE
 // fully contained label; candidate lineage/ownership/purity still gate edits.
 const labels=paths.length?[]:index.items.filter(i=>i.kind==='text'&&i.bounds[0]>=f.bounds[0]-1&&i.bounds[1]>=f.bounds[1]-1&&i.bounds[2]<=f.bounds[2]+1&&i.bounds[3]<=f.bounds[3]+1);
 const ids=(paths.length?paths:labels.length===1?labels:[]).map(i=>i.id).sort();
 return{confirmation_id:f.receipt_id,source_sha256:f.source_sha256,index_sha256:indexHash,ids,kind:'current-source-index-observation',historical_membership_not_claimed:true,quality_accepted:false};});
}
export function pendingConfirmedSourceLabelOwner(index:ReferenceIndex,work:any){
 const facts:SourceLabelConfirmation[]=work.source_label_confirmations??[],retired=new Set(facts.map(f=>f.supersedes));
 for(const f of facts){assertSourceLabelConfirmation(f);if(f.source_sha256!==index.source.sha256||retired.has(f.receipt_id)||(work.source_label_revisions??[]).some((r:any)=>r.complete&&r.evidence.user_resolution?.confirmation_id===f.receipt_id))continue;
  const item=index.items.find(i=>i.kind==='path'&&['committed','verified'].includes(work.items[i.id]?.status)&&i.points.every(([x,y])=>x>=f.bounds[0]-1&&y>=f.bounds[1]-1&&x<=f.bounds[2]+1&&y<=f.bounds[3]+1));
  if(item)return 'source_tile_'+sourceItemOwner(index,item);
 }
 return undefined;
}
export function assertSourceLabelConfirmation(value:SourceLabelConfirmation){
 const {receipt_id,...body}=value??{};let input:z.infer<typeof inputSchema>;
 try{input=inputSchema.parse(JSON.parse(value.raw_input));}catch{throw Error('SOURCE_LABEL_CONFIRMATION_INVALID');}
 if(value.contract!=='cader-source-label-confirmation/1'||value.origin!=='interactive-user-command'||value.quality_accepted!==false||value.not_ocr_success!==true||!value.task_id||![value.source_sha256,value.request_sha256,value.manifest_sha256].every(s=>/^[a-f0-9]{64}$/.test(s))||!Number.isFinite(Date.parse(value.at))||hash(body)!==receipt_id||hash(input.bounds)!==hash(value.bounds)||input.text!==value.text||input.rotation!==value.rotation||input.supersedes!==value.supersedes||value.bounds[2]<=value.bounds[0]||value.bounds[3]<=value.bounds[1])throw Error('SOURCE_LABEL_CONFIRMATION_INVALID');
 return value;
}
export function matchingSourceLabelConfirmation(confirmations:SourceLabelConfirmation[],source:string,bounds:number[],membership?:{ids:readonly string[];memberships:SourceLabelConfirmationMembership[];index_sha256:string}){
 if(confirmations.length>256)throw Error('SOURCE_LABEL_CONFIRMATION_CAPACITY');
 for(const c of confirmations)assertSourceLabelConfirmation(c);
 const retired=new Set(confirmations.map(c=>c.supersedes).filter(Boolean));
 const sameGroup=(c:SourceLabelConfirmation)=>{
  if(!membership||!membership.ids.length||new Set(membership.ids).size!==membership.ids.length||bounds.length!==4||!bounds.every(Number.isFinite)||bounds.some((v,i)=>Math.abs(v-c.bounds[i]!)>8)||bounds[0]!>=c.bounds[2]||bounds[2]!<=c.bounds[0]||bounds[1]!>=c.bounds[3]||bounds[3]!<=c.bounds[1])return false;
  const observed=membership.memberships.find(m=>m.confirmation_id===c.receipt_id&&m.source_sha256===source&&m.index_sha256===membership.index_sha256&&m.kind==='current-source-index-observation'&&m.historical_membership_not_claimed===true&&m.quality_accepted===false);
  return Boolean(observed&&observed.ids.length<=63&&hash(observed.ids)===hash([...membership.ids].sort()));
 };
 const matches=confirmations.filter(c=>c.source_sha256===source&&(hash(c.bounds)===hash(bounds)||sameGroup(c))&&!retired.has(c.receipt_id));
 if(matches.length>1&&matches.some(c=>c.text!==matches[0]!.text||c.rotation!==matches[0]!.rotation))throw Error('SOURCE_LABEL_CONFIRMATION_CONFLICT');
 return matches.at(-1);
}
/** Source-only hint retirement, never a user confirmation or CAD acceptance.
 * A completed migration retires its raw path membership. Bind the later
 * consensus to those exact paths, so unrelated/new disagreements stay visible. */
function resolvedOrientationQuestion(work:any,rejection:any,ids:string[]){
 const old=rejection.evidence,prior=old?.attempts,box=old?.region_binding?.bounds,paths=old?.region_binding?.paths_sha256;
 const current=(e:any)=>e?.method==='source-label-source-region/5'&&e.report_schema_revision===SOURCE_LABEL_REPORT_REVISION&&e.orientation_revision===SOURCE_LABEL_ORIENTATION_REVISION;
 const sameIds=(value:any)=>Array.isArray(value)&&value.every((id:any)=>typeof id==='string')&&value.length===ids.length&&new Set(value).size===value.length&&hash([...value].sort())===hash([...ids].sort());
 if(!current(old)||!Array.isArray(ids)||!ids.every(id=>typeof id==='string')||!ids.length||ids.length>63||new Set(ids).size!==ids.length||!Array.isArray(prior)||prior.length!==2||prior.some((a:any)=>a.reading?.status!=='clear'||![0,90,180,270].includes(a.reading.rotation))||!sameObservedSourceLiteral(prior[0].reading.text,prior[1].reading.text)||prior[0].reading.rotation===prior[1].reading.rotation||!/^[a-f0-9]{64}$/.test(paths??'')||old.region_binding.source_sha256!==work.source_sha256)return false;
 return (work.source_label_revisions??[]).some((r:any)=>{
  const e=r.evidence,p=r.proposal,b=p?.bounds;
  if(r.complete!==true||r.quality_accepted!==false||r.unknown||r.integrity_failure||r.source_sha256!==work.source_sha256||!/^[a-f0-9]{64}$/.test(r.native_snapshot_sha256??'')||!sameIds(p?.ids)||r.target?.kind!=='text'||r.target.text!==p.text||!sameObservedSourceLiteral(p.text,prior[0].reading.text)||!prior.some((a:any)=>a.reading.rotation===p.rotation))return false;
  if(!Array.isArray(b)||b.length!==4||!b.every(Number.isFinite)||b[2]<=b[0]||b[3]<=b[1]||!Array.isArray(box)||box.length!==4||!box.every(Number.isFinite)||box[2]<=box[0]||box[3]<=box[1]||b.some((v:number,i:number)=>Math.abs(v-box[i])>8)||b[0]>=box[2]||b[2]<=box[0]||b[1]>=box[3]||b[3]<=box[1])return false;
  if(!current(e)||e.contract!=='cader-source-label-observation/1'||e.user_resolution||e.source_sha256!==work.source_sha256||e.proposal_sha256!==hash(p)||e.quality_accepted!==false||e.region_binding?.source_sha256!==work.source_sha256||e.region_binding.paths_sha256!==paths||e.region_binding.path_count!==ids.length||!Array.isArray(e.region_binding.bounds)||e.region_binding.bounds.length!==4||hash(e.region_binding.bounds)!==hash(b)||!Array.isArray(e.attempts)||e.attempts.length!==2||new Set(e.attempts.map((a:any)=>a.id)).size!==2)return false;
  return e.attempts.every((a:any)=>a.id&&a.reading?.status==='clear'&&a.reading.pure_text_region===true&&a.reading.exclusively_label===true&&!a.reading.candidates?.length&&sameObservedSourceLiteral(a.reading.text,p.text)&&a.reading.rotation===p.rotation&&sameIds(a.numeric_preview?.path_ids));
 });
}
export function pendingSourceLabelQuestions(work:any){
 const questions:any[]=[],seen=new Set<string>();
 for(const rejection of [...work?.source_label_rejections??[]].reverse()){
  const e=rejection.evidence,bounds=e?.region_binding?.bounds,readers=e?.attempts;
  if(rejection.source_sha256!==work.source_sha256||!Array.isArray(bounds)||bounds.length!==4||!Array.isArray(readers)||readers.length!==2||readers.some((a:any)=>a.reading?.pure_text_region!==true||a.reading?.exclusively_label!==true)||matchingSourceLabelConfirmation(work.source_label_confirmations??[],work.source_sha256,bounds,{ids:readers[0]?.numeric_preview?.path_ids??[],memberships:work.source_label_confirmation_memberships??[],index_sha256:work.index_sha256}))continue;
  const readIds=readers[0]?.numeric_preview?.path_ids??[];if(readIds.length&&(work.source_label_revisions??[]).some((r:any)=>r.complete&&r.source_sha256===work.source_sha256&&r.evidence?.user_resolution&&(work.source_label_confirmations??[]).some((f:SourceLabelConfirmation)=>f.receipt_id===r.evidence.user_resolution.confirmation_id)&&hash([...r.proposal.ids].sort())===hash([...readIds].sort())))continue;
  if(resolvedOrientationQuestion(work,rejection,readIds))continue;
  const spacingOnly=e.method==='source-label-source-region/5'&&e.report_schema_revision===SOURCE_LABEL_REPORT_REVISION&&e.orientation_revision===SOURCE_LABEL_ORIENTATION_REVISION&&readers.every((a:any)=>a.reading.status==='clear')&&sameObservedSourceLiteral(readers[0].reading.text,readers[1].reading.text);
  if((readers[0].reading.text===readers[1].reading.text||spacingOnly)&&readers[0].reading.rotation===readers[1].reading.rotation)continue;
  const key=hash(bounds);if(seen.has(key))continue;seen.add(key);
  questions.push({source_sha256:work.source_sha256,bounds,readings:readers.map((a:any)=>({text:a.reading.text,rotation:a.reading.rotation,status:a.reading.status})),question:'请确认此原图框中的准确文字和阅读方向；确认仅解决源事实，不是CAD或视觉通过。',reply_command:'/quality clarify '+JSON.stringify({bounds,text:'<请填写准确文字>',rotation:0}),quality_accepted:false});if(questions.length>=8)break;
 }
 return questions;
}
/** Called only by the explicit CLI user command, never registered as an Agent
 * tool. Original manifests/OCR/visual results are not rewritten. */
export async function recordSourceLabelConfirmation(workspace:string,manifest:string,value:unknown){
 const input=inputSchema.parse(value),{saved,raw}=await readQualityManifest(manifest),work=saved.progressive?.source_worklist;
 if(work?.active_batch||work?.pending_source_label||work?.pending_source_geometry||Object.values(work?.items??{}).some((s:any)=>s.pending_path_revision))throw Error('SOURCE_LABEL_CONFIRMATION_PREFIX_PENDING');
 if(!work||saved.quality_accepted||saved.phase==='complete'||!saved.reference_task?.image)throw Error('SOURCE_LABEL_CONFIRMATION_TASK_REQUIRED');
 const image=await readReferenceImage(workspace,saved.reference_task.image.path);
 if(createHash('sha256').update(image.data).digest('hex')!==work.source_sha256||input.bounds[2]<=input.bounds[0]||input.bounds[3]<=input.bounds[1]||input.bounds[2]>image.width||input.bounds[3]>image.height||Math.max(input.bounds[2]-input.bounds[0],input.bounds[3]-input.bounds[1])>512)throw Error('SOURCE_LABEL_CONFIRMATION_SOURCE_CHANGED');
 const current=await loadSourceLabelConfirmations(manifest,saved),prior:SourceLabelConfirmation[]=current.progressive.source_worklist.source_label_confirmations??[];
 const old=matchingSourceLabelConfirmation(prior,work.source_sha256,input.bounds);
 if(old&&old.text===input.text&&old.rotation===input.rotation&&!input.supersedes)return old;
 if(input.supersedes&&(!old||input.supersedes!==old.receipt_id)||old&&(old.text!==input.text||old.rotation!==input.rotation)&&input.supersedes!==old.receipt_id)throw Error('SOURCE_LABEL_CONFIRMATION_EXPLICIT_SUPERSESSION_REQUIRED');
 const body={contract:'cader-source-label-confirmation/1' as const,origin:'interactive-user-command' as const,task_id:saved.task_id as string,request_sha256:saved.request_sha256 as string,manifest_sha256:createHash('sha256').update(raw).digest('hex'),source_sha256:work.source_sha256 as string,bounds:input.bounds,text:input.text,rotation:input.rotation,raw_input:JSON.stringify(input),at:new Date().toISOString(),...input.supersedes?{supersedes:input.supersedes}:{},quality_accepted:false as const,not_ocr_success:true as const};
 const receipt={...body,receipt_id:hash(body)};assertSourceLabelConfirmation(receipt);
 if((await readQualityManifest(manifest)).raw!==raw)throw Error('SOURCE_LABEL_CONFIRMATION_TASK_CHANGED');
 const directory=join(dirname(manifest),'source-label-confirmations');await mkdir(directory,{recursive:true});
 await writeFile(join(directory,receipt.receipt_id+'.json'),JSON.stringify(receipt,null,2),{flag:'wx'});return receipt;
}
/** Same-source facts survive a reviewed cold fork. Their original user command
 * and original manifest hash remain provenance, never a copied OCR success. */
export async function loadSourceLabelConfirmations(manifest:string,saved:any){
 const work=saved.progressive?.source_worklist;if(!work)return saved;
 const directory=join(dirname(manifest),'source-label-confirmations');let names:string[]=[];
 try{names=(await readdir(directory)).filter(n=>/^[a-f0-9]{64}\.json$/.test(n));}catch(error){if((error as NodeJS.ErrnoException).code!=='ENOENT')throw error;}
 if(names.length>256)throw Error('SOURCE_LABEL_CONFIRMATION_CAPACITY');
 const facts:SourceLabelConfirmation[]=[...work.source_label_confirmations??[]];
 for(const name of names){const raw=await readFile(join(directory,name),'utf8');if(raw.length>16384)throw Error('SOURCE_LABEL_CONFIRMATION_INVALID');const receipt=assertSourceLabelConfirmation(JSON.parse(raw));if(name!==receipt.receipt_id+'.json')throw Error('SOURCE_LABEL_CONFIRMATION_INVALID');if(!facts.some(f=>f.receipt_id===receipt.receipt_id))facts.push(receipt);}
 for(const fact of facts)if(assertSourceLabelConfirmation(fact).source_sha256!==work.source_sha256||fact.request_sha256!==saved.request_sha256)throw Error('SOURCE_LABEL_CONFIRMATION_TASK_CHANGED');
 for(const fact of facts)matchingSourceLabelConfirmation(facts,work.source_sha256,fact.bounds);
 if(!facts.length)return saved;
 const result=structuredClone(saved),next=result.progressive.source_worklist;next.source_label_confirmations=facts;
 const sourceIndex=JSON.parse(await readFile(work.index_path,'utf8'));if(sourceIndex.source.sha256!==work.source_sha256)throw Error('SOURCE_LABEL_CONFIRMATION_SOURCE_CHANGED');
 next.source_label_confirmation_memberships=sourceLabelConfirmationMemberships(sourceIndex,facts);
 const applied=new Set<string>(next.source_label_confirmation_applied_ids??[]),fresh=facts.filter(f=>!applied.has(f.receipt_id)||next.source_label_confirmation_binding_revision!=='complete-source-membership/3');
 if(fresh.length){
  const index=JSON.parse(await readFile(work.index_path,'utf8'));
  if(index.source.sha256!==work.source_sha256)throw Error('SOURCE_LABEL_CONFIRMATION_SOURCE_CHANGED');
  for(const fact of fresh){
   const paths=index.items.filter((i:any)=>i.kind==='path'&&['committed','verified'].includes(next.items[i.id]?.status)&&(next.items[i.id]?.path_revision?.target??i).points.every(([x,y]:[number,number])=>x>=fact.bounds[0]-1&&x<=fact.bounds[2]+1&&y>=fact.bounds[1]-1&&y<=fact.bounds[3]+1));
   const owners=[...new Set<number>(paths.map((i:any)=>sourceItemOwner(index,i)))];
   for(const owner of owners){
    const region=result.progressive.regions.find((r:any)=>r.id==='source_tile_'+owner),view=index.tiles[owner].view;if(!region||fact.bounds[0]<view[0]||fact.bounds[1]<view[1]||fact.bounds[2]>view[2]||fact.bounds[3]>view[3])continue;
    const ids=paths.filter((i:any)=>sourceItemOwner(index,i)===owner).slice(0,16).map((i:any)=>i.id);if(!ids.length)continue;
    const scope={key:hash(ids),source_ids:ids,crop:{left:Math.max(view[0],fact.bounds[0]-8),top:Math.max(view[1],fact.bounds[1]-8),width:Math.min(view[2],fact.bounds[2]+8)-Math.max(view[0],fact.bounds[0]-8),height:Math.min(view[3],fact.bounds[3]+8)-Math.max(view[1],fact.bounds[1]-8)},defect:{type:'explicit_user_source_label_fact',confirmation_id:fact.receipt_id,quality_accepted:false}};
    const prior=region.source_path_group_state,groups=structuredClone(prior?.groups??[]);let cursor=groups.findIndex((g:any)=>g.key===scope.key);if(cursor<0){if(groups.length>=64)throw Error('SOURCE_LABEL_CONFIRMATION_REPAIR_GROUP_CAPACITY');cursor=groups.length;groups.push(scope);}else groups[cursor]=scope;
    (region.source_path_group_history??=[]).push({reason:'explicit_user_source_label_fact',confirmation_id:fact.receipt_id,previous_group:structuredClone(prior??null),not_ocr_success:true,quality_accepted:false});
    // A reviewed cold fork removes old-owner window evidence. Copying the old
    // group's key makes Scheduler discard this new bounded fact seed and fall
    // back to the complete source window. Bind to its CURRENT evidence epoch.
    region.source_path_group_state={...prior,round:prior?.round??result.round,evidence_sha256:sourcePathRepairEvidenceKey(index,next,owner,region.source_path_pending_review??region.window_review,prior?.evidence_sha256),groups,cursor,attempted:(prior?.attempted??[]).filter((n:number)=>n!==cursor),pass_attempts:prior?.pass_attempts??0,native_progress:prior?.native_progress??0};
    region.source_path_repair_requested=true;region.status='pending';region.failure=null;
   }
   applied.add(fact.receipt_id);
  }
 }
 next.source_label_confirmation_applied_ids=[...applied];next.source_label_confirmation_binding_revision='complete-source-membership/3';return result;
}
