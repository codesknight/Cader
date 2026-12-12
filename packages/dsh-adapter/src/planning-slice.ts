/** Cached execution facts guard planning continuity only, never CAD approval.
 * Every later write still needs the normal fresh Native/source/permission gates. */
type PlanningOperation={id:string;outcome:string;dispatched:boolean|undefined};
export function planningOwner(value: unknown) {
  const f=value as any;
  if(!f||f.frozen!==false||f.session_counts?.unknown!==0||typeof f.local_connection_id!=='string'||!f.local_connection_id||typeof f.scratch!=='string'||!f.scratch||typeof f.native_target?.instance_id!=='string'||!f.native_target.instance_id||typeof f.native_target?.document_id!=='string'||!f.native_target.document_id||!Array.isArray(f.operations))return null;
  if(f.operations.some((o:any)=>!o||typeof o.operation_id!=='string'||!o.operation_id||!(o.outcome==='committed'||o.outcome==='failed_before_dispatch'&&o.dispatched===false)))return null;
  const operations:PlanningOperation[]=f.operations.map((o:any)=>({id:o.operation_id,outcome:o.outcome,dispatched:o.dispatched}));
  return {connection:f.local_connection_id as string,document:f.scratch as string,target:[f.native_target.instance_id,f.native_target.document_id]as string[],operations};
}
export function sameUnwrittenPlanningOwner(before:ReturnType<typeof planningOwner>,value:unknown){
  const now=planningOwner(value);
  return Boolean(before&&now&&before.connection===now.connection&&before.document===now.document&&JSON.stringify(before.target)===JSON.stringify(now.target)&&now.operations.length>=before.operations.length&&before.operations.every((o,i)=>JSON.stringify(o)===JSON.stringify(now.operations[i]))&&now.operations.slice(before.operations.length).every(o=>o.outcome==='failed_before_dispatch'&&o.dispatched===false));
}
const recoverable=new Set(['TOOL_ARGUMENTS_INVALID','SOURCE_FRAME_INTENT_INCOMPLETE','SOURCE_GEOMETRY_TARGET_OUTSIDE_SCOPE','SOURCE_GEOMETRY_SOURCE_SUPPORT_REQUIRED','SOURCE_GEOMETRY_EXTERIOR_CONNECTION_REQUIRED','SOURCE_GEOMETRY_COMPLETE_GROUP_REQUIRED','SOURCE_GEOMETRY_GROUP_SCOPE','SOURCE_GEOMETRY_PRESERVE_CAPACITY','SOURCE_LABEL_REGION_NOT_ISOLATED','SOURCE_LABEL_COMPLETE_GROUP_REQUIRED','SOURCE_LABEL_GROUP_SCOPE']);
export function planningRejectionKey(tool:string,args:unknown,error:unknown){
  if(!['cader_apply_source_batch','cader_source_geometry_group','cader_source_label_group'].includes(tool))return null;
  try{
    const message=(error as any)?.message;if(typeof message!=='string')return null;
    const report=JSON.parse(message);if(report.dispatched!==false||!recoverable.has(report.code))return null;
    return JSON.stringify({tool,args},(_key,value)=>value&&typeof value==='object'&&!Array.isArray(value)?Object.fromEntries(Object.keys(value).sort().map(k=>[k,value[k]])):value);
  }catch{return null;}
}
