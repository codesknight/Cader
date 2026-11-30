import test from 'node:test';import assert from 'node:assert/strict';
import {mkdtemp,writeFile} from 'node:fs/promises';import {resolve,join} from 'node:path';import {pathToFileURL} from 'node:url';import {createHash} from 'node:crypto';
import {createSourceWorklist,sourceDigest,sourceItemOperation,runIndexedRegions,sourcePathRepairContext} from '@cader/profile';
const {reportedGapScopes,discoverReportedSourceGaps,restoreArchivedSourceRepairs}=await import(pathToFileURL(resolve('packages/profile/dist/source-local-gap.js')).href);
async function fixture(){
 const directory=await mkdtemp(resolve('.cader/tests/local-gaps-')),image=join(directory,'explicit-component-image-fixture.bin'),pixels=Buffer.from('Component report-byte fixture, not a CAD screenshot');await writeFile(image,pixels);
 const path:any={id:'old',kind:'path',status:'proposal',bounds:[30,40,40,40],points:[[30,40],[40,40]],closed:false,pixel_length:10,stroke_width:1};
 const index:any={version:1,source:{sha256:'a'.repeat(64),width:100,height:100},engine:{coordinate_system:'original-pixels-top-left-y-down'},coverage:{},tiles:[{owner:[0,0,50,100],view:[0,0,60,100]},{owner:[50,0,100,100],view:[40,0,100,100]}],items:[path],semantics:'not_verified',quality_accepted:false};
 const work=createSourceWorklist(index,'sealed-index');Object.assign(work.items.old!,{status:'committed',entity_ids:[1],operation_ids:['confirmed']});work.gap_discoveries=Array.from({length:3},()=>({parent_index_sha256:'prior',index_sha256:'old',index_path:'retained',report_path:'retained',source_sha256:index.source.sha256,snapshot_sha256:'old',added_ids:[],quality_accepted:false}));
 const a:any=sourceItemOperation(index,path,work.items.old!).arguments,entities=[{object_id:1,type:'AcDb2dPolyline',coordinates:a.points.flat(),coordinate_dimension:3,constant_width:a.width,normal:[0,0,1],elevation:0,closed:false,bulges:[0,0]}];
 const scope:any={id:'old-reviewed-scope',source_sha256:index.source.sha256,view:{sourceView:{crop:{left:0,top:0,width:60,height:100}}}};
 const review:any={review_valid:true,structured:{verdict:'fail',defects:[{source_bounds:[[.45,.35],[.75,.55]]}]},evidence:{reference:{sha256:index.source.sha256},review_scope:scope,width:2048,height:2048,sha256:createHash('sha256').update(pixels).digest('hex'),capture_receipt:{file_path:image,stage:'complete',restoration_verified:true,cleanup_verified:true,mutation_uncertain:false}}};
 const region:any={id:'source_tile_0',status:'blocked',batches:[],repairs:0,source_path_repair_requested:true,window_review:{parts:[{scope,review}]}};
 region.source_path_group_state={round:2,cursor:0,evidence_sha256:sourceDigest(region.window_review),attempted:[],groups:sourcePathRepairContext(index,work,0,region.window_review).group_scopes};
 const p:any={source_worklist:work,document:'owned',regions:[region],plan:{regions:[{id:region.id}]}};let calls=0,reads=0;const operations:any[]=[{operation_id:'old-op',outcome:'committed'}],events:any[]=[];
 const owner:any={runDirectory:directory,facts:()=>({frozen:false,operations,local_connection_id:'new-owner',native_target:{document_id:'new-doc'}})};
 const runtime:any={executionStop(){},async proposeSourceGaps(_p:any,_i:any,input:any){calls++;assert.ok(input.gap_scope.boxes.length);return {path:'fixed-local-helper',report:{method:'independent-source-contrast-gaps/1',source_sha256:index.source.sha256,snapshot_sha256:sourceDigest(entities),document:owner.facts().native_target,input_sha256:'b'.repeat(64),proposals:[{...path,id:'new_gap',bounds:[30,40,40,50],points:[[30,50],[40,40]]}],remaining_proposals:0,quality_accepted:false,semantics:'not_verified'}};}};
 const o:any={index,progressive:p,runtime,owner,sourcePath:'actual-source-fixture',async observe(){reads++;return {entities,document:'owned',scope:'full_document'};},async assertSource(){},async persist(){},emit(e:any){events.push(e);}};
 return {directory,image,index,work,entities,scope,review,region,p,operations,runtime,owner,o,events,calls:()=>calls,reads:()=>reads};
}
test('reported local gaps remain available after3 global discoveries; old evidence is only a source ROI hint',async()=>{
 const f=await fixture(),old=sourceDigest(f.work.items.old),native=sourceDigest(f.entities);assert.equal(await discoverReportedSourceGaps(f.o),true);assert.equal(f.calls(),1);assert.equal(f.reads(),2);assert.equal(sourceDigest(f.work.items.old),old);assert.equal(sourceDigest(f.entities),native);assert.equal(f.work.items['new_gap']!.status,'pending');assert.equal(f.work.local_gap_discoveries!.length,1);assert.equal(f.region.source_path_repair_requested,false);assert.equal(f.region.source_path_group_state,undefined);assert.ok(f.region.source_path_review_history.length);assert.equal(f.events[0].quality_accepted,false);assert.equal(await discoverReportedSourceGaps(f.o),false,'Pending proposals cannot be discovered again or dispatched automatically');
});

test('unfinished source repair survives additive migration and is requeued once after pending additions are committed',async()=>{
 const f=await fixture(),oldGroup=structuredClone(f.region.source_path_group_state),oldState=sourceDigest(f.work.items.old),ops=sourceDigest(f.operations);
 f.region.source_path_repair_item_ids=['old'];await discoverReportedSourceGaps(f.o);
 assert.equal(await restoreArchivedSourceRepairs(f.o),false,'Do not supersede Main drawing the new IDs');
 Object.assign(f.work.items.new_gap!,{status:'committed',entity_ids:[2],operation_ids:['actual-fixture-ack']});
 assert.equal(await restoreArchivedSourceRepairs(f.o),true);assert.equal(f.region.source_path_repair_requested,true);assert.deepEqual(f.region.source_path_group_state,oldGroup);assert.deepEqual(f.region.source_path_repair_item_ids,['old']);assert.ok(f.region.source_path_pending_review);
 assert.equal(f.region.window_review,undefined,'No stale Native/window acceptance restored');assert.equal(f.region.final_sha256,undefined);assert.equal(sourceDigest(f.work.items.old),oldState);assert.equal(sourceDigest(f.operations),ops,'Requeuing creates no Native operation or replay');
 f.region.source_path_repair_requested=false;assert.equal(await restoreArchivedSourceRepairs(f.o),false);assert.equal(f.events.filter((e:any)=>e.type==='task.source_repair_hint_requeued').length,1);
});

for(const mode of ['active-repair','pending-prefix','unknown','frozen','wrong-source','pass','image-changed','image-missing']as const)test('archived source hints retain validation and priority boundaries: '+mode,async()=>{
 const f=await fixture();await discoverReportedSourceGaps(f.o);Object.assign(f.work.items.new_gap!,{status:'committed',entity_ids:[2],operation_ids:['actual-fixture-ack']});
 if(mode==='active-repair'){f.region.source_path_repair_requested=true;f.region.source_path_pending_review={newer:true};}if(mode==='pending-prefix')f.work.items.old!.pending_path_revision={created_entity_id:3}as any;if(mode==='unknown')f.operations.push({outcome:'unknown'});if(mode==='frozen'){const base=f.owner.facts;f.owner.facts=()=>({...base(),frozen:true});}if(mode==='wrong-source')f.review.evidence.reference.sha256='c'.repeat(64);if(mode==='pass')f.review.structured.verdict='pass';if(mode==='image-changed')await writeFile(f.image,'changed');if(mode==='image-missing')f.review.evidence.capture_receipt.file_path=join(f.directory,'missing.bin');
 const source=sourceDigest(f.work.items.old),ops=sourceDigest(f.operations);assert.equal(await restoreArchivedSourceRepairs(f.o),false);assert.equal(sourceDigest(f.work.items.old),source);assert.equal(sourceDigest(f.operations),ops);assert.equal(f.region.source_path_review_history[0].source_hint_requeued,undefined);
 if(mode==='active-repair')assert.deepEqual(f.region.source_path_pending_review,{newer:true});else assert.equal(f.region.source_path_repair_requested,false);
});

test('latest unfinished hint is restored before older history without dropping either record',async()=>{
 const f=await fixture();await discoverReportedSourceGaps(f.o);Object.assign(f.work.items.new_gap!,{status:'committed',entity_ids:[2],operation_ids:['actual-fixture-ack']});
 const older=f.region.source_path_review_history[0],latest=structuredClone(older);latest.groups.round=3;f.region.source_path_review_history.push(latest);
 assert.equal(await restoreArchivedSourceRepairs(f.o),true);assert.equal(f.region.source_path_group_state.round,3);assert.equal(latest.source_hint_requeued,true);assert.equal(older.source_hint_requeued,undefined);assert.equal(f.operations.length,1);
});

test('cross-owner hint validates its original observation view rather than misreading it as the repair owner view',async()=>{
 const f=await fixture();f.scope.region='source_tile_0';await discoverReportedSourceGaps(f.o);Object.assign(f.work.items.new_gap!,{status:'committed',entity_ids:[2],operation_ids:['actual-fixture-ack']});
 const other:any={id:'source_tile_1',status:'pending',batches:[],repairs:0,source_path_review_history:[{reason:'additive_reported_gap_discovery',pending:{parts:[{scope:f.scope,review:f.review}]},quality_accepted:false}]};f.p.regions.push(other);
 assert.equal(await restoreArchivedSourceRepairs(f.o),true);assert.equal(other.source_path_repair_requested,true);assert.equal(other.source_path_pending_review.parts[0].scope.region,'source_tile_0');assert.equal(other.window_review,undefined);assert.equal(f.operations.length,1);
});
for(const mode of ['pass','invalid','no-bounds','wrong-source','unrestored','unknown','image-changed','native-changed','wrong-document','owner-changed','budget-stop','no-progress']as const)test('local discovery preserves failure/authority boundaries: '+mode,async()=>{
 const f=await fixture();
 if(mode==='pass')f.review.structured.verdict='pass';if(mode==='invalid')f.review.review_valid=false;if(mode==='no-bounds')delete f.review.structured.defects[0].source_bounds;if(mode==='wrong-source')f.review.evidence.reference.sha256='c'.repeat(64);if(mode==='unrestored')f.review.evidence.capture_receipt.restoration_verified=false;if(mode==='unknown')f.operations.push({outcome:'unknown'});if(mode==='image-changed')await writeFile(f.image,'changed');if(mode==='native-changed'){let n=0;f.o.observe=async()=>({entities:++n===1?f.entities:[],document:'owned',scope:'full_document'});}if(mode==='wrong-document')f.o.observe=async()=>({entities:f.entities,document:'foreign',scope:'full_document'});if(mode==='owner-changed'){let n=0;const original=f.owner.facts;f.owner.facts=()=>({...original(),local_connection_id:++n===1?'new-owner':'foreign'});}if(mode==='budget-stop')f.runtime.executionStop=()=> 'TASK_TOKEN_BUDGET_EXCEEDED';if(mode==='no-progress'){const original=f.runtime.proposeSourceGaps;f.runtime.proposeSourceGaps=async(...args:any[])=>{const r=await original(...args);r.report.proposals=[];return r;};}
 if(mode==='image-changed')await assert.rejects(discoverReportedSourceGaps(f.o),/IMAGE_CHANGED/);else if(mode==='unknown'||mode==='wrong-document')await assert.rejects(discoverReportedSourceGaps(f.o),/NATIVE_INVALID/);else if(mode==='native-changed'||mode==='owner-changed')await assert.rejects(discoverReportedSourceGaps(f.o),/NATIVE_CHANGED/);else if(mode==='budget-stop')await assert.rejects(discoverReportedSourceGaps(f.o),/TASK_TOKEN_BUDGET_EXCEEDED/);else assert.equal(await discoverReportedSourceGaps(f.o),false);
 assert.equal(f.index.items.length,1);assert.equal(f.operations.filter(o=>o.tool).length,0);
 if(mode==='no-progress'){assert.equal(f.work.local_gap_discoveries!.length,1);assert.equal((await reportedGapScopes(f.index,f.p)).length,0);await discoverReportedSourceGaps(f.o);assert.equal(f.calls(),1,'No result is retained; unchanged report is never resampled until clear');}
});
test('Scheduler hands additive proposals to Main source-batch selection; no fixed CAD sequence or replay',async()=>{
 const f=await fixture();let models=0;const c:any={...f.o,task:'generic complex redraw',async enter(){},async checkpoint(){},onEvidenceError(){},onVisual(){},runtime:{...f.runtime,setVerificationScope(){},async checkSourcePaths(){return {report:{checks:[]}};}},owner:{...f.owner,definitions:()=>[]},async model(_instruction:string,request:any){models++;assert.equal(f.region.source_path_repair_requested,false);assert.equal(f.work.items['new_gap']!.status,'pending');assert.ok(request.sourceBatch);throw Error('FIXTURE_MAIN_SELECTION_REACHED_NO_NATIVE');}};
 await assert.rejects(runIndexedRegions(c),/FIXTURE_MAIN_SELECTION_REACHED_NO_NATIVE/);assert.equal(models,1);assert.equal(f.calls(),1);assert.equal(f.operations.length,1);
});
