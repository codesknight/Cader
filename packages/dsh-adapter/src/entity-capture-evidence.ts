import {isDeepStrictEqual} from 'node:util';
import {assertToolArguments} from './tool-validation.js';
const sha={type:'string',pattern:'^[a-f0-9]{64}$'};
const numbers=(n:number)=>({type:'array',minItems:n,maxItems:n,items:{type:'number'}});
const nullable=(value:unknown)=>({anyOf:[{type:'null'},value]});
const view={type:'object',additionalProperties:false,properties:{center:numbers(2),height:{type:'number',exclusiveMinimum:0},width:{type:'number',exclusiveMinimum:0},direction:numbers(3),target:numbers(3),twist:{type:'number'}},required:['center','height','width','direction','target','twist']};
const state={type:'object',additionalProperties:false,properties:{view,graphics_background:{type:'integer'},selections:{type:'array',uniqueItems:true,items:{type:'string'}},model_space_count:{type:'integer',minimum:0},target_fingerprint:sha},required:['view','graphics_background','selections','model_space_count','target_fingerprint']};
const names=['selection_add','selection_items','set_view_center','set_view_height','set_view_width','apply_capture_view','graphics_background','export_selection_wmf','selection_delete','restore_view_center','restore_view_height','restore_view_width','restore_active_view','restore_graphics_background'];
const schema={name:'native_entity_capture',parameters:{type:'object',additionalProperties:false,properties:{
 contract:{const:'autocad-entity-capture/1'},request_id:{type:'string',minLength:1},file_path:{type:'string'},document:nullable({type:'string'}),layout:{const:'Model'},format:{const:'WMF'},stage:{enum:['preflight','select','configure','export','artifact','complete']},
 capture_mutations_started:{type:'boolean'},mutation_uncertain:{type:'boolean'},restoration_verified:{type:'boolean'},cleanup_verified:{type:'boolean'},before:nullable(state),after:nullable(state),
 actions:{type:'array',items:{type:'object',additionalProperties:false,properties:{name:{enum:names},acknowledged:{type:'boolean'}},required:['name','acknowledged']}},
 restoration_errors:{type:'array',items:{type:'object',additionalProperties:false,properties:{action:{type:'string'},error:{type:'string'}},required:['action','error']}},error:nullable({type:'object'}),pixel_to_world:{type:'null'},mapping_mode:{const:'isolated native selection, not a pixel-to-WCS transform'},
 requested_entity_ids:{type:'array',minItems:1,maxItems:64,uniqueItems:true,items:{type:'integer',minimum:1}},selected_entities:{type:'array',maxItems:64,items:{type:'object',additionalProperties:false,properties:{object_id:{type:'string',pattern:'^[1-9][0-9]*$'},handle:{type:'string',pattern:'^[A-Fa-f0-9]+$'},type:{type:'string'},native_sha256:sha},required:['object_id','handle','type','native_sha256']}},
 world_window:numbers(4),entity_writes:{const:0},saved_flag_before:{type:'boolean'},saved_flag_after:{type:'boolean'},capture_view:view,target_view_verified:{type:'boolean'},file_bytes:nullable({type:'integer',minimum:1,maximum:67108864}),file_sha256:nullable(sha)
},required:['contract','request_id','file_path','document','layout','format','stage','capture_mutations_started','mutation_uncertain','restoration_verified','cleanup_verified','before','after','actions','restoration_errors','error','pixel_to_world','mapping_mode','requested_entity_ids','selected_entities','world_window','entity_writes','file_bytes','file_sha256']}};
export interface EntityCaptureReceipt {
 contract:'autocad-entity-capture/1';request_id:string;file_path:string;document:string|null;stage:string;
 capture_mutations_started:boolean;mutation_uncertain:boolean;restoration_verified:boolean;cleanup_verified:boolean;
 before:Record<string,unknown>|null;after:Record<string,unknown>|null;actions:{name:string;acknowledged:boolean}[];restoration_errors:unknown[];error:unknown;
 requested_entity_ids:number[];selected_entities:{object_id:string;handle:string;type:string;native_sha256:string}[];
 world_window:number[];file_bytes:number|null;file_sha256:string|null;target_view_verified?:boolean;[key:string]:unknown;
}
/** Returns only a proven safe preflight/restoration, never an unknown or mismatched scope. */
export function entityCaptureEvidence(value:unknown,requestId:string,path:string,document:string,ids:number[],window:number[]):EntityCaptureReceipt|undefined{
 try{assertToolArguments(schema,value);const r=value as EntityCaptureReceipt;
  if(r.request_id!==requestId||r.file_path!==path||r.document!==null&&r.document!==document||JSON.stringify(r.requested_entity_ids)!==JSON.stringify(ids)||JSON.stringify(r.world_window)!==JSON.stringify(window)||r.mutation_uncertain||!r.restoration_verified||!r.cleanup_verified||r.restoration_errors.length||r.actions.some(a=>!a.acknowledged)||!isDeepStrictEqual(r.before,r.after))return;
  if(!r.capture_mutations_started){if(r.actions.length||r.stage==='complete')return;return structuredClone(r);}
  if(!r.before||!r.after||!r.actions.length||r.stage!=='complete'&&r.error===null)return;
  if(r.stage==='complete'&&(r.document!==document||r.error!==null||!r.capture_view||!r.target_view_verified||!r.file_bytes||!r.file_sha256||!r.actions.some(a=>a.name==='export_selection_wmf')||!r.actions.some(a=>a.name==='selection_delete')||r.selected_entities.length!==ids.length||r.selected_entities.some((e,i)=>e.object_id!==String(ids[i]))||new Set(r.selected_entities.map(e=>e.handle.toUpperCase())).size!==ids.length))return;
  return structuredClone(r);
 }catch{return;}
}
