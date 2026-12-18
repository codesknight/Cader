import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {mkdtemp,readFile,writeFile,readdir} from 'node:fs/promises';
import {resolve} from 'node:path';
import {readReferenceImage} from '@cader/config';
import {observeSourceLabel,sourceLabelOrientation,sourceLabelRegionBinding} from '@cader/dsh-adapter';
import type {SourceItem,ReferenceIndex} from '@cader/dsh-adapter';

for(const scenario of ['mapped','out-of-range','inverted','unrelated','clear-candidate','blank-literal','excess-candidates']as const)test('source label localization stays a bounded source-only hypothesis: '+scenario,async()=>{
 const file='benchmark/fixtures/vision-calibration.png',image=await readReferenceImage(process.cwd(),file),sha=createHash('sha256').update(image.data).digest('hex'),index={source:{sha256:sha,width:image.width,height:image.height}}as ReferenceIndex;
 const proposal:any={ids:['a'],bounds:[40,40,70,60],text:'SECRET_PRODUCER_LITERAL',rotation:0},paths:SourceItem[]=[{id:'a',kind:'path',status:'proposal',bounds:[42,42,50,50],points:[[42,42],[50,50]],closed:false,pixel_length:12}];let calls=0;
 const run=async(_p:string,instruction:string,r:any)=>{
  calls++;assert.doesNotMatch(instruction,/SECRET_PRODUCER_LITERAL/);assert.match(instruction,/CONTEXT/);const crop=r.sourceDetails[0].view.crop;
  const bounds=[(44-crop.left)/crop.width,(43-crop.top)/crop.height,(56-crop.left)/crop.width,(54-crop.top)/crop.height];
  if(scenario==='out-of-range')bounds[0]=-0.1;if(scenario==='inverted')bounds[2]=bounds[0]!-0.01;if(scenario==='unrelated')bounds.splice(0,4,0,0,0.05,0.05);
  const candidate={bounds,text:scenario==='blank-literal'?'   ':'X7',rotation:90},row={status:scenario==='clear-candidate'?'clear':'reject',text:'mixed source labels',rotation:90,exclusively_label:scenario==='clear-candidate',evidence:'Independent source fixture',candidates:scenario==='excess-candidates'?[candidate,candidate,candidate]:[candidate]};
  await r.extraTools[0].execute(row,{concludeTurn(){}});return{id:'localization-reader-'+calls,status:'succeeded'}as any;
 };
 const action=()=>observeSourceLabel(run,'fixture',process.cwd(),file,index,proposal,paths);
 if(scenario!=='mapped'){await assert.rejects(action());assert.equal(calls,1);return;}
 const report=await action();assert.equal(calls,2);assert.equal(report.quality_accepted,false);
 for(const attempt of report.attempts){assert.equal(attempt.reading.status,'reject');assert.equal(attempt.reading.exclusively_label,false);assert.deepEqual(attempt.localization_hypotheses,[{bounds:[44,43,56,54],text:'X7',rotation:90,coordinate_system:'original-pixels-top-left-y-down',quality_accepted:false}]);}
 assert.notDeepEqual(report.attempts[0]!.reading.candidates![0]!.bounds,report.attempts[1]!.reading.candidates![0]!.bounds,'Each reader uses its own actual context frame');
});

for(const scenario of ['clear','single-path','disagree','diagram','uncertain','provider-failure','source-drift','duplicate-path']as const)test('label reads are independent source-only evidence: '+scenario,async()=>{
 const file='benchmark/fixtures/vision-calibration.png',image=await readReferenceImage(process.cwd(),file),sha=createHash('sha256').update(image.data).digest('hex'),index={source:{sha256:scenario==='source-drift'?'b'.repeat(64):sha,width:image.width,height:image.height}}as ReferenceIndex,proposal:any={ids:['a','b'],bounds:[10,10,40,25],text:'SECRET_PRODUCER_LITERAL',rotation:0};
 if(scenario==='single-path')proposal.ids=['a'];
 const paths:SourceItem[]=Array.from({length:scenario==='single-path'?1:2},(_,j)=>({id:scenario==='duplicate-path'?'a':j?'b':'a',kind:'path',status:'proposal',bounds:[10+j*10,10,15+j*10,20],points:[[10+j*10,10],[15+j*10,20]],closed:false,pixel_length:12,stroke_width:1}));let calls=0,reservations=0;
 const run=async(_profile:string,instruction:string,r:any)=>{
  calls++;assert.doesNotMatch(instruction,/SECRET_PRODUCER_LITERAL/);assert.equal(r.independentEvidence,true);assert.equal(r.image,file);assert.ok(r.imageView.display_scale>=1);assert.ok(!r.onlyTools.some((n:string)=>/mcp|shell|patch/.test(n)));assert.equal(r.cadDetails,undefined);assert.equal(r.sourceDetails.length,1);assert.equal(r.sourceDetails[0].path,file);assert.ok(r.sourceDetails[0].view.crop.width>=r.imageView.crop.width);assert.doesNotMatch(JSON.stringify(r.sourceDetails),/SECRET_PRODUCER_LITERAL/);assert.equal(r.taskState().evidence_scope.includes('no proposed literal'),true);
  if(scenario==='provider-failure')return {id:'reader-'+calls,status:'failed',errorCode:'QUOTA'}as any;
  const row={status:scenario==='uncertain'?'uncertain':scenario==='diagram'?'reject':'clear',text:scenario==='disagree'&&calls===2?'10KΩ':'10kΩ',rotation:0,exclusively_label:scenario!=='diagram',evidence:'Actual source-only fixture observation'};
  await r.extraTools[0].execute(row,{concludeTurn(){}});return {id:'independent-reader-'+calls,status:'succeeded'}as any;
 };
 const action=()=>observeSourceLabel(run,'fixture',process.cwd(),file,index,proposal,paths,undefined,()=>{reservations++;});
 if(['source-drift','duplicate-path','provider-failure'].includes(scenario)){await assert.rejects(action(),scenario==='source-drift'?/REFERENCE_CHANGED/:scenario==='provider-failure'?/QUOTA/:/SOURCE_LABEL_OBSERVATION_SCOPE/);assert.equal(calls,scenario==='provider-failure'?1:0);return;}
 const report=await action();assert.equal(calls,2);assert.equal(reservations,2);assert.equal(report.quality_accepted,false);assert.equal(report.method,'source-label-context/2');assert.ok(report.attempts.every(a=>a.context_view));assert.equal(report.source_sha256,sha);assert.notEqual(report.attempts[0]!.id,report.attempts[1]!.id);assert.notDeepEqual(report.attempts[0]!.view.crop,report.attempts[1]!.view.crop);
 if(scenario==='disagree')assert.notEqual(report.attempts[0]!.reading.text,report.attempts[1]!.reading.text);if(scenario==='diagram')assert.ok(report.attempts.every(a=>a.reading.exclusively_label===false));assert.equal(createHash('sha256').update((await readReferenceImage(process.cwd(),file)).data).digest('hex'),sha);
});

for(const status of ['clear','reject','tampered']as const)test('source-bound numeric audit stays outside independent source-reader images without promoting '+status,async()=>{
 const file='benchmark/fixtures/vision-calibration.png',image=await readReferenceImage(process.cwd(),file),sha=createHash('sha256').update(image.data).digest('hex'),index={source:{sha256:sha,width:image.width,height:image.height}}as ReferenceIndex;
 const proposal:any={ids:['a'],bounds:[10,10,40,25],text:'SECRET_PRODUCER_LITERAL',rotation:0},paths:SourceItem[]=[{id:'a',kind:'path',status:'proposal',bounds:[10,10,20,20],points:[[10,10],[20,20]],closed:false,pixel_length:14,stroke_width:1}],directory=await mkdtemp(resolve('.cader/tests/label-preview-reader-'));let calls=0;
 const run=async(_profile:string,instruction:string,r:any)=>{
  calls++;assert.equal(r.image,file);assert.equal(r.independentEvidence,true);assert.doesNotMatch(instruction,/SECRET_PRODUCER_LITERAL/);assert.match(instruction,/只看实际源像素/);assert.doesNotMatch(instruction,/selected_numeric_paths/);assert.equal(r.sourceDetails.length,2);assert.equal(r.sourceDetails[1].view.display_scale,1);assert.equal(r.sourceDetails[0].path,file);assert.equal(r.maxImageViews,0);
  const previews=await Promise.all((await readdir(directory)).filter(n=>n.endsWith('.png')).map(async n=>({path:resolve(directory,n),image:await readReferenceImage(process.cwd(),resolve(directory,n))})));const currentPreview=previews.find(p=>p.image.width===r.imageView.crop.width&&p.image.height===r.imageView.crop.height)!;const previewPath=currentPreview.path,preview=currentPreview.image;assert.equal(preview.width,r.imageView.crop.width);assert.equal(preview.height,r.imageView.crop.height);assert.ok(r.sourceDetails.every((d:any)=>d.path===file),'Source readers never receive old numeric-path pixels');
  await r.extraTools[0].execute({status:status==='tampered'?'clear':status,text:'10kΩ',orientation_view:'BASE',baseline_direction:'right',pure_text_region:status!=='reject',evidence:'Deterministic pixel/geometry check'}, {concludeTurn(){}});if(status==='tampered')await writeFile(previewPath,'Modified during reading');return{id:'independent-preview-reader-'+calls,status:'succeeded'}as any;
 };
 const action=()=>observeSourceLabel(run,'fixture',process.cwd(),file,index,proposal,paths,undefined,()=>{},{pathPreviewDirectory:directory});if(status==='tampered'){await assert.rejects(action(),/SOURCE_LABEL_PREVIEW_CHANGED/);assert.equal(calls,1);return;}
 const report=await action();assert.equal(calls,2);assert.equal(report.method,'source-label-source-region/5');assert.equal(report.quality_accepted,false);
 for(const attempt of report.attempts){assert.equal(attempt.reading.status,status);assert.equal(attempt.numeric_preview!.source_sha256,sha);assert.equal(attempt.numeric_preview!.supplied_to_reader,false);assert.deepEqual(attempt.numeric_preview!.path_ids,['a']);assert.equal(createHash('sha256').update(await readFile(attempt.numeric_preview!.path)).digest('hex'),attempt.numeric_preview!.sha256);}
 assert.notEqual(report.attempts[0]!.numeric_preview!.specification_sha256,report.attempts[1]!.numeric_preview!.specification_sha256);assert.equal(createHash('sha256').update((await readReferenceImage(process.cwd(),file)).data).digest('hex'),sha);
});

for(const [view,rotation]of [['BASE',0],['READING_90',90],['READING_270',270]]as const)for(const[direction,expected]of [['right',0],['up',90],['left',180],['down',270]]as const)test('source-view character direction maps to CAD angle: '+view+'/'+direction,()=>{
 assert.equal(sourceLabelOrientation(direction,view),(expected+rotation)%360);
});
for(const wrong of ['direction','view']as const)test('invalid source orientation never silently normalizes: '+wrong,()=>assert.throws(()=>sourceLabelOrientation(wrong==='direction'?'diagonal'as any:'right',wrong==='view'?'missing'as any:'BASE'),/SOURCE_LABEL_ORIENTATION_INVALID/));
for(const direction of ['right','left']as const)test('vertical source uses one actual report frame without producer literal or CAD access: '+direction,async()=>{
 const file='benchmark/fixtures/vision-calibration.png',image=await readReferenceImage(process.cwd(),file),sha=createHash('sha256').update(image.data).digest('hex'),index={source:{sha256:sha,width:image.width,height:image.height}}as ReferenceIndex,proposal:any={ids:['a'],bounds:[20,10,35,60],text:'SECRET_PRODUCER_LITERAL',rotation:90},paths:SourceItem[]=[{id:'a',kind:'path',status:'proposal',bounds:[22,12,30,50],points:[[22,12],[30,50]],closed:false,pixel_length:39}];let calls=0;
 const directory=await mkdtemp(resolve('.cader/tests/label-reading-view-'));
 const run=async(_profile:string,instruction:string,r:any)=>{calls++;assert.doesNotMatch(instruction,/SECRET_PRODUCER_LITERAL/);assert.equal(r.sourceDetails.length,2);assert.ok(r.sourceDetails.every((d:any)=>d.path===file));assert.doesNotMatch(instruction,/selected_numeric_paths/);assert.equal(r.maxImageViews,0);assert.equal(r.sourceDetails[1].view.rotation,90);assert.deepEqual(r.extraTools[0].parameters.properties.orientation_view.enum,['READING_90']);assert.equal(r.sourceDetails[0].view.rotation,undefined);assert.equal(r.imageView.rotation,undefined);assert.equal(r.onlyTools.some((n:string)=>/mcp__|shell|patch/.test(n)&&!n.startsWith('cader_submit_source_label')),false);
  await r.extraTools[0].execute({status:'clear',text:'X7',pure_text_region:true,orientation_view:'READING_90',baseline_direction:direction,evidence:'Synthetic source-only region fixture; old shapes may be damaged'}, {concludeTurn(){}});return{id:'upright-reader-'+calls,status:'succeeded'}as any;};
 const e=await observeSourceLabel(run,'fixture',process.cwd(),file,index,proposal,paths,undefined,()=>{},{pathPreviewDirectory:directory});assert.equal(calls,2);assert.equal(e.method,'source-label-source-region/5');assert.deepEqual(e.region_binding,sourceLabelRegionBinding(sha,proposal,paths));assert.equal(e.quality_accepted,false);
 for(const a of e.attempts){assert.equal(a.reading.rotation,direction==='right'?90:270);assert.equal(a.reading.pure_text_region,true);assert.equal(a.reading_views!.length,1);assert.ok(a.reading_views!.every(v=>v.source_sha256===sha&&/^[a-f0-9]{64}$/.test(v.view_sha256)));}
});

for(const view of ['BASE','READING_270']as const)test('vertical source refuses a direction bound to the wrong image before accepting evidence: '+view,async()=>{
 const file='benchmark/fixtures/vision-calibration.png',image=await readReferenceImage(process.cwd(),file),sha=createHash('sha256').update(image.data).digest('hex'),proposal:any={ids:['a'],bounds:[20,10,35,60],text:'SECRET',rotation:90},paths:any[]=[{id:'a',kind:'path',bounds:[22,12,30,50],points:[[22,12],[30,50]],closed:false,pixel_length:39}];let calls=0;
 const run=async(_p:string,_i:string,r:any)=>{calls++;await r.extraTools[0].execute({status:'clear',text:'X7',pure_text_region:true,orientation_view:view,baseline_direction:'right',evidence:'Wrong report frame fixture'},{concludeTurn(){throw Error('Wrong frame must not conclude');}});throw Error('Wrong frame must not return');};
 await assert.rejects(observeSourceLabel(run,'fixture',process.cwd(),file,{source:{sha256:sha}}as ReferenceIndex,proposal,paths,undefined,()=>{},{pathPreviewDirectory:await mkdtemp(resolve('.cader/tests/label-wrong-frame-'))}));assert.equal(calls,1);
});
test('pure-region adapter rejects an old numeric fragment outside the bounded replacement box before paid readers',async()=>{
 const file='benchmark/fixtures/vision-calibration.png',image=await readReferenceImage(process.cwd(),file),sha=createHash('sha256').update(image.data).digest('hex');let calls=0;const p:any={ids:['a'],bounds:[10,10,40,25],text:'X',rotation:0},paths:any[]=[{id:'a',kind:'path',points:[[5,10],[20,20]],bounds:[5,10,20,20]}];
 await assert.rejects(observeSourceLabel(async()=>{calls++;throw Error('Not allowed');},'fixture',process.cwd(),file,{source:{sha256:sha}}as ReferenceIndex,p,paths,undefined,()=>{},{pathPreviewDirectory:resolve('.cader/tests/not-created-region')}),/SOURCE_LABEL_REGION_BINDING_INVALID/);assert.equal(calls,0);
});

for(const scenario of ['clear-hint','reject-outside','uncertain-inverted','clear-outside']as const)test('optional localization cannot invalidate or promote a source observation: '+scenario,async()=>{
 const file='benchmark/fixtures/vision-calibration.png',image=await readReferenceImage(process.cwd(),file),sha=createHash('sha256').update(image.data).digest('hex'),index={source:{sha256:sha,width:image.width,height:image.height}}as ReferenceIndex,proposal:any={ids:['a'],bounds:[40,40,70,60],text:'SECRET_PRODUCER_LITERAL',rotation:0},paths:SourceItem[]=[{id:'a',kind:'path',status:'proposal',bounds:[42,42,50,50],points:[[42,42],[50,50]],closed:false,pixel_length:12}],directory=await mkdtemp(resolve('.cader/tests/label-hint-normalization-'));let calls=0;
 const run=async(_profile:string,instruction:string,r:any)=>{calls++;assert.doesNotMatch(instruction,/SECRET_PRODUCER_LITERAL|selected_numeric_paths/);assert.ok(r.sourceDetails.every((d:any)=>d.path===file));const c=r.sourceDetails[0].view.crop;let bounds=[(44-c.left)/c.width,(43-c.top)/c.height,(56-c.left)/c.width,(54-c.top)/c.height];if(scenario.includes('outside'))bounds=[0,0,0.01,0.01];if(scenario==='uncertain-inverted')bounds=[0.8,0.4,0.2,0.6];
  await r.extraTools[0].execute({status:scenario.startsWith('clear')?'clear':scenario.startsWith('reject')?'reject':'uncertain',text:'X7',pure_text_region:scenario.startsWith('clear'),orientation_view:'BASE',baseline_direction:'right',evidence:'Deterministic fixture retains doubt',candidates:[{bounds,text:'X7',rotation:0}]},{concludeTurn(){}});return{id:'hint-source-'+calls,status:'succeeded'}as any;};
 const action=()=>observeSourceLabel(run,'fixture',process.cwd(),file,index,proposal,paths,undefined,()=>{},{pathPreviewDirectory:directory});
 if(scenario.startsWith('clear')){await assert.rejects(action(),/TOOL_ARGUMENTS_INVALID/);assert.equal(calls,1);return;}
 const e=await action();assert.equal(calls,2);assert.equal(e.quality_accepted,false);
 for(const a of e.attempts){assert.equal(a.reading.status,scenario.startsWith('reject')?'reject':'uncertain');assert.equal(a.reading.candidates?.length,scenario==='clear-hint'?1:0);assert.ok(a.reading.localization_notes!.length>0);assert.equal(a.numeric_preview!.supplied_to_reader,false);}
});

test('small original glyph receives a bounded wider original orientation context',async()=>{
 const {sourceLabelOrientationContext}=await import('@cader/dsh-adapter');
 assert.deepEqual(sourceLabelOrientationContext({width:4967,height:3509},[2230,909,2248,915]),{crop:{left:1855,top:528,width:768,height:768},display_scale:1});
 assert.equal(sourceLabelOrientationContext({width:4967,height:3509},[20,20,90,40]),undefined);
 const edge=sourceLabelOrientationContext({width:100,height:80},[1,1,12,8])!;assert.deepEqual(edge.crop,{left:0,top:0,width:100,height:80});
});

test('Native-label reread supplies actual orientation context without exposing current or proposed text',async()=>{
 const file='benchmark/fixtures/vision-calibration.png',image=await readReferenceImage(process.cwd(),file),sha=createHash('sha256').update(image.data).digest('hex'),index={source:{sha256:sha,width:image.width,height:image.height}}as ReferenceIndex;
 const proposal:any={ids:['machine_label'],bounds:[40,40,58,46],text:'PROPOSED_SECRET',rotation:90},member:any={id:'machine_label',kind:'text',status:'proposal',bounds:[40,40,58,46],text:'CURRENT_NATIVE_SECRET',quad:[[40,40],[58,40],[58,46],[40,46]],score:0,alternatives:[]};let calls=0;
 const directory=await mkdtemp(resolve('.cader/tests/native-source-only-'));
 const result=await observeSourceLabel(async(_profile,instruction,r)=>{calls++;assert.doesNotMatch(instruction+JSON.stringify(r.sourceDetails),/PROPOSED_SECRET|CURRENT_NATIVE_SECRET/);assert.equal(r.sourceDetails.length,2);assert(r.sourceDetails.every((d:any)=>d.path===file));assert.equal(r.sourceDetails[1].view.display_scale,1);assert.equal(r.cadDetails,undefined);assert.equal(r.onlyTools.length,1);await r.extraTools[0].execute({status:'clear',text:'Q',pure_text_region:true,orientation_view:'BASE',baseline_direction:'up',evidence:'Deterministic source reader fixture'}, {concludeTurn(){}});return {id:'native-source-reader-'+calls,status:'succeeded'}as any;},'fixture',process.cwd(),file,index,proposal,[member],undefined,()=>{},{pathPreviewDirectory:directory});
 assert.equal(calls,2);assert.equal(result.context_revision,'original-orientation-context/1');assert(result.attempts.every(a=>a.numeric_preview===undefined&&a.orientation_context_view!==undefined));assert.equal(result.quality_accepted,false);
});


test('source-reader contract separates literal uncertainty from complete text membership without promoting a reading',async()=>{
 const file='benchmark/fixtures/vision-calibration.png',image=await readReferenceImage(process.cwd(),file),sha=createHash('sha256').update(image.data).digest('hex'),index={source:{sha256:sha,width:image.width,height:image.height}}as ReferenceIndex;
 const proposal:any={ids:['known-machine-label'],bounds:[40,40,58,46],text:'SECRET_PROPOSED',rotation:90},member:any={id:proposal.ids[0],kind:'text',status:'proposal',bounds:proposal.bounds,text:'SECRET_CURRENT',quad:[[40,40],[58,40],[58,46],[40,46]],score:0,alternatives:[]};let calls=0;
 const evidence=await observeSourceLabel(async(_p,instruction,r)=>{calls++;const tool=r.extraTools[0],description=tool.parameters.properties.pure_text_region.description;
  assert.doesNotMatch(description,/COMPLETE legible label/i,'Literal readability cannot be a membership prerequisite');assert.match(description,/independent|separate/i);assert.doesNotMatch(instruction,/字面值不清则pure_text_region=false/);assert.doesNotMatch(instruction+JSON.stringify(r.sourceDetails),/SECRET_PROPOSED|SECRET_CURRENT/);assert.equal(r.cadDetails,undefined);
  await tool.execute({status:'uncertain',text:null,pure_text_region:true,orientation_view:'BASE',baseline_direction:null,evidence:'Synthetic isolated complete label; literal and direction unreadable, membership separately observed'}, {concludeTurn(){}});return{id:'uncertain-membership-fixture-'+calls,status:'succeeded'}as any;
 },'fixture',process.cwd(),file,index,proposal,[member],undefined,()=>{},{pathPreviewDirectory:await mkdtemp(resolve('.cader/tests/uncertain-membership-'))});
 assert.equal(calls,2);assert.equal(evidence.report_schema_revision,'clear-without-relocation/3');assert.equal(evidence.quality_accepted,false);assert.deepEqual(evidence.attempts.map(a=>[a.reading.status,a.reading.text,a.reading.rotation,a.reading.pure_text_region]),[['uncertain',null,null,true],['uncertain',null,null,true]]);assert(evidence.attempts.every(a=>!a.reading.candidates?.length&&!a.localization_hypotheses?.length));
});
