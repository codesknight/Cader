import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFile} from 'node:fs/promises';
import {resolve} from 'node:path';
import {readReferenceImage} from '@cader/config';
import {sourcePathPreview,reviewIndexedSource} from '@cader/dsh-adapter';
import type {SourceItem,ReferenceIndex} from '@cader/dsh-adapter';

const item:SourceItem={id:'stroke',kind:'path',status:'proposal',bounds:[10,10,40,20],points:[[10,10],[40,10],[40,20]],closed:false,stroke_width:1,pixel_length:40};
test('numeric path preview is content-bound, finite and explicitly not source/CAD authority',async()=>{
 const directory=resolve('.cader/tests/numeric-path-preview'),crop={left:9,top:9,width:33,height:13};
 const a=await sourcePathPreview(directory,'a'.repeat(64),item,crop),b=await sourcePathPreview(directory,'a'.repeat(64),item,crop);
 assert.equal(a.path,b.path);assert.equal(a.evidence.sha256,createHash('sha256').update(await readFile(a.path)).digest('hex'));
 assert.match(a.evidence.authority,/not original pixels, not CAD, not acceptance/);
 assert.deepEqual(a.evidence.crop,crop);assert.deepEqual(a.evidence.item,item);
 for(const bad of [{...crop,width:1025},{...crop,left:11},{...crop,width:NaN}])await assert.rejects(sourcePathPreview(directory,'a'.repeat(64),item,bad),/SOURCE_PATH_PREVIEW_SCOPE_INVALID/);
 await assert.rejects(sourcePathPreview(directory,'bad',item,crop),/SOURCE_PATH_PREVIEW_SCOPE_INVALID/);
});
for(const status of ['clear','reject']as const)test('independent source reading sees numeric diagnostic without overriding its '+status+' verdict',async()=>{
 // Deterministic reader + actual calibration pixels. No paid model/CAD claim.
 const file='benchmark/fixtures/vision-calibration.png',image=await readReferenceImage(process.cwd(),file),sha=createHash('sha256').update(image.data).digest('hex');
 const index={source:{sha256:sha,width:image.width,height:image.height}}as ReferenceIndex;
 let calls=0;
 const run=async(_p:string,instruction:string,request:any)=>{
  calls++;assert.match(instruction,/非原图、非CAD截图、非已批准结果/);assert.match(instruction,/真正错线仍reject/);
  assert.equal(request.image,file);assert.ok(request.imageView.display_scale>1);
  const detail=request.sourceDetails[0];assert.match(detail.label,/NOT source pixels, NOT CAD, NOT acceptance/);
  const diagnostic=await readReferenceImage(process.cwd(),detail.path);assert.equal(diagnostic.width,request.imageView.crop.width);assert.equal(diagnostic.height,request.imageView.crop.height);
  await request.extraTools[0].execute({items:[{id:item.id,status,text:null,rotation:null,evidence:'Deterministic source verdict',semantic_pending:true}]},{concludeTurn(){}});
  return{id:'fixture',status:'succeeded'}as any;
 };
 const result=await reviewIndexedSource(run,'fixture',process.cwd(),file,index,[item],'fixture',undefined,()=>{},{pathPreviewDirectory:resolve('.cader/tests/source-reading-preview-'+status)});
 assert.equal(calls,1);assert.equal(result.items[0]!.status,status);assert.equal(result.complete_source_accepted,false);
 assert.ok(result.attempts[0]!.numeric_path_preview);assert.equal(createHash('sha256').update((await readReferenceImage(process.cwd(),file)).data).digest('hex'),sha);
});
