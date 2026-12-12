import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFile,mkdtemp,writeFile} from 'node:fs/promises';
import {resolve} from 'node:path';
import {readReferenceImage} from '@cader/config';
import {sourcePathPreview,sourceLabelPathPreview,sourcePathOverlay,reviewIndexedSource} from '@cader/dsh-adapter';
import type {SourceItem,ReferenceIndex} from '@cader/dsh-adapter';

const item:SourceItem={id:'stroke',kind:'path',status:'proposal',bounds:[10,10,40,20],points:[[10,10],[40,10],[40,20]],closed:false,stroke_width:1,pixel_length:40};

test('source overlay binds actual source pixels, exact crop and numeric target without claiming CAD',async()=>{
 const file='benchmark/fixtures/vision-calibration.png',source=await readReferenceImage(process.cwd(),file),sha=createHash('sha256').update(source.data).digest('hex'),directory=await mkdtemp(resolve('.cader/tests/source-overlay-')),crop={left:9,top:9,width:33,height:13};
 const a=await sourcePathOverlay(directory,sha,source.data,item,crop),b=await sourcePathOverlay(directory,sha,source.data,item,crop);
 assert.equal(a.path,b.path);assert.equal(a.evidence.contract,'numeric-source-path-overlay/1');assert.deepEqual(a.evidence.crop,crop);assert.equal(a.evidence.target_sha256,createHash('sha256').update(JSON.stringify(item)).digest('hex'));assert.match(a.evidence.authority,/not unmodified source, not CAD, not approval/);
 assert.equal(a.evidence.sha256,createHash('sha256').update(await readFile(a.path)).digest('hex'));assert.equal(a.evidence.specification_sha256,createHash('sha256').update(await readFile(a.evidence.specification_path)).digest('hex'));
 const rendered=await readReferenceImage(process.cwd(),a.path);assert.equal(rendered.width,33);assert.equal(rendered.height,13);assert.equal(createHash('sha256').update((await readReferenceImage(process.cwd(),file)).data).digest('hex'),sha);
 await assert.rejects(sourcePathOverlay(directory,'b'.repeat(64),source.data,item,crop),/SOURCE_PATH_OVERLAY_SOURCE_CHANGED/);
});

for(const mode of ['clear','first-reject','second-reject','uncertain','duplicate-id','tamper','no-overlay']as const)test('legacy source disagreement requires two bound independent overlay reads: '+mode,async()=>{
 const file='benchmark/fixtures/vision-calibration.png',source=await readReferenceImage(process.cwd(),file),sha=createHash('sha256').update(source.data).digest('hex'),index={source:{sha256:sha,width:source.width,height:source.height}}as ReferenceIndex,directory=await mkdtemp(resolve('.cader/tests/source-overlay-read-'));let calls=0,reservations=0;
 const run=async(_p:string,instruction:string,r:any)=>{
  calls++;assert.equal(r.image,file);assert.match(instruction,/未修改BASE/);assert.doesNotMatch(instruction,/OLD_READER_VERDICT/);const overlay=r.sourceDetails.find((d:any)=>d.label.startsWith('SOURCE COPY + NUMERIC OVERLAY'));assert.ok(overlay);assert.equal(overlay.view.display_scale,r.imageView.display_scale);
  const status=mode==='first-reject'&&calls===1||mode==='second-reject'&&calls===2?'reject':mode==='uncertain'?'uncertain':'clear';
  await r.extraTools[0].execute({items:[{id:item.id,status,text:null,rotation:null,evidence:'Independent fixture observation',semantic_pending:true}]},{concludeTurn(){}});
  if(mode==='tamper')await writeFile(overlay.path,'tampered during reader');
  return{id:mode==='duplicate-id'?'same-reader':'overlay-reader-'+calls,status:'succeeded'}as any;
 };
 const action=()=>reviewIndexedSource(run,'fixture',process.cwd(),file,index,[item],'fixture',undefined,()=>{reservations++;},{...mode==='no-overlay'?{}:{pathPreviewDirectory:directory},forcePathConfirmation:true});
 if(['duplicate-id','tamper','no-overlay'].includes(mode)){await assert.rejects(action(),mode==='duplicate-id'?/INDEPENDENT_CONFIRMATION/:mode==='tamper'?/PREVIEW_CHANGED/:/RECONCILIATION_SCOPE/);assert.equal(calls,mode==='duplicate-id'?2:mode==='tamper'?1:0);return;}
 const result=await action();assert.equal(calls,2);assert.equal(reservations,2);assert.equal(result.observation_contract,'numeric-source-path-review/4');assert.equal(result.complete_source_accepted,false);assert.equal(result.items[0]!.status,mode==='clear'?'clear':mode==='uncertain'?'uncertain':'reject');
 for(const attempt of result.attempts){assert.equal(attempt.numeric_source_overlay!.source_sha256,sha);assert.equal(attempt.numeric_source_overlay!.target_sha256,createHash('sha256').update(JSON.stringify(item)).digest('hex'));}
});

test('bounded label group preview retains exact path geometry, crop and source binding without a proposed literal',async()=>{
 const crop={left:9,top:9,width:33,height:13},directory=resolve('.cader/tests/numeric-label-preview'),other={...item,id:'second'};
 const a=await sourceLabelPathPreview(directory,'a'.repeat(64),[item,other],crop),b=await sourceLabelPathPreview(directory,'a'.repeat(64),[item,other],crop);
 assert.equal(a.path,b.path);assert.deepEqual(a.evidence.path_ids,['stroke','second']);assert.equal(a.evidence.sha256,createHash('sha256').update(await readFile(a.path)).digest('hex'));assert.match(a.evidence.authority,/not original pixels, not CAD/);
 const raw=await readFile(a.evidence.specification_path),spec=JSON.parse(raw.toString());assert.equal(createHash('sha256').update(raw).digest('hex'),a.evidence.specification_sha256);assert.deepEqual(spec.paths,[item,other]);assert.deepEqual(spec.crop,crop);assert.equal(spec.text,undefined);
 const image=await readReferenceImage(process.cwd(),a.path);assert.equal(image.width,crop.width);assert.equal(image.height,crop.height);
 const changed=await sourceLabelPathPreview(directory,'a'.repeat(64),[{...item,stroke_width:2},other],crop);assert.notEqual(changed.evidence.sha256,a.evidence.sha256);assert.notEqual(changed.evidence.paths_sha256,a.evidence.paths_sha256);
});

for(const fault of ['duplicate','outside','nonfinite','oversized','width']as const)test('label preview refuses unbound or unbounded geometry: '+fault,async()=>{
 const paths:any[]=[structuredClone(item)],crop={left:9,top:9,width:33,height:13};
 if(fault==='duplicate')paths.push(paths[0]);if(fault==='outside')paths[0].points[0]=[1,1];if(fault==='nonfinite')paths[0].points[0]=[NaN,10];if(fault==='oversized')paths[0].points=Array.from({length:4097},()=>[10,10]);if(fault==='width')paths[0].stroke_width=NaN;
 await assert.rejects(sourceLabelPathPreview(resolve('.cader/tests/numeric-label-invalid'),'a'.repeat(64),paths,crop),/SOURCE_LABEL_PREVIEW_SCOPE_INVALID/);
});
test('numeric path preview is content-bound, finite and explicitly not source/CAD authority',async()=>{
 const directory=resolve('.cader/tests/numeric-path-preview'),crop={left:9,top:9,width:33,height:13};
 const a=await sourcePathPreview(directory,'a'.repeat(64),item,crop),b=await sourcePathPreview(directory,'a'.repeat(64),item,crop);
 assert.equal(a.path,b.path);assert.equal(a.evidence.sha256,createHash('sha256').update(await readFile(a.path)).digest('hex'));
 assert.match(a.evidence.authority,/not original pixels, not CAD, not acceptance/);
 assert.deepEqual(a.evidence.crop,crop);assert.deepEqual(a.evidence.item,item);
 for(const bad of [{...crop,width:1025},{...crop,left:11},{...crop,width:NaN}])await assert.rejects(sourcePathPreview(directory,'a'.repeat(64),item,bad),/SOURCE_PATH_PREVIEW_SCOPE_INVALID/);
 await assert.rejects(sourcePathPreview(directory,'bad',item,crop),/SOURCE_PATH_PREVIEW_SCOPE_INVALID/);
});
test('numeric context retains crossing paths, binds the Native epoch and stores full geometry separately',async()=>{
 const directory=resolve('.cader/tests/numeric-path-context'),crop={left:9,top:9,width:33,height:13};
 const other:SourceItem={...item,id:'neighbor',points:[[0,12],[60,12]],bounds:[0,12,60,12]},context={items:[other],snapshot_sha256:'c'.repeat(64)};
 const a=await sourcePathPreview(directory,'a'.repeat(64),item,crop,context),b=await sourcePathPreview(directory,'a'.repeat(64),item,crop,{...context,snapshot_sha256:'d'.repeat(64)});
 assert.notEqual(a.path,b.path);assert.equal(a.evidence.sha256,b.evidence.sha256,'Changing epoch changes binding, never the numeric pixels');
 assert.equal(a.evidence.context!.paths.length,1);assert.equal(a.evidence.context!.snapshot_sha256,context.snapshot_sha256);
 const raw=await readFile(a.evidence.specification_path),spec=JSON.parse(raw.toString());assert.equal(createHash('sha256').update(raw).digest('hex'),a.evidence.specification_sha256);assert.deepEqual(spec.context.items[0].points,other.points);assert.deepEqual(spec.crop,crop);
 for(const bad of [{...context,snapshot_sha256:'bad'},{...context,items:[other,other]},{...context,items:[item]},{...context,items:[{...other,points:[[NaN,12],[60,12]] as [number,number][]}]}])await assert.rejects(sourcePathPreview(directory,'a'.repeat(64),item,crop,bad),/SOURCE_PATH_PREVIEW_CONTEXT_INVALID/);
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
test('uncertain path closeups retain geometry rather than becoming literal-only label requests',async()=>{
 const file='benchmark/fixtures/vision-calibration.png',image=await readReferenceImage(process.cwd(),file),sha=createHash('sha256').update(image.data).digest('hex');
 const index={source:{sha256:sha,width:image.width,height:image.height}}as ReferenceIndex;let calls=0;
 const run=async(_p:string,instruction:string,request:any)=>{
  calls++;assert.doesNotMatch(instruction,/The entire supplied TARGET image is this single frozen source label/);
  assert.equal((instruction.match(/"points":/g)??[]).length,1,'Numeric coordinates appear once, not duplicated in preview metadata');
  if(calls>1){assert.deepEqual(request.imageView.crop,{left:9,top:9,width:33,height:13});assert.match(instruction,/"kind":"path".*"bounds".*"points"/);assert.doesNotMatch(instruction,/这是对有冲突字面值的第二次独立读取/);}
  await request.extraTools[0].execute({items:[{id:item.id,status:calls===1?'uncertain':'clear',text:null,rotation:null,evidence:'Deterministic geometric observation',semantic_pending:true}]},{concludeTurn(){}});
  return{id:'path-closeup-'+calls,status:'succeeded'}as any;
 };
 const result=await reviewIndexedSource(run,'fixture',process.cwd(),file,index,[item],'fixture',undefined,()=>{},{pathPreviewDirectory:resolve('.cader/tests/source-reading-path-closeup')});
 assert.equal(calls,3);assert.equal(result.attempts[0]!.items[0]!.status,'uncertain');assert.equal(result.items[0]!.status,'clear');assert.equal(result.complete_source_accepted,false);
});
test('source reader receives labeled numeric context without turning a refusal into acceptance',async()=>{
 const file='benchmark/fixtures/vision-calibration.png',image=await readReferenceImage(process.cwd(),file),sha=createHash('sha256').update(image.data).digest('hex');
 const index={source:{sha256:sha,width:image.width,height:image.height}}as ReferenceIndex,context={items:[{...item,id:'other'}],snapshot_sha256:'c'.repeat(64)};
 const run=async(_p:string,instruction:string,request:any)=>{
  assert.match(instruction,/灰色.*红色/);assert.match(instruction,/其它缺陷仍由完整窗口另验/);assert.match(request.sourceDetails[0].label,/red is the proposed path and gray/);
  await request.extraTools[0].execute({items:[{id:item.id,status:'reject',text:null,rotation:null,evidence:'Deterministic actual-source mismatch',semantic_pending:true}]},{concludeTurn(){}});return{id:'context-reader',status:'succeeded'}as any;
 };
 const result=await reviewIndexedSource(run,'fixture',process.cwd(),file,index,[item],'fixture',undefined,()=>{},{pathPreviewDirectory:resolve('.cader/tests/source-context-reader'),pathPreviewContext:context});
 assert.equal(result.items[0]!.status,'reject');assert.equal(result.complete_source_accepted,false);assert.equal(result.attempts[0]!.numeric_path_preview!.context!.snapshot_sha256,context.snapshot_sha256);
});
