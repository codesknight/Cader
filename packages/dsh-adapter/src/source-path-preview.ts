import sharp from 'sharp';
import {createHash} from 'node:crypto';
import {mkdir,writeFile,readFile} from 'node:fs/promises';
import {join} from 'node:path';
import type {SourceItem} from './reference-index.js';
import type {ImageView} from './image-view.js';

/** Numeric proposal illustration only: never a source image or CAD receipt. */
export async function sourcePathPreview(directory:string,source:string,item:SourceItem,crop:NonNullable<ImageView['crop']>){
 if(item.kind!=='path'||!/^[a-f0-9]{64}$/.test(source)||item.points.length<2||item.points.length>256||Object.values(crop).some(n=>!Number.isSafeInteger(n))||crop.left<0||crop.top<0||crop.width<1||crop.height<1||Math.max(crop.width,crop.height)>1024||!Number.isFinite(item.stroke_width??1)||(item.stroke_width??1)<.25||(item.stroke_width??1)>20||item.points.some(p=>p.length!==2||p.some(n=>!Number.isFinite(n))||p[0]<crop.left||p[1]<crop.top||p[0]>crop.left+crop.width||p[1]>crop.top+crop.height))throw Error('SOURCE_PATH_PREVIEW_SCOPE_INVALID');
 const specification={contract:'numeric-source-path-preview/1',source_sha256:source,item,crop,authority:'Unverified numeric candidate; not original pixels, not CAD, not acceptance'};
 const specification_sha256=createHash('sha256').update(JSON.stringify(specification)).digest('hex');
 const points=item.points.map(([x,y])=>`${x-crop.left},${y-crop.top}`).join(' ');
 const svg=`<svg xmlns="http://www.w3.org/2000/svg" width="${crop.width}" height="${crop.height}"><rect width="100%" height="100%" fill="white"/><${item.closed?'polygon':'polyline'} points="${points}" fill="none" stroke="black" stroke-width="${item.stroke_width??1}" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
 const data=await sharp(Buffer.from(svg)).png().toBuffer(),sha256=createHash('sha256').update(data).digest('hex');
 await mkdir(directory,{recursive:true});const path=join(directory,specification_sha256+'.png');
 try{await writeFile(path,data,{flag:'wx'});}catch(error){if((error as NodeJS.ErrnoException).code!=='EEXIST')throw error;if(!data.equals(await readFile(path)))throw Error('SOURCE_PATH_PREVIEW_CHANGED');}
 const evidence={...specification,specification_sha256,path,sha256,width:crop.width,height:crop.height};
 return {path,evidence};
}
