import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {mkdir,mkdtemp,copyFile,readFile,writeFile,rm} from 'node:fs/promises';
import {resolve,join} from 'node:path';
import {loadConfig} from '@cader/config';
import {createLiveRuntime} from '@cader/dsh-adapter';
import type {StreamChunk,PublicEvent} from '@cader/dsh-adapter';

// Actual DSH assembly with deterministic model/capture fixtures. No real CAD.
async function* tool(name:string,args:unknown,n:number):AsyncGenerator<StreamChunk>{
  const id=('scope-fixture-'+n) as Extract<StreamChunk,{type:'tool-call-delta'}>['id'],text=JSON.stringify(args);
  yield {type:'block-start',index:0,blockType:'tool-call'};yield {type:'tool-call-delta',index:0,id,name,argumentsDelta:text};yield {type:'block-end',index:0,block:{type:'tool-call',id,name,arguments:text}};yield {type:'finish',reason:{kind:'tool-calls'}};
}

test('actual DSH sends complete source window plus two real-capture fixture pairs without per-ID claims',async()=>{
 const config=await loadConfig(process.cwd());process.env.CADER_WINDOW_HD_FIXTURE='offline-fixture';config.profiles=config.profiles.map(p=>({...p,api_key_env:'CADER_WINDOW_HD_FIXTURE'}));
 const image=resolve('benchmark/fixtures/vision-calibration.png'),bytes=await readFile(image),width=bytes.readUInt32BE(16),height=bytes.readUInt32BE(20),sha=createHash('sha256').update(bytes).digest('hex'),mid=Math.floor(height/2);let captures=0;
 const events:PublicEvent[]=[],requests:unknown[]=[];
 const runtime=await createLiveRuntime({...config,root:process.cwd(),runDirectory:resolve('.cader/tests/full-window-hd'),profiles:config.profiles,onEvent:e=>events.push(e),captureCadView:async(_signal,request)=>{captures++;requests.push(request);return {path:image,evidence:{source:'Synthetic Native capture fixture; not real CAD',document:'fixture.dwg',sha256:sha}};}});
 const view={world_window:[0,0,100,100]as[number,number,number,number],min_long_edge:2048,sourceView:{crop:{left:0,top:0,width,height}},details:[{entity_ids:[],request:{world_window:[0,50,100,100]as[number,number,number,number],min_long_edge:2048},sourceView:{crop:{left:0,top:0,width,height:mid}}},{entity_ids:[],request:{world_window:[0,0,100,50]as[number,number,number,number],min_long_edge:2048},sourceView:{crop:{left:0,top:mid,width,height:height-mid}}}]};
 runtime.ctx.on('llm/stream',async function*(request):AsyncGenerator<StreamChunk>{assert.match(JSON.stringify(request.messages),/bound source-window partition/);assert.doesNotMatch(JSON.stringify(request.messages),/ONLY target entity IDs \[\]/);yield* tool('cader_submit_visual_report',{scope_id:'hd-fixture',checked_entity_ids:[],verdict:'pass',defects:[],checklist:[{requirement_id:'indexed_region_fidelity',status:'pass',evidence:'Synthetic paired pixels'}],uncertainties:[]},1);});
 try{const report=await runtime.reviewCadView(JSON.stringify({review_scope:{id:'hd-fixture',mode:'source-window',geometry_only:false,entity_ids:[]},entity_snapshot:[],requirements:[{id:'indexed_region_fidelity'}]}),undefined,image,undefined,view);assert.equal(report.review_valid,true);assert.equal(captures,3);assert.equal(requests.length,3);assert.equal(events.filter(e=>e.type==='image.attached').length,6);assert.equal((report.evidence as any).local_details.length,2);assert.equal(await runtime.isCadReviewCurrent(report),true);}finally{await runtime.dispose();}
});

test('scoped label OCR freezes location on both passes, clips details, and converts BASE coordinates once',async()=>{
  const config=await loadConfig(process.cwd());process.env.CADER_SCOPE_FIXTURE='offline-fixture';config.profiles=config.profiles.map(p=>({...p,api_key_env:'CADER_SCOPE_FIXTURE'}));
  const events:PublicEvent[]=[];let steps=0,ocr=0,checkingMain=false;
  const runtime=await createLiveRuntime({...config,root:process.cwd(),runDirectory:resolve('.cader/tests/source-label-scope'),taskState:()=>({last_visual:'STALE_MAIN_REVIEW_SENTINEL'}),executionState:()=>({operations:[{tool:'STALE_CAD_OPERATION_SENTINEL'}]}),onEvent:e=>events.push(e)});
  const label={text:'SOURCE_LABEL_CANDIDATE_SENTINEL',bounds:[[0.1,0.1],[0.2,0.2]],certainty:'uncertain'};
  runtime.ctx.on('llm/stream',async function*(request):AsyncGenerator<StreamChunk>{
    if(checkingMain){assert.match(JSON.stringify(request.messages),/STALE_MAIN_REVIEW_SENTINEL/);yield {type:'block-start',index:0,blockType:'text'};yield {type:'text-delta',index:0,text:'Offline main context retained'};yield {type:'block-end',index:0,block:{type:'text',text:'Offline main context retained'}};yield {type:'finish',reason:{kind:'stop'}};return;}
    assert.doesNotMatch(JSON.stringify(request.messages),/STALE_MAIN_REVIEW_SENTINEL|STALE_CAD_OPERATION_SENTINEL/);
    steps++;const names=request.tools?.map(t=>t.name)??[];assert.ok(names.includes('cader_load_skill'));
    if(names.includes('cader_submit_reference_observation'))yield* tool('cader_submit_reference_observation',{version:1,drawing_kind:'layout',summary:'Synthetic label fixture',coordinate_system:'normalized-crop-top-left-y-down',content_bounds:[[0,0],[1,1]],objects:[],visible_text:[label],connections:[],unknowns:[]},steps);
    else if(names.includes('cader_submit_reference_label_inventory')){assert.doesNotMatch(JSON.stringify(request.messages),/SOURCE_LABEL_CANDIDATE_SENTINEL/);yield* tool('cader_submit_reference_label_inventory',{coordinate_system:'normalized-crop-top-left-y-down',visible_text:[label]},steps);}
    else{ocr++;assert.ok(!JSON.stringify(request.tools?.find(t=>t.name==='cader_submit_reference_labels')).includes('"bounds":'));assert.ok(!JSON.stringify(request.messages).includes('单项可按原图归一化坐标修正bounds'));yield* tool('cader_submit_reference_labels',{coordinate_system:'normalized-crop-top-left-y-down',labels:[{index:0,text:'A',certainty:ocr===1?'uncertain':'clear'}]},steps);}
  });
  try{runtime.enableTaskBudget();const report=await runtime.inspectReference('benchmark/fixtures/vision-calibration.png','Synthetic scoped OCR',undefined,{id:'bottom-right',bounds:[[0.5,0.5],[1,1]]});assert.equal(report.valid,true);assert.equal(ocr,2);assert.deepEqual(report.structured!.visible_text[0]!.bounds,[[0.55,0.55],[0.6,0.6]]);assert.equal(report.structured!.visible_text[0]!.certainty,'clear');
    const views=events.filter(e=>e.type==='image.attached');assert.ok(views.length>3);for(const e of views){const c=e.crop as {left:number;top:number};assert.ok(c.left>=(e.source_width as number)*0.5&&c.top>=(e.source_height as number)*0.5);}
    assert.ok(!events.some(e=>e.type==='tool.result'&&JSON.stringify(e).includes('SOURCE_LABEL_BOUNDS_OUTSIDE_CROP')));
    checkingMain=true;assert.equal((await runtime.run('MainAgent','Offline context retention',{onlyTools:[],maxModelSteps:1})).status,'succeeded');
  }finally{await runtime.dispose();}
});

for(const bad of ['scope','entity','empty-defect','unverified-style','unrelated-pending','missing-target-check'])test(`bound native local review rejects ${bad} mismatch and reuses all registered detail pixels`,async()=>{
  const config=await loadConfig(process.cwd());process.env.CADER_SCOPE_REVIEW='offline-fixture';config.profiles=config.profiles.map(p=>({...p,api_key_env:'CADER_SCOPE_REVIEW'}));
  const parent=resolve('.cader/tests');await mkdir(parent,{recursive:true});const dir=await mkdtemp(join(parent,'bound-review-'));const primary=join(dir,'primary.png'),detail=join(dir,'detail.png');await copyFile('benchmark/fixtures/vision-calibration.png',primary);await copyFile(primary,detail);const sha=createHash('sha256').update(await readFile(primary)).digest('hex');
  let captures=0,steps=0;const events:PublicEvent[]=[];
  const runtime=await createLiveRuntime({...config,root:process.cwd(),runDirectory:dir,taskState:()=>({last_visual:'STALE_FOREIGN_SCOPE_SENTINEL'}),executionState:()=>({operations:[{arguments:'STALE_NATIVE_ARGUMENTS_SENTINEL'}]}),onEvent:e=>events.push(e),captureCadView:async(_signal,request)=>{captures++;assert.equal(request?.min_long_edge,2048);return {path:captures===1?primary:detail,evidence:{source:'synthetic capture fixture',sha256:sha,document:'fixture.dwg'}};}});
  const question=JSON.stringify({review_scope:{id:'scope-1',mode:'affected-batch',geometry_only:true,entity_ids:[7]},entity_snapshot:[{object_id:7,type:'AcDbText',text_string:'A'}],requirements:[{id:'appearance'}]});
  const view={world_window:[0,0,10,10] as [number,number,number,number],min_long_edge:2048,details:[{request:{world_window:[1,1,2,2] as [number,number,number,number],min_long_edge:2048},entity_ids:[7]}]};
  runtime.ctx.on('llm/stream',async function*(request):AsyncGenerator<StreamChunk>{steps++;assert.match(JSON.stringify(request.messages),/review_scope指定/);assert.doesNotMatch(JSON.stringify(request.messages),/STALE_FOREIGN_SCOPE_SENTINEL|STALE_NATIVE_ARGUMENTS_SENTINEL/);const invalid=steps===1;
    const defect=invalid&&['empty-defect','unverified-style'].includes(bad);
    yield* tool('cader_submit_visual_report',{scope_id:invalid&&bad==='scope'?'foreign-scope':'scope-1',checked_entity_ids:invalid&&bad==='entity'?[8]:[7],verdict:defect?'fail':invalid&&bad==='unrelated-pending'?'uncertain':'pass',geometry_checks:invalid&&bad==='missing-target-check'?[]:[{entity_id:7,check:'primitive_visibility',status:'pass',evidence:'Synthetic target is visible'},{entity_id:7,check:'text_readability',status:'pass',evidence:'Synthetic A is legible'}],defects:defect?[{type:bad==='unverified-style'?'stroke_width_mismatch':'Missing unrelated feature',severity:'major',location:'fixture',evidence:'fixture',suggestion:'fixture',entity_ids:bad==='empty-defect'?[]:[7]}]:[],checklist:[{requirement_id:'appearance',status:defect?'fail':invalid&&bad==='unrelated-pending'?'uncertain':'pass',evidence:'Synthetic local pixels'}],uncertainties:invalid&&bad==='unrelated-pending'?['Full topology and unobserved style remain pending']:[]},steps);
  });
  try{const report=await runtime.reviewCadView(question,undefined,undefined,undefined,view);assert.equal(report.review_valid,true,JSON.stringify(events.filter(e=>e.type==='tool.result'&&e.isError)));assert.equal(report.structured!.verdict,'pass');assert.equal(captures,2);assert.ok(events.some(e=>e.type==='tool.result'&&e.isError===true));
    const repeated=await runtime.reassessCadView(question,report.image_ref,undefined,undefined,undefined,view);assert.equal(repeated.review_valid,true);assert.equal(captures,2);assert.equal(await runtime.isCadReviewCurrent(report),true);await writeFile(detail,'changed fixture bytes');assert.equal(await runtime.isCadReviewCurrent(report),false);
  }finally{await runtime.dispose();await rm(dir,{recursive:true});}
});


test('per-target visual uncertainty remains pending and is never normalized into a pass',async()=>{
  const config=await loadConfig(process.cwd());process.env.CADER_SCOPE_GENUINE='offline-fixture';config.profiles=config.profiles.map(p=>({...p,api_key_env:'CADER_SCOPE_GENUINE'}));
  const image=resolve('benchmark/fixtures/vision-calibration.png'),sha=createHash('sha256').update(await readFile(image)).digest('hex');let steps=0;
  const runtime=await createLiveRuntime({...config,root:process.cwd(),runDirectory:resolve('.cader/tests/genuine-target-uncertainty'),captureCadView:async()=>({path:image,evidence:{source:'synthetic capture fixture',sha256:sha,document:'fixture.dwg'}})});
  runtime.ctx.on('llm/stream',async function*():AsyncGenerator<StreamChunk>{yield* tool('cader_submit_visual_report',{scope_id:'one',checked_entity_ids:[7],geometry_checks:[{entity_id:7,check:'primitive_visibility',status:'uncertain',evidence:'Target overlaps another stroke in synthetic pixels'}],verdict:'uncertain',defects:[],checklist:[{requirement_id:'appearance',status:'uncertain',evidence:'The target is not independently resolvable'}],uncertainties:['Target visibility is unresolved']},++steps);});
  try{const result=await runtime.reviewCadView(JSON.stringify({review_scope:{id:'one',mode:'affected-batch',geometry_only:true,entity_ids:[7]},entity_snapshot:[{object_id:7,type:'AcDbLine'}],requirements:[{id:'appearance'}]}),undefined,undefined,undefined,{world_window:[0,0,1,1],min_long_edge:2048});assert.equal(result.review_valid,true);assert.equal(result.structured!.verdict,'uncertain');assert.equal(steps,1);assert.equal((result.scope_report?.geometry_checks as any[])[0].status,'uncertain');}finally{await runtime.dispose();}
});
