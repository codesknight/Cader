import {createHash}from'node:crypto';
import {readFile,writeFile,mkdir,readdir}from'node:fs/promises';
import {dirname,join}from'node:path';
import {z}from'zod';
import {readReferenceImage}from'@cader/config';
import {readQualityManifest}from'./quality-store.js';
const inputSchema=z.object({kind:z.literal('fidelity'),mode:z.enum(['engineering','source-appearance']),note:z.string().max(2000).optional(),supersedes:z.string().regex(/^[a-f0-9]{64}$/).optional()}).strict();
const hash=(v:unknown)=>createHash('sha256').update(JSON.stringify(v)).digest('hex');
export interface SourceFidelityConfirmation{
 contract:'cader-source-fidelity-confirmation/1';origin:'interactive-user-command';task_id:string;request_sha256:string;manifest_sha256:string;source_sha256:string;
 mode:'engineering'|'source-appearance';raw_input:string;at:string;supersedes?:string;receipt_id:string;quality_accepted:false;criteria_only:true;not_source_observation:true;
}
export function assertSourceFidelityConfirmation(f:SourceFidelityConfirmation){
 let input:z.infer<typeof inputSchema>;try{input=inputSchema.parse(JSON.parse(f.raw_input));}catch{throw Error('SOURCE_FIDELITY_CONFIRMATION_INVALID');}
 const {receipt_id,...body}=f;
 if(f.contract!=='cader-source-fidelity-confirmation/1'||f.origin!=='interactive-user-command'||f.quality_accepted!==false||f.criteria_only!==true||f.not_source_observation!==true||!f.task_id||![f.source_sha256,f.request_sha256,f.manifest_sha256].every(s=>/^[a-f0-9]{64}$/.test(s))||!Number.isFinite(Date.parse(f.at))||hash(body)!==receipt_id||input.mode!==f.mode||input.supersedes!==f.supersedes)throw Error('SOURCE_FIDELITY_CONFIRMATION_INVALID');
 return f;
}
export function activeSourceFidelityConfirmation(facts:readonly SourceFidelityConfirmation[]=[]){
 if(facts.length>16)throw Error('SOURCE_FIDELITY_CONFIRMATION_CAPACITY');for(const f of facts)assertSourceFidelityConfirmation(f);
 const retired=new Set(facts.map(f=>f.supersedes).filter(Boolean));
 if([...retired].some(id=>!facts.some(f=>f.receipt_id===id)))throw Error('SOURCE_FIDELITY_CONFIRMATION_LINEAGE_INVALID');
 const active=facts.filter(f=>!retired.has(f.receipt_id));if(active.length>1)throw Error('SOURCE_FIDELITY_CONFIRMATION_CONFLICT');return active[0];
}
export function sourceFidelityDescription(mode:'engineering'|'source-appearance'){
 return mode==='engineering'?'用户明确要求按工程内容与可读性验收：元件/符号含义、准确文字/大小写/数值/单位、连接、相对布局、可读性，以及所有明确指定的尺寸、颜色、风格和已确认闭框仍必须满足。漏线、错连、错字、压线、越格、遮挡和不可读不得豁免。仅未指定的字体、轻微字距及线宽差异，在不改变含义、不遮挡或重叠且保持可读时属于建议项，可在checklist.evidence如实记录，不应单独造成fail/uncertain；真正必需条件未满足仍须fail/uncertain。此确认不是源图读数、写权限或验收通过。':'用户明确要求按原图外观验收；核对全部可见符号、准确文字数值、连接、布局和必要外观。保持已指定条件；抗锯齿和源像素矢量近似不等于缺失。真正缺陷fail、必要条件不明uncertain，不得为完成任务强制通过。此确认不授予写入或验收。';
}
function settled(saved:any){const w=saved.progressive?.source_worklist;return !saved.execution?.frozen&&!saved.execution?.session_counts?.unknown&&!w?.active_batch&&!w?.pending_source_label&&!w?.pending_source_geometry&&!Object.values(w?.items??{}).some((s:any)=>s.pending_path_revision);}
/** Privileged user CLI lane only. A criterion amendment never edits Native,
 * original manifests, task counters, source truth or an acceptance verdict. */
export async function recordSourceFidelityConfirmation(workspace:string,manifest:string,value:unknown){
 const input=inputSchema.parse(value),{saved,raw}=await readQualityManifest(manifest),work=saved.progressive?.source_worklist;
 if(!work||saved.quality_accepted||saved.phase==='complete'||!saved.reference_task?.image)throw Error('SOURCE_FIDELITY_CONFIRMATION_TASK_REQUIRED');
 if(!settled(saved))throw Error('SOURCE_FIDELITY_CONFIRMATION_UNSETTLED');
 const image=await readReferenceImage(workspace,saved.reference_task.image.path);if(createHash('sha256').update(image.data).digest('hex')!==work.source_sha256)throw Error('SOURCE_FIDELITY_CONFIRMATION_SOURCE_CHANGED');
 const current=await loadSourceFidelityConfirmations(manifest,saved),prior=current.progressive.source_worklist.source_fidelity_confirmations??[],old=activeSourceFidelityConfirmation(prior);
 if(old?.mode===input.mode){if(input.supersedes&&input.supersedes!==old.receipt_id)throw Error('SOURCE_FIDELITY_CONFIRMATION_EXPLICIT_SUPERSESSION_REQUIRED');return old;}
 if(input.supersedes!==old?.receipt_id)throw Error('SOURCE_FIDELITY_CONFIRMATION_EXPLICIT_SUPERSESSION_REQUIRED');
 const body={contract:'cader-source-fidelity-confirmation/1' as const,origin:'interactive-user-command' as const,task_id:saved.task_id,request_sha256:saved.request_sha256,manifest_sha256:createHash('sha256').update(raw).digest('hex'),source_sha256:work.source_sha256,mode:input.mode,raw_input:JSON.stringify(input),at:new Date().toISOString(),...input.supersedes?{supersedes:input.supersedes}:{},quality_accepted:false as const,criteria_only:true as const,not_source_observation:true as const};
 const fact={...body,receipt_id:hash(body)};assertSourceFidelityConfirmation(fact);
 if((await readQualityManifest(manifest)).raw!==raw)throw Error('SOURCE_FIDELITY_CONFIRMATION_TASK_CHANGED');
 const directory=join(dirname(manifest),'source-fidelity-confirmations');await mkdir(directory,{recursive:true});await writeFile(join(directory,fact.receipt_id+'.json'),JSON.stringify(fact,null,2),{flag:'wx'});return fact;
}
export async function loadSourceFidelityConfirmations(manifest:string,saved:any){
 const work=saved.progressive?.source_worklist;if(!work)return saved;
 const facts:SourceFidelityConfirmation[]=[...work.source_fidelity_confirmations??[]],directory=join(dirname(manifest),'source-fidelity-confirmations');let names:string[]=[];
 try{names=(await readdir(directory)).filter(n=>/^[a-f0-9]{64}\.json$/.test(n));}catch(e){if((e as NodeJS.ErrnoException).code!=='ENOENT')throw e;}
 if(names.length>16||facts.length>16)throw Error('SOURCE_FIDELITY_CONFIRMATION_CAPACITY');
 for(const name of names){const raw=await readFile(join(directory,name),'utf8');if(raw.length>16384)throw Error('SOURCE_FIDELITY_CONFIRMATION_INVALID');const f=assertSourceFidelityConfirmation(JSON.parse(raw));if(name!==f.receipt_id+'.json')throw Error('SOURCE_FIDELITY_CONFIRMATION_INVALID');if(!facts.some(x=>x.receipt_id===f.receipt_id))facts.push(f);}
 for(const f of facts){assertSourceFidelityConfirmation(f);if(f.source_sha256!==work.source_sha256||f.request_sha256!==saved.request_sha256)throw Error('SOURCE_FIDELITY_CONFIRMATION_TASK_CHANGED');}
 const active=activeSourceFidelityConfirmation(facts);if(!active)return saved;
 const changed=work.source_fidelity_applied_id!==active.receipt_id;if(changed&&!settled(saved))throw Error('SOURCE_FIDELITY_CONFIRMATION_UNSETTLED');
 const result=structuredClone(saved),next=result.progressive.source_worklist;next.source_fidelity_confirmations=facts;
 if(changed){
  (next.source_fidelity_history??=[]).push({receipt_id:active.receipt_id,prior_manifest:manifest,prior_manifest_sha256:active.manifest_sha256,previous_policy:work.source_fidelity_applied_id??null,quality_accepted:false});
  for(const state of Object.values(next.items)as any[])if(state.status==='verified')state.status='committed';
  for(const region of result.progressive.regions){if(['verified','partial_verified'].includes(region.status))region.status='awaiting_region_review';delete region.window_review;delete region.final_sha256;}
  result.visual=null;result.quality_accepted=false;next.source_fidelity_applied_id=active.receipt_id;
 }
 return result;
}
