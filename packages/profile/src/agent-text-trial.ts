import {execFile} from 'node:child_process';
import {createHash} from 'node:crypto';
import {createReadStream} from 'node:fs';
import {lstat,readFile,realpath,writeFile} from 'node:fs/promises';
import {basename,dirname,join,resolve} from 'node:path';
import {promisify} from 'node:util';
import {workspacePath} from '@cader/config';
import {z} from 'zod';

const digest=z.string().regex(/^[a-f0-9]{64}$/);
const count=z.number().int().min(0).max(1440);
const reviewRows=z.array(z.object({review_only:z.literal(true)}));
const extraCounts=z.strictObject({
  code:count.max(192),repeat:count.max(192),spaced:count.max(96).optional(),review_attempts:count,
});
const response=z.discriminatedUnion('status',[
  z.strictObject({status:z.literal('ready'),added:count.positive(),safe:z.literal(true),
    delivery:z.literal(false),sha256:digest}),
  z.strictObject({status:z.literal('empty'),added:z.literal(0),safe:z.boolean(),delivery:z.literal(false)}),
  z.strictObject({status:z.literal('unavailable'),added:z.literal(0),safe:z.literal(false),delivery:z.literal(false)}),
  z.strictObject({status:z.literal('held'),added:count,safe:z.literal(false),delivery:z.literal(false)}),
]);

interface TrialInput {
  root:string; workspace:string; dir:string; source:string;
  parent:{batch_sha256:string;dwg_sha256:string;proof_sha256:string};
  credentialNames:string[]; authorized:()=>boolean; signal?:AbortSignal;
}
export type TrialProcess=(options:TrialInput,signal:AbortSignal)=>Promise<string>;
export type TextTrial=z.infer<typeof response> & {
  file?:string; reason?:'cancelled'|'timeout'|'unverified';
  review_only?:{oblique:number;tall:number;file:string;sha256:string} & Partial<z.infer<typeof extraCounts>>;
};

/** Discarded reads also cost slots. Older code-review receipts can omit spacing. */
export function checkReviewBudget(retained:number,limit:960|1440,
    code:number|undefined,repeat:number|undefined,attempts:number|undefined,spaced?:number){
  if(!Number.isSafeInteger(retained)||retained<0||retained>limit)throw Error('TRIAL_REVIEW_BUDGET');
  if(code===undefined&&repeat===undefined&&attempts===undefined&&spaced===undefined)return;
  const extra=extraCounts.parse({code,repeat,review_attempts:attempts,...(spaced===undefined?{}:{spaced})});
  if(retained+extra.code+extra.repeat+(extra.spaced??0)>extra.review_attempts||extra.review_attempts>limit)
    throw Error('TRIAL_REVIEW_BUDGET');
  return extra;
}

const invoke:TrialProcess=async({root,workspace,dir,source,credentialNames},signal)=>{
  const secrets=new Set(credentialNames.map(k=>k.toUpperCase()));
  const env=Object.fromEntries(Object.entries(process.env).filter(([k])=>
    !secrets.has(k.toUpperCase())&&!/KEY|TOKEN|SECRET|PASSWORD/i.test(k)));
  // Keep the pinned model bundle at the project root, separate from the authorized job.
  const python=resolve(root,'cader-mcp/.venv/Scripts/python.exe');
  const {stdout}=await promisify(execFile)(python,[
    '-I','-m','cader_mcp.agent_text_trial','--workspace',workspace,'--job',dir,'--source',source,
  ],{cwd:root,encoding:'utf8',env,windowsHide:true,signal,maxBuffer:65536});
  return stdout;
};

async function privateFile(dir:string,file:string,maxSize:number){
  const path=await workspacePath(dir,file);
  const info=await lstat(path);
  if(path!==join(dir,file)||!info.isFile()||info.nlink!==1||!info.size||info.size>maxSize)
    throw Error('INVALID_TRIAL_FILE');
  return path;
}

async function dxfDigest(dir:string,file:string){
  const path=await privateFile(dir,file,256*1024**2);
  const hash=createHash('sha256');
  for await (const chunk of createReadStream(path))hash.update(chunk);
  return hash.digest('hex');
}

const geometryCheck=z.strictObject({
  reason:z.enum(['double_chevron','left_bar','dash_dot','han_glyph']),at:count.max(127),reference:count.max(159),
});
const tripletCheck=z.strictObject({at:count.max(10),literal:count.max(159),bar:count.max(159)});
const noteChecks=z.strictObject({
  schema:z.enum(['cader.inclined-notes.v1','cader.inclined-notes.v2']),review_only:z.literal(true),delivery:z.literal(false),
  additional_attempts:z.literal(0),bindings_sha256:digest,
  checks:z.array(z.strictObject({
    index:count.max(159),spaces_after_marker:z.number().int().min(0).max(12).nullable(),
    geometry:geometryCheck.optional(),triplet:tripletCheck.optional(),
    identifier_review:z.strictObject({at:count.max(63),peer:count.max(159)}).optional(),
    leader_review:z.strictObject({
      at:z.literal(0),first:count.max(159),second:count.max(159),protected:z.boolean(),
    }).optional(),
    review_only:z.literal(true),content_disagreement:z.boolean(),identifier_disagreement:z.boolean(),
  })).min(1).max(160),
});
const noteBox=z.array(z.number().int().min(0).max(64000000)).length(4);
const noteReading=z.tuple([z.string().max(256).regex(/^[^\p{Cc}\p{Cf}\p{Cs}]*$/u),z.number().min(0).max(1)]);
const noteRow=z.object({
  review_only:z.literal(true),kind:z.enum(['paragraph','callout']),
  frame:noteBox,interval:noteBox,box:noteBox,grayscale:noteReading,binary:noteReading,
});

function verifyGeometry(hint:z.infer<typeof geometryCheck>,row:z.infer<typeof noteRow>,
    observations:unknown[],index:number){
  const {reason,at,reference}=hint;
  const [text,confidence]=row.grayscale;
  const [other,score]=row.binary;
  const chars=Array.from(text);
  const height=row.interval[3]!-row.interval[1]!;
  if(height<8||height>28||chars.length>128)throw Error('TRIAL_NOTES_SIZE');
  if(reason==='double_chevron'){
    // Offsets are Unicode code points, including when supplementary glyphs precede the marker.
    const anchor=chars.slice(at+1,at+3).join('');
    const second=Array.from(other).slice(at).join('');
    const rebuilt=[...chars.slice(0,at),'<',...chars.slice(at)].join('');
    if(row.kind!=='paragraph'||chars.length>=128||chars[at]!=='<'||
       chars[reference]!=='<'||chars[reference+1]!=='<'||at===reference||at===reference+1||
       (at>0&&!'：:、，。；（( \u3000'.includes(chars[at-1]!))||score<.7||
       !/^[\u3400-\u9fff]{2}$/u.test(anchor)||
       (!second.startsWith('《'+anchor)&&!second.startsWith('<<'+anchor))||
       chars.filter(c=>c==='<').length!==3||chars.filter(c=>c==='>').length!==4||
       (rebuilt.match(/<<[^<>]{2,30}>>/gu)?.length??0)!==2)
      throw Error('TRIAL_NOTES_CHEVRON');
  }else if(reason==='han_glyph'){
    if(at<2||at>=chars.length-2||reference===index)throw Error('TRIAL_HAN_POSITION');
  }else if(reason==='dash_dot'){
    if(at!==chars.length-1||reference===index)throw Error('TRIAL_DASH_POSITION');
  }else{
    const peer=noteRow.parse(observations[reference]);
    const [x,y,r,b]=row.box as [number,number,number,number];
    const [l,t,u,v]=peer.box as [number,number,number,number];
    if(at!==0||index===reference||row.kind!=='callout'||peer.kind!=='callout'||
       !/^[\u3400-\u9fff]{5,12}$/u.test(text)||'一二三四五六七八九十百千万两壹贰叁肆伍陆柒捌玖拾零'.includes(chars[0]!)||
       confidence<.65||confidence>=.95||score<.65||other.includes(chars[0]!)||
       new Set(chars.slice(1).filter(c=>other.includes(c))).size<2||
       peer.grayscale[0]!==chars.slice(1).join('')||peer.grayscale[1]<.95||
       (Math.min(r,u)>Math.max(x,l)&&Math.min(b,v)>Math.max(y,t)))
      throw Error('TRIAL_NOTES_EDGE');
  }
  return [reason,at,reference];
}

function balancedNote(text:string){
  const expected:string[]=[];
  for(const c of text){
    const start='(（<'.indexOf(c);
    if(start>=0)expected.push(')）>'[start]!);
    else if(')）>'.includes(c)&&expected.pop()!==c)return false;
  }
  return expected.length===0;
}

// The process pin binds the pixel check. Recompute the possible partners here so
// a single mark, cross-frame reference or ambiguous third line cannot be used.
function verifyDashPairs(checks:z.infer<typeof noteChecks>['checks'],observations:unknown[]){
  if(!checks.some(c=>c.geometry?.reason==='dash_dot'))return;
  const pool=checks.flatMap((_,index)=>{
    const row=noteRow.parse(observations[index]);
    const [text,q]=row.grayscale;
    const [other,score]=row.binary;
    const size=Array.from(text).length;
    const [x,y,u,v]=row.frame as [number,number,number,number];
    const [left,top,right,bottom]=row.interval as [number,number,number,number];
    const height=bottom-top;
    if(row.kind!=='paragraph'||size<10||size>128||q<.88||score<.78||
       !/[\u3400-\u4dbf\u4e00-\u9fff)）>】》][。.!！?？][:：]$/u.test(text)||
       !other.endsWith(text.slice(-2))||!balancedNote(text)||
       (text.match(/[\u3400-\u4dbf\u4e00-\u9fff]/gu)?.length??0)<4||
       row.box[0]!>=row.box[2]!||row.box[1]!>=row.box[3]!||
       x>=u||y>=v||v-y>4096||right>u-x||bottom>v-y||
       height<10||height>28||right-left<4*height||right-left>1024)return [];
    const {deskew}=z.object({deskew:z.number()}).parse(observations[index]);
    return [{index,deskew,frame:row.frame,box:row.box,top,right,height,area:(u-x)*(v-y)}];
  });
  if(pool.length>16)throw Error('TRIAL_DASH_BUDGET');
  const partners=new Map<number,number>();
  for(const a of pool){
    const matches=pool.filter(b=>{
      const h=Math.min(a.height,b.height);
      return a.index!==b.index&&a.deskew===b.deskew&&a.frame.every((n,k)=>n===b.frame[k])&&
        Math.abs(a.height-b.height)<=2&&Math.abs(a.right-b.right)<=.35*h&&
        Math.abs(a.top-b.top)>=2*h&&[0,1].some(k=>
          Math.min(a.box[k+2]!,b.box[k+2]!)<=Math.max(a.box[k]!,b.box[k]!));
    });
    if(matches.length===1)partners.set(a.index,matches[0]!.index);
  }
  const area=pool.reduce((sum,row)=>{
    const other=partners.get(row.index);
    return other!==undefined&&row.index<other&&partners.get(other)===row.index?sum+row.area:sum;
  },0);
  if(area>2_000_000)throw Error('TRIAL_DASH_AREA');
  checks.forEach((record,i)=>{
    const hint=record.geometry;
    if(hint?.reason!=='dash_dot')return;
    const peer=checks[hint.reference]?.geometry;
    if(peer?.reason!=='dash_dot'||peer.reference!==i||partners.get(i)!==hint.reference)
      throw Error('TRIAL_DASH_PAIR');
  });
}

// Match small_notes_triplet.py. CPython 3.11 (Unicode 14), U+3400..U+9FFF, c.isnumeric() or c=="两".
function numericHan(row:Pick<z.infer<typeof noteRow>,'grayscale'>){
  return /[㐅㒃㠪㭍一七万三两九二五亖亿什仟仨伍佰億兆兩八六十千卄卅卌叁参參叄四壱壹幺廾廿弌弍弎弐拾捌柒漆玖百肆萬貮貳贰阡陆陌陸零]/u.test(row.grayscale[0]);
}

function verifyHanPairs(checks:z.infer<typeof noteChecks>['checks'],observations:unknown[]){
  const active=checks.filter(c=>c.geometry?.reason==='han_glyph');
  if(!active.length)return;
  if(active.length>4)throw Error('TRIAL_HAN_LIMIT');
  const plain=/^[\u3400-\u4dbf\u4e00-\u9fff，。；：]{12,64}$/u;
  const punctuation=/[，。；：]/u;
  const pool=checks.flatMap((_,index)=>{
    const row=noteRow.parse(observations[index]);
    const [text,q]=row.grayscale;
    const [other,score]=row.binary;
    const width=row.interval[2]!-row.interval[0]!,height=row.interval[3]!-row.interval[1]!;
    if(row.kind!=='paragraph'||q<.9||score<.82||text.length!==other.length||
       !plain.test(text)||!plain.test(other)||numericHan(row)||numericHan({grayscale:row.binary})||
       row.box[0]!>=row.box[2]!||row.box[1]!>=row.box[3]!||height<12||height>22||
       width/text.length<10||width/text.length>18||
       Array.from(text).some((c,i)=>c!==other[i]&&punctuation.test(c+other[i]!)))return [];
    const {deskew}=z.object({deskew:z.number()}).parse(observations[index]);
    return [{row,index,width,height,text,other,q,score,deskew}];
  });
  const unique=(p:typeof pool[number],expected:number)=>{
    const matches=pool.filter(t=>p.index!==t.index&&p.text.length===t.text.length&&
      Array.from(p.text).filter((c,i)=>c!==t.text[i]).length<=1);
    return matches.length===1&&matches[0]!.index===expected;
  };
  const overlap=(a:number[],b:number[])=>[0,1].every(k=>
    Math.min(a[k+2]!,b[k+2]!)>Math.max(a[k]!,b[k]!));
  for(const check of active){
    const {at,reference}=check.geometry!;
    const a=pool.find(p=>p.index===check.index),b=pool.find(p=>p.index===reference);
    const peer=checks[reference];
    if(!a||!b||!peer||!check.content_disagreement||check.identifier_disagreement||
       peer.geometry||peer.triplet||peer.identifier_disagreement||peer.spaces_after_marker!==null||
       !unique(a,reference)||!unique(b,check.index)||
       Math.abs(a.deskew-b.deskew)>2||Math.abs(a.height-b.height)>2||
       Math.abs(a.width-b.width)>.08*Math.min(a.width,b.width)||overlap(a.row.box,b.row.box)||
       (a.deskew===b.deskew&&a.row.frame.every((n,k)=>n===b.row.frame[k])&&
        overlap(a.row.interval,b.row.interval))||
       b.q<.95||b.score<.9||b.q<=a.q||b.score<=a.score||
       a.text[at]===b.text[at]||a.text[at]===a.other[at]||
       a.text[at-1]!==a.other[at-1]||a.text[at+1]!==a.other[at+1]||
       punctuation.test(a.text.slice(at-1,at+2)+b.text.slice(at-1,at+2))||
       b.text.slice(at-1,at+2)!==b.other.slice(at-1,at+2))
      throw Error('TRIAL_HAN_REFERENCE');
  }
}

const calloutRow=noteRow.extend({kind:z.literal('callout'),deskew:z.number()});
function verifyTriplet(hint:z.infer<typeof tripletCheck>,checks:z.infer<typeof noteChecks>['checks'],
    observations:unknown[],index:number,used:Set<number>){
  const {at,literal,bar}=hint;
  const edge=checks[bar]?.geometry;
  if(edge?.reason!=='left_bar'||edge.reference!==literal||checks[index]!.geometry||
     checks[literal]?.geometry||checks[literal]?.triplet||checks[bar]?.triplet||used.size>=24)
    throw Error('TRIAL_TRIPLET_SOURCE');
  const [target,peer,strip]=[index,literal,bar].map(i=>{
    const check=checks[i];
    if(!check||check.spaces_after_marker!==null||check.identifier_disagreement||used.has(i))
      throw Error('TRIAL_TRIPLET_CONFLICT');
    used.add(i);
    const row=calloutRow.parse(observations[i]);
    if([row.interval,row.frame,row.box].some(box=>box[0]!>=box[2]!||box[1]!>=box[3]!))
      throw Error('TRIAL_TRIPLET_SIZE');
    if(!/^[\u3400-\u4dbf\u4e00-\u9fff]{4,12}$/u.test(row.grayscale[0])||numericHan(row))
      throw Error('TRIAL_TRIPLET_NUMBER');
    return row;
  });
  const overlaps=(a:number[],b:number[])=>Math.min(a[2]!,b[2]!)>Math.max(a[0]!,b[0]!)&&
    Math.min(a[3]!,b[3]!)>Math.max(a[1]!,b[1]!);
  for(const [a,b] of [[target!,peer!],[target!,strip!],[peer!,strip!]] as const){
    if(Math.abs(a.deskew-b.deskew)>2||overlaps(a.box,b.box)||
       (a.deskew===b.deskew&&a.frame.every((n,k)=>n===b.frame[k])&&overlaps(a.interval,b.interval)))
      throw Error('TRIAL_TRIPLET_LOCATION');
  }
  const text=target!.grayscale[0];
  const word=peer!.grayscale[0];
  if(peer!.grayscale[1]<.95||word!==strip!.grayscale[0].slice(1)||text.length!==word.length||at>=text.length||
     text[at]===word[at]||text.slice(0,at)+word[at]+text.slice(at+1)!==word)
    throw Error('TRIAL_TRIPLET_DIFF');
  return [at,literal,bar];
}

// Recompute the unique pair and original positions. Neither reference is a
// replacement. Two similar paragraphs can legitimately use different codes.
function verifyIdentifierPositions(checks:z.infer<typeof noteChecks>['checks'],observations:unknown[]){
  const active=checks.filter(c=>c.identifier_review);
  if(!active.length)return;
  if(active.length!==2||!active.some(c=>c.identifier_disagreement))
    throw Error('TRIAL_IDENTIFIER_COUNT');
  const plain=/^[\u3400-\u4dbf\u4e00-\u9fff，。；：、（）《》\x20-\x7e]{16,64}$/u;
  const pool=checks.flatMap((check,index)=>{
    const row=noteRow.parse(observations[index]);
    const [text,score]=row.grayscale;
    const w=row.interval[2]!-row.interval[0]!,h=row.interval[3]!-row.interval[1]!;
    if(row.kind!=='paragraph'||score<.9||row.binary[1]<.8||h<12||h>22||w<=0||w>1024||
       row.box[0]!>=row.box[2]!||row.box[1]!>=row.box[3]!||!plain.test(text)||
       (text.match(/[\u3400-\u9fff]/gu)?.length??0)<4)return [];
    const g=check.geometry;
    if(g&&g.reason!=='dash_dot'&&g.reason!=='double_chevron')return [];
    const line=g?.reason==='dash_dot'?text.slice(0,-1):
      g?text.slice(0,g.at)+'<'+text.slice(g.at):text;
    if(!/[0-9]{2}[A-Za-z0-9][0-9]{2}/u.test(line)||
       (line.match(/[A-Za-z0-9<>]/gu)?.length??0)>24)return [];
    const {deskew}=z.object({deskew:z.number()}).parse(observations[index]);
    return [{row,index,check,w,h,line,deskew}];
  });
  type Line=typeof pool[number];
  const pairs:Array<[Line,Line,number[]]>=[];
  for(const a of pool)for(const b of pool){
    if(b.index<=a.index||a.line.length!==b.line.length)continue;
    const diff=Array.from(a.line).flatMap((c,k)=>b.line[k]===c?[]:[k]);
    if(diff.length<=1)pairs.push([a,b,diff]);
  }
  if(pairs.length!==1||pairs[0]![2].length!==1)throw Error('TRIAL_IDENTIFIER_UNIQUE');
  const [a,b,diff]=pairs[0]!,k=diff[0]!;
  const overlap=(u:number[],v:number[])=>[0,1].every(n=>
    Math.min(u[n+2]!,v[n+2]!)>Math.max(u[n]!,v[n]!));
  if(Math.abs(a.deskew-b.deskew)>2||Math.abs(a.w-b.w)>.1*Math.min(a.w,b.w)||
     Math.abs(a.h-b.h)>.2*Math.min(a.h,b.h)||overlap(a.row.box,b.row.box)||
     (a.deskew===b.deskew&&a.row.frame.every((n,i)=>n===b.row.frame[i])&&
       overlap(a.row.interval,b.row.interval)))throw Error('TRIAL_IDENTIFIER_LOCATION');
  const words=[a,b].map(p=>p.line.slice(k-2,k+3));
  if(!words.every(s=>/^[0-9]{2}[A-Za-z0-9][0-9]{2}$/u.test(s))||
     /[A-Za-z]/u.test(a.line[k]!)===/[A-Za-z]/u.test(b.line[k]!))
    throw Error('TRIAL_IDENTIFIER_GLYPHS');
  const remote=Array.from(a.line).filter((c,n)=>Math.abs(n-k)>1&&/[A-Za-z0-9<>]/u.test(c));
  const repeats=remote.reduce((total,c,n)=>total+remote.slice(0,n).filter(v=>v===c).length,0);
  if(repeats<3)throw Error('TRIAL_IDENTIFIER_LAYOUT');
  let conflict=false;
  for(const p of [a,b]){
    const {check,line,row}=p;
    const g=check.geometry;
    const at=g?.reason==='double_chevron'&&g.at<k?k-1:k;
    const hint=check.identifier_review;
    if(!hint||hint.at!==at||hint.peer!==(p===a?b:a).index||check.triplet||
       check.spaces_after_marker!==null||!(line.slice(0,k)+line.slice(k+1)).includes(line[k]!))
      throw Error('TRIAL_IDENTIFIER_POSITION');
    const scan=(value:string)=>Array.from(value).flatMap((_,n,chars)=>{
      const s=chars.slice(n,n+5).join('');
      return n+5<=chars.length&&s.startsWith(line.slice(k-2,k))&&s.endsWith(line.slice(k+1,k+3))?[s]:[];
    });
    const origin=scan(row.grayscale[0]),hits=scan(row.binary[0]);
    if(origin.length!==1||origin[0]!==line.slice(k-2,k+3)||hits.length!==1||!words.includes(hits[0]!))
      throw Error('TRIAL_IDENTIFIER_CONTEXT');
    if(hits[0]!==origin[0]){
      if(!check.identifier_disagreement)throw Error('TRIAL_IDENTIFIER_FLAG');
      conflict=true;
    }
  }
  if(!conflict)throw Error('TRIAL_IDENTIFIER_CONFLICT');
}

// A slanted stroke can also be a true identifier. The Python image check
// supplies positions only. Rebuild the eligible pool from unchanged readings.
function verifyLeaders(checks:z.infer<typeof noteChecks>['checks'],observations:unknown[]){
  const active=checks.filter(c=>c.leader_review);
  if(!active.length)return;
  // ASCII Po from CPython unicodedata.category and the same punctuation
  // subset as _LEADER_PREFIX in agent_note_spacing.py.
  const prefixes=new Set(Array.from("!\"#%&'*,./:;?@\\，。；：、！？0123456789"));
  const plain=(text:string)=>/^[\u3400-\u4dbf\u4e00-\u9fff]{4,12}$/u.test(text)&&
    !numericHan({grayscale:[text,1]});
  const pool=checks.flatMap((check,index)=>{
    const row=noteRow.parse(observations[index]);
    const width=row.interval[2]!-row.interval[0]!,height=row.interval[3]!-row.interval[1]!;
    if(row.kind!=='callout'||width<32||width>384||height<12||height>28||
       row.box[0]!>=row.box[2]!||row.box[1]!>=row.box[3]!)return [];
    const {deskew}=z.object({deskew:z.number()}).parse(observations[index]);
    const [text,score]=row.grayscale;
    return [{row,index,check,deskew,text,score}];
  });
  type Label=typeof pool[number];
  const overlap=(a:number[],b:number[])=>[0,1].every(k=>
    Math.min(a[k+2]!,b[k+2]!)>Math.max(a[k]!,b[k]!));
  const distinct=(a:Label,b:Label)=>Math.abs(a.deskew-b.deskew)<=2&&!overlap(a.row.box,b.row.box)&&
    (a.deskew!==b.deskew||a.row.frame.some((n,k)=>n!==b.row.frame[k])||!overlap(a.row.interval,b.row.interval));
  const unmodified=(c:Label['check'])=>!c.geometry&&!c.triplet&&!c.identifier_review&&c.spaces_after_marker===null;
  const witnesses=pool.filter(z=>z.score>=.95&&plain(z.text));
  let candidates=0,links=0,verified=0;
  for(const a of pool){
    const {row,check,text,score}=a;
    const [other,confidence]=row.binary;
    const prefix=text[0]??'',body=text.slice(1);
    const digit=/^[0-9]$/u.test(prefix);
    if(!prefixes.has(prefix)||score<.80||confidence<.60||body.length!==other.length||
       !plain(body)||!plain(other)||digit&&body!==other)continue;
    const options=witnesses.filter(z=>z.text.length===body.length&&distinct(a,z));
    const same=options.filter(z=>z.text===body);
    if(same.length<2)continue;
    links+=options.length;
    if(++candidates>8||links>64||options.length>12)throw Error('TRIAL_LEADER_LIMIT');
    const hint=check.leader_review;
    if(!hint)continue;
    const first=same.find(z=>z.index===hint.first),second=same.find(z=>z.index===hint.second);
    if(!first||!second||hint.first>=hint.second||!distinct(first,second)||!unmodified(check)||
       hint.protected!==digit||check.identifier_disagreement!==digit||
       check.content_disagreement!==(digit||body!==other)||
       [first,second].some(z=>!unmodified(z.check)||z.check.leader_review||z.check.identifier_disagreement))
      throw Error('TRIAL_LEADER_REFERENCES');
    verified++;
  }
  if(verified!==active.length)throw Error('TRIAL_LEADER_UNBOUND');
}

/** Rebind local hints to the exact original readings without exporting their strings. */
function verifyNotes(raw:unknown,source:string,expected:string|undefined,pinned:boolean){
  const packet=z.object({inclined_notes:noteChecks.optional()}).parse(raw);
  const notes=packet.inclined_notes;
  if(pinned!==(notes?.schema==='cader.inclined-notes.v2')||
      Boolean(notes?.checks.some(check=>check.geometry||check.identifier_review||check.leader_review))!==pinned)
    throw Error('TRIAL_NOTES_VERSION');
  if(!notes&&!expected)return;
  if(!notes||notes.bindings_sha256!==expected)throw Error('TRIAL_NOTES_UNBOUND');
  const {oblique_rows:rows,review_attempts:attempts}=z.object({
    oblique_rows:z.array(z.unknown()).max(160),review_attempts:count,
  }).parse(raw);
  // Shallow windows precede any steep local views. They share the existing budget.
  verifyDashPairs(notes.checks,rows);
  verifyHanPairs(notes.checks,rows);
  verifyIdentifierPositions(notes.checks,rows);
  verifyLeaders(notes.checks,rows);
  const used=new Set<number>();
  const bound=notes.checks.map((check,i)=>{
    const row=noteRow.parse(rows[i]);
    const slots=check.spaces_after_marker;
    if(check.index!==i||check.identifier_disagreement&&!check.content_disagreement)
      throw Error('TRIAL_NOTES_ORDER');
    if(slots!==null){
      const text=row.grayscale[0];
      const marker=/^[0-9]+[.．、]( *)([^\s\p{Nd}])/u.exec(text);
      if(row.kind!=='paragraph'||Array.from(text).length<16||!marker||marker[1]!.length===slots)
        throw Error('TRIAL_NOTES_MARKER');
    }
    const entry:unknown[]=[i,row.kind,row.frame,row.interval,row.box,row.grayscale[0],row.binary[0],slots,
      check.content_disagreement,check.identifier_disagreement];
    if(check.geometry&&slots!==null)throw Error('TRIAL_NOTES_CONFLICT');
    if(pinned)entry.push(check.geometry?verifyGeometry(check.geometry,row,rows,i):null);
    if(check.triplet){
      if(!pinned)throw Error('TRIAL_TRIPLET_VERSION');
      entry.push(verifyTriplet(check.triplet,notes.checks,rows,i,used));
    }
    if(check.identifier_review){
      entry.push(['identifier_review',check.identifier_review.at,check.identifier_review.peer]);
    }
    if(check.leader_review){
      const {at,first,second,protected:isProtected}=check.leader_review;
      entry.push(['leader_review',at,first,second,isProtected]);
    }
    return entry;
  });
  z.array(z.object({kind:z.literal('steep_local'),review_only:z.literal(true)}))
    .parse(rows.slice(bound.length));
  const data=pinned?[notes.schema,source,attempts,bound]:[source,attempts,bound];
  const hash=createHash('sha256').update(JSON.stringify(data)).digest('hex');
  if(hash!==expected)throw Error('TRIAL_NOTES_CHANGED');
}

// Only the counts, digest and fixed private path leave the review-only packet.
async function localReview(dir:string,source:string,added:number,pin?:string){
  const proof=await privateFile(dir,'text-trial/verification.json',65536);
  const verification=z.object({
    printed:z.literal(false),delivery:z.literal(false),content_review_required:z.literal(true),
    checks:z.object({added:z.literal(added),safe:z.literal(true),issues:z.array(z.never()).length(0)}),
    review_only_sha256:digest,inclined_notes_sha256:digest.optional(),
  }).parse(JSON.parse(await readFile(proof,'utf8')));
  const file='text-trial/review-only.json';
  const raw=await readFile(await privateFile(dir,file,4*1024**2));
  const sha256=createHash('sha256').update(raw).digest('hex');
  if(sha256!==verification.review_only_sha256||pin!==undefined&&pin!==sha256)
    throw Error('TRIAL_REVIEW_CHANGED');
  const decoded:unknown=JSON.parse(raw.toString());
  verifyNotes(decoded,source,verification.inclined_notes_sha256,pin!==undefined);
  const packet=z.object({
    source:z.object({sha256:z.literal(source),id:z.literal('B'+source.slice(0,12))}),
    delivery:z.literal(false),review_only:z.literal(true),limit:z.literal(1440),orthogonal:count,
    oblique_rows:reviewRows.max(160),
    tall_rows:z.array(z.object({review_only:z.literal(true),kind:z.literal('tall_ink').optional()}))
      .max(96).default([]),
    code_rows:reviewRows.max(192).optional(),
    repeat_rows:reviewRows.max(192).optional(),
    spaced_rows:z.array(z.object({review_only:z.literal(true),kind:z.literal('spaced_han')}))
      .max(96).optional(),
    review_attempts:count.optional(),
  }).parse(decoded);
  const oblique=packet.oblique_rows.length;
  const tall=packet.tall_rows.length;
  if(packet.orthogonal<added)throw Error('TRIAL_REVIEW_BUDGET');
  const extra=checkReviewBudget(packet.orthogonal+oblique+tall,packet.limit,
    packet.code_rows?.length,packet.repeat_rows?.length,packet.review_attempts,packet.spaced_rows?.length);
  if(oblique||tall||extra?.code||extra?.repeat||extra?.spaced)return {oblique,tall,...extra,file,sha256};
}

async function claim(input:TrialInput,allowed:()=>boolean){
  const {dir,source,parent}=input;
  const workspace=await realpath(input.workspace);
  const runs=join(workspace,'.cader','runs');
  if(dirname(dir)!==runs||await workspacePath(runs,dir)!==dir||
      !/^vector-[a-f0-9-]{36}$/.test(basename(dir))||!digest.safeParse(source).success)
    throw Error('INVALID_TRIAL_BINDING');
  const drawing=join('engine','final','B'+source.slice(0,12)+'.dxf');
  const original=await dxfDigest(dir,drawing);
  const binding={source,batch:parent.batch_sha256,dwg:parent.dwg_sha256,proof:parent.proof_sha256,original};
  if(!allowed())throw Error('TRIAL_DENIED');
  await writeFile(join(dir,'text-trial-claim.json'),JSON.stringify(binding),{flag:'wx'});
  return {binding,workspace,drawing};
}

/** A separate, bounded DXF diagnostic. No CAD process, model review or automatic promotion. */
export async function localTextTrial(input:TrialInput,checkParent:()=>Promise<void>,run:TrialProcess=invoke):Promise<TextTrial>{
  const {dir,authorized}=input;
  const timeout=AbortSignal.timeout(300_000);
  const revoked=new AbortController();
  const signal=AbortSignal.any([timeout,revoked.signal,...(input.signal?[input.signal]:[])]);
  const allowed=()=>!signal.aborted&&authorized();
  const held=():TextTrial=>({status:'held',added:0,safe:false,delivery:false,
    reason:timeout.aborted?'timeout':!allowed()?'cancelled':'unverified'});
  if(!allowed())return held();
  const attempt=await claim(input,allowed).catch(()=>undefined);
  if(!attempt||!allowed())return held();
  const {workspace,binding,drawing}=attempt;
  let result:TextTrial;
  const watch=setInterval(()=>{if(!authorized())revoked.abort();},1000);
  watch.unref();
  try{
    const reply=(await run({...input,workspace},signal)).trim();
    if(!allowed()||/[\r\n]/.test(reply)||Buffer.byteLength(reply)>4096)throw Error();
    // Consume the v2 process pin here. It must match the private file even if
    // both on-disk JSON files were replaced with consistent legacy receipts.
    const {note_v2_sha256:pin,...bounded}=z.looseObject({note_v2_sha256:digest.optional()})
      .parse(JSON.parse(reply));
    result=response.parse(bounded);
    if(pin!==undefined&&result.status!=='ready'&&result.status!=='empty')throw Error();
    if(binding.original!==await dxfDigest(dir,drawing))throw Error();
    if(result.status==='ready'){
      const file='text-trial/candidate.dxf';
      if(result.sha256!==await dxfDigest(dir,file)||result.sha256===binding.original)throw Error();
      result.file=file;
    }
    if(result.status==='ready'||result.status==='empty'){
      const review=await localReview(dir,input.source,result.added,pin);
      if(review)result.review_only=review;
    }
  }catch{result=held();}
  finally{clearInterval(watch);}
  // Even a failed process may have changed the parent. Never publish a stale success.
  await checkParent();
  try{
    if(!allowed())return held();
    await writeFile(join(dir,'text-trial-receipt.json'),JSON.stringify({...binding,...result}),{flag:'wx'});
    return allowed()?result:held();
  }catch{return held();}
}
