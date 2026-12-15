import {readFile,writeFile} from 'node:fs/promises';
import {resolve,join,dirname,basename} from 'node:path';
import {createHash,randomUUID} from 'node:crypto';
import {workspacePath,readReferenceImage} from '@cader/config';
import {runSourceHelper} from './source-helper.js';
import {fileURLToPath} from 'node:url';
import {existsSync} from 'node:fs';
import {paletteOnlyNativeWmf} from './native-negative-observation.js';
export function nativeEntityRendererAvailable(){return process.platform==='win32'&&existsSync(resolve(fileURLToPath(new URL('../../../',import.meta.url)),'cader-mcp/.venv/Lib/site-packages/PIL/Image.py'));}
export async function renderNativeEntityWmf(options:{root?:string;workspace:string;runDirectory:string},sourcePath:string,sourceSha:string,outputPath:string,minLongEdge:number,signal:AbortSignal){
 const root=options.root??fileURLToPath(new URL('../../../',import.meta.url));
 const source=await workspacePath(options.workspace,sourcePath),output=join(await workspacePath(options.workspace,dirname(resolve(options.workspace,outputPath))),basename(outputPath));
 const digest=(data:Uint8Array)=>createHash('sha256').update(data).digest('hex');
 if(digest(await readFile(source))!==sourceSha)throw Error('NATIVE_ENTITY_WMF_CHANGED');
 const id=randomUUID(),input=join(options.runDirectory,`entity-render-${id}.input.json`),report=join(options.runDirectory,`entity-render-${id}.json`);
 await writeFile(input,JSON.stringify({source_path:source,source_sha256:sourceSha,output_path:output,min_long_edge:minLongEdge}),{flag:'wx'});
 const python=resolve(root,'cader-mcp/.venv',process.platform==='win32'?'Scripts/python.exe':'bin/python');
 await runSourceHelper({python,args:['-m','cader_mcp.native_entity_render',input,report],root,signal,diagnostic:report+'.diagnostic',metadata:{scope:'Renderer only, preceding native capture audited separately',source_sha256:sourceSha}});
 const r=JSON.parse(await readFile(report,'utf8')),png=await readReferenceImage(options.workspace,output);
 if(r.contract!=='cader-native-entity-raster/1'||r.source_sha256!==sourceSha||r.png_sha256!==digest(png.data)||digest(await readFile(source))!==sourceSha||r.width!==png.width||r.height!==png.height||Math.max(png.width,png.height)<minLongEdge||r.interpolated_source_image!==false||r.pixel_to_cad!==null||r.cad_verified_by_renderer!==false||r.quality_accepted!==false)throw Error('NATIVE_ENTITY_RENDER_BINDING_INVALID');
 if(r.negative_only===true&&(r.foreground_bounds!==null||r.negative_reason!=='no-native-wmf-paint-records'||!paletteOnlyNativeWmf(await readFile(source))))throw Error('NATIVE_ENTITY_NEGATIVE_BINDING_INVALID');
 return {path:output,render:r};
}
