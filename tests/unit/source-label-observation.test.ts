import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readReferenceImage} from '@cader/config';
import {observeSourceLabel} from '@cader/dsh-adapter';
import type {SourceItem,ReferenceIndex} from '@cader/dsh-adapter';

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
