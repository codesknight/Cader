import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdir,writeFile,readFile} from 'node:fs/promises';
import {resolve,join} from 'node:path';
import {createHash} from 'node:crypto';
import {deflateSync} from 'node:zlib';
import {loadConfig} from '@cader/config';
import {createLiveRuntime} from '@cader/dsh-adapter';
import type {StreamChunk} from '@cader/dsh-adapter';
import {reviewSourceWindowPairs,sourceWindowPairsAccepted,reviewSourceGapBatch,sourceDigest,recordSourceFidelityConfirmation} from '@cader/profile';
import {fixtureWindowEvidence} from './source-window-fixture.js';
import {labelFact,geometryFact,frameFact} from './source-user-fact-fixture.js';

// Synthetic PNG and deterministic model/Native callbacks. Actual DSH only;
// this test never asserts real visual correctness or actual CAD execution.
function png(w:number,h:number){
 const crc=(b:Buffer)=>{let n=0xffffffff;for(const v of b){n^=v;for(let j=0;j<8;j++)n=(n>>>1)^((n&1)?0xedb88320:0);}return(n^0xffffffff)>>>0;};
 const chunk=(name:string,data:Buffer)=>{const b=Buffer.alloc(data.length+12);b.writeUInt32BE(data.length);b.write(name,4);data.copy(b,8);b.writeUInt32BE(crc(b.subarray(4,-4)),b.length-4);return b;};
 const header=Buffer.alloc(13);header.writeUInt32BE(w);header.writeUInt32BE(h,4);header[8]=8;
 const raw=Buffer.alloc((w+1)*h,255);for(let y=0;y<h;y++)raw[y*(w+1)]=0;
 return Buffer.concat([Buffer.from([137,80,78,71,13,10,26,10]),chunk('IHDR',header),chunk('IDAT',deflateSync(raw)),chunk('IEND',Buffer.alloc(0))]);
}

test('actual DSH enforces an explicit engineering criterion checkbox and repairs omission without a new capture',async()=>{
 const root=process.cwd(),dir=resolve('.cader/tests/source-engineering-runtime');await mkdir(dir,{recursive:true});const image=join(dir,'source.png');await writeFile(image,png(2048,2048));const sha=createHash('sha256').update(await readFile(image)).digest('hex'),task='Generic source redraw with explicit red annotation',manifest=join(dir,'quality.json');
 await writeFile(manifest,JSON.stringify({task_id:'fixture',original_request:task,request_sha256:createHash('sha256').update(task).digest('hex'),phase:'pending_verification',quality_accepted:false,reference_task:{image:{path:image}},progressive:{source_worklist:{source_sha256:sha,items:{}},regions:[]}}));
 const receipt=await recordSourceFidelityConfirmation(dir,manifest,{kind:'fidelity',mode:'engineering',note:'Actual CLI lane fixture only'}),facts={source_sha256:sha,source_fidelity_confirmations:[receipt]},config=await loadConfig(root);let captures=0,models=0;process.env.CADER_ENGINEERING_RUNTIME_FIXTURE='offline-fixture';
 const runtime=await createLiveRuntime({...config,root,runDirectory:dir,profiles:config.profiles.map(p=>({...p,api_key_env:'CADER_ENGINEERING_RUNTIME_FIXTURE'})),captureCadView:async(_s,view)=>{captures++;return{path:image,evidence:{document:'owned',...fixtureWindowEvidence({view}),sha256:sha}};}});
 runtime.ctx.on('llm/stream',async function*(request):AsyncGenerator<StreamChunk>{models++;const text=JSON.stringify(request.messages);assert.match(text,/acceptance_criteria/);assert.match(text,/engineering/);const schema:any=request.tools!.find(t=>t.name==='cader_submit_visual_report')!.parameters,ids:string[]=schema.properties.checklist.items.properties.requirement_id.enum;assert(ids.includes('source_fidelity_criteria'));const id=('engineering-'+models)as any,args=JSON.stringify({scope_id:schema.properties.scope_id.const,checked_entity_ids:[],verdict:'pass',defects:[],checklist:ids.filter(requirement_id=>models!==1||requirement_id!=='source_fidelity_criteria').map(requirement_id=>({requirement_id,status:'pass',evidence:'Synthetic engineering criterion check only'})),uncertainties:[]});yield{type:'block-start',index:0,blockType:'tool-call'};yield{type:'tool-call-delta',index:0,id,name:'cader_submit_visual_report',argumentsDelta:args};yield{type:'block-end',index:0,block:{type:'tool-call',id,name:'cader_submit_visual_report',arguments:args}};yield{type:'finish',reason:{kind:'tool-calls'}};});
 const index:any={source:{sha256:sha,width:2048,height:2048},tiles:[{owner:[0,0,2048,2048],view:[0,0,2048,2048]}]},entities=[{object_id:1,bounding_box:{min:[0,0,0],max:[1000,1000,0]}}];
 try{const bundle=await reviewSourceWindowPairs({runtime,index,tile:0,entities,document:'owned',snapshot:'state',sourcePath:image,task,sourceUserFacts:facts});assert.equal(captures,2);assert.equal(models,3);assert(sourceWindowPairsAccepted(bundle,index,0,entities,'owned','state','state',[],facts));assert(bundle.parts.every(p=>p.review.structured!.checklist.some(c=>c.requirement_id==='source_fidelity_criteria'&&c.status==='pass')));}finally{await runtime.dispose();}
});

for(const outcome of ['pass','uncertain']as const)test('actual DSH reconciles adjacent context with the same capture: '+outcome,async()=>{
 const root=process.cwd(),dir=resolve('.cader/tests/source-window-context-runtime-'+outcome);await mkdir(dir,{recursive:true});
 const image=join(dir,'source.png');await writeFile(image,png(2048,2048));const sha=createHash('sha256').update(await readFile(image)).digest('hex'),config=await loadConfig(root);
 process.env.CADER_PAIR_CONTEXT_FIXTURE='offline-fixture';let captures=0,models=0,attachments=0;
 const runtime=await createLiveRuntime({...config,root,runDirectory:dir,profiles:config.profiles.map(p=>({...p,api_key_env:'CADER_PAIR_CONTEXT_FIXTURE'})),onEvent:e=>{if(e.type==='image.attached')attachments++;},captureCadView:async(_s,view)=>{captures++;return{path:image,evidence:{document:'owned',...fixtureWindowEvidence({view}),sha256:sha}};}});
 runtime.ctx.on('llm/stream',async function*(request):AsyncGenerator<StreamChunk>{
  models++;const schema:any=request.tools!.find(t=>t.name==='cader_submit_visual_report')!.parameters,ids:string[]=schema.properties.checklist.items.properties.requirement_id.enum;
  if(models===3){assert.match(JSON.stringify(request.messages),/independent-source-window-context-reconciliation/);assert.match(JSON.stringify(request.messages),/adjacent_evidence/);}
  const verdict=models===1?'uncertain':models===3?outcome:'pass',id=('context-'+models)as any,args=JSON.stringify({scope_id:schema.properties.scope_id.const,checked_entity_ids:[],verdict,defects:[],checklist:ids.map(requirement_id=>({requirement_id,status:verdict,evidence:'Deterministic source-boundary fixture only'})),uncertainties:verdict==='uncertain'?['Boundary-cut observation is not resolved']:[]});
  yield{type:'block-start',index:0,blockType:'tool-call'};yield{type:'tool-call-delta',index:0,id,name:'cader_submit_visual_report',argumentsDelta:args};yield{type:'block-end',index:0,block:{type:'tool-call',id,name:'cader_submit_visual_report',arguments:args}};yield{type:'finish',reason:{kind:'tool-calls'}};
 });
 const index:any={source:{sha256:sha,width:2048,height:2048},tiles:[{owner:[0,0,2048,2048],view:[0,0,2048,2048]}]},entities=[{object_id:1,bounding_box:{min:[0,0,0],max:[1000,1000,0]}}];
 try{runtime.enableTaskBudget();const bundle=await reviewSourceWindowPairs({runtime,index,tile:0,entities,document:'owned',snapshot:'state',sourcePath:image,task:'Generic original drawing'});assert.equal(captures,2);assert.equal(models,3);assert.equal(attachments,6);assert.equal(bundle.parts[0]!.initial_context_review!.structured!.verdict,'uncertain');assert.equal(bundle.parts[0]!.initial_context_review!.image_ref,bundle.parts[0]!.review.image_ref);assert.equal(sourceWindowPairsAccepted(bundle,index,0,entities,'owned','state','state'),outcome==='pass');assert.equal(runtime.budgetState().model_token_reservations,0);}finally{await runtime.dispose();}
});

for(const shared of [false,true])for(const frames of (shared?[false,true]:[false]))test('actual DSH retains fine obligations beyond passing overview pairs: shared='+shared+' frames='+frames,async()=>{
 const root=process.cwd(),dir=resolve('.cader/tests/source-retained-detail-runtime-'+shared+'-'+frames);await mkdir(dir,{recursive:true});
 const image=join(dir,'source.png');await writeFile(image,png(2048,2048));const sha=createHash('sha256').update(await readFile(image)).digest('hex'),config=await loadConfig(root);
 process.env.CADER_RETAINED_DETAIL_FIXTURE='offline-fixture';let captures=0,models=0,attachments=0,focused=0;
 const index:any={source:{sha256:sha,width:2048,height:2048},tiles:[{owner:[0,0,2048,2048],view:[0,0,2048,2048]}]},entities=[{object_id:1,bounding_box:{min:[0,0,0],max:[1000,1000,0]}}];
 const crop={left:200,top:200,width:60,height:40},target={key:sourceDigest({source:sha,crop}),source_sha256:sha,crop,claims:[{report_sha256:'d'.repeat(64),defects:[{type:'Synthetic fine mismatch'}],uncertainties:[]}]};
 const secondCrop={...crop,left:220},targets=[target,...shared?[{...target,key:sourceDigest({source:sha,crop:secondCrop}),crop:secondCrop}]:[]];
 const sourceFacts=shared?{source_sha256:sha,source_label_confirmations:[labelFact(sha,[210,210,220,220])],source_geometry_confirmations:[geometryFact(sha,[240,210,250,220]),...frames?[frameFact(sha,[230,200,280,240])]:[]]}:undefined;
 const runtime=await createLiveRuntime({...config,root,runDirectory:dir,profiles:config.profiles.map(p=>({...p,api_key_env:'CADER_RETAINED_DETAIL_FIXTURE'})),onEvent:e=>{if(e.type==='image.attached')attachments++;},captureCadView:async(_s,view)=>{captures++;const w=view!.world_window!,width=2048,height=Math.round(width*(w[3]-w[1])/(w[2]-w[0]));return {path:image,evidence:{document:'owned',...fixtureWindowEvidence({view}),width:2048,height:2048,plot_frame:{crop:{left:0,top:0,width,height},world_window:w},sha256:sha}};}});
 runtime.ctx.on('llm/stream',async function*(request):AsyncGenerator<StreamChunk>{
  models++;assert.equal(attachments,models*2);const schema:any=request.tools!.find(t=>t.name==='cader_submit_visual_report')!.parameters,ids:string[]=schema.properties.checklist.items.properties.requirement_id.enum;
  if(ids.some(id=>id.startsWith('retained_detail_'))){focused++;assert.match(JSON.stringify(request.messages),/Synthetic fine mismatch/);if(sourceFacts){assert.match(JSON.stringify(request.messages),/cader-scoped-source-user-facts\/1/);assert(JSON.stringify(request.messages).includes(sourceFacts.source_label_confirmations[0]!.receipt_id));}}
  const id=('detail-'+models)as any,args=JSON.stringify({scope_id:schema.properties.scope_id.const,checked_entity_ids:[],verdict:'pass',defects:[],checklist:ids.map(requirement_id=>({requirement_id,status:'pass',evidence:'deterministic focused fixture only'})),uncertainties:[]});
  yield{type:'block-start',index:0,blockType:'tool-call'};yield{type:'tool-call-delta',index:0,id,name:'cader_submit_visual_report',argumentsDelta:args};yield{type:'block-end',index:0,block:{type:'tool-call',id,name:'cader_submit_visual_report',arguments:args}};yield{type:'finish',reason:{kind:'tool-calls'}};
 });
 try{
  const bundle=await reviewSourceWindowPairs({runtime,index,tile:0,entities,document:'owned',snapshot:'actual-fixture-bracket',sourcePath:image,task:'generic drawing',requiredDetails:targets,sourceUserFacts:sourceFacts});
  assert.equal(captures,3);assert.equal(models,3);assert.equal(focused,1);assert.equal(attachments,6);
  assert.equal(bundle.detail_groups?.length??0,shared?1:0);assert.equal(sourceWindowPairsAccepted(bundle,index,0,entities,'owned','actual-fixture-bracket','actual-fixture-bracket',targets,sourceFacts),true);
  if(frames){assert(bundle.parts.some(p=>p.review.structured!.checklist.some(c=>c.requirement_id.startsWith('source_frames_intent_'))));const changed=structuredClone(bundle);for(const part of changed.parts)part.review.structured!.checklist=part.review.structured!.checklist.filter(c=>!c.requirement_id.startsWith('source_frames_intent_'));assert.equal(sourceWindowPairsAccepted(changed,index,0,entities,'owned','actual-fixture-bracket','actual-fixture-bracket',targets,sourceFacts),false,'overview pass cannot omit the explicit frame intent');}
  const omitted=structuredClone(bundle);delete omitted.required_details;
  assert.equal(sourceWindowPairsAccepted(omitted,index,0,entities,'owned','actual-fixture-bracket','actual-fixture-bracket',targets,sourceFacts),false);
 }finally{await runtime.dispose();}
});
test('actual DSH full-window retry caps follow evidence epochs and survive resume',async()=>{
 const root=process.cwd(),dir=resolve('.cader/tests/source-window-epoch-budget');await mkdir(dir,{recursive:true});
 const image=join(dir,'source.png');await writeFile(image,png(2048,2048));
 const sha=createHash('sha256').update(await readFile(image)).digest('hex'),config=await loadConfig(root);
 process.env.CADER_PAIR_EPOCH_FIXTURE='offline-fixture';let captures=0,models=0;
 const makeRuntime=()=>createLiveRuntime({...config,root,runDirectory:dir,runtime:{...config.runtime,max_visual_reviews_per_turn:1},profiles:config.profiles.map(p=>({...p,api_key_env:'CADER_PAIR_EPOCH_FIXTURE'})),captureCadView:async(_s,view)=>{captures++;return {path:image,evidence:{document:'owned',...fixtureWindowEvidence({view}),sha256:sha}};}});
 const index:any={source:{sha256:sha,width:2048,height:2048},tiles:[{owner:[0,0,2048,2048],view:[0,0,2048,2048]}]},entities=[{object_id:1,bounding_box:{min:[0,0,0],max:[1000,1000,0]}}];
 const attach=(runtime:Awaited<ReturnType<typeof makeRuntime>>)=>runtime.ctx.on('llm/stream',async function*(request):AsyncGenerator<StreamChunk>{
  models++;const schema:any=request.tools!.find(t=>t.name==='cader_submit_visual_report')!.parameters,id=('epoch-'+models)as any;
  const args=JSON.stringify({scope_id:schema.properties.scope_id.const,checked_entity_ids:[],verdict:'pass',defects:[],checklist:[{requirement_id:'indexed_region_fidelity',status:'pass',evidence:'deterministic fixture'}],uncertainties:[]});
  yield{type:'block-start',index:0,blockType:'tool-call'};yield{type:'tool-call-delta',index:0,id,name:'cader_submit_visual_report',argumentsDelta:args};yield{type:'block-end',index:0,block:{type:'tool-call',id,name:'cader_submit_visual_report',arguments:args}};yield{type:'finish',reason:{kind:'tool-calls'}};
 });
 const run=(runtime:Awaited<ReturnType<typeof makeRuntime>>,snapshot:string)=>reviewSourceWindowPairs({runtime,index,tile:0,entities,document:'owned',snapshot,sourcePath:image,task:'generic source fidelity'});
 let runtime=await makeRuntime();attach(runtime);
 try{
  runtime.enableTaskBudget();const first=await run(runtime,'native-before-repair');assert.ok(sourceWindowPairsAccepted(first,index,0,entities,'owned','native-before-repair','native-before-repair'));
  const second=await run(runtime,'native-after-repair');assert.ok(sourceWindowPairsAccepted(second,index,0,entities,'owned','native-after-repair','native-after-repair'));assert.equal(captures,4);assert.equal(models,4);
  const saved=runtime.budgetState(),counts=saved.verification_scopes.visual;assert.equal(counts.length,4);assert.ok(counts.every(([,n])=>n===1));
  await runtime.dispose();runtime=await makeRuntime();attach(runtime);runtime.enableTaskBudget();runtime.restoreTaskBudget(saved);
  await assert.rejects(run(runtime,'native-after-repair'),/VISUAL_REVIEW_BUDGET_EXCEEDED/);assert.equal(captures,4);assert.equal(models,4);
  assert.equal(runtime.budgetState().started_at,saved.started_at);assert.equal(runtime.budgetState().reported_tokens,saved.reported_tokens);
 }finally{await runtime.dispose();}
});
for(const mode of ['pass','resolved','local-fail','gap-batch']as const)test('actual DSH source pair and local reconciliation: '+mode,async()=>{
 const root=process.cwd(),dir=resolve('.cader/tests/source-window-independent-pairs-'+mode);await mkdir(dir,{recursive:true});const image=join(dir,'source-fixture.png');await writeFile(image,png(2048,2048));const sha=createHash('sha256').update(await readFile(image)).digest('hex');
 const config=await loadConfig(root);process.env.CADER_PAIR_RUNTIME_FIXTURE='offline-fixture';let captures=0,models=0,attachments=0;const images:any[]=[];
 const runtime=await createLiveRuntime({...config,root,runDirectory:dir,profiles:config.profiles.map(p=>({...p,api_key_env:'CADER_PAIR_RUNTIME_FIXTURE'})),onEvent:e=>{if(e.type==='image.attached')attachments++;if(e.type==='image.attached')images.push(e);},captureCadView:async(_s,view)=>{captures++;return {path:image,evidence:{document:'owned',...fixtureWindowEvidence({view}),sha256:sha}};}});
 runtime.ctx.on('llm/stream',async function*(request):AsyncGenerator<StreamChunk>{models++;assert.equal(attachments,models*2);assert.doesNotMatch(JSON.stringify(request.messages),/Paired ORIGINAL detail/);if(mode!=='gap-batch'){assert.match(JSON.stringify(request.messages),/observed-native-text-context\/1/);assert.match(JSON.stringify(request.messages),/CAD_OBSERVED_LITERAL/);}const schema:any=request.tools!.find(t=>t.name==='cader_submit_visual_report')!.parameters,id=('pair-'+models)as any,fail=mode!=='pass'&&mode!=='gap-batch'&&(models===1||mode==='local-fail'&&models===2);assert.ok(schema.properties.defects.items.required.includes('source_bounds'));if(mode!=='gap-batch')assert.ok(schema.properties.defects.items.required.includes('reference_target'));const args=JSON.stringify({scope_id:schema.properties.scope_id.const,checked_entity_ids:[],verdict:fail?'fail':'pass',defects:fail?[{type:'candidate difference',reference_target:{description:'Fixture original source object'},severity:'major',location:'source crop',source_bounds:[[0.1,0.1],[0.3,0.2]],evidence:'deterministic fixture',suggestion:'Observe first',entity_ids:[]}]:[],checklist:[{requirement_id:mode==='gap-batch'?'indexed_gap_batch_fidelity':'indexed_region_fidelity',status:fail?'fail':'pass',evidence:'deterministic pair fixture'}],uncertainties:[]});yield{type:'block-start',index:0,blockType:'tool-call'};yield{type:'tool-call-delta',index:0,id,name:'cader_submit_visual_report',argumentsDelta:args};yield{type:'block-end',index:0,block:{type:'tool-call',id,name:'cader_submit_visual_report',arguments:args}};yield{type:'finish',reason:{kind:'tool-calls'}};});
 const index:any={source:{sha256:sha,width:2048,height:2048},tiles:[{owner:[0,0,2048,2048],view:[0,0,2048,2048]}]},entities=[{object_id:1,...mode!=='gap-batch'?{text_string:'CAD_OBSERVED_LITERAL'}:{},bounding_box:{min:[0,0,0],max:[1000,1000,0]}}];
 try{if(mode==='gap-batch'){const result=await reviewSourceGapBatch({runtime,index,items:[{id:'pixel-proposal',kind:'path',status:'proposal',bounds:[10,10,20,20],points:[[10,10],[20,20]],closed:false,pixel_length:14}],entities,document:'owned',sourcePath:image,task:'generic source drawing'});assert.equal(captures,1);assert.equal(models,1);assert.equal(attachments,2);assert.ok(result.accepted(entities));}else{Object.assign(runtime,{locateSourceDefect:undefined});const bundle=await reviewSourceWindowPairs({runtime,index,tile:0,entities,document:'owned',snapshot:'state',sourcePath:image,task:'generic source drawing'});assert.equal(captures,mode==='pass'?2:3);assert.equal(models,mode==='pass'?2:4);assert.equal(attachments,models*2);assert.equal(sourceWindowPairsAccepted(bundle,index,0,entities,'owned','state','state'),mode!=='local-fail');if(mode!=='pass'){
 const local=bundle.parts[0]!.local_reviews![0]!.scope.view;
 assert.equal((local.sourceView as any).display_scale,2);
 assert.deepEqual(local.sourceView.crop,{left:200,top:100,width:419,height:112});
 const enlarged=images.find(e=>e.view_width===838&&e.view_height===224&&e.source_sha256===sha&&JSON.stringify(e.view_to_source)===JSON.stringify([0.5,0,200,0,0.5,100]));
 assert.ok(enlarged,'actual DSH attachment must carry enlarged original pixels and inverse crop mapping');
 assert.equal(bundle.parts[0]!.initial_review?.structured?.verdict,'fail');assert.equal(bundle.parts[0]!.review.image_ref,bundle.parts[0]!.initial_review!.image_ref);}}}finally{await runtime.dispose();}
});


test('actual DSH yields a grounded failed window after parent plus two independent source readers and one actual local pair',async()=>{
 const root=process.cwd(),dir=resolve('.cader/tests/source-window-grounded-handoff-runtime');await mkdir(dir,{recursive:true});const image=join(dir,'source.png');await writeFile(image,png(2048,2048));const sha=createHash('sha256').update(await readFile(image)).digest('hex'),config=await loadConfig(root),prior=process.env.CADER_WINDOW_HANDOFF_FIXTURE;process.env.CADER_WINDOW_HANDOFF_FIXTURE='offline-only';let models=0,captures=0,cells=0,pairs=0;const events:any[]=[];
 const runtime=await createLiveRuntime({...config,root,runDirectory:dir,profiles:config.profiles.map(p=>({...p,api_key_env:'CADER_WINDOW_HANDOFF_FIXTURE'})),onEvent:e=>events.push(e),captureCadView:async(_s,view)=>{captures++;return{path:image,evidence:{document:'owned',...fixtureWindowEvidence({view}),sha256:sha}};}});
 runtime.ctx.on('llm/stream',async function*(request):AsyncGenerator<StreamChunk>{models++;assert(!request.tools?.some(t=>t.name.startsWith('mcp__')));const cell=request.tools?.find(t=>t.name==='cader_submit_source_target_cells');let name:string,args:string;
  if(cell){cells++;name=cell.name;args=JSON.stringify({status:'visible',cell_ids:['B5'],evidence:'Independent deterministic actual-source grid fixture'});}else{pairs++;name='cader_submit_visual_report';const schema:any=request.tools!.find(t=>t.name===name)!.parameters,ids:string[]=schema.properties.checklist.items.properties.requirement_id.enum;args=JSON.stringify({scope_id:schema.properties.scope_id.const,checked_entity_ids:[],verdict:'fail',defects:[{type:'Fixture source stroke difference',reference_target:{description:'Generic original black rectangular source object'},severity:'major',location:'Source crop only',source_bounds:[[.1,.1],[.4,.3]],evidence:'Deterministic local A/B fixture; no real CAD claim',suggestion:'Return to controlled repair',entity_ids:[]}],checklist:ids.map(requirement_id=>({requirement_id,status:requirement_id==='localized_source_target'?'pass':'fail',evidence:'Explicit deterministic fixture'})),uncertainties:[]});}
  const id=('handoff-'+models)as any;yield{type:'block-start',index:0,blockType:'tool-call'};yield{type:'tool-call-delta',index:0,id,name,argumentsDelta:args};yield{type:'block-end',index:0,block:{type:'tool-call',id,name,arguments:args}};yield{type:'finish',reason:{kind:'tool-calls'}};
 });
 const index:any={source:{sha256:sha,width:2048,height:2048},tiles:[{owner:[0,0,2048,2048],view:[0,0,2048,2048]}]},entities=[{object_id:1,bounding_box:{min:[0,0,0],max:[1000,1000,0]}}];
 try{runtime.enableTaskBudget();const bundle=await reviewSourceWindowPairs({runtime,index,tile:0,entities,document:'owned',snapshot:'fixture-current-state',sourcePath:image,task:'Generic original drawing',yieldOnGroundedFailure:true});assert.equal(models,4,JSON.stringify(events.filter(e=>e.type==='tool.result'&&e.isError)));assert.equal(cells,2);assert.equal(pairs,2);assert.equal(captures,2);assert.equal(bundle.scheduler_handoff?.reason,'GROUNDED_LOCAL_DEFECT');assert.equal(bundle.scheduler_handoff?.quality_accepted,false);assert.equal(bundle.parts.length,1);assert.equal(sourceWindowPairsAccepted(bundle,index,0,entities,'owned','fixture-current-state','fixture-current-state'),false);assert.equal(runtime.budgetState().model_steps,4);assert.equal(runtime.budgetState().model_token_reservations,0);assert.equal(runtime.completed().length,4);}finally{await runtime.dispose();if(prior===undefined)delete process.env.CADER_WINDOW_HANDOFF_FIXTURE;else process.env.CADER_WINDOW_HANDOFF_FIXTURE=prior;}
});
