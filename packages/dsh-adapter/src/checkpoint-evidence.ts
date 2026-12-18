import{createHash}from'node:crypto';import{resolve,relative,basename}from'node:path';
import{EvidenceProtocolError,parseNativeBinding}from'./execution-evidence.js';
import type{ObservedRequest,ExecutionReceipt}from'./execution-evidence.js';

export interface CheckpointExpectation {source:{path:string;sha256:string;byte_size:number};output_directory:string;old_instance_id:string;old_document_id:string;snapshot_sha256:string;grant_sha256:string;entities:{object_id:string;handle:string;type:string}[]}
export interface CheckpointFork {contract:'autocad-checkpoint-fork/1';instance_id:string;document_id:string;name:string;managed:true;read_only:false;source:{path:string;sha256:string;byte_size:number};working:{path:string;sha256:string;byte_size:number};mapping:{handle:string;old_object_id:string;new_object_id:string;type:string}[];snapshot_sha256:string;mapping_sha256:string;quality_accepted:false;[key:string]:unknown}
// Mapping has string values only: this canonicalization agrees with Python's
// declared sort_keys contract. Do NOT apply it to floating-point snapshots.
export function checkpointMappingHash(rows:CheckpointFork['mapping']){
 return createHash('sha256').update(JSON.stringify(rows.map(row=>Object.fromEntries(Object.keys(row).sort().map(k=>[k,(row as any)[k]]))))).digest('hex');
}
export function parseCheckpointFork(value:unknown,request:ObservedRequest,receipt:ExecutionReceipt,expected:CheckpointExpectation):CheckpointFork{
 const fail=(code:string):never=>{throw new EvidenceProtocolError('MCP_CHECKPOINT_'+code);};const v=value as any;
 if(request.operation!=='fork_checkpoint'||request.document_id!==null||receipt.operation!==request.operation||receipt.request_id!==request.request_id||receipt.request_instance_id!==request.instance_id||receipt.instance_id!==request.instance_id||receipt.request_document_id!==null||receipt.stage!=='completed'||receipt.status!=='succeeded'||!receipt.native_acknowledged||receipt.observation!=='succeeded')fail('RECEIPT_REQUIRED');
 if(!v||v.contract!=='autocad-checkpoint-fork/1'||v.mapping_complete!==true||v.quality_accepted!==false||v.old_instance_id!==expected.old_instance_id||v.old_document_id!==expected.old_document_id||v.snapshot_sha256!==expected.snapshot_sha256||v.grant_sha256!==expected.grant_sha256)fail('PROVENANCE_MISMATCH');
 parseNativeBinding(v,{instance_id:request.instance_id,document_id:receipt.result_document_id??undefined},true);
 if(v.document_id===expected.old_document_id||v.managed!==true||v.read_only!==false||v.revision!==null||v.revision_mode!=='unsupported')fail('NEW_DOCUMENT_REQUIRED');
 for(const key of ['source','working'])if(!v[key]||v[key].sha256!==expected.source.sha256||v[key].byte_size!==expected.source.byte_size||typeof v[key].path!=='string')fail('FILE_FINGERPRINT');
 const inside=relative(resolve(expected.output_directory),resolve(v.working.path));
 if(resolve(v.source.path)!==resolve(expected.source.path)||resolve(v.working.path)===resolve(v.source.path)||!inside||inside.startsWith('..')||resolve(inside)===inside||!/^checkpoint-[a-f0-9]+[\\/]working-[a-f0-9]+\.dwg$/.test(inside)||basename(v.name)!==basename(v.working.path))fail('WORKING_PATH');
 if(!Array.isArray(v.mapping)||v.mapping.length!==expected.entities.length||!v.mapping.length||v.actual_snapshot_sha256!==undefined&&!/^[a-f0-9]{64}$/.test(v.actual_snapshot_sha256))fail('MAPPING_INCOMPLETE');
 const byHandle=new Map(expected.entities.map(e=>[e.handle,e])),old=new Set(),fresh=new Set(),handles=new Set();
 if(byHandle.size!==expected.entities.length)fail('EXPECTED_HANDLE_AMBIGUOUS');
 for(const row of v.mapping){
  if(!row||Object.keys(row).sort().join(',')!=='handle,new_object_id,old_object_id,type'||typeof row.handle!=='string'||!/^[0-9A-F]+$/.test(row.handle)||typeof row.old_object_id!=='string'||typeof row.new_object_id!=='string'||!/^\d+$/.test(row.old_object_id)||!/^[1-9]\d*$/.test(row.new_object_id)||!Number.isSafeInteger(Number(row.new_object_id)))fail('MAPPING_ROW');
  const original=byHandle.get(row.handle);if(!original||original.object_id!==row.old_object_id||original.type!==row.type||old.has(row.old_object_id)||fresh.has(row.new_object_id)||handles.has(row.handle))fail('MAPPING_NOT_BIJECTIVE');old.add(row.old_object_id);fresh.add(row.new_object_id);handles.add(row.handle);
 }
 if(checkpointMappingHash(v.mapping)!==v.mapping_sha256)fail('MAPPING_HASH');
 return structuredClone(v);
}
