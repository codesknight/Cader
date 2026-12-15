import {createHash} from 'node:crypto';
import {readReferenceImage} from '@cader/config';
import type {ToolDefinition} from '@deepseek-ai/dsh-tools';
import type {AgentResult} from './live.js';
import type {ReferenceIndex,SourceItem,PixelBox} from './reference-index.js';
import {assertToolArguments} from './tool-validation.js';
import {sourceLabelPathPreview} from './source-path-preview.js';
import {readFile} from 'node:fs/promises';
import {prepareImageView,IMAGE_VIEW_PREPARATION,type ImageView} from './image-view.js';

/** Raster word gaps do not encode a count of ASCII spaces. Never rewrite reads. */
export function sameObservedSourceLiteral(left:unknown,right:unknown):boolean{
 return typeof left==='string'&&typeof right==='string'&&Boolean(left.trim())&&Boolean(right.trim())&&left.replace(/ {2,}/g,' ')===right.replace(/ {2,}/g,' ');
}

export interface SourceLabelProposal {ids:string[];bounds:PixelBox;text:string;rotation:0|90|180|270}
type LabelLocation={bounds:PixelBox;text:string;rotation:0|90|180|270};
export type LabelDirection='right'|'down'|'left'|'up';
export type LabelOrientationView='BASE'|'READING_90'|'READING_270';
export function sourceLabelOrientation(direction:LabelDirection,view:LabelOrientationView):0|90|180|270{
 const directions=['right','down','left','up'],rotation={BASE:0,READING_90:1,READING_270:3};
 if(!directions.includes(direction)||!Object.hasOwn(rotation,view))throw Error('SOURCE_LABEL_ORIENTATION_INVALID');
 return ([0,270,180,90]as const)[(directions.indexOf(direction)-rotation[view]+4)%4]!;
}
export function sourceLabelRegionBinding(source:string,proposal:SourceLabelProposal,paths:SourceItem[]){
 const b=proposal.bounds;
 if(!Array.isArray(b)||b.length!==4||!b.every(Number.isFinite)||b[2]<=b[0]||b[3]<=b[1]||!paths.length||paths.length!==proposal.ids.length||new Set(paths.map(p=>p.id)).size!==paths.length||paths.some(p=>!proposal.ids.includes(p.id)||(p.kind==='path'?p.points.some(([x,y])=>x<b[0]-1||y<b[1]-1||x>b[2]+1||y>b[3]+1):paths.length!==1||p.kind!=='text'||p.bounds[0]<b[0]-1||p.bounds[1]<b[1]-1||p.bounds[2]>b[2]+1||p.bounds[3]>b[3]+1)))throw Error('SOURCE_LABEL_REGION_BINDING_INVALID');
 return {...paths[0]!.kind==='text'?{member_kind:'machine-native-text' as const}:{},contract:'source-label-region/1' as const,source_sha256:source,proposal_sha256:digest(proposal),paths_sha256:digest(paths),bounds:[...b],path_count:paths.length,rule:'All selected effective path points within label box plus1px; caller separately checks complete Native ownership' as const};
}
export interface SourceLabelReading {localization_notes?:string[];pure_text_region?:boolean;orientation_view?:LabelOrientationView;baseline_direction?:LabelDirection|null;status:'clear'|'uncertain'|'reject';text:string|null;rotation:0|90|180|270|null;exclusively_label:boolean;evidence:string;candidates?:LabelLocation[]}
export interface SourceLabelEvidence {
 format_retries?:{failed_run_id:string;retry_run_id:string;error_code:'MALFORMED_RESPONSE'|'OUTPUT_TRUNCATED';source_sha256:string;quality_accepted:false}[];
 user_resolution?:{source:'explicit_user_confirmation';confirmation_id:string};
 contract:'cader-source-label-observation/1';context_revision?:string;orientation_revision?:string;image_preparation_revision?:string;report_schema_revision?:string;method?:'source-label-context/2'|'source-label-path-preview/3'|'source-label-pure-region/4'|'source-label-source-region/5';region_binding?:ReturnType<typeof sourceLabelRegionBinding>;source_sha256:string;proposal_sha256:string;quality_accepted:false;
 attempts:{id:string;reading:SourceLabelReading;view:{crop:{left:number;top:number;width:number;height:number};display_scale:number};context_view?:{crop:{left:number;top:number;width:number;height:number};display_scale:number};orientation_context_view?:ImageView;localization_hypotheses?:(LabelLocation&{coordinate_system:'original-pixels-top-left-y-down';quality_accepted:false})[];reading_views?:{id:LabelOrientationView;view:ImageView;source_sha256:string;view_sha256:string;width:number;height:number}[];numeric_preview?:Awaited<ReturnType<typeof sourceLabelPathPreview>>['evidence']&{supplied_to_reader?:boolean}}[];
}
const digest=(v:unknown)=>createHash('sha256').update(JSON.stringify(v)).digest('hex');
export const SOURCE_LABEL_REPORT_REVISION='clear-without-relocation/3';
export const SOURCE_LABEL_ORIENTATION_REVISION='single-source-frame/1';
export const SOURCE_LABEL_CONTEXT_REVISION='original-orientation-context/1';
/** Broad ORIGINAL pixels disambiguate a small glyph from a rotated letter.
 * This expands evidence only, never target membership, permission or bounds. */
export function sourceLabelOrientationContext(source:{width:number;height:number},bounds:PixelBox):ImageView|undefined{
 if(Math.max(bounds[2]-bounds[0],bounds[3]-bounds[1])>32)return;
 const x=(bounds[0]+bounds[2])/2,y=(bounds[1]+bounds[3])/2,left=Math.max(0,Math.floor(x-384)),top=Math.max(0,Math.floor(y-384));
 return {crop:{left,top,width:Math.min(source.width,Math.ceil(x+384))-left,height:Math.min(source.height,Math.ceil(y+384))-top},display_scale:1};
}

/** Reader locations are source-only hypotheses in the explicitly supplied
 * context image. The host, never Main, maps them back to original pixels.
 * They confer no membership, literal, Native or write approval. */
function labelLocations(reading:SourceLabelReading,context:{left:number;top:number;width:number;height:number},target:PixelBox):NonNullable<SourceLabelEvidence['attempts'][number]['localization_hypotheses']>{
 const snap=(n:number)=>Math.abs(n-Math.round(n))<1e-9?Math.round(n):n;
 return (reading.candidates??[]).map(candidate=>{
  const b=candidate.bounds;
  if(reading.status==='clear'||b[2]<=b[0]||b[3]<=b[1]||!candidate.text.trim()||/[\r\n\u0000]/u.test(candidate.text))throw Error('SOURCE_LABEL_LOCALIZATION_INVALID');
  const bounds:PixelBox=[Math.floor(snap(context.left+b[0]*context.width)),Math.floor(snap(context.top+b[1]*context.height)),Math.ceil(snap(context.left+b[2]*context.width)),Math.ceil(snap(context.top+b[3]*context.height))];
  if(bounds[2]<=bounds[0]||bounds[3]<=bounds[1]||Math.max(bounds[2]-bounds[0],bounds[3]-bounds[1])>512||bounds[0]>=target[2]||bounds[2]<=target[0]||bounds[1]>=target[3]||bounds[3]<=target[1])throw Error('SOURCE_LABEL_LOCALIZATION_INVALID');
  return {bounds,text:candidate.text,rotation:candidate.rotation,coordinate_system:'original-pixels-top-left-y-down',quality_accepted:false};
 });
}

/** Source-only evidence. No old CAD verdict, producer score or proposed text is
 * supplied to the readers. Native ownership is checked by the caller. */
export async function observeSourceLabel(run:(profile:string,instruction:string,request:any)=>Promise<AgentResult>,profile:string,root:string,path:string,index:ReferenceIndex,proposal:SourceLabelProposal,paths:SourceItem[],signal?:AbortSignal,reserve:()=>void=()=>{},options:{pathPreviewDirectory?:string;onFormatRetry?:(event:Record<string,unknown>)=>void}={}) :Promise<SourceLabelEvidence>{
 const image=await readReferenceImage(root,path),sha=createHash('sha256').update(image.data).digest('hex'),b=proposal.bounds;
 if(sha!==index.source.sha256)throw Error('REFERENCE_CHANGED_RESELECT_REQUIRED');
 if(!Array.isArray(b)||b.length!==4||!b.every(Number.isFinite)||b[0]<0||b[1]<0||b[2]>=image.width||b[3]>=image.height||b[2]<=b[0]||b[3]<=b[1]||Math.max(b[2]-b[0],b[3]-b[1])>512||!proposal.ids.length||proposal.ids.length>63||new Set(proposal.ids).size!==proposal.ids.length||paths.length!==proposal.ids.length||new Set(paths.map(p=>p.id)).size!==proposal.ids.length||paths.some(p=>!proposal.ids.includes(p.id)||(p.kind!=='path'&&(paths.length!==1||p.kind!=='text'||!options.pathPreviewDirectory)))||paths.reduce((n,p)=>n+(p.kind==='path'?p.points.length:0),0)>4096)throw Error('SOURCE_LABEL_OBSERVATION_SCOPE_INVALID');
 const modern=Boolean(options.pathPreviewDirectory),regionBinding=modern?sourceLabelRegionBinding(sha,proposal,paths):undefined;
 const attempts:SourceLabelEvidence['attempts']=[];
 const formatRetries:NonNullable<SourceLabelEvidence['format_retries']>=[];
 for(const padding of [3,1]){
  reserve();const left=Math.max(0,Math.floor(b[0])-padding),top=Math.max(0,Math.floor(b[1])-padding),right=Math.min(image.width,Math.ceil(b[2])+padding),bottom=Math.min(image.height,Math.ceil(b[3])+padding),crop={left,top,width:right-left,height:bottom-top},view={crop,display_scale:Math.min(8,Math.max(1,Math.ceil(768/Math.max(crop.width,crop.height))))};
  const margin=padding===3?32:40,contextLeft=Math.max(0,Math.floor(b[0])-margin),contextTop=Math.max(0,Math.floor(b[1])-margin),contextCrop={left:contextLeft,top:contextTop,width:Math.min(image.width,Math.ceil(b[2])+margin)-contextLeft,height:Math.min(image.height,Math.ceil(b[3])+margin)-contextTop},contextView={crop:contextCrop,display_scale:Math.min(8,Math.max(1,Math.ceil(768/Math.max(contextCrop.width,contextCrop.height))))};
  let reading:SourceLabelReading|undefined;
  const readingViews:NonNullable<SourceLabelEvidence['attempts'][number]['reading_views']>=[];
  if(modern&&b[3]-b[1]>b[2]-b[0])for(const rotation of [90]as const){
   const readingView={...view,rotation},prepared=await prepareImageView(root,path,readingView);
   if(prepared.audit.source_sha256!==sha)throw Error('REFERENCE_CHANGED_RESELECT_REQUIRED');
   readingViews.push({id:'READING_90',view:readingView,source_sha256:sha,view_sha256:prepared.audit.view_sha256,width:prepared.audit.view_width,height:prepared.audit.view_height});
  }
  // One report frame, chosen from source aspect ratio, never from Main's angle.
  // Multiple opposite images let a reader bind a correct literal to the wrong
  // image name. BASE/context remain unrotated location and purity evidence.
  const orientationViews=[readingViews[0]?.id??'BASE'];
  const candidateSchema={type:'array',maxItems:2,description:'Only for reject/uncertain that actually requires RELOCATION; clear, or an isolated complete label with only uncertain literal/direction, must omit this field or use an empty array. Unapproved single-label locations in the unrotated ACTUAL SOURCE CONTEXT. Rotation is CAD WCS CCW:0=right,90=up,180=left,270=down; never image rotation to read.',items:{type:'object',additionalProperties:false,properties:{bounds:{type:'array',minItems:4,maxItems:4,items:{type:'number',minimum:0,maximum:1}},text:{type:'string',minLength:1,maxLength:256},rotation:{type:'integer',enum:[0,90,180,270]}},required:['bounds','text','rotation']}};
  const orientationProperties=modern?{pure_text_region:{type:'boolean',description:'The actual boxed source contains exactly one COMPLETE text label, without wire, border, symbol, fraction/multiline layout or adjacent label. Membership is independent of literal, case or direction readability: report those doubts as status=uncertain, not automatically as false here. If text-vs-graphic classification or completeness is uncertain, this remains false. Damaged old numeric paths need not already resemble correct glyphs; their complete bounded Native ownership is checked by program.'},orientation_view:{type:'string',enum:orientationViews},baseline_direction:{type:['string','null'],enum:['right','down','left','up',null],description:'Direction from FIRST to LAST character in the selected actual source view, whose y points down. Harness converts to CAD WCS angle. Do not report the angle needed to rotate an image.'}}:{rotation:{type:['integer','null'],enum:[0,90,180,270,null]},exclusively_label:{type:'boolean'}};
  const tool:ToolDefinition={name:'cader_submit_source_label_observation',description:modern?'Observe one actual source text-only region and its character-order direction; program binds complete owned old fragments. No CAD or replacement authority.':'Read actual source glyphs and verify whether every selected numeric path belongs exclusively to this one label. No CAD or replacement authority.',parameters:{type:'object',additionalProperties:false,properties:{status:{type:'string',enum:['clear','uncertain','reject']},text:{type:['string','null'],maxLength:256},...orientationProperties,evidence:{type:'string',minLength:1,maxLength:600},candidates:candidateSchema},required:['status','text',...modern?['pure_text_region','orientation_view','baseline_direction']:['rotation','exclusively_label'],'evidence'],...modern?{allOf:[{if:{properties:{status:{const:'clear'}},required:['status']},then:{properties:{candidates:{type:'array',maxItems:0}}}}]}:{}},output:{schema:{type:'string'},render:(_a,v)=>[{type:'text',text:String(v)}]},async execute(args,exec){
   assertToolArguments(tool,args);const raw=args as SourceLabelReading;
   const row:SourceLabelReading=modern?{...raw,exclusively_label:raw.pure_text_region===true,rotation:raw.baseline_direction===null?null:sourceLabelOrientation(raw.baseline_direction!,raw.orientation_view!)}:raw;
   if(row.status==='clear'&&(!row.text?.trim()||row.rotation===null||!row.exclusively_label))throw Error('SOURCE_LABEL_OBSERVATION_INCOMPLETE');
   if(modern&&row.candidates?.length){
    const candidates=row.candidates;row.candidates=[];row.localization_notes=[];
    for(const candidate of candidates){try{labelLocations({...row,candidates:[candidate]},contextCrop,b);row.candidates.push(candidate);}catch{row.localization_notes.push('DISCARDED_HINT_OUTSIDE_AUTHORIZED_SOURCE_REGION');}}
   }
   labelLocations(row,contextCrop,b);reading=structuredClone(row);exec.concludeTurn();return JSON.stringify({reading,quality_accepted:false});
  }};
  const local=([x,y]:number[])=>[(x!-left)/crop.width,(y!-top)/crop.height];
  const selected=paths.map(p=>({id:p.id,bounds:[local(p.bounds.slice(0,2)),local(p.bounds.slice(2))],...p.kind==='path'?{points:p.points.map(local),closed:p.closed,stroke_width_original_pixels:p.stroke_width??1}:{}}));
  const orientationContext=modern?sourceLabelOrientationContext(image,b):undefined;
  const preview=options.pathPreviewDirectory&&paths.every(p=>p.kind==='path')?await sourceLabelPathPreview(options.pathPreviewDirectory,sha,paths,crop):undefined;
  const previewNote=preview?'另附NUMERIC SELECTED PATHS图，仅是所列数值路径在与BASE完全相同裁片坐标中的白底绘制，帮助比较几何归属；它不是源图、不是实际CAD、不能证明字面值或验收通过。不要根据预览补全原图文字，也不要把字形内部采样碎片单凭细小/闭合形状就断定为独立器件；必须与未修改的BASE及上下文实际像素对应。':'';
  const readSource:typeof run=(p,instruction,request)=>run(p,(modern?'字面值及纯文字区域只看实际源像素；旧数值路径及其预览不供应本读者，由程序校验完整归属。':previewNote)+instruction,{...request,sourceDetails:[...request.sourceDetails??[],...preview&&!modern?[{path:preview.path,view:{display_scale:view.display_scale},label:'NUMERIC SELECTED PATHS ONLY — exact same crop and scale as BASE; not source pixels, not CAD, not approval. Literal authority remains the unmodified BASE.'}]:[]]});
  const instruction=modern?'只做独立原图观察，不执行CAD。本轮只开放cader_submit_source_label_observation；BASE/CONTEXT及可用旋转视图已直接附上，没有cader_view_image入口。clear报告的candidates必须省略或空数组；需要重新定位时必须报告reject/uncertain，不能同时提交clear与候选。实际BASE是字面值依据，ACTUAL SOURCE CONTEXT用于排除相邻标签、导线、图框、符号或分式多行排版。判断BASE指定框是否恰含一个完整纯文字标签，范围归属与字面值、大小写或方向的可读性分开。混入导线、图框、图符、其它标签、分式多行排版、框截字，或文字/图形类别仍不确定时，pure_text_region=false且reject/uncertain。已能确认完整单一文字标签而只是字面值或方向读不清时，status=uncertain、text=null或baseline_direction=null，pure_text_region仍按可见归属独立填写，不因识字不确定自动改为false；无需重新定位时candidates省略或空。只有可见范围确需重定位时才提交候选；不能用候选或调用者文字猜纯文字归属。旧数值路径是本任务已损坏的描边，并非正确字形模板：不能仅因它们破碎、落在字形间留白、形状失真或缺笔就否定纯文字源区；程序另查全部旧路径在框内、完整Native归属、权限与新鲜读回。NUMERIC不是源像素，不从旧路径猜字。逐字保留大小写、数值、单位及标点，不推断工程常用值。方向报告只使用工具Schema中唯一允许的orientation_view：竖长框为READING_90，横框为BASE；不得根据图片旋转所需角度猜方向。READING_90只是同一BASE像素顺时针90°的副本，没有新信息。baseline_direction描述这个唯一报告视图中字符串从首字符到末字符朝right/down/left/up哪个方向，y向下；即使文字倒置也按实际首尾位置报告，无法辨认则uncertain。程序把方向逆变换为原始源图并转成CAD WCS角度。candidates只可用未旋转ACTUAL SOURCE CONTEXT的归一化bounds，rotation为CAD角度0右/90上/180左/270下；候选非批准，不可靠就省略。evidence最多600字符，只写可见证据。调用cader_submit_source_label_observation；clear必须完整字面值、方向和纯文字区域。':'只做独立原图文字组观察，不能执行CAD。实际BASE图片是唯一字面值依据，另附原图周边上下文只用于区分标签、数学排版、导线或符号，不得把相邻文字并入目标；单条完整字形也可是真实标签，数值路径是待核对几何，不是正确答案。逐字读取指定文字框，保留大小写、数字、单位及标点；不能猜型号或工程含义。核对所列每一条数值路径是否全部且仅属于同一标签的字形：若包含导线、图框、符号、引线或其它标签，exclusively_label=false且reject；不能删除这些几何。文字或范围无法确认则uncertain。不要把像素放大当作新增细节。坐标为当前BASE归一化左上原点y向下；不得自行换算到原图像素。拒绝或不确定时，若能在ACTUAL SOURCE CONTEXT中直接看清更准确的完整单个标签，可用可选candidates给出最多2个待核假设：bounds必须相对于这张CONTEXT图归一化到0到1，不能使用BASE或NUMERIC图坐标；每框只含一个完整标签、与原目标框相交，逐字给text及rotation。分式多行排版、线框或不清楚的文字不要强塞成单行标签，没有可靠候选就省略。候选不是通过，Harness会换算原图坐标，Main必须重新查完整路径组并经两次独立读取。evidence只写简短可见证据，最多600字符，不逐点复述路径或输出长篇分析。调用cader_submit_source_label_observation提交观察；clear必须给出完整原始字面值、方向且确认全部所列路径均为该标签笔画。';
  const invoke=()=>readSource(profile,instruction+' 单个字形不能凭包围框横竖判定阅读方向；近裁片可能使旋转字母看起来像标点。若另附ORIENTATION CONTEXT，须结合同一原图中的文字排列与字形方向辨认目标，不把邻字并入目标，不凭工程常识补字；字面值或方向仍不清则uncertain。'+JSON.stringify({...orientationContext?{orientation_context_frame:orientationContext}:{},source_label_box:[local(b.slice(0,2)),local(b.slice(2))],...modern?{}:{selected_numeric_paths:selected},localization_context_frame:{coordinate_system:'normalized-actual-source-context-top-left-y-down',width:contextCrop.width,height:contextCrop.height,target_bounds:[[(b[0]-contextCrop.left)/contextCrop.width,(b[1]-contextCrop.top)/contextCrop.height],[(b[2]-contextCrop.left)/contextCrop.width,(b[3]-contextCrop.top)/contextCrop.height]]}}),{image:path,imageView:view,sourceDetails:[{path,view:contextView,label:'ACTUAL SOURCE CONTEXT ONLY; unrotated original-pixel location authority; no producer literal or CAD verdict.'},...orientationContext?[{path,view:orientationContext,label:'ACTUAL ORIGINAL ORIENTATION CONTEXT: locate the same marked target inside the near context using the original source frame; neighboring letters may establish a rotated baseline, but are not part of the target literal. This is not a producer suggestion or a new edit scope.'}]:[],...readingViews.map(v=>({path,view:v.view,label:'ACTUAL SOURCE '+v.id+' ONLY: the same BASE pixels rotated clockwise by '+v.view.rotation+' degrees. Reading aid, NOT candidate-location coordinates. Describe first-to-last character direction in this named view.'}))],observationFrame:[[left/image.width,top/image.height],[right/image.width,bottom/image.height]],observationViewAware:true,independentEvidence:true,taskState:()=>({phase:'reference',source_sha256:sha,evidence_scope:'Source-only label observation; no proposed literal, prior reader or CAD verdict'}),signal,onlyTools:modern?[tool.name]:[tool.name,'cader_view_image'],extraTools:[tool],maxImageViews:modern?0:2,maxModelSteps:4,schemaRepair:{tool:tool.name,maxSteps:1,preserveFields:modern?['status','text','pure_text_region','orientation_view','baseline_direction']:['status','text','rotation','exclusively_label','candidates']},resultText:()=>reading?JSON.stringify(reading):undefined});
  let result=await invoke();
  // Retry only a wire-format failure with no submitted reading or tool effect.
  // This is a fresh source-only read, never a resample of reject/uncertain votes.
  if(result.status==='failed'&&!reading&&Array.isArray(result.tools)&&result.tools.length===0&&(result.errorCode==='MALFORMED_RESPONSE'||result.errorCode==='OUTPUT_TRUNCATED')){
   const failed=result,code:'MALFORMED_RESPONSE'|'OUTPUT_TRUNCATED'=result.errorCode;
   signal?.throwIfAborted();
   if(createHash('sha256').update((await readReferenceImage(root,path)).data).digest('hex')!==sha)throw Error('REFERENCE_CHANGED_RESELECT_REQUIRED');
   reserve();options.onFormatRetry?.({state:'started',failed_run_id:failed.id,error_code:code,source_sha256:sha,bounds:b,retry:1,max_retries:1,native_writes_dispatched:0,quality_accepted:false});
   result=await invoke();
   if(result.status==='succeeded'&&reading){
    if(result.id===failed.id)throw Error('SOURCE_LABEL_FORMAT_RETRY_ID_INVALID');
    failed.recovered_by=result.id;failed.recovery_kind='source_readonly_format_retry';
    const record={failed_run_id:failed.id,retry_run_id:result.id,error_code:code,source_sha256:sha,quality_accepted:false as const};formatRetries.push(record);
    options.onFormatRetry?.({state:'recovered_report_only',...record,retry:1,max_retries:1,native_writes_dispatched:0});
   }else options.onFormatRetry?.({state:'exhausted',failed_run_id:failed.id,retry_run_id:result.id,error_code:code,source_sha256:sha,retry:1,max_retries:1,native_writes_dispatched:0,quality_accepted:false});
  }
  if(result.status!=='succeeded'||!reading)throw Error(result.errorCode??'SOURCE_LABEL_OBSERVATION_INVALID');
  if(preview&&(createHash('sha256').update(await readFile(preview.path)).digest('hex')!==preview.evidence.sha256||createHash('sha256').update(await readFile(preview.evidence.specification_path)).digest('hex')!==preview.evidence.specification_sha256))throw Error('SOURCE_LABEL_PREVIEW_CHANGED');
  if(modern&&digest(sourceLabelRegionBinding(sha,proposal,paths))!==digest(regionBinding))throw Error('SOURCE_LABEL_PATH_SPEC_CHANGED');
  attempts.push({id:result.id,reading,view,context_view:contextView,...orientationContext?{orientation_context_view:orientationContext}:{},...readingViews.length?{reading_views:readingViews}:{},...reading.candidates?.length?{localization_hypotheses:labelLocations(reading,contextCrop,b)}:{},...preview?{numeric_preview:{...preview.evidence,supplied_to_reader:!modern}}:{}});
 }
 return {...formatRetries.length?{format_retries:formatRetries}:{},contract:'cader-source-label-observation/1',image_preparation_revision:IMAGE_VIEW_PREPARATION,...modern?{context_revision:SOURCE_LABEL_CONTEXT_REVISION,report_schema_revision:SOURCE_LABEL_REPORT_REVISION,orientation_revision:SOURCE_LABEL_ORIENTATION_REVISION}:{},method:modern?'source-label-source-region/5':'source-label-context/2',...regionBinding?{region_binding:regionBinding}:{},source_sha256:sha,proposal_sha256:digest(proposal),quality_accepted:false,attempts};
}
