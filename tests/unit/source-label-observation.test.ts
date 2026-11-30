import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {mkdtemp,readFile,writeFile} from 'node:fs/promises';
import {resolve} from 'node:path';
import {readReferenceImage} from '@cader/config';
import {observeSourceLabel} from '@cader/dsh-adapter';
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

for(const status of ['clear','reject','tampered']as const)test('independent label readers receive source-bound group preview without promoting '+status,async()=>{
 const file='benchmark/fixtures/vision-calibration.png',image=await readReferenceImage(process.cwd(),file),sha=createHash('sha256').update(image.data).digest('hex'),index={source:{sha256:sha,width:image.width,height:image.height}}as ReferenceIndex;
 const proposal:any={ids:['a'],bounds:[10,10,40,25],text:'SECRET_PRODUCER_LITERAL',rotation:0},paths:SourceItem[]=[{id:'a',kind:'path',status:'proposal',bounds:[10,10,20,20],points:[[10,10],[20,20]],closed:false,pixel_length:14,stroke_width:1}],directory=await mkdtemp(resolve('.cader/tests/label-preview-reader-'));let calls=0;
 const run=async(_profile:string,instruction:string,r:any)=>{
  calls++;assert.equal(r.image,file);assert.equal(r.independentEvidence,true);assert.doesNotMatch(instruction,/SECRET_PRODUCER_LITERAL/);assert.match(instruction,/不是实际CAD/);assert.equal(r.sourceDetails.length,2);assert.equal(r.sourceDetails[0].path,file);assert.match(r.sourceDetails[1].label,/not source pixels, not CAD, not approval/);
  const preview=await readReferenceImage(process.cwd(),r.sourceDetails[1].path);assert.equal(preview.width,r.imageView.crop.width);assert.equal(preview.height,r.imageView.crop.height);assert.equal(r.sourceDetails[1].view.display_scale,r.imageView.display_scale);
  await r.extraTools[0].execute({status:status==='tampered'?'clear':status,text:'10kΩ',rotation:0,exclusively_label:status!=='reject',evidence:'Deterministic pixel/geometry check'}, {concludeTurn(){}});if(status==='tampered')await writeFile(r.sourceDetails[1].path,'Modified during reading');return{id:'independent-preview-reader-'+calls,status:'succeeded'}as any;
 };
 const action=()=>observeSourceLabel(run,'fixture',process.cwd(),file,index,proposal,paths,undefined,()=>{},{pathPreviewDirectory:directory});if(status==='tampered'){await assert.rejects(action(),/SOURCE_LABEL_PREVIEW_CHANGED/);assert.equal(calls,1);return;}
 const report=await action();assert.equal(calls,2);assert.equal(report.method,'source-label-path-preview/3');assert.equal(report.quality_accepted,false);
 for(const attempt of report.attempts){assert.equal(attempt.reading.status,status);assert.equal(attempt.numeric_preview!.source_sha256,sha);assert.deepEqual(attempt.numeric_preview!.path_ids,['a']);assert.equal(createHash('sha256').update(await readFile(attempt.numeric_preview!.path)).digest('hex'),attempt.numeric_preview!.sha256);}
 assert.notEqual(report.attempts[0]!.numeric_preview!.specification_sha256,report.attempts[1]!.numeric_preview!.specification_sha256);assert.equal(createHash('sha256').update((await readReferenceImage(process.cwd(),file)).data).digest('hex'),sha);
});
