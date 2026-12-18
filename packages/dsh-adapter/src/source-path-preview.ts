import sharp from 'sharp';
import {createHash} from 'node:crypto';
import {mkdir,writeFile,readFile} from 'node:fs/promises';
import {join} from 'node:path';
import type {SourceItem} from './reference-index.js';
import type {ImageView} from './image-view.js';
export interface SourcePathPreviewContext {items:SourceItem[];snapshot_sha256:string}

async function persistPreview(directory:string,specification:object,svg:string|Buffer){
 const specification_sha256=createHash('sha256').update(JSON.stringify(specification)).digest('hex');
 const data=await sharp(Buffer.from(svg)).png().toBuffer(),sha256=createHash('sha256').update(data).digest('hex');
 await mkdir(directory,{recursive:true});const path=join(directory,specification_sha256+'.png'),specification_path=join(directory,specification_sha256+'.json');
 for(const [file,bytes]of [[path,data],[specification_path,Buffer.from(JSON.stringify(specification))]]as const){try{await writeFile(file,bytes,{flag:'wx'});}catch(error){if((error as NodeJS.ErrnoException).code!=='EEXIST')throw error;if(!bytes.equals(await readFile(file)))throw Error('SOURCE_PATH_PREVIEW_CHANGED');}}
 return {specification_sha256,specification_path,path,sha256};
}

/** Measurement aid only. Keep the unmodified source as a separate BASE;
 * colored numeric ink on this COPY neither changes source nor proves CAD. */
export async function sourcePathOverlay(directory:string,source:string,data:Buffer,item:SourceItem,crop:NonNullable<ImageView['crop']>){
 if(createHash('sha256').update(data).digest('hex')!==source)throw Error('SOURCE_PATH_OVERLAY_SOURCE_CHANGED');
 await sourcePathPreview(directory,source,item,crop); // Reuse the finite, bounded geometry validator.
 if(item.kind!=='path')throw Error('SOURCE_PATH_PREVIEW_SCOPE_INVALID');
 const actual=await sharp(data,{limitInputPixels:40_000_000}).extract(crop).flatten({background:'#ffffff'}).png().toBuffer();
 const points=item.points.map(([x,y])=>`${x-crop.left},${y-crop.top}`).join(' ');
 const layer=Buffer.from(`<svg xmlns="http://www.w3.org/2000/svg" width="${crop.width}" height="${crop.height}"><${item.closed?'polygon':'polyline'} points="${points}" fill="none" stroke="#be00be" stroke-opacity="0.5" stroke-width="${item.stroke_width??1}" stroke-linecap="round" stroke-linejoin="round"/></svg>`);
 const combined=await sharp(actual).composite([{input:layer}]).png().toBuffer();
 const specification={contract:'numeric-source-path-overlay/1',source_sha256:source,target_sha256:createHash('sha256').update(JSON.stringify(item)).digest('hex'),source_crop_sha256:createHash('sha256').update(actual).digest('hex'),item,crop,authority:'Actual source COPY with translucent magenta numeric candidate; not unmodified source, not CAD, not approval. Use separate unmodified BASE for truth.'};
 const saved=await persistPreview(directory,specification,combined);
 const {item:_item,...metadata}=specification;
 return {path:saved.path,evidence:{...metadata,...saved,width:crop.width,height:crop.height}};
}

/** Complete bounded numeric group, not source pixels and never a CAD render. */
export async function sourceLabelPathPreview(directory:string,source:string,paths:SourceItem[],crop:NonNullable<ImageView['crop']>){
 if(!/^[a-f0-9]{64}$/.test(source)||!paths.length||paths.length>63||new Set(paths.map(p=>p.id)).size!==paths.length||Object.values(crop).some(n=>!Number.isSafeInteger(n))||crop.left<0||crop.top<0||crop.width<1||crop.height<1||Math.max(crop.width,crop.height)>1024||paths.some(p=>p.kind!=='path'||p.points.length<2||!Number.isFinite(p.stroke_width??1)||(p.stroke_width??1)<.25||(p.stroke_width??1)>20||p.points.some(v=>v.length!==2||v.some(n=>!Number.isFinite(n))||v[0]<crop.left||v[1]<crop.top||v[0]>crop.left+crop.width||v[1]>crop.top+crop.height))||paths.reduce((n,p)=>n+(p.kind==='path'?p.points.length:0),0)>4096)throw Error('SOURCE_LABEL_PREVIEW_SCOPE_INVALID');
 const specification={contract:'numeric-source-label-preview/1',source_sha256:source,paths,crop,authority:'Unverified selected numeric paths ONLY; not original pixels, not CAD, not text or membership approval'};
 const shapes=paths.map(p=>{if(p.kind!=='path')throw Error('SOURCE_LABEL_PREVIEW_SCOPE_INVALID');return `<${p.closed?'polygon':'polyline'} points="${p.points.map(([x,y])=>`${x-crop.left},${y-crop.top}`).join(' ')}" fill="none" stroke="black" stroke-width="${p.stroke_width??1}" stroke-linecap="round" stroke-linejoin="round"/>`;}).join('');
 const svg=`<svg xmlns="http://www.w3.org/2000/svg" width="${crop.width}" height="${crop.height}"><rect width="100%" height="100%" fill="white"/>${shapes}</svg>`;
 const saved=await persistPreview(directory,specification,svg);
 const {paths:_paths,...metadata}=specification;
 return {path:saved.path,evidence:{...metadata,path_ids:paths.map(p=>p.id),paths_sha256:createHash('sha256').update(JSON.stringify(paths)).digest('hex'),...saved,width:crop.width,height:crop.height}};
}

/** Numeric proposal illustration only: never a source image or CAD receipt. */
export async function sourcePathPreview(directory:string,source:string,item:SourceItem,crop:NonNullable<ImageView['crop']>,context?:SourcePathPreviewContext){
 if(item.kind!=='path'||!/^[a-f0-9]{64}$/.test(source)||item.points.length<2||item.points.length>256||Object.values(crop).some(n=>!Number.isSafeInteger(n))||crop.left<0||crop.top<0||crop.width<1||crop.height<1||Math.max(crop.width,crop.height)>1024||!Number.isFinite(item.stroke_width??1)||(item.stroke_width??1)<.25||(item.stroke_width??1)>20||item.points.some(p=>p.length!==2||p.some(n=>!Number.isFinite(n))||p[0]<crop.left||p[1]<crop.top||p[0]>crop.left+crop.width||p[1]>crop.top+crop.height))throw Error('SOURCE_PATH_PREVIEW_SCOPE_INVALID');
 if(context&&(!/^[a-f0-9]{64}$/.test(context.snapshot_sha256)||context.items.length>256||new Set(context.items.map(i=>i.id)).size!==context.items.length||context.items.some(i=>i.id===item.id||i.kind!=='path'||i.points.length<2||!Number.isFinite(i.stroke_width??1)||(i.stroke_width??1)<.25||(i.stroke_width??1)>20||i.points.some(p=>p.length!==2||p.some(n=>!Number.isFinite(n)||Math.abs(n)>1_000_000)))||context.items.reduce((n,i)=>n+(i.kind==='path'?i.points.length:0),0)>16384))throw Error('SOURCE_PATH_PREVIEW_CONTEXT_INVALID');
 const specification={contract:context?'numeric-source-path-context/1':'numeric-source-path-preview/1',source_sha256:source,item,crop,...context?{context}:{},authority:'Unverified numeric candidate; not original pixels, not CAD, not acceptance'};
 const shape=(i:SourceItem,color:string)=>{if(i.kind!=='path')throw Error('SOURCE_PATH_PREVIEW_CONTEXT_INVALID');const points=i.points.map(([x,y])=>`${x-crop.left},${y-crop.top}`).join(' ');return `<${i.closed?'polygon':'polyline'} points="${points}" fill="none" stroke="${color}" stroke-width="${i.stroke_width??1}" stroke-linecap="round" stroke-linejoin="round"/>`;};
 const svg=`<svg xmlns="http://www.w3.org/2000/svg" width="${crop.width}" height="${crop.height}"><rect width="100%" height="100%" fill="white"/>${context?.items.map(i=>shape(i,'#777')).join('')??''}${shape(item,context?'#c00000':'black')}</svg>`;
 const {specification_sha256,specification_path,path,sha256}=await persistPreview(directory,specification,svg);
 const {context:_context,...metadata}=specification;
 const evidence={...metadata,...context?{context:{snapshot_sha256:context.snapshot_sha256,paths:context.items.map(i=>({id:i.id,sha256:createHash('sha256').update(JSON.stringify(i)).digest('hex')})),scope:'Gray other paths, red proposed path. Numeric context only; never source or CAD evidence.'}}:{},specification_sha256,specification_path,path,sha256,width:crop.width,height:crop.height};
 return {path,evidence};
}
