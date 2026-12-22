import {createHash,randomUUID} from 'node:crypto';
import {readFile,writeFile} from 'node:fs/promises';
import {join,resolve} from 'node:path';
import {readReferenceImage} from '@cader/config';
import {validSeparatedOCR,type SeparatedOCR} from './drawing-priors.js';
import {runSourceHelper} from './source-helper.js';

export type LabelLocationCrop=[number,number,number,number];
export interface SourceLabelLocations {
 separated_ocr?: SeparatedOCR;
 contract:'cader-source-label-locations/1';method:'bounded-rapidocr-orthogonal/1';source_sha256:string;crop:LabelLocationCrop;quality_accepted:false;
 candidates:{id:string;text_hypothesis:string;bounds:LabelLocationCrop;quad:number[][];input_rotation_clockwise:0|90;score_not_acceptance:number;isolation_status:'clear'|'uncertain';ink_bounds:LabelLocationCrop|null;touches_crop_edge:boolean;source_approved:false}[];
 source_ink_regions?:{contract:'source-ink-regions/1';source_sha256:string;crop:LabelLocationCrop;components:{id:string;bounds:LabelLocationCrop;pixels:number;touches_crop_edge:boolean}[];row_hypotheses:{axis:'horizontal'|'vertical';component_ids:string[];bounds:LabelLocationCrop}[];truncated:boolean;row_hypotheses_truncated:boolean;not_source_approval:true;quality_accepted:false};
}
/** Search context is bounded by the original owner perception, never a new
 * global census. A proposed label can retain its whole box plus available margin. */
export function sourceLabelSearchCrop(bounds:number[],view:number[]):LabelLocationCrop{
 if(bounds.length!==4||view.length!==4||[...bounds,...view].some(n=>!Number.isFinite(n))||!view.every(Number.isSafeInteger)||view[0]!<0||view[1]!<0||view[2]!<=view[0]!||view[3]!<=view[1]!||bounds[0]!<view[0]!||bounds[1]!<view[1]!||bounds[2]!>view[2]!||bounds[3]!>view[3]!||bounds[2]!<=bounds[0]!||bounds[3]!<=bounds[1]!)throw Error('SOURCE_LABEL_LOCATION_SCOPE_INVALID');
 const left=Math.floor(bounds[0]!),top=Math.floor(bounds[1]!),right=Math.ceil(bounds[2]!),bottom=Math.ceil(bounds[3]!);
 if(right-left>512||bottom-top>512)throw Error('SOURCE_LABEL_LOCATION_SCOPE_INVALID');
 const dx=Math.min(32,Math.floor((512-right+left)/2)),dy=Math.min(32,Math.floor((512-bottom+top)/2)),x=Math.max(Math.ceil(view[0]!),left-dx),y=Math.max(Math.ceil(view[1]!),top-dy);
 return [x,y,Math.min(Math.floor(view[2]!),right+dx)-x,Math.min(Math.floor(view[3]!),bottom+dy)-y];
}
export function parseSourceLabelLocations(value:unknown,source:string,crop:LabelLocationCrop):SourceLabelLocations{
 const v=value as SourceLabelLocations;
 if(v?.contract!=='cader-source-label-locations/1'||v.method!=='bounded-rapidocr-orthogonal/1'||v.source_sha256!==source||JSON.stringify(v.crop)!==JSON.stringify(crop)||v.quality_accepted!==false||!Array.isArray(v.candidates)||v.candidates.length>16||v.candidates.some(c=>!c||typeof c!=='object')||new Set(v.candidates.map(c=>c.id)).size!==v.candidates.length)throw Error('SOURCE_LABEL_LOCATION_REPORT_INVALID');
 for(const c of v.candidates){const b=c.bounds;
  if(typeof c.id!=='string'||!/^[a-f0-9]{24}$/.test(c.id)||typeof c.text_hypothesis!=='string'||!c.text_hypothesis.trim()||c.text_hypothesis.length>256||/[\u0000-\u001f]/u.test(c.text_hypothesis)||!Array.isArray(b)||b.length!==4||!b.every(Number.isSafeInteger)||b[0]<crop[0]||b[1]<crop[1]||b[2]>crop[0]+crop[2]||b[3]>crop[1]+crop[3]||b[0]>=b[2]||b[1]>=b[3]||![0,90].includes(c.input_rotation_clockwise)||!Number.isFinite(c.score_not_acceptance)||c.score_not_acceptance<0||c.score_not_acceptance>1||typeof c.touches_crop_edge!=='boolean'||c.source_approved!==false||!Array.isArray(c.quad)||c.quad.length!==4||c.quad.some(p=>!Array.isArray(p)||p.length!==2||!p.every(Number.isFinite)||p[0]!<b[0]||p[0]!>b[2]||p[1]!<b[1]||p[1]!>b[3]))throw Error('SOURCE_LABEL_LOCATION_CANDIDATE_INVALID');
  const ink=c.ink_bounds;
  if(!['clear','uncertain'].includes(c.isolation_status)||c.isolation_status==='uncertain'&&ink!==null||c.isolation_status==='clear'&&(!Array.isArray(ink)||ink.length!==4||!ink.every(Number.isSafeInteger)||ink[0]<b[0]||ink[1]<b[1]||ink[2]>b[2]||ink[3]>b[3]||ink[0]>=ink[2]||ink[1]>=ink[3]))throw Error('SOURCE_LABEL_LOCATION_INK_INVALID');
 }
 if(v.separated_ocr!==undefined&&!validSeparatedOCR(v.separated_ocr,crop))throw Error('SOURCE_SEPARATED_OCR_INVALID');
 if(v.source_ink_regions!==undefined){const r=v.source_ink_regions,box=(b:number[])=>Array.isArray(b)&&b.length===4&&b.every(Number.isSafeInteger)&&b[0]!>=crop[0]&&b[1]!>=crop[1]&&b[2]!<=crop[0]+crop[2]&&b[3]!<=crop[1]+crop[3]&&b[0]!<b[2]!&&b[1]!<b[3]!;
  if(!r||r.contract!=='source-ink-regions/1'||r.source_sha256!==source||JSON.stringify(r.crop)!==JSON.stringify(crop)||r.not_source_approval!==true||r.quality_accepted!==false||typeof r.truncated!=='boolean'||typeof r.row_hypotheses_truncated!=='boolean'||!Array.isArray(r.components)||r.components.length>128||!Array.isArray(r.row_hypotheses)||r.row_hypotheses.length>64||new Set(r.components.map(c=>c?.id)).size!==r.components.length)throw Error('SOURCE_INK_REGIONS_INVALID');
  for(const c of r.components)if(!c||!/^C\d{3}$/.test(c.id)||!box(c.bounds)||!Number.isSafeInteger(c.pixels)||c.pixels<1||c.pixels>(c.bounds[2]-c.bounds[0])*(c.bounds[3]-c.bounds[1])||c.touches_crop_edge!==(c.bounds[0]===crop[0]||c.bounds[1]===crop[1]||c.bounds[2]===crop[0]+crop[2]||c.bounds[3]===crop[1]+crop[3]))throw Error('SOURCE_INK_COMPONENT_INVALID');
  for(const row of r.row_hypotheses){if(!row||!['horizontal','vertical'].includes(row.axis)||!Array.isArray(row.component_ids)||!row.component_ids.length||new Set(row.component_ids).size!==row.component_ids.length||!box(row.bounds))throw Error('SOURCE_INK_ROW_INVALID');const parts=row.component_ids.map(id=>r.components.find(c=>c.id===id));if(parts.some(c=>!c||c.touches_crop_edge))throw Error('SOURCE_INK_ROW_INVALID');const b=[Math.max(crop[0],Math.min(...parts.map(c=>c!.bounds[0]))-2),Math.max(crop[1],Math.min(...parts.map(c=>c!.bounds[1]))-2),Math.min(crop[0]+crop[2],Math.max(...parts.map(c=>c!.bounds[2]))+2),Math.min(crop[1]+crop[3],Math.max(...parts.map(c=>c!.bounds[3]))+2)];if(JSON.stringify(b)!==JSON.stringify(row.bounds))throw Error('SOURCE_INK_ROW_INVALID');}
 }
 return structuredClone(v);
}
export async function locateSourceLabels(options:{root:string;workspace:string;runDirectory:string},path:string,source:string,crop:LabelLocationCrop,signal:AbortSignal){
 const image=await readReferenceImage(options.workspace,path);
 if(createHash('sha256').update(image.data).digest('hex')!==source)throw Error('SOURCE_LABEL_LOCATION_IMAGE_CHANGED');
 if(crop.length!==4||!crop.every(Number.isSafeInteger)||crop[0]<0||crop[1]<0||crop[2]<=0||crop[3]<=0||crop[2]>512||crop[3]>512||crop[0]+crop[2]>image.width||crop[1]+crop[3]>image.height)throw Error('SOURCE_LABEL_LOCATION_SCOPE_INVALID');
 const id=randomUUID(),input=join(options.runDirectory,'label-locations-'+id+'.input.json'),output=join(options.runDirectory,'label-locations-'+id+'.json');
 await writeFile(input,JSON.stringify({source_path:path,source_sha256:source,crop}),{flag:'wx'});
 const python=resolve(options.root,'cader-mcp/.venv',process.platform==='win32'?'Scripts/python.exe':'bin/python');
 await runSourceHelper({python,args:['-m','cader_mcp.source_label_components',input,output],root:options.root,signal,diagnostic:output+'.diagnostic',metadata:{source_sha256:source,crop}});
 const after=await readReferenceImage(options.workspace,path);if(createHash('sha256').update(after.data).digest('hex')!==source)throw Error('SOURCE_LABEL_LOCATION_IMAGE_CHANGED');
 const result=parseSourceLabelLocations(JSON.parse(await readFile(output,'utf8')),source,crop);if(!result.source_ink_regions)throw Error('SOURCE_INK_REGIONS_REQUIRED');return result;
}
