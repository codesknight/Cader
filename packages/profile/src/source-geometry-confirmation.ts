import {createHash} from 'node:crypto';
import {readFile,writeFile,mkdir,readdir} from 'node:fs/promises';
import {dirname,join} from 'node:path';
import {z} from 'zod';
import {readReferenceImage} from '@cader/config';
import {scopedGeometryClassifications} from '@cader/dsh-adapter';
import type {SourceGeometryClassification,ReferenceIndex} from '@cader/dsh-adapter';
import {readQualityManifest} from './quality-store.js';
import {sourceItemOwner} from './source-worklist.js';
import {loadSourceLabelConfirmations} from './source-label-confirmation.js';
import {effectiveSourcePath,sourcePathRepairContext,sourcePathRepairEvidenceKey} from './source-path-refinement.js';
const GROUP_BINDING_REVISION='canonical-planning-seeds/2';
const FRAME_GOAL_ROUTING_REVISION='frame-goal-clearance/2';
const common={kind:z.literal('geometry'),bounds:z.tuple([z.number().int().nonnegative(),z.number().int().nonnegative(),z.number().int().positive(),z.number().int().positive()]),note:z.string().max(2000).optional()};
const inputSchema=z.discriminatedUnion('classification',[
 z.object({...common,classification:z.literal('nonliteral-graphic')}).strict(),
 z.object({...common,classification:z.literal('frame-outline-intent'),restoration:z.object({kind:z.literal('complete-frames'),expected_count:z.number().int().min(1).max(16),description:z.string().trim().min(1).max(1000)}).strict()}).strict(),
]);
const hash=(v:unknown)=>createHash('sha256').update(JSON.stringify(v)).digest('hex');
const overlaps=(a:number[],b:number[])=>a[0]!<b[2]!&&a[2]!>b[0]!&&a[1]!<b[3]!&&a[3]!>b[1]!;
export interface SourceGeometryConfirmation extends SourceGeometryClassification {
 contract:'cader-source-geometry-confirmation/1';origin:'interactive-user-command';task_id:string;request_sha256:string;manifest_sha256:string;raw_input:string;at:string;quality_accepted:false;not_source_observation:true;
}
export function assertSourceGeometryConfirmation(f:SourceGeometryConfirmation){
 let input:z.infer<typeof inputSchema>;try{input=inputSchema.parse(JSON.parse(f.raw_input));}catch{throw Error('SOURCE_GEOMETRY_CONFIRMATION_INVALID');}
 const {receipt_id,...body}=f;
 if(f.contract!=='cader-source-geometry-confirmation/1'||f.origin!=='interactive-user-command'||f.quality_accepted!==false||f.not_source_observation!==true||!f.task_id||![f.request_sha256,f.manifest_sha256].every(x=>/^[a-f0-9]{64}$/.test(x))||hash(body)!==receipt_id||hash(input.bounds)!==hash(f.bounds)||input.classification!==f.classification||!Number.isFinite(Date.parse(f.at)))throw Error('SOURCE_GEOMETRY_CONFIRMATION_INVALID');
 if(hash('restoration'in input?input.restoration:null)!==hash(f.restoration??null))throw Error('SOURCE_GEOMETRY_CONFIRMATION_INVALID');
 scopedGeometryClassifications([f],f.source_sha256,f.bounds);return f;
}
function assertNoTextConflict(work:any,f:SourceGeometryConfirmation){
 if(f.classification==='frame-outline-intent')return; // Frame intent never classifies or changes an enclosed label.
 const labels=work.source_label_confirmations??[],retired=new Set(labels.map((x:any)=>x.supersedes));
 if(labels.some((x:any)=>!retired.has(x.receipt_id)&&overlaps(x.bounds,f.bounds)))throw Error('SOURCE_GEOMETRY_CONFIRMATION_TEXT_CONFLICT');
}
/** Explicit user CLI lane only; never an Agent tool or write authorization. */
export async function recordSourceGeometryConfirmation(workspace:string,manifest:string,value:unknown){
 const input=inputSchema.parse(value),{saved,raw}=await readQualityManifest(manifest),work=saved.progressive?.source_worklist;
 if(work?.active_batch||work?.pending_source_label||work?.pending_source_geometry||Object.values(work?.items??{}).some((s:any)=>s.pending_path_revision))throw Error('SOURCE_GEOMETRY_CONFIRMATION_PREFIX_PENDING');
 if(!work||saved.quality_accepted||saved.phase==='complete'||!saved.reference_task?.image)throw Error('SOURCE_GEOMETRY_CONFIRMATION_TASK_REQUIRED');
 const image=await readReferenceImage(workspace,saved.reference_task.image.path);
 if(createHash('sha256').update(image.data).digest('hex')!==work.source_sha256||input.bounds[2]>image.width||input.bounds[3]>image.height)throw Error('SOURCE_GEOMETRY_CONFIRMATION_SOURCE_CHANGED');
 const current=await loadSourceGeometryConfirmations(manifest,await loadSourceLabelConfirmations(manifest,saved)),old=current.progressive.source_worklist.source_geometry_confirmations?.find((f:SourceGeometryConfirmation)=>hash(f.bounds)===hash(input.bounds)&&f.classification===input.classification);if(old){if(hash(old.restoration??null)!==hash('restoration'in input?input.restoration:null))throw Error('SOURCE_GEOMETRY_CONFIRMATION_CONFLICT');return old;}
 const body={contract:'cader-source-geometry-confirmation/1' as const,origin:'interactive-user-command' as const,task_id:saved.task_id,request_sha256:saved.request_sha256,manifest_sha256:createHash('sha256').update(raw).digest('hex'),source_sha256:work.source_sha256,bounds:input.bounds,classification:input.classification,...'restoration'in input?{restoration:input.restoration}:{},raw_input:JSON.stringify(input),at:new Date().toISOString(),quality_accepted:false as const,not_source_observation:true as const};
 const fact={...body,receipt_id:hash(body)};assertSourceGeometryConfirmation(fact);assertNoTextConflict(current.progressive.source_worklist,fact);
 if((await readQualityManifest(manifest)).raw!==raw)throw Error('SOURCE_GEOMETRY_CONFIRMATION_TASK_CHANGED');
 const directory=join(dirname(manifest),'source-geometry-confirmations');await mkdir(directory,{recursive:true});await writeFile(join(directory,fact.receipt_id+'.json'),JSON.stringify(fact,null,2),{flag:'wx'});return fact;
}
/** Retain original receipts and raw reader disagreements. Reopen an answered
 * source group once; never reset task use, Native state or prior acceptance. */
export async function loadSourceGeometryConfirmations(manifest:string,saved:any){
 const work=saved.progressive?.source_worklist;if(!work)return saved;
 let names:string[]=[];const directory=join(dirname(manifest),'source-geometry-confirmations');try{names=(await readdir(directory)).filter(n=>/^[a-f0-9]{64}\.json$/.test(n));}catch(e){if((e as NodeJS.ErrnoException).code!=='ENOENT')throw e;}
 const facts:SourceGeometryConfirmation[]=[...work.source_geometry_confirmations??[]];if(names.length>256||facts.length>256)throw Error('SOURCE_GEOMETRY_CONFIRMATION_CAPACITY');
 for(const name of names){const raw=await readFile(join(directory,name),'utf8');if(raw.length>16384)throw Error('SOURCE_GEOMETRY_CONFIRMATION_INVALID');const f=assertSourceGeometryConfirmation(JSON.parse(raw));if(name!==f.receipt_id+'.json')throw Error('SOURCE_GEOMETRY_CONFIRMATION_INVALID');if(!facts.some(x=>x.receipt_id===f.receipt_id))facts.push(f);}
 for(const f of facts){assertSourceGeometryConfirmation(f);if(f.source_sha256!==work.source_sha256||f.request_sha256!==saved.request_sha256)throw Error('SOURCE_GEOMETRY_CONFIRMATION_TASK_CHANGED');assertNoTextConflict(work,f);}
 if(!facts.length)return saved;if(facts.length>256)throw Error('SOURCE_GEOMETRY_CONFIRMATION_CAPACITY');
 const result=structuredClone(saved),next=result.progressive.source_worklist,index:ReferenceIndex=JSON.parse(await readFile(work.index_path,'utf8'));if(index.source.sha256!==work.source_sha256)throw Error('SOURCE_GEOMETRY_CONFIRMATION_SOURCE_CHANGED');
 const applied=new Set<string>(next.source_geometry_confirmation_applied_ids??[]);
 const migrate=next.source_geometry_confirmation_binding_revision!==GROUP_BINDING_REVISION;
 // Older readers could clear the planning flag from a raw-scan pass. Requeue
 // those already-confirmed frame goals once, without inventing a new receipt,
 // retrying a Native prefix or resetting the independent geometry migration cap.
 const migrateFrames=next.source_frame_goal_routing_revision!==FRAME_GOAL_ROUTING_REVISION;
 const needsRouting=(f:SourceGeometryConfirmation)=>migrate||!applied.has(f.receipt_id)||migrateFrames&&f.classification==='frame-outline-intent';
 if(facts.some(needsRouting)&&(work.active_batch||work.pending_source_label||work.pending_source_geometry||Object.values(work.items??{}).some((s:any)=>s.pending_path_revision)))throw Error('SOURCE_GEOMETRY_CONFIRMATION_PREFIX_PENDING');
 for(const f of facts){if(f.bounds[2]>index.source.width||f.bounds[3]>index.source.height)throw Error('SOURCE_GEOMETRY_CONFIRMATION_SOURCE_CHANGED');if(!needsRouting(f))continue;
  const paths=index.items.filter(i=>i.kind==='path'&&['committed','verified'].includes(next.items[i.id]?.status)&&effectiveSourcePath(index,i,next.items[i.id]).points.every(([x,y])=>x>=f.bounds[0]-1&&x<=f.bounds[2]+1&&y>=f.bounds[1]-1&&y<=f.bounds[3]+1));
  for(const owner of new Set(paths.map(i=>sourceItemOwner(index,i)))){const region=result.progressive.regions.find((r:any)=>r.id==='source_tile_'+owner),view=index.tiles[owner]!.view;if(!region)continue;
   const ids=paths.filter(i=>sourceItemOwner(index,i)===owner).map(i=>i.id);if(ids.length>63)throw Error('SOURCE_GEOMETRY_CONFIRMATION_REPAIR_GROUP_CAPACITY');if(!ids.length)continue;
   // Frame goal bounds are the actual target; the inspection entry separately
   // adds and labels context when needed. Do not promote padding to an edit ROI.
   const pad=f.classification==='frame-outline-intent'?0:32;
   const left=Math.max(view[0],f.bounds[0]-pad),top=Math.max(view[1],f.bounds[1]-pad),right=Math.min(view[2],f.bounds[2]+pad),bottom=Math.min(view[3],f.bounds[3]+pad);if(right<=left||bottom<=top)continue;
   const prior=region.source_path_group_state,groups:any[]=[],attempted:number[]=[];
   // Replace only this fact's derived groups; preserve the raw old checkpoint.
   for(const [n,g]of (prior?.groups??[]).entries()){
    if(g.defect?.type==='explicit_user_source_geometry_classification'&&g.defect.confirmation_id===f.receipt_id)continue;
    if(prior?.attempted?.includes(n))attempted.push(groups.length);groups.push(structuredClone(g));
   }
   const targets:number[]=[];
   // Bounded planning seeds, never a claim of complete geometry membership.
   // Each geometry query still resolves all intersecting Native-backed paths.
   for(let n=0;n<ids.length;n+=16){const seeds=ids.slice(n,n+16),scope={key:hash(seeds),source_ids:seeds,crop:{left,top,width:right-left,height:bottom-top},defect:{type:'explicit_user_source_geometry_classification',confirmation_id:f.receipt_id,quality_accepted:false}};
    let at=groups.findIndex(g=>g.key===scope.key);if(at<0){at=groups.length;groups.push(scope);}else groups[at]=scope;
    const oldAttempt=attempted.indexOf(at);if(oldAttempt>=0)attempted.splice(oldAttempt,1);targets.push(at);
   }
   if(groups.length>64)throw Error('SOURCE_GEOMETRY_CONFIRMATION_REPAIR_GROUP_CAPACITY');
   sourcePathRepairContext(index,next,owner,null,targets[0]!,[],groups);
   const evidence=sourcePathRepairEvidenceKey(index,next,owner,region.source_path_pending_review??region.window_review,prior?.evidence_sha256);
   (region.source_path_group_history??=[]).push({reason:migrateFrames&&applied.has(f.receipt_id)&&f.classification==='frame-outline-intent'?'frame_goal_clearance_routing_migration':'explicit_user_source_geometry_classification',binding_revision:GROUP_BINDING_REVISION,...f.classification==='frame-outline-intent'?{frame_goal_routing_revision:FRAME_GOAL_ROUTING_REVISION}:{},confirmation_id:f.receipt_id,previous_group:structuredClone(prior??null),quality_accepted:false});region.source_path_group_state={...prior,round:prior?.round??result.round,evidence_sha256:evidence,groups,cursor:targets[0],attempted,pass_attempts:prior?.pass_attempts??0,native_progress:prior?.native_progress??0};region.source_path_repair_requested=true;region.status='pending';region.failure=null;
  }applied.add(f.receipt_id);
 }
 next.source_geometry_confirmations=facts;next.source_geometry_confirmation_applied_ids=[...applied];next.source_geometry_confirmation_binding_revision=GROUP_BINDING_REVISION;if(facts.some(f=>f.classification==='frame-outline-intent'))next.source_frame_goal_routing_revision=FRAME_GOAL_ROUTING_REVISION;return result;
}
export function pendingSourceGeometryQuestions(work:any){
 const rows:any[]=[],seen=new Set<string>();for(const r of [...work?.source_geometry_rejections??[]].reverse()){
  const a=r.evidence?.attempts,b=r.bounds;if(r.source_sha256!==work.source_sha256||!Array.isArray(b)||b.length!==4||!Array.isArray(a)||a.length!==2||!a.every((x:any)=>x.reading?.source_region_observable===true&&x.reading?.source_blank===false)||!a.some((x:any)=>x.reading.contains_literal_text===true)||!a.some((x:any)=>x.reading.contains_literal_text===false))continue;
  const key=hash(b);if(seen.has(key)||(work.source_geometry_confirmations??[]).some((f:SourceGeometryConfirmation)=>f.classification==='nonliteral-graphic'&&f.source_sha256===r.source_sha256&&f.bounds[0]<=b[0]&&f.bounds[1]<=b[1]&&f.bounds[2]>=b[2]&&f.bounds[3]>=b[3]))continue;seen.add(key);
  rows.push({source_sha256:r.source_sha256,bounds:b,question:'此原图区域内短笔/交叉线是图形符号还是字面文字？确认只解决该源图区域的分类，不是CAD或验收通过。',reply_command:'/quality clarify '+JSON.stringify({kind:'geometry',bounds:b,classification:'nonliteral-graphic'}),quality_accepted:false});if(rows.length>=8)break;
 }return rows;
}
/** Prioritize an answered, unattempted group once; original Native prefixes
 * still take precedence in the Scheduler. No inference of repair completion. */
export function pendingConfirmedSourceGeometryOwner(regions:any[],work:any){
 const confirmed=new Set((work.source_geometry_confirmations??[]).map((f:SourceGeometryConfirmation)=>assertSourceGeometryConfirmation(f).receipt_id));
 return regions.find(r=>r.source_path_repair_requested&&r.source_path_group_state?.groups?.some((g:any,i:number)=>g.defect?.type==='explicit_user_source_geometry_classification'&&confirmed.has(g.defect.confirmation_id)&&!r.source_path_group_state.attempted?.includes(i)))?.id as string|undefined;
}
