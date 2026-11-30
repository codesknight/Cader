import {createHash} from 'node:crypto';
import {readReferenceImage} from '@cader/config';
import type {ToolDefinition} from '@deepseek-ai/dsh-tools';
import type {AgentResult} from './live.js';
import type {ReferenceIndex,SourceItem,PixelBox} from './reference-index.js';
import {assertToolArguments} from './tool-validation.js';
import {sourceLabelPathPreview} from './source-path-preview.js';
import {readFile} from 'node:fs/promises';

export interface SourceLabelProposal {ids:string[];bounds:PixelBox;text:string;rotation:0|90|180|270}
export interface SourceLabelReading {status:'clear'|'uncertain'|'reject';text:string|null;rotation:0|90|180|270|null;exclusively_label:boolean;evidence:string}
export interface SourceLabelEvidence {
 contract:'cader-source-label-observation/1';method?:'source-label-context/2'|'source-label-path-preview/3';source_sha256:string;proposal_sha256:string;quality_accepted:false;
 attempts:{id:string;reading:SourceLabelReading;view:{crop:{left:number;top:number;width:number;height:number};display_scale:number};context_view?:{crop:{left:number;top:number;width:number;height:number};display_scale:number};numeric_preview?:Awaited<ReturnType<typeof sourceLabelPathPreview>>['evidence']}[];
}
const digest=(v:unknown)=>createHash('sha256').update(JSON.stringify(v)).digest('hex');

/** Source-only evidence. No old CAD verdict, producer score or proposed text is
 * supplied to the readers. Native ownership is checked by the caller. */
export async function observeSourceLabel(run:(profile:string,instruction:string,request:any)=>Promise<AgentResult>,profile:string,root:string,path:string,index:ReferenceIndex,proposal:SourceLabelProposal,paths:SourceItem[],signal?:AbortSignal,reserve:()=>void=()=>{},options:{pathPreviewDirectory?:string}={}) :Promise<SourceLabelEvidence>{
 const image=await readReferenceImage(root,path),sha=createHash('sha256').update(image.data).digest('hex'),b=proposal.bounds;
 if(sha!==index.source.sha256)throw Error('REFERENCE_CHANGED_RESELECT_REQUIRED');
 if(!Array.isArray(b)||b.length!==4||!b.every(Number.isFinite)||b[0]<0||b[1]<0||b[2]>=image.width||b[3]>=image.height||b[2]<=b[0]||b[3]<=b[1]||Math.max(b[2]-b[0],b[3]-b[1])>512||!proposal.ids.length||proposal.ids.length>63||new Set(proposal.ids).size!==proposal.ids.length||paths.length!==proposal.ids.length||new Set(paths.map(p=>p.id)).size!==proposal.ids.length||paths.some(p=>p.kind!=='path'||!proposal.ids.includes(p.id))||paths.reduce((n,p)=>n+(p.kind==='path'?p.points.length:0),0)>4096)throw Error('SOURCE_LABEL_OBSERVATION_SCOPE_INVALID');
 const attempts:SourceLabelEvidence['attempts']=[];
 for(const padding of [3,1]){
  reserve();const left=Math.max(0,Math.floor(b[0])-padding),top=Math.max(0,Math.floor(b[1])-padding),right=Math.min(image.width,Math.ceil(b[2])+padding),bottom=Math.min(image.height,Math.ceil(b[3])+padding),crop={left,top,width:right-left,height:bottom-top},view={crop,display_scale:Math.min(8,Math.max(1,Math.ceil(768/Math.max(crop.width,crop.height))))};
  const margin=padding===3?32:40,contextLeft=Math.max(0,Math.floor(b[0])-margin),contextTop=Math.max(0,Math.floor(b[1])-margin),contextCrop={left:contextLeft,top:contextTop,width:Math.min(image.width,Math.ceil(b[2])+margin)-contextLeft,height:Math.min(image.height,Math.ceil(b[3])+margin)-contextTop},contextView={crop:contextCrop,display_scale:Math.min(8,Math.max(1,Math.ceil(768/Math.max(contextCrop.width,contextCrop.height))))};
  let reading:SourceLabelReading|undefined;
  const tool:ToolDefinition={name:'cader_submit_source_label_observation',description:'Read actual source glyphs and verify whether every selected numeric path belongs exclusively to this one label. No CAD or replacement authority.',parameters:{type:'object',additionalProperties:false,properties:{status:{type:'string',enum:['clear','uncertain','reject']},text:{type:['string','null'],maxLength:256},rotation:{type:['integer','null'],enum:[0,90,180,270,null]},exclusively_label:{type:'boolean'},evidence:{type:'string',minLength:1,maxLength:600}},required:['status','text','rotation','exclusively_label','evidence']},output:{schema:{type:'string'},render:(_a,v)=>[{type:'text',text:String(v)}]},async execute(args,exec){assertToolArguments(tool,args);const row=args as SourceLabelReading;if(row.status==='clear'&&(!row.text?.trim()||row.rotation===null||!row.exclusively_label))throw Error('SOURCE_LABEL_OBSERVATION_INCOMPLETE');reading=structuredClone(row);exec.concludeTurn();return JSON.stringify({reading,quality_accepted:false});}};
  const local=([x,y]:number[])=>[(x!-left)/crop.width,(y!-top)/crop.height];
  const selected=paths.map(p=>({id:p.id,bounds:[local(p.bounds.slice(0,2)),local(p.bounds.slice(2))],...p.kind==='path'?{points:p.points.map(local),closed:p.closed,stroke_width_original_pixels:p.stroke_width??1}:{}}));
  const preview=options.pathPreviewDirectory?await sourceLabelPathPreview(options.pathPreviewDirectory,sha,paths,crop):undefined;
  const previewNote=preview?'另附NUMERIC SELECTED PATHS图，仅是所列数值路径在与BASE完全相同裁片坐标中的白底绘制，帮助比较几何归属；它不是源图、不是实际CAD、不能证明字面值或验收通过。不要根据预览补全原图文字，也不要把字形内部采样碎片单凭细小/闭合形状就断定为独立器件；必须与未修改的BASE及上下文实际像素对应。':'';
  const readSource:typeof run=(p,instruction,request)=>run(p,previewNote+instruction,{...request,sourceDetails:[...request.sourceDetails??[],...preview?[{path:preview.path,view:{display_scale:view.display_scale},label:'NUMERIC SELECTED PATHS ONLY — exact same crop and scale as BASE; not source pixels, not CAD, not approval. Literal authority remains the unmodified BASE.'}]:[]]});
  const result=await readSource(profile,'只做独立原图文字组观察，不能执行CAD。实际BASE图片是唯一字面值依据，另附原图周边上下文只用于区分标签、数学排版、导线或符号，不得把相邻文字并入目标；单条完整字形也可是真实标签，数值路径是待核对几何，不是正确答案。逐字读取指定文字框，保留大小写、数字、单位及标点；不能猜型号或工程含义。核对所列每一条数值路径是否全部且仅属于同一标签的字形：若包含导线、图框、符号、引线或其它标签，exclusively_label=false且reject；不能删除这些几何。文字或范围无法确认则uncertain。不要把像素放大当作新增细节。坐标为当前BASE归一化左上原点y向下；不输出或自行换算位置。evidence只写简短可见证据，最多600字符，不逐点复述路径或输出长篇分析。调用cader_submit_source_label_observation提交观察；clear必须给出完整原始字面值、方向且确认全部所列路径均为该标签笔画。'+JSON.stringify({source_label_box:[local(b.slice(0,2)),local(b.slice(2))],selected_numeric_paths:selected}),{image:path,imageView:view,sourceDetails:[{path,view:contextView,label:'ACTUAL SOURCE CONTEXT ONLY; read the boxed BASE target, not neighboring labels. No producer literal or CAD verdict.'}],observationFrame:[[left/image.width,top/image.height],[right/image.width,bottom/image.height]],observationViewAware:true,independentEvidence:true,taskState:()=>({phase:'reference',source_sha256:sha,evidence_scope:'Source-only label observation; no proposed literal, prior reader or CAD verdict'}),signal,onlyTools:[tool.name,'cader_view_image'],extraTools:[tool],maxImageViews:2,maxModelSteps:4,schemaRepair:{tool:tool.name,maxSteps:1,preserveFields:['status','text','rotation','exclusively_label']},resultText:()=>reading?JSON.stringify(reading):undefined});
  if(result.status!=='succeeded'||!reading)throw Error(result.errorCode??'SOURCE_LABEL_OBSERVATION_INVALID');
  if(preview&&(createHash('sha256').update(await readFile(preview.path)).digest('hex')!==preview.evidence.sha256||createHash('sha256').update(await readFile(preview.evidence.specification_path)).digest('hex')!==preview.evidence.specification_sha256))throw Error('SOURCE_LABEL_PREVIEW_CHANGED');
  attempts.push({id:result.id,reading,view,context_view:contextView,...preview?{numeric_preview:preview.evidence}:{}});
 }
 return {contract:'cader-source-label-observation/1',method:options.pathPreviewDirectory?'source-label-path-preview/3':'source-label-context/2',source_sha256:sha,proposal_sha256:digest(proposal),quality_accepted:false,attempts};
}
