import {baiduPage} from './baidu-ocr.js';
import {createHash} from 'node:crypto';
import {mkdir,readFile,writeFile} from 'node:fs/promises';
import {join,resolve} from 'node:path';
import {z} from 'zod';
import {loadConfig,readPng,requireCredential,workspacePath} from '@cader/config';
import {sheetWindow} from '@cader/dsh-adapter';

const sum=(bytes:Buffer)=>createHash('sha256').update(bytes).digest('hex');
const coord=z.number().int().nonnegative();
const windowSchema=z.tuple([coord,coord,coord,coord,z.union([z.literal(0),z.literal(90),z.literal(270)])]);
const resultSchema=z.object({
  object:z.literal('ocr.result'),purpose:z.literal('rich_layout_recognition'),page_count:z.literal(1),
  pages:z.tuple([z.object({index:z.literal(0),text:z.string().max(200000),finish_reason:z.literal('stop')})])
});

const lineSchema=resultSchema.extend({purpose:z.literal('text_recognition')});
export function parseOcrResponse(value:unknown,line=false){
  if(!value||typeof value!=='object'||'error' in value)throw Error('OCR_PROVIDER_ERROR');
  const parsed=(line?lineSchema:resultSchema).safeParse(value);
  if(!parsed.success)throw Error('OCR_INCOMPLETE_RESPONSE');
  return parsed.data.pages[0].text;
}

export async function recognizeWindow(png:Buffer,credential:string,send:typeof fetch=fetch,line=false){
  const form=new FormData();
  form.set('purpose',line?'text_recognition':'rich_layout_recognition');
  form.set('file',new Blob([new Uint8Array(png)],{type:'image/png'}),'window.png');
  const r=await send('https://api.deepseek.com/v1/tools/ocr',{
    method:'POST',body:form,headers:{Authorization:'Bearer '+credential},
    redirect:'error',signal:AbortSignal.timeout(185000)});
  if(!r.ok)throw Error('OCR_HTTP_'+r.status);
  return parseOcrResponse(await r.json(),line);
}

export type BoundRead={source:string;window:number[];png:string;id:string;patch:Buffer;text:string};
export async function runSheetOcr(root:string,planFile:string,authorized:boolean,line=false,
  bound?:{sha256:string;path:string;allowed:()=>boolean;windows?:number[][];record?:(read:BoundRead)=>void},
  provider:'deepseek'|'baidu'='deepseek'){
  if(authorized!==true||(!line&&provider==='baidu')||!['deepseek','baidu'].includes(provider))throw Error('USAGE_ERROR');
  const privateRoot=await workspacePath(root,'.cader/runs');
  const path=await workspacePath(privateRoot,resolve(root,planFile));
  const plan=z.array(z.object({sha256:z.string().regex(/^[0-9a-f]{64}$/),
    path:z.string().min(1),windows:z.array(windowSchema).min(1).max(24)}).strict()).min(1).max(50)
    .parse(JSON.parse(await readFile(path,'utf8')));
  if(bound&&(!line||plan.length!==1||plan[0]!.windows.length>3||
    plan[0]!.sha256!==bound.sha256||plan[0]!.path!==bound.path||
    (bound.windows&&JSON.stringify(plan[0]!.windows)!==JSON.stringify(bound.windows))))throw Error('OCR_SCOPE');
  if(provider==='baidu')return baiduPage(root,privateRoot,plan,bound);
  const profile=(await loadConfig(root)).profiles.find(p=>p.role==='vision');
  if(!profile||new URL(profile.base_url).origin!=='https://api.deepseek.com')throw Error('OCR_PROVIDER_REQUIRED');
  requireCredential(profile);
  const dir=join(privateRoot,line?'ocr-line-v2':'ocr-layout-v1');
  await mkdir(dir,{recursive:true});
  await workspacePath(privateRoot,dir);
  const summary={requested:0,completed:0,cached:0,failed:0};
  for(const item of plan){
    const raw=await readPng(privateRoot,item.path,'sheet');
    if(sum(raw)!==item.sha256)throw Error('OCR_SOURCE_CHANGED');
    const tasks=item.windows.slice();
    await Promise.all(Array.from({length:Math.min(4,tasks.length)},async()=>{
      while(tasks.length){
        const window=tasks.shift()!;
        const [x,y,w,h,turn]=window;
        const patch=await sheetWindow(raw,[x,y,w,h],turn,line?3:1);
        const binding={source:item.sha256,window,png:sum(patch)};
        const id=sum(Buffer.from(JSON.stringify(binding)));
        const cache=join(dir,id+'.json');
        try{
          const saved=JSON.parse(await readFile(await workspacePath(dir,cache),'utf8'));
          if(saved.source!==item.sha256||saved.png!==binding.png||JSON.stringify(saved.window)!==JSON.stringify(window)||typeof saved.text!=='string')
            throw Error('OCR_CACHE_MISMATCH');
          bound?.record?.({...binding,id,patch,text:saved.text});
          summary.cached++;
          continue;
        }catch(e){if((e as NodeJS.ErrnoException).code!=='ENOENT')throw e;}
        if(bound&&!bound.allowed())throw Error('OCR_SCOPE');
        const claim=join(dir,id+'.claim');
        try{await writeFile(claim,JSON.stringify(binding),{flag:'wx'});}
        catch(e){if((e as NodeJS.ErrnoException).code==='EEXIST'){summary.failed++;continue;}throw e;}
        summary.requested++;
        try{
          if(bound&&!bound.allowed())throw Error('OCR_SCOPE');
          const text=await recognizeWindow(patch,process.env[profile.api_key_env]!,fetch,line);
          await writeFile(cache,JSON.stringify({...binding,text}),{flag:'wx'});
          bound?.record?.({...binding,id,patch,text});
          summary.completed++;
        }catch(e){
          summary.failed++;
          const message=e instanceof Error?e.message:'';
          const code=/^OCR_[A-Z0-9_]+$/.test(message)?message:'OCR_UNCONFIRMED';
          await writeFile(join(dir,id+'.failure'),code,{flag:'wx'});
          if(['OCR_HTTP_401','OCR_HTTP_402','OCR_HTTP_403'].includes(code))throw Error(code);
        }
      }
    }));
    if(summary.failed>=4)break;
  }
  return summary;
}
