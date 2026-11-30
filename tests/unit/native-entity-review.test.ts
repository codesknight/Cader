import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdir,mkdtemp,copyFile,readFile,writeFile,rm} from 'node:fs/promises';
import {resolve,join} from 'node:path';
import {createHash} from 'node:crypto';
import {loadConfig} from '@cader/config';
import {createLiveRuntime} from '@cader/dsh-adapter';
import type {StreamChunk,PublicEvent} from '@cader/dsh-adapter';

// Actual DSH runtime, deterministic provider and synthetic PNGs. No paid model or CAD.
for(const mode of ['supported','unsupported','tampered','wrong-proof']as const)test('batch selected Native image assembly and reuse: '+mode,async()=>{
 const parent=resolve('.cader/tests');await mkdir(parent,{recursive:true});const dir=await mkdtemp(join(parent,'native-review-')),raw=join(dir,'raw.png'),native=join(dir,'native.png');await copyFile('benchmark/fixtures/vision-calibration.png',raw);await copyFile(raw,native);const sha=createHash('sha256').update(await readFile(raw)).digest('hex');
 const config=await loadConfig(process.cwd());process.env.CADER_NATIVE_REVIEW_FIXTURE='offline-only';let captures=0,steps=0;const events:PublicEvent[]=[];
 const runtime=await createLiveRuntime({...config,root:process.cwd(),runDirectory:dir,profiles:config.profiles.map(p=>({...p,api_key_env:'CADER_NATIVE_REVIEW_FIXTURE'})),onEvent:e=>events.push(e),canCaptureEntities:()=>mode!=='unsupported',captureCadView:async(_signal,request)=>{captures++;const selected=Boolean(request?.entity_ids);if(selected)assert.deepEqual(request!.entity_ids,[7]);return {path:selected?native:raw,evidence:{document:'fixture.dwg',sha256:sha,...selected?{native_selection:true,capture_receipt:{contract:'autocad-entity-capture/1',stage:'complete',restoration_verified:true,cleanup_verified:true,mutation_uncertain:false,requested_entity_ids:mode==='wrong-proof'?[8]:[7]}}:{}}};}});
 const question=JSON.stringify({review_scope:{id:'batch-fixture',mode:'affected-batch',geometry_only:true,entity_ids:[7]},entity_snapshot:[{object_id:7,type:'AcDbLine'}],requirements:[{id:'appearance'}]}),view={world_window:[0,0,10,10]as[number,number,number,number],min_long_edge:2048};
 runtime.ctx.on('llm/stream',async function*(request):AsyncGenerator<StreamChunk>{steps++;const messages=JSON.stringify(request.messages);if(mode!=='unsupported')assert.match(messages,/ISOLATED ACTUAL NATIVE SELECTION/);else assert.doesNotMatch(messages,/ISOLATED ACTUAL NATIVE SELECTION for/);const value={scope_id:'batch-fixture',checked_entity_ids:[7],geometry_checks:[{entity_id:7,check:'primitive_visibility',status:'uncertain',evidence:'Deterministic fixture; no CAD claim'}],verdict:'uncertain',defects:[],uncertainties:['Fixture intentionally pending'],checklist:[{requirement_id:'appearance',status:'uncertain',evidence:'Fixture'}]};const id='native-review-fixture' as Extract<StreamChunk,{type:'tool-call-delta'}>['id'],args=JSON.stringify(value);yield {type:'block-start',index:0,blockType:'tool-call'};yield {type:'tool-call-delta',index:0,id,name:'cader_submit_visual_report',argumentsDelta:args};yield {type:'block-end',index:0,block:{type:'tool-call',id,name:'cader_submit_visual_report',arguments:args}};yield {type:'finish',reason:{kind:'tool-calls'}};});
 try{
  if(mode==='wrong-proof'){await assert.rejects(runtime.reviewCadView(question,undefined,undefined,undefined,view),/BINDING_INVALID/);assert.equal(steps,0);return;}
  const first=await runtime.reviewCadView(question,undefined,undefined,undefined,view);assert.equal(first.review_valid,true);assert.equal(first.structured!.verdict,'uncertain');assert.equal(captures,mode==='unsupported'?1:2);
  const changed=JSON.parse(question);changed.entity_snapshot[0].type='AcDbCircle';await assert.rejects(runtime.reassessCadView(JSON.stringify(changed),first.image_ref,undefined,undefined,undefined,view),/SCOPE_CHANGED/);
  if(mode==='tampered'){const changedImage=Buffer.from(await readFile(native));changedImage[changedImage.length-1]=changedImage[changedImage.length-1]!^1;await writeFile(native,changedImage);await assert.rejects(runtime.reassessCadView(question,first.image_ref,undefined,undefined,undefined,view),/IMAGE_CHANGED/);assert.equal(steps,1);}
  else{const second=await runtime.reassessCadView(question,first.image_ref,undefined,undefined,undefined,view);assert.equal(second.image_ref,first.image_ref);assert.equal(captures,mode==='unsupported'?1:2);assert.equal(steps,2);}
  assert.equal(events.filter(e=>e.type==='cad.native_entity_detail').length,mode==='unsupported'?0:1);
 }finally{await runtime.dispose();await rm(dir,{recursive:true});}
});


