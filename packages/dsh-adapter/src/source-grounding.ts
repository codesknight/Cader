import sharp from 'sharp';
import {createHash,randomUUID}from'node:crypto';import{mkdir,writeFile}from'node:fs/promises';import{join}from'node:path';
import{readReferenceImage,parseSourceReferenceTarget}from'@cader/config';import type{ToolDefinition}from'@deepseek-ai/dsh-tools';
import type{AgentResult}from'./live.js';import{prepareImageView}from'./image-view.js';import{assertToolArguments}from'./tool-validation.js';
export const SOURCE_GROUNDING_REVISION='source-object-grid/2';
export interface GroundingCrop{left:number;top:number;width:number;height:number}
export interface GroundingClaim{type:string;location?:string;reference_target?:{description:string;literal?:string}}
type Cell={id:string;bounds:[number,number,number,number]};
type Reading={status:'visible'|'absent'|'uncertain';cell_ids:string[];evidence:string};
export interface SourceGroundingEvidence{contract:typeof SOURCE_GROUNDING_REVISION;source_sha256:string;crop:GroundingCrop;claim_sha256:string;grid_sha256:string;cells:Cell[];attempts:{id:string;reading:Reading;source_view_sha256:string;marked_view_sha256:string}[];bounds:[[number,number],[number,number]]|null;quality_accepted:false}
const digest=(v:unknown)=>createHash('sha256').update(JSON.stringify(v)).digest('hex');
export const sourceGroundingCacheKey=(source:string,crop:GroundingCrop,claim_sha256:string)=>digest({revision:SOURCE_GROUNDING_REVISION,source,crop,claim_sha256});
// The original type/location remain in the immutable parent report. Neither
// enters this independent reader or its cache identity: location frequently
// embeds the very guessed coordinates this step must independently verify.
export function groundingClaim(claim:GroundingClaim){try{return{reference_target:parseSourceReferenceTarget(claim.reference_target)};}catch{throw Error('SOURCE_GROUNDING_TARGET_INVALID');}}
export function sourceGridCells(crop:GroundingCrop):Cell[]{
 if(!crop||![crop.left,crop.top,crop.width,crop.height].every(Number.isSafeInteger)||crop.left<0||crop.top<0||crop.width<2||crop.height<2||Math.max(crop.width,crop.height)>4096)throw Error('SOURCE_GROUNDING_SCOPE_INVALID');
 const cols=Math.min(8,Math.max(1,Math.floor(crop.width/80))),rows=Math.min(6,Math.max(1,Math.floor(crop.height/80)));
 return Array.from({length:cols*rows},(_,i)=>{const x=i%cols,y=Math.floor(i/cols);return{id:String.fromCharCode(65+y)+(x+1),bounds:[crop.left+Math.floor(x*crop.width/cols),crop.top+Math.floor(y*crop.height/rows),crop.left+Math.floor((x+1)*crop.width/cols),crop.top+Math.floor((y+1)*crop.height/rows)]};});
}
export function sourceGroundingBounds(e:SourceGroundingEvidence,source:string,crop:GroundingCrop,claim:GroundingClaim){
 const cells=sourceGridCells(crop),map=new Map(cells.map(c=>[c.id,c]));
 if(!e||e.contract!==SOURCE_GROUNDING_REVISION||e.source_sha256!==source||e.quality_accepted!==false||digest(e.crop)!==digest(crop)||digest(e.cells)!==digest(cells)||e.grid_sha256!==digest({source,crop,cells})||e.claim_sha256!==digest(groundingClaim(claim))||!Array.isArray(e.attempts)||e.attempts.length!==2||new Set(e.attempts.map(a=>a.id)).size!==2||e.attempts.some(a=>!a.id||!/^[a-f0-9]{64}$/.test(a.source_view_sha256)||!/^[a-f0-9]{64}$/.test(a.marked_view_sha256)||!a.reading||!['visible','absent','uncertain'].includes(a.reading.status)||typeof a.reading.evidence!=='string'||!a.reading.evidence.trim()||a.reading.evidence.length>600||!Array.isArray(a.reading.cell_ids)||a.reading.cell_ids.length>cells.length||new Set(a.reading.cell_ids).size!==a.reading.cell_ids.length||a.reading.cell_ids.some(id=>!map.has(id))||(a.reading.status==='visible'?a.reading.cell_ids.length===0:a.reading.cell_ids.length!==0)))throw Error('SOURCE_GROUNDING_EVIDENCE_INVALID');
 const [a,b]=e.attempts.map(a=>a.reading);let bounds:SourceGroundingEvidence['bounds']=null;
 if(a!.status==='visible'&&b!.status==='visible'&&a!.cell_ids.some(id=>b!.cell_ids.includes(id))){
  const selected=[...new Set([...a!.cell_ids,...b!.cell_ids])].map(id=>map.get(id)!.bounds),x=Math.min(...selected.map(b=>b[0])),y=Math.min(...selected.map(b=>b[1])),right=Math.max(...selected.map(b=>b[2])),bottom=Math.max(...selected.map(b=>b[3]));
  bounds=[[(x-crop.left)/crop.width,(y-crop.top)/crop.height],[(right-crop.left)/crop.width,(bottom-crop.top)/crop.height]];
 }
 if(digest(e.bounds)!==digest(bounds))throw Error('SOURCE_GROUNDING_BOUNDS_CHANGED');return bounds;
}
/** Two source-only readers choose program-marked cells. No CAD, guessed pixels,
 * source-role approval or task acceptance is granted by this localisation. */
export async function locateSourceDefect(run:(profile:string,instruction:string,request:any)=>Promise<AgentResult>,profile:string,workspace:string,directory:string,path:string,source:string,crop:GroundingCrop,claim:GroundingClaim,signal?:AbortSignal,reserve:()=>void=()=>{},cache?:Map<string,SourceGroundingEvidence>){
 const image=await readReferenceImage(workspace,path);if(createHash('sha256').update(image.data).digest('hex')!==source)throw Error('REFERENCE_CHANGED_RESELECT_REQUIRED');
 const cacheKey=sourceGroundingCacheKey(source,crop,digest(groundingClaim(claim))),saved=cache?.get(cacheKey);if(saved){sourceGroundingBounds(saved,source,crop,claim);return structuredClone(saved);}
 const cells=sourceGridCells(crop);if(crop.left+crop.width>image.width||crop.top+crop.height>image.height||typeof claim.type!=='string'||!claim.type.trim()||claim.type.length>600||typeof(claim.location??'')!=='string'||(claim.location??'').length>600)throw Error('SOURCE_GROUNDING_SCOPE_INVALID');
 const folder=join(directory,'source-grounding',randomUUID());await mkdir(folder,{recursive:true});
 const base=await sharp(image.data,{limitInputPixels:40_000_000}).extract(crop).flatten({background:'#ffffff'}).png().toBuffer();
 const marks=cells.map(c=>{const[x,y,a,b]=c.bounds.map((n,i)=>n-(i%2?crop.top:crop.left));return '<rect x="'+x+'" y="'+y+'" width="'+(a!-x!)+'" height="'+(b!-y!)+'" fill="none" stroke="#c000c0" stroke-opacity=".45" stroke-width=".8"/><rect x="'+(x!+1)+'" y="'+(y!+1)+'" width="24" height="15" fill="white" fill-opacity=".85"/><text x="'+(x!+3)+'" y="'+(y!+13)+'" font-family="sans-serif" font-size="12" fill="#900090">'+c.id+'</text>';}).join('');
 const png=await sharp(base).composite([{input:Buffer.from('<svg xmlns="http://www.w3.org/2000/svg" width="'+crop.width+'" height="'+crop.height+'">'+marks+'</svg>')}]).png().toBuffer(),marked=join(folder,'marked-source.png');await writeFile(marked,png,{flag:'wx'});
 const view={crop,display_scale:Math.min(4,Math.max(1,Math.ceil(1200/Math.max(crop.width,crop.height))))},actual=await prepareImageView(workspace,path,view),markedView=await prepareImageView(workspace,marked,{display_scale:view.display_scale}),markedHash=markedView.audit.view_sha256;if(markedView.audit.source_sha256!==createHash('sha256').update(png).digest('hex'))throw Error('SOURCE_GROUNDING_MARKED_IMAGE_CHANGED');
 if(actual.audit.source_sha256!==source)throw Error('REFERENCE_CHANGED_RESELECT_REQUIRED');
 const evidence:SourceGroundingEvidence={contract:SOURCE_GROUNDING_REVISION,source_sha256:source,crop:{...crop},claim_sha256:digest(groundingClaim(claim)),grid_sha256:digest({source,crop,cells}),cells,attempts:[],bounds:null,quality_accepted:false};
 for(let i=0;i<2;i++){
  reserve();let reading:Reading|undefined;
  const tool:ToolDefinition={name:'cader_submit_source_target_cells',description:'Locate the requested reference region using supplied source cell IDs only, including source blank space for an alleged CAD addition. No CAD or defect approval.',parameters:{type:'object',additionalProperties:false,properties:{status:{type:'string',enum:['visible','absent','uncertain']},cell_ids:{type:'array',uniqueItems:true,maxItems:cells.length,items:{type:'string',enum:cells.map(c=>c.id)}},evidence:{type:'string',minLength:1,maxLength:600}},required:['status','cell_ids','evidence'],allOf:[{if:{properties:{status:{const:'visible'}},required:['status']},then:{properties:{cell_ids:{type:'array',minItems:1}}},else:{properties:{cell_ids:{type:'array',maxItems:0}}}}]},output:{schema:{type:'string'},render:(_a,v)=>[{type:'text',text:String(v)}]},async execute(args,exec){assertToolArguments(tool,args);reading=structuredClone(args as Reading);exec.concludeTurn();return JSON.stringify({reading,quality_accepted:false});}};
  const result=await run(profile,'只做原图目标定位，不查看CAD，不确认CAD缺陷。BASE是未修改原图；NUMBERED COPY是同裁片的编号测量副本，不是真实图元。根据请求描述，在原图找出被指称的对象或参考位置，选择覆盖其完整范围的网格ID；若报告指称CAD多出对象，应定位原图中相应空白/相邻锚点所在位置，不要求原图含该新增对象；visible表示参考位置可观察而非证明该新增对象存在；跨格对象需全部覆盖。只返回实际印在副本上的ID，不估算像素/归一化坐标。找不到对象返回absent，无法可靠定位返回uncertain，两种情况cell_ids=[]。不要将旁边无关图形认作被请求文字、不要根据工程常识补对象。仅调用cader_submit_source_target_cells，不能给绘图或验收结论。'+JSON.stringify({target:groundingClaim(claim),cells:cells.map(c=>c.id)}),{image:path,imageView:view,sourceDetails:[{path:marked,view:{display_scale:view.display_scale},label:'NUMBERED COPY OF SAME SOURCE BASE — grid IDs are measurement aids, NOT CAD or unmodified source.'}],onlyTools:[tool.name],extraTools:[tool],maxImageViews:0,maxModelSteps:3,independentEvidence:true,signal,schemaRepair:{tool:tool.name,maxSteps:1,preserveFields:['status','cell_ids']},taskState:()=>({phase:'reference',source_sha256:source,scope:'Source-object location only; no CAD, prior coordinates, prior reader verdict or acceptance'}),resultText:()=>reading?JSON.stringify(reading):undefined});
  if(result.status!=='succeeded'||!reading)throw Error(result.errorCode??'SOURCE_GROUNDING_REPORT_INVALID');evidence.attempts.push({id:result.id,reading,source_view_sha256:actual.audit.view_sha256,marked_view_sha256:markedHash});
 }
 const[a,b]=evidence.attempts.map(a=>a.reading);if(a!.status==='visible'&&b!.status==='visible'&&a!.cell_ids.some(id=>b!.cell_ids.includes(id))){const selected=[...new Set([...a!.cell_ids,...b!.cell_ids])].map(id=>cells.find(c=>c.id===id)!.bounds);evidence.bounds=[[(Math.min(...selected.map(b=>b[0]))-crop.left)/crop.width,(Math.min(...selected.map(b=>b[1]))-crop.top)/crop.height],[(Math.max(...selected.map(b=>b[2]))-crop.left)/crop.width,(Math.max(...selected.map(b=>b[3]))-crop.top)/crop.height]];}
 sourceGroundingBounds(evidence,source,crop,claim);const again=await readReferenceImage(workspace,path);if(createHash('sha256').update(again.data).digest('hex')!==source)throw Error('REFERENCE_CHANGED_RESELECT_REQUIRED');await writeFile(join(folder,'report.json'),JSON.stringify(evidence,null,2),{flag:'wx'});if(evidence.bounds)cache?.set(cacheKey,structuredClone(evidence));return evidence;
}
