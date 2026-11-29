import sharp from 'sharp';
import {createHash} from 'node:crypto';
import {mkdir,writeFile,readFile} from 'node:fs/promises';
import {join} from 'node:path';
import type {SourceItem} from './reference-index.js';
import type {ImageView} from './image-view.js';
export interface SourcePathPreviewContext {items:SourceItem[];snapshot_sha256:string}

/** Numeric proposal illustration only: never a source image or CAD receipt. */
export async function sourcePathPreview(directory:string,source:string,item:SourceItem,crop:NonNullable<ImageView['crop']>,context?:SourcePathPreviewContext){
 if(item.kind!=='path'||!/^[a-f0-9]{64}$/.test(source)||item.points.length<2||item.points.length>256||Object.values(crop).some(n=>!Number.isSafeInteger(n))||crop.left<0||crop.top<0||crop.width<1||crop.height<1||Math.max(crop.width,crop.height)>1024||!Number.isFinite(item.stroke_width??1)||(item.stroke_width??1)<.25||(item.stroke_width??1)>20||item.points.some(p=>p.length!==2||p.some(n=>!Number.isFinite(n))||p[0]<crop.left||p[1]<crop.top||p[0]>crop.left+crop.width||p[1]>crop.top+crop.height))throw Error('SOURCE_PATH_PREVIEW_SCOPE_INVALID');
 if(context&&(!/^[a-f0-9]{64}$/.test(context.snapshot_sha256)||context.items.length>256||new Set(context.items.map(i=>i.id)).size!==context.items.length||context.items.some(i=>i.id===item.id||i.kind!=='path'||i.points.length<2||!Number.isFinite(i.stroke_width??1)||(i.stroke_width??1)<.25||(i.stroke_width??1)>20||i.points.some(p=>p.length!==2||p.some(n=>!Number.isFinite(n)||Math.abs(n)>1_000_000)))||context.items.reduce((n,i)=>n+(i.kind==='path'?i.points.length:0),0)>16384))throw Error('SOURCE_PATH_PREVIEW_CONTEXT_INVALID');
 const specification={contract:context?'numeric-source-path-context/1':'numeric-source-path-preview/1',source_sha256:source,item,crop,...context?{context}:{},authority:'Unverified numeric candidate; not original pixels, not CAD, not acceptance'};
 const specification_sha256=createHash('sha256').update(JSON.stringify(specification)).digest('hex');
 const shape=(i:SourceItem,color:string)=>{if(i.kind!=='path')throw Error('SOURCE_PATH_PREVIEW_CONTEXT_INVALID');const points=i.points.map(([x,y])=>`${x-crop.left},${y-crop.top}`).join(' ');return `<${i.closed?'polygon':'polyline'} points="${points}" fill="none" stroke="${color}" stroke-width="${i.stroke_width??1}" stroke-linecap="round" stroke-linejoin="round"/>`;};
 const svg=`<svg xmlns="http://www.w3.org/2000/svg" width="${crop.width}" height="${crop.height}"><rect width="100%" height="100%" fill="white"/>${context?.items.map(i=>shape(i,'#777')).join('')??''}${shape(item,context?'#c00000':'black')}</svg>`;
 const data=await sharp(Buffer.from(svg)).png().toBuffer(),sha256=createHash('sha256').update(data).digest('hex');
 await mkdir(directory,{recursive:true});const path=join(directory,specification_sha256+'.png'),specification_path=join(directory,specification_sha256+'.json');
 for(const [file,bytes]of [[path,data],[specification_path,Buffer.from(JSON.stringify(specification))]]as const){try{await writeFile(file,bytes,{flag:'wx'});}catch(error){if((error as NodeJS.ErrnoException).code!=='EEXIST')throw error;if(!bytes.equals(await readFile(file)))throw Error('SOURCE_PATH_PREVIEW_CHANGED');}}
 const {context:_context,...metadata}=specification;
 const evidence={...metadata,...context?{context:{snapshot_sha256:context.snapshot_sha256,paths:context.items.map(i=>({id:i.id,sha256:createHash('sha256').update(JSON.stringify(i)).digest('hex')})),scope:'Gray other paths, red proposed path. Numeric context only; never source or CAD evidence.'}}:{},specification_sha256,specification_path,path,sha256,width:crop.width,height:crop.height};
 return {path,evidence};
}
