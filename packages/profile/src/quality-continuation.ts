/** Local ownership preflight only. Native identity and full checkpoint checks
 * still run inside Scheduler; this never grants or restores write authority. */
export function qualityContinuationBlock(saved:any,current:{frozen:boolean;local_connection_id:string|null;scratch:string|null;native_target?:unknown}){
 const operations=Array.isArray(saved.execution?.operations)?saved.execution.operations:[];
 const unknown=operations.some((op:any)=>op.outcome==='unknown'||op.outcome==='committed_observation_failed'&&!(op.tool==='export_current_view'&&['capture_restored','entity_capture_restored'].includes(op.stage)));
 if(current.frozen||saved.execution?.frozen||unknown)return {code:'CAD_WRITE_FROZEN',reason:'原写入屏障或未知操作仍需对账；未连接模型、未重放CAD。'};
 const owned=operations.some((op:any)=>op.outcome==='committed'&&op.tool==='new_drawing')||Boolean(saved.progressive?.document);
 if(!owned)return null;
 const oldNative=saved.execution?.native_target,newNative=current.native_target as {instance_id?:string;document_id?:string}|null|undefined;
 const nativeMatches=oldNative&&newNative?Boolean(oldNative.instance_id&&oldNative.document_id&&oldNative.instance_id===newNative.instance_id&&oldNative.document_id===newNative.document_id):!oldNative&&!newNative;
 if(!saved.execution?.local_connection_id||saved.execution.local_connection_id!==current.local_connection_id||!saved.execution.scratch||saved.execution.scratch!==current.scratch||!nativeMatches){
   const artifact=saved.artifact??saved.execution?.artifact;
   return {code:'ORIGINAL_TASK_CONNECTION_LOST',reason:'原任务连接/文档身份已丢失或改变，当前客户端不能继承旧图写权。未调用模型、未重连、未重放CAD。'+(artifact?.path?' 保留的待验DWG：'+artifact.path+'；该文件未通过整图验收。':' 本轮没有已登记的保存文件，请保留原CAD和执行证据。')+' 当前尚无受控跨进程工作图恢复入口；不能仅靠重启续写。'};
 }
 return null;
}
