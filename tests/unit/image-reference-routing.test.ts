import assert from 'node:assert/strict';
import test from 'node:test';
import {mkdir,mkdtemp,writeFile,readFile} from 'node:fs/promises';
import {resolve,join} from 'node:path';
import {loadConfig} from '@cader/config';
import {createLiveRuntime,prepareImageView} from '@cader/dsh-adapter';
import type {StreamChunk,PublicEvent} from '@cader/dsh-adapter';
const key='CADER_IMAGE_CATALOG_FIXTURE';
const original=resolve('benchmark/fixtures/vision-calibration.png');
function* call(name:string,args:unknown):Generator<StreamChunk>{const id='image-catalog-call' as Extract<StreamChunk,{type:'tool-call-delta'}>['id'],json=JSON.stringify(args);yield{type:'block-start',index:0,blockType:'tool-call'};yield{type:'tool-call-delta',index:0,id,name,argumentsDelta:json};yield{type:'block-end',index:0,block:{type:'tool-call',id,name,arguments:json}};yield{type:'finish',reason:{kind:'tool-calls'}};}
function* done():Generator<StreamChunk>{yield{type:'block-start',index:0,blockType:'text'};yield{type:'text-delta',index:0,text:'Fixture image observation finished'};yield{type:'block-end',index:0,block:{type:'text',text:'Fixture image observation finished'}};yield{type:'finish',reason:{kind:'stop'}};}
async function fixture(name:string){
 await mkdir('.cader/tests',{recursive:true});const directory=await mkdtemp(resolve('.cader/tests/image-catalog-'));const cropped=await prepareImageView(process.cwd(),original,{crop:{left:0,top:0,width:20,height:10}}),detail=join(directory,'small-detail.png');await writeFile(detail,cropped.data);
 const config=await loadConfig(process.cwd());config.profiles=config.profiles.map(p=>({...p,api_key_env:key}));const events:PublicEvent[]=[];
 const runtime=await createLiveRuntime({...config,root:process.cwd(),runDirectory:join(directory,name),images:{original,detail,foreign:resolve('tests/images/not-authorized.png')},onEvent:e=>events.push(e)});
 return{runtime,detail,events};
}
function blocks(messages:unknown){return (JSON.parse(JSON.stringify(messages)) as {content:{type:string;text?:string}[]}[]).flatMap(m=>m.content);}
function audits(messages:unknown){return blocks(messages).filter(b=>b.text?.startsWith('Image coordinate evidence: ')).map(b=>JSON.parse(b.text!.slice('Image coordinate evidence: '.length)));}
type CatalogItem={image_ref:string;original_pixels?:{width:number;height:number};purposes:string[];crop_allowed:boolean};
function catalog(messages:unknown):CatalogItem[]{let current:CatalogItem[]|undefined;for(const block of blocks(messages))for(const line of block.text?.split('\n')??[]){if(!line.includes('"image_catalog"'))continue;try{const value=JSON.parse(line);if(Array.isArray(value.image_catalog))current=value.image_catalog;}catch{}}if(current)return current;throw Error('Actual model request lacks the Available image catalog');}

test('actual DSH maps the named rotated display and rejects another image before attaching pixels',async()=>{
 const old=process.env[key];process.env[key]='offline-image-catalog';const f=await fixture('display-normalized');let steps=0,ref='';
 f.runtime.ctx.on('llm/stream',async function*(request):AsyncGenerator<StreamChunk>{
  steps++;const text=JSON.stringify(request.messages);
  if(steps===1){const a=audits(request.messages)[0];ref=a.display_view_ref;assert.match(ref,/^display-[a-f0-9]{64}$/);assert.equal(a.display_crop_entry.coordinate_space,'display-normalized');assert.equal(a.display_crop_entry.display_view_ref,ref);yield*call('cader_view_image',{image_ref:'detail',display_view_ref:ref,coordinate_space:'display-normalized',left:.25,top:.25,width:.5,height:.5});return;}
  if(steps===2){assert.match(text,/DISPLAY_VIEW_IMAGE_MISMATCH/);assert.equal(f.events.filter(e=>e.type==='image.attached').length,2);yield*call('cader_view_image',{image_ref:'original',display_view_ref:ref,coordinate_space:'display-normalized',left:.25,top:.25,width:.5,height:.5});return;}
  const attached=f.events.filter(e=>e.type==='image.attached');assert.equal(attached.length,3);assert.deepEqual(attached[2]!.crop,{left:45,top:15,width:10,height:10});assert.equal(attached[2]!.rotation,90);assert.notEqual(attached[2]!.display_view_ref,ref);yield*done();
 });
 try{const r=await f.runtime.run('MainAgent','Inspect the displayed CAD-like crop without manual pixel offsets',{image:original,imageView:{crop:{left:40,top:10,width:20,height:20},rotation:90,display_scale:3},sourceDetails:[{path:f.detail,view:{},label:'Another authorized image, not the primary frame'}],onlyTools:['cader_view_image'],maxImageViews:1});assert.equal(r.status,'succeeded',JSON.stringify(r));assert.equal(steps,3);assert.deepEqual(f.events.filter(e=>e.type==='tool.result').map(e=>e.isError),[true,false]);assert.ok(!r.tools.some(t=>t.includes('autocad')));}
 finally{await f.runtime.dispose();if(old===undefined)delete process.env[key];else process.env[key]=old;}
});

test('actual DSH never reuses a prior Agent display ref even for the same authorized image',async()=>{
 const old=process.env[key];process.env[key]='offline-image-catalog';const f=await fixture('display-agent-binding');let steps=0,stale='';
 f.runtime.ctx.on('llm/stream',async function*(request):AsyncGenerator<StreamChunk>{steps++;if(steps===1){stale=audits(request.messages)[0].display_view_ref;yield*done();return;}if(steps===2){assert.notEqual(audits(request.messages)[0].display_view_ref,stale);yield*call('cader_view_image',{image_ref:'original',display_view_ref:stale,coordinate_space:'display-normalized',left:0,top:0,width:1,height:1});return;}assert.match(JSON.stringify(request.messages),/DISPLAY_VIEW_DENIED/);yield*done();});
 try{assert.equal((await f.runtime.run('MainAgent','First invocation',{image:original,onlyTools:['cader_view_image']})).status,'succeeded');assert.equal((await f.runtime.run('MainAgent','Second invocation',{image:original,onlyTools:['cader_view_image']})).status,'succeeded');assert.equal(f.events.filter(e=>e.type==='image.attached').length,2);assert.equal(steps,3);}
 finally{await f.runtime.dispose();if(old===undefined)delete process.env[key];else process.env[key]=old;}
});

test('actual DSH rejects changed source bytes before emitting a named-view lookup image',async()=>{
 const old=process.env[key];process.env[key]='offline-image-catalog';const f=await fixture('display-source-hash');let steps=0;
 f.runtime.ctx.on('llm/stream',async function*(request):AsyncGenerator<StreamChunk>{steps++;if(steps===1){const ref=audits(request.messages)[0].display_view_ref;await writeFile(f.detail,Buffer.concat([await readFile(f.detail),Buffer.from('changed fixture bytes')]));yield*call('cader_view_image',{image_ref:'detail',display_view_ref:ref,coordinate_space:'display-normalized',left:0,top:0,width:1,height:1});return;}assert.match(JSON.stringify(request.messages),/DISPLAY_VIEW_SOURCE_CHANGED/);yield*done();});
 try{const r=await f.runtime.run('MainAgent','Hash-bound lookup',{image:f.detail,onlyTools:['cader_view_image']});assert.equal(r.status,'succeeded',JSON.stringify(r));assert.equal(steps,2);assert.equal(f.events.filter(e=>e.type==='image.attached').length,1);assert.deepEqual(f.events.filter(e=>e.type==='tool.result').map(e=>e.isError),[true]);assert.ok(!r.tools.some(t=>t.includes('autocad')));}
 finally{await f.runtime.dispose();if(old===undefined)delete process.env[key];else process.env[key]=old;}
});

test('actual DSH binds each source/detail image_ref and corrects a wrong-reference pixel crop without CAD',async()=>{
 const old=process.env[key];process.env[key]='offline-image-catalog';const f=await fixture('wrong-ref');let steps=0;
 f.runtime.ctx.on('llm/stream',async function*(request):AsyncGenerator<StreamChunk>{
  steps++;const text=JSON.stringify(request.messages);
  if(steps===1){const a=audits(request.messages);assert.equal(a[0].image_ref,'original');assert.equal(a[1].image_ref,'detail');assert.deepEqual(a[1].original_pixels,{width:20,height:10});const c=catalog(request.messages);assert.deepEqual(c.map(i=>i.image_ref),['original','detail']);assert.ok(c[0]!.purposes.includes('primary'));assert.deepEqual(c[1]!.original_pixels,{width:20,height:10});assert.ok(!text.includes('not-authorized.png'));yield*call('cader_view_image',{image_ref:'detail',left:40,top:10,width:20,height:20,rotation:90});return;}
  if(steps===2){assert.match(text,/IMAGE_CROP_OUT_OF_BOUNDS/);assert.match(text,/requested_original_pixels/);yield*call('cader_view_image',{image_ref:'original',left:40,top:10,width:20,height:20,rotation:90});return;}
  assert.match(text,/original/);yield* done();
 });
 try{const r=await f.runtime.run('MainAgent','Inspect source image only',{image:original,sourceDetails:[{path:f.detail,view:{},label:'Numeric detail, not full source'}]});assert.equal(r.status,'succeeded',JSON.stringify(r));assert.equal(steps,3);const attached=f.events.filter(e=>e.type==='image.attached');assert.equal(attached.length,3);assert.equal(attached[2]!.image_ref,'original');assert.deepEqual(attached[2]!.crop,{left:40,top:10,width:20,height:20});assert.ok(attached[2]!.source_width as number>20);assert.ok(!r.tools.some(t=>t.includes('autocad')));}
 finally{await f.runtime.dispose();if(old===undefined)delete process.env[key];else process.env[key]=old;}
});

test('scoped independent reader exposes BASE-only crop schema and no foreign image metadata',async()=>{
 const old=process.env[key];process.env[key]='offline-image-catalog';const f=await fixture('base-scope');let steps=0;
 f.runtime.ctx.on('llm/stream',async function*(request):AsyncGenerator<StreamChunk>{steps++;const text=JSON.stringify(request.messages);assert.ok(!text.includes('foreign'));assert.ok(!text.includes('not-authorized.png'));assert.ok(!text.includes('original_pixels'));assert.ok(!text.includes('base_crop_original_pixels'));const c=catalog(request.messages);assert.equal(c.find(i=>i.image_ref==='original')!.crop_allowed,true);assert.equal(c.find(i=>i.image_ref==='detail')!.crop_allowed,false);const schema=JSON.stringify(request.tools?.find(t=>t.name==='cader_view_image'));assert.match(schema,/"enum":\["original"\]/);if(steps===1){yield*call('cader_view_image',{image_ref:'detail',left:0.1,top:0.1,width:0.4,height:0.4,rotation:0});return;}if(steps===2){yield*call('cader_view_image',{image_ref:'original',left:0.1,top:0.1,width:0.4,height:0.4,rotation:0});return;}yield* done();});
 try{const r=await f.runtime.run('VisionAgent','Observe BASE only',{image:original,sourceDetails:[{path:f.detail,view:{},label:'Detail'}],independentEvidence:true,observationFrame:[[0.1,0.2],[0.5,0.7]],observationViewAware:true,onlyTools:['cader_view_image']});assert.equal(r.status,'succeeded',JSON.stringify(r));assert.equal(steps,3);assert.equal(f.events.filter(e=>e.type==='image.attached').length,3);assert.deepEqual(f.events.filter(e=>e.type==='tool.result'&&e.tool==='cader_view_image').map(e=>e.isError),[true,false]);}
 finally{await f.runtime.dispose();if(old===undefined)delete process.env[key];else process.env[key]=old;}
});

test('newly opened workspace image joins the next Available catalog with observed dimensions',async()=>{
 const old=process.env[key];process.env[key]='offline-image-catalog';const config=await loadConfig(process.cwd());config.profiles=config.profiles.map(p=>({...p,api_key_env:key}));const runtime=await createLiveRuntime({...config,root:process.cwd(),runDirectory:resolve('.cader/tests/image-catalog-open')});let steps=0;
 runtime.ctx.on('llm/stream',async function*(request):AsyncGenerator<StreamChunk>{steps++;if(steps===1){assert.deepEqual(catalog(request.messages),[]);yield*call('cader_open_image',{path:'benchmark/fixtures/vision-calibration.png'});return;}const c=catalog(request.messages);assert.equal(c.length,1);assert.deepEqual(c[0]!.purposes,['opened workspace image']);assert.match(c[0]!.image_ref,/image-[a-f0-9-]+/);assert.ok(c[0]!.original_pixels!.width>20);yield* done();});
 try{const r=await runtime.run('MainAgent','Open the fixture image');assert.equal(r.status,'succeeded',JSON.stringify(r));assert.equal(steps,2);}
 finally{await runtime.dispose();if(old===undefined)delete process.env[key];else process.env[key]=old;}
});


for(const cap of [0,1])test('image view budget stays discoverable and refuses extra pixels explicitly: '+cap,async()=>{
 const old=process.env[key];process.env[key]='offline-image-catalog';const f=await fixture('budget-visible-'+cap);let steps=0;
 f.runtime.ctx.on('llm/stream',async function*(request):AsyncGenerator<StreamChunk>{steps++;assert(request.tools?.some(t=>t.name==='cader_view_image'),'Registered budget-limited tool must not disappear');const c=catalog(request.messages);assert.equal(c.find(i=>i.image_ref==='original')!.crop_allowed,steps===1&&cap>0);if(steps<=cap+1){yield*call('cader_view_image',{image_ref:'original',left:0,top:0,width:5,height:5});return;}const text=JSON.stringify(request.messages);assert.match(text,/IMAGE_VIEW_BUDGET_EXHAUSTED/);assert.doesNotMatch(text,/unknown tool/);assert.match(text,/view_attached/);yield*done();});
 try{const result=await f.runtime.run('MainAgent','Bounded offline image budget fixture',{image:original,onlyTools:['cader_view_image'],maxImageViews:cap});assert.equal(result.status,'succeeded',JSON.stringify(result));assert.equal(steps,cap+2);assert.equal(f.events.filter(e=>e.type==='image.attached').length,1+cap);const errors=f.events.filter(e=>e.type==='tool.result'&&e.isError);assert.equal(errors.length,1);assert.match(JSON.stringify(errors[0]),/IMAGE_VIEW_BUDGET_EXHAUSTED/);assert.ok(!result.tools.some(t=>t.includes('autocad')));}finally{await f.runtime.dispose();if(old===undefined)delete process.env[key];else process.env[key]=old;}
});
