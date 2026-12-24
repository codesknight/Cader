import {createHash} from 'node:crypto';
import {mkdir,readFile,writeFile} from 'node:fs/promises';
import {join,resolve} from 'node:path';
import {parseProfile,readPng,requireCredential,workspacePath} from '@cader/config';
import {sheetWindow,sheetOcrPage} from '@cader/dsh-adapter';
import type {BoundRead} from './sheet-ocr.js';
import {z} from 'zod';

const model='unlimited-ocr-2';
const base='https://qianfan.baidubce.com/v2';
export async function baiduProfile(root:string){
  const profile=parseProfile(await readFile(resolve(root,'configs/models/BaiduOcr.yaml'),'utf8'));
  if(profile.id!=='BaiduOcr'||profile.model!==model||profile.role!=='vision'||profile.api_key_env!=='BAIDU_API_KEY'||
     profile.base_url!==base||profile.can_delegate)throw Error('OCR_PROVIDER_REQUIRED');
  requireCredential(profile);
  return profile;
}

const choice=z.object({
  index:z.literal(0),finish_reason:z.literal('stop'),flag:z.literal(0).optional(),
  message:z.object({role:z.literal('assistant'),content:z.string().max(64000)})
});
const response=z.object({model:z.literal(model),choices:z.tuple([choice]),
  usage:z.object({total_tokens:z.number().int().nonnegative()}).optional()});

const sum=(bytes:Buffer)=>createHash('sha256').update(bytes).digest('hex');
type Window=[number,number,number,number,0|90|270];
type Plan={path:string;sha256:string;windows:Window[]}[];
type Binding=Pick<BoundRead,'source'|'window'|'png'>;

// Require both the row marker and matching page location. Several adjacent
// rows may be returned in a single block. Never shift indices past a blank.
export function parseBaidu(value:unknown,count:number){
  if(!Number.isInteger(count)||count<1||count>12)throw Error('OCR_SCOPE');
  if(!value||typeof value!=='object'||'error' in value||'error_code' in value)throw Error('OCR_PROVIDER_ERROR');
  const result=response.safeParse(value);
  if(!result.success)throw Error('OCR_INCOMPLETE_RESPONSE');
  const data=result.data;
  const raw=data.choices[0].message.content.trim();
  if(!raw.startsWith('<PAGE>')||raw.indexOf('<PAGE>',6)!==-1)throw Error('OCR_INCOMPLETE_RESPONSE');
  const height=Math.max(480,180+count*100);
  const lines=Array.from({length:count},()=>[] as string[]);
  const blocks=raw.slice(6).split('<BLOCK>');
  for(const item of blocks){
    const match=/^(?:text|title|paragraph|list)\s*\[\s*(\d{1,4})\s*,\s*(\d{1,4})\s*,\s*(\d{1,4})\s*,\s*(\d{1,4})\s*\]\s*<FORK>([^<>]*)$/u.exec(item.trim());
    if(!match)continue;
    const [x,y,r,b]=match.slice(1,5).map(Number) as [number,number,number,number];
    if(x>=r||y>=b||r>1000||b>1000)continue;
    for(const row of match[5]!.split(/\r?\n/u)){
      const token=/^R(\d{2})\s*[:：]\s*(.*)$/u.exec(row.trim());
      if(!token)continue;
      const index=Number(token[1])-1;
      if(index<0||index>=count)continue;
      const center=160+index*100;
      const text=token[2]!.trim();
      lines[index]!.push(y*height/1000<=center+18&&b*height/1000>=center-18&&
        text.length<=48&&/[\p{L}\p{N}]/u.test(text)&&
        !/[\p{C}{}\\%"\uFFFD\u{10000}-\u{10FFFF}]|R\d{2}\s*[:：]/u.test(text)?text:'');
    }
  }
  return {provider:model,tokens:data.usage?.total_tokens,blocks:blocks.length-1,
    lines:lines.map(v=>v.length===1?v[0]!:'')};
}

export async function recognizeBaidu(png:Buffer,key:string,timeout:number,count:number,send:typeof fetch=fetch){
  const r=await send(base+'/chat/completions',{
    method:'POST',headers:{Authorization:'Bearer '+key,'Content-Type':'application/json'},
    body:JSON.stringify({model,stream:false,messages:[{role:'user',
      content:[{type:'image_url',image_url:{url:'data:image/png;base64,'+png.toString('base64')}}]}]}),
    redirect:'error',signal:AbortSignal.timeout(timeout)
  });
  if(!r.ok)throw Error('OCR_HTTP_'+r.status);
  return parseBaidu(await r.json(),count);
}
export async function prepareBaiduPage(privateRoot:string,plan:Plan){
  const count=plan.reduce((n,item)=>n+item.windows.length,0);
  if(!count||count>12)throw Error('OCR_SCOPE');
  const pixels=new Map<string,number>();
  const patches:Buffer[]=[];
  const rows:Binding[]=[];
  for(const item of plan){
    const raw=await readPng(privateRoot,item.path,'sheet');
    if(sum(raw)!==item.sha256)throw Error('OCR_SOURCE_CHANGED');
    for(const window of item.windows){
      const [x,y,w,h,turn]=window;
      const used=(pixels.get(item.sha256)??0)+w*h;
      if(used*4>raw.readUInt32BE(16)*raw.readUInt32BE(20))throw Error('OCR_SCOPE');
      pixels.set(item.sha256,used);
      const patch=await sheetWindow(raw,[x,y,w,h],turn,3);
      patches.push(patch);
      rows.push({source:item.sha256,window,png:sum(patch)});
    }
  }
  const keys=rows.map(row=>sum(Buffer.from(JSON.stringify(row))));
  if(new Set(keys).size!==keys.length)throw Error('OCR_SCOPE');
  const page=await sheetOcrPage(patches);
  if(page.length>=10_000_000)throw Error('OCR_SCOPE');
  return {rows,keys,patches,page};
}

export async function baiduPage(root:string,privateRoot:string,plan:Plan,
  bound?:{allowed:()=>boolean;record?:(read:BoundRead)=>void}){
  const {rows,keys,patches,page}=await prepareBaiduPage(privateRoot,plan);
  const profile=await baiduProfile(root);
  const dir=join(privateRoot,'baidu-page-v1');
  await mkdir(dir,{recursive:true});
  await workspacePath(privateRoot,dir);
  const binding={model,rows,png:sum(page)};
  const id=sum(Buffer.from(JSON.stringify(binding)));
  const receipt=join(dir,id+'.json');
  let cached=false;
  let result:ReturnType<typeof parseBaidu>;
  try{
    const entry=JSON.parse(await readFile(await workspacePath(dir,receipt),'utf8'));
    if(JSON.stringify(entry.binding)!==JSON.stringify(binding)||entry.result?.provider!==model||
       !z.array(z.string().max(48)).length(rows.length).safeParse(entry.result?.lines).success)
      throw Error('OCR_CACHE_MISMATCH');
    result=entry.result;
    cached=true;
  }catch(e){
    if((e as NodeJS.ErrnoException).code!=='ENOENT')throw e;
    if(bound&&!bound.allowed())throw Error('OCR_SCOPE');
    await writeFile(join(dir,id+'.claim'),JSON.stringify(binding),{flag:'wx'});
    try{
      if(bound&&!bound.allowed())throw Error('OCR_SCOPE');
      result=await recognizeBaidu(page,process.env[profile.api_key_env]!,profile.timeout_ms,rows.length);
      await writeFile(receipt,JSON.stringify({binding,result}),{flag:'wx'});
    }catch(error){
      const code=error instanceof Error&&/^OCR_[A-Z0-9_]+$/.test(error.message)?error.message:'OCR_UNCONFIRMED';
      await writeFile(join(dir,id+'.failure'),code,{flag:'wx'});
      throw Error(code);
    }
  }
  rows.forEach((row,i)=>bound?.record?.({...row,id:keys[i]!,patch:patches[i]!,text:result.lines[i]!}));
  return {requested:cached?0:1,cached:cached?1:0,completed:cached?0:1,failed:0,
    windows:rows.length,readable:result.lines.filter(Boolean).length,page:id};
}
