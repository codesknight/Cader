import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdir,mkdtemp,writeFile} from 'node:fs/promises';
import {join,resolve} from 'node:path';
import {createHash} from 'node:crypto';
import {createRequire} from 'node:module';
import {observeSourceGeometry} from '@cader/dsh-adapter';
import {createLiveRuntime} from '@cader/dsh-adapter';
import type {StreamChunk} from '@cader/dsh-adapter';
import {loadConfig} from '@cader/config';
import {geometryFixture} from './source-geometry-fixture.js';
const sharp=createRequire(resolve('packages/dsh-adapter/package.json'))('sharp');
type Reading='blank'|'graphic'|'literal'|'uncertain'|'provider';
async function scene(kind:'line'|'outside'|'blank'|'dark'='line'){
 await mkdir(resolve('.cader/tests'),{recursive:true});const root=await mkdtemp(resolve('.cader/tests/role-recheck-')),file=join(root,'source.png'),data=Buffer.alloc(100*80*3,kind==='dark'?0:255);
 if(kind!=='blank')for(let y=kind==='outside'?10:40;y<(kind==='outside'?13:43);y++)for(let x=10;x<90;x++)data.fill(kind==='dark'?255:0,(y*100+x)*3,(y*100+x)*3+3);
 const png=await sharp(data,{raw:{width:100,height:80,channels:3}}).png().toBuffer();await writeFile(file,png);
 return{root,file,index:{source:{sha256:createHash('sha256').update(png).digest('hex'),width:100,height:80}}as any,bounds:[25,25,75,55]as [number,number,number,number]};
}
async function observe(f:Awaited<ReturnType<typeof scene>>,script:Reading[],failReserve=0){
 let calls=0,reservations=0;const requests:any[]=[],events:any[]=[];
 const run=async(_profile:string,instruction:string,request:any)=>{
  const reading=script[calls++]??'graphic';requests.push({instruction,request});
  assert.equal(request.independentEvidence,true);assert.equal(request.maxImageViews,0);assert.deepEqual(request.onlyTools,['cader_submit_source_geometry_observation']);assert(!request.cadDetails);
  if(reading==='provider')return{id:'reader-'+calls,status:'failed',errorCode:'QUOTA'}as any;
  await request.extraTools[0].execute({status:reading==='uncertain'?'uncertain':reading==='literal'?'reject':'clear',source_region_observable:true,source_blank:reading==='blank',contains_literal_text:reading==='literal',uncertainties:reading==='uncertain'?['Real ambiguity']:[],evidence:'Independent source-only fixture reading '+calls},{concludeTurn(){}});
  return{id:'reader-'+calls,status:'succeeded'}as any;
 };
 const action=()=>observeSourceGeometry(run,'fixture',f.root,f.file,f.index,f.bounds,undefined,()=>{if(++reservations===failReserve)throw Error('SOURCE_BUDGET_EXCEEDED');},[],event=>events.push(event));
 return{action,requests,events,counters:()=>({calls,reservations})};
}
for(const kind of ['line','dark']as const)test('visible '+kind+' ink causes one fresh independent re-read, preserving initial false blank',async()=>{
 const f=await scene(kind),o=await observe(f,['blank','graphic','graphic']),r=await o.action();
 assert.deepEqual(o.counters(),{calls:3,reservations:3});assert.equal(o.events.length,1);assert.equal(o.events[0].type,'source.geometry_role_recheck');
 const h=r.attempts[0]!.blank_recheck!;assert.equal(h.initial_id,'reader-1');assert.equal(h.initial_reading.source_blank,true);assert.equal(r.attempts[0]!.id,'reader-2');assert.equal(r.attempts[0]!.reading.source_blank,false);assert.equal(h.max_rechecks,1);assert.equal(h.witness.contrast_pixels,150);assert.deepEqual(h.witness.contrast_bounds,[25,40,75,43]);assert.equal(h.witness.source_sha256,f.index.source.sha256);assert.equal(h.witness.quality_accepted,false);assert.equal(r.quality_accepted,false);
 assert.deepEqual(o.requests[0].request.imageView,o.requests[1].request.imageView);assert.notDeepEqual(o.requests[1].request.imageView,o.requests[2].request.imageView);assert.match(o.requests[1].instruction,/SOURCE_PIXEL_WITNESS/);assert.doesNotMatch(o.requests[1].instruction,/initial_id|initial_reading|reader-1/);assert.equal(r.attempts[1]!.blank_recheck,undefined);
});
for(const kind of ['blank','outside']as const)test(kind+' ink cannot trigger a false ROI contradiction',async()=>{const o=await observe(await scene(kind),['blank','blank']),r=await o.action();assert.deepEqual(o.counters(),{calls:2,reservations:2});assert.equal(o.events.length,0);assert(r.attempts.every(a=>a.reading.source_blank&&!a.blank_recheck));});
for(const reading of ['literal','uncertain','graphic']as const)test(reading+' verdict is never rewritten by pixel contrast',async()=>{const o=await observe(await scene(),[reading,reading]),r=await o.action();assert.equal(o.counters().calls,2);assert.equal(o.events.length,0);assert(r.attempts.every(a=>!a.blank_recheck));assert.equal(r.attempts[0]!.reading.contains_literal_text,reading==='literal');});
for(const reading of ['literal','uncertain']as const)test('fresh re-read '+reading+' remains rejected or uncertain',async()=>{const o=await observe(await scene(),['blank',reading,'graphic']),r=await o.action();assert.equal(o.counters().calls,3);assert.equal(r.attempts[0]!.reading.status,reading==='literal'?'reject':'uncertain');assert.equal(r.attempts[0]!.blank_recheck!.initial_reading.source_blank,true);assert.equal(r.quality_accepted,false);});
test('continued false blank is bounded to four calls and never promoted',async()=>{const o=await observe(await scene(),['blank','blank','blank','blank']),r=await o.action();assert.deepEqual(o.counters(),{calls:4,reservations:4});assert.equal(o.events.length,2);assert(r.attempts.every(a=>a.reading.source_blank&&a.blank_recheck));assert.equal(r.quality_accepted,false);});
for(const failure of ['quota','budget']as const)test('re-read '+failure+' preserves initial evidence and propagates to Scheduler',async()=>{const o=await observe(await scene(),['blank','provider'],failure==='budget'?2:0);await assert.rejects(o.action(),failure==='quota'?/QUOTA/:/SOURCE_BUDGET_EXCEEDED/);assert.equal(o.counters().calls,failure==='quota'?2:1);assert.equal(o.events.length,1);assert.equal(o.events[0].initial.initial_reading.source_blank,true);assert.equal(o.events[0].quality_accepted,false);});
function validRecheck(f:ReturnType<typeof geometryFixture>){const a:any=f.roles.attempts[0],b=f.group.bounds;return{initial_id:'archived-initial-reader',initial_reading:{...a.reading,source_blank:true},max_rechecks:1,witness:{contract:'source-role-ink-witness/1',source_sha256:f.index.source.sha256,bounds:[...b],contrast_threshold:64,contrast_pixels:50,region_pixels:(b[2]-b[0])*(b[3]-b[1]),contrast_bounds:[...b],quality_accepted:false}};}
for(const fault of ['source','bounds','threshold','zero','count','box','bbox-count','same-id','retry-count','initial-text','initial-uncertainty']as const)test('source evidence rejects malformed blank recheck '+fault+' before Native planning',()=>{
 const f=geometryFixture(),a:any=f.roles.attempts[0],h=validRecheck(f);a.blank_recheck=h;
 if(fault==='source')h.witness.source_sha256='f'.repeat(64);if(fault==='bounds')h.witness.bounds[0]++;if(fault==='threshold')h.witness.contrast_threshold=32;if(fault==='zero')h.witness.contrast_pixels=0;if(fault==='count')h.witness.contrast_pixels=999999;if(fault==='box')h.witness.contrast_bounds[0]--;if(fault==='same-id')h.initial_id=a.id;if(fault==='retry-count')h.max_rechecks=2;if(fault==='initial-text')h.initial_reading.contains_literal_text=true;if(fault==='initial-uncertainty')h.initial_reading.uncertainties=['ambiguous'];
 if(fault==='bbox-count'){const b=h.witness.contrast_bounds;b[2]=b[0]+1;b[3]=b[1]+1;}
 assert.throws(()=>f.prepare(),/SOURCE_GEOMETRY_ROLE_RECHECK_INVALID/);assert(!f.work.pending_source_geometry&&!f.work.active_batch);
});
test('valid history permits only the existing complete source and Native gates',()=>{const f=geometryFixture();(f.roles.attempts[0]as any).blank_recheck=validRecheck(f);assert.doesNotThrow(()=>f.prepare());const bad=geometryFixture();(bad.roles.attempts[0]as any).blank_recheck=validRecheck(bad);bad.roles.attempts[0].reading.source_blank=true;assert.throws(()=>bad.prepare(),/SOURCE_GEOMETRY_INDEPENDENT_ROLES_REQUIRED/);assert(!bad.work.pending_source_geometry);});
for(const continuedBlank of [false,true])test('actual DSH source-role recheck accounts every call and retains refusal='+continuedBlank,async()=>{
 const f=await scene(),prior=process.env.CADER_ROLE_RECHECK_FIXTURE;process.env.CADER_ROLE_RECHECK_FIXTURE='deterministic-offline-only';
 const config=await loadConfig(process.cwd());config.profiles=config.profiles.map(p=>({...p,api_key_env:'CADER_ROLE_RECHECK_FIXTURE'}));const events:any[]=[];
 const runtime=await createLiveRuntime({...config,root:process.cwd(),workspaceRoot:f.root,runDirectory:join(f.root,'dsh-run'),onEvent:e=>events.push(e)});let calls=0;
 runtime.ctx.on('llm/stream',async function*(request):AsyncGenerator<StreamChunk>{
  calls++;assert.deepEqual(request.tools?.map(t=>t.name),['cader_submit_source_geometry_observation']);
  const args=JSON.stringify({status:'clear',source_region_observable:true,contains_literal_text:false,source_blank:continuedBlank||calls===1,uncertainties:[],evidence:'Actual DSH deterministic source-only fixture'}),id=('role-'+calls)as any,name='cader_submit_source_geometry_observation';
  yield{type:'block-start',index:0,blockType:'tool-call'};yield{type:'tool-call-delta',index:0,id,name,argumentsDelta:args};yield{type:'block-end',index:0,block:{type:'tool-call',id,name,arguments:args}};yield{type:'finish',reason:{kind:'tool-calls'}};
 });
 try{
  const result=await runtime.observeSourceGeometry(f.file,f.index,f.bounds),expected=continuedBlank?4:3;
  assert.equal(calls,expected);assert.equal(runtime.budgetState().model_steps,expected);assert.equal(runtime.budgetState().source_review_reservations,expected);assert.deepEqual(runtime.budgetState().pending,[]);assert.equal(events.filter(e=>e.type==='source.geometry_role_recheck').length,continuedBlank?2:1);assert.equal(result.attempts[0]!.reading.source_blank,continuedBlank);assert.equal(result.quality_accepted,false);assert(!events.some(e=>e.type==='tool.dispatch'&&e.tool.startsWith('mcp__')));
 }finally{await runtime.dispose();if(prior===undefined)delete process.env.CADER_ROLE_RECHECK_FIXTURE;else process.env.CADER_ROLE_RECHECK_FIXTURE=prior;}
});
