import test from 'node:test';
import assert from 'node:assert/strict';
import {retainedSourceDetails,sourceDetailState,sourceDetailHistory,sourceDetailCheckId,sourceDetailNativeScope,sourceDetailNativeHash,sourceDigest,reviewSourceWindowPairs,sourceWindowPairsAccepted,sourceWindowRepairParts} from '@cader/profile';
import {fixtureWindowEvidence} from './source-window-fixture.js';
import {sourceDetailTargetsByRegion,sourceDetailObservationCrop} from '@cader/profile';

// Synthetic reports/Native/provider only. These are not real drawing verdicts.
function fixture(){
 const index:any={source:{sha256:'a'.repeat(64),width:1600,height:1600},tiles:[{owner:[0,0,1600,1600],view:[0,0,1600,1600]}]},crop={left:100,top:100,width:50,height:40};
 const entities:any[]=[{object_id:1,type:'AcDbLine',start_point:[70,920,0],end_point:[75,925,0],bounding_box:{min:[70,920,0],max:[75,925,0]}}];
 const history=(verdict:'pass'|'fail'|'uncertain'='fail',data=entities,pixels='d',at='2026-01-01T00:00:00Z')=>{
  const snapshot=sourceDigest(data),scope=sourceDetailNativeScope(index,0,crop,data,'owned',snapshot).scope.binding;
  const review:any={review_valid:true,image_ref:'fixture',evidence:{document:'owned',reference:{sha256:index.source.sha256},captured_at:at,review_scope:scope,...fixtureWindowEvidence(scope),sha256:pixels.repeat(64)},structured:{verdict,defects:verdict==='fail'?[{type:'unreadable token',evidence:'Synthetic visible defect'}]:[],uncertainties:verdict==='uncertain'?['Synthetic unresolved detail']:[],checklist:[{requirement_id:'indexed_region_fidelity',status:verdict==='pass'?'pass':'fail'}]}};
  return {contract:'cader-source-repair-inspection/1' as const,crop:{...crop},before_sha256:snapshot,after_sha256:snapshot,review,usable_for_replanning:true,quality_accepted:false as const};
 };
 return {index,crop,entities,history};
}

test('a same-pixel generic resampling or a wider pass cannot erase a known fine failure',()=>{
 const f=fixture(),bad=f.history(),resampled=f.history('pass',f.entities,'d','2026-01-01T00:01:00Z');
 assert.equal(retainedSourceDetails(f.index,0,[bad,resampled],[],f.entities,'owned').length,1);
 const wide=f.history('pass');wide.crop={left:0,top:0,width:1600,height:1600};wide.review.evidence.review_scope=sourceDetailNativeScope(f.index,0,wide.crop,f.entities,'owned',sourceDigest(f.entities)).scope.binding;
 assert.equal(retainedSourceDetails(f.index,0,[bad,wide],[],f.entities,'owned').length,1);
});

for(const declared of [true,false])test('foreign archived closeup is routed to its actual source window: declared='+declared,()=>{
 const f=fixture();f.index.tiles=[{owner:[0,0,800,1600],view:[0,0,800,1600]},{owner:[800,0,1600,1600],view:[800,0,1600,1600]}];
 const h=f.history();if(declared)h.review.evidence.review_scope.region='source_tile_0:pair:0:defect:0';
 const regions=[{id:'source_tile_0'},{id:'source_tile_1',source_path_inspection_history:[h]}],before=sourceDigest(regions),rows=sourceDetailTargetsByRegion(f.index,regions);
 assert.equal(rows[0]!.targets.length,1);assert.equal(rows[1]!.targets.length,0);assert.deepEqual(rows[0]!.targets[0]!.crop,f.crop);assert.equal(sourceDigest(regions),before);
});

test('a declared source owner with an incompatible crop remains an error, never expanded or skipped',()=>{
 const f=fixture(),h=f.history();f.index.tiles=[{owner:[0,0,800,1600],view:[0,0,800,1600]},{owner:[800,0,1600,1600],view:[800,0,1600,1600]}];h.review.evidence.review_scope.region='source_tile_1:pair:0:defect:0';
 assert.throws(()=>sourceDetailTargetsByRegion(f.index,[{id:'source_tile_0',source_path_inspection_history:[h]},{id:'source_tile_1'}]),/SOURCE_RETAINED_DETAIL_INVALID/);
});

test('a legacy generic pass cannot prove explicit resolution even after a local change',()=>{
 const f=fixture(),changed=structuredClone(f.entities);changed[0].end_point[0]+=.25;
 const h=[f.history(),f.history('pass',changed,'e','2026-01-01T00:01:00Z')];
 assert.equal(retainedSourceDetails(f.index,0,h,[],changed,'owned').length,1);
 assert.equal(retainedSourceDetails(f.index,0,h,[],f.entities,'owned').length,1);
 assert.equal(retainedSourceDetails(f.index,0,h,[],changed,'new-document').length,1);
});

test('remembered obligations survive replacement of the current window report',()=>{
 const f=fixture(),state=sourceDetailState(f.index,0,[f.history()],[],f.entities,'owned');
 assert.equal(retainedSourceDetails(f.index,0,[],[],f.entities,'owned',state.targets).length,1);
 const target=state.targets[0]!,observation_crop=sourceDetailObservationCrop(target.crop,f.index.tiles[0].view),native=sourceDetailNativeHash(f.index,0,observation_crop,f.entities,'owned');
 const resolution={key:target.key,claims_sha256:sourceDigest(target.claims),document:'owned',native_detail_sha256:native,review_bundle_sha256:'e'.repeat(64),observation_crop};
 assert.equal(retainedSourceDetails(f.index,0,[],[resolution],f.entities,'owned',state.targets).length,0);
 const unrelated=[...f.entities,{object_id:9,type:'AcDbLine',bounding_box:{min:[10,10,0],max:[20,20,0]}}];
 assert.equal(retainedSourceDetails(f.index,0,[],[resolution],unrelated,'owned',state.targets).length,0);
 const changed=structuredClone(f.entities);changed[0].end_point[0]+=.1;
 assert.equal(retainedSourceDetails(f.index,0,[],[resolution],changed,'owned',state.targets).length,1);
 const style=structuredClone(f.entities);style[0].color=3;
 assert.equal(retainedSourceDetails(f.index,0,[],[resolution],style,'owned',state.targets).length,1,'Style edits with unchanged bounds reopen detail');
 assert.equal(retainedSourceDetails(f.index,0,[],[resolution],f.entities,'new-document',state.targets).length,1);
 const staleClaims=structuredClone(state.targets);staleClaims[0]!.claims.push({...staleClaims[0]!.claims[0]!,report_sha256:'f'.repeat(64)});
 assert.equal(retainedSourceDetails(f.index,0,[],[resolution],f.entities,'owned',staleClaims).length,1,'New actual concern invalidates old focus result');
});

test('a pending interrupted closeup is recorded without fabricating a model report or Native bracket',()=>{
 const f=fixture(),h=f.history(),part:any={scope:h.review.evidence.review_scope,initial_review:h.review,review:h.review,pending_local_scopes:[{defect_index:0,scope:h.review.evidence.review_scope}]};
 const region:any={window_review:{contract:'cader-source-window-pairs/1',parts:[part]}};
 const history=sourceDetailHistory(region);assert.equal(history.length,1);assert.equal(history[0]!.review,h.review);assert.equal(history[0]!.usable_for_replanning,false);assert.equal(history[0]!.after_sha256,undefined);
 assert.equal(sourceDetailHistory({source_path_review_history:[{pending:region.window_review}]}).length,1,'Archived pending bundles retain the same requested detail');
 assert.equal(retainedSourceDetails(f.index,0,history,[],f.entities,'owned').length,1);
});

test('a cancelled actual closeup leaves its requested scope in the persisted pair bundle',async()=>{
 const f=fixture();let persisted:any,calls=0;
 const runtime:any={setVerificationScope(){},reassessCadView(){throw Error('Must not reach reconciliation');},async reviewCadView(question:string){
  if(++calls>1)throw Error('fixture cancelled capture');const q=JSON.parse(question);
  return {review_valid:true,image_ref:'parent-fixture',evidence:{document:'owned',reference:{sha256:f.index.source.sha256},review_scope:q.review_scope,...fixtureWindowEvidence(q.review_scope)},structured:{verdict:'fail',defects:[{type:'Synthetic defect',source_bounds:[[.1,.1],[.2,.2]]}],checklist:[{requirement_id:'indexed_region_fidelity',status:'fail'}],uncertainties:[]}};
 }};
 await assert.rejects(reviewSourceWindowPairs({runtime,index:f.index,tile:0,entities:f.entities,document:'owned',snapshot:sourceDigest(f.entities),sourcePath:'fixture',task:'generic diagram',onReview:(_r,_p,b)=>{persisted=structuredClone(b);}}),/fixture cancelled capture/);
 assert.equal(persisted.parts[0].pending_local_scopes.length,1);assert.equal(persisted.parts[0].local_reviews.length,0);
 const history=sourceDetailHistory({window_review:persisted});assert.equal(history.length,1);assert.equal(history[0]!.after_sha256,undefined);
 assert.equal(retainedSourceDetails(f.index,0,history,[],f.entities,'owned').length,1);
});

async function pairFixture(detail:'pass'|'fail'|'uncertain'|'invalid'|'missing-check'='pass'){
 const f=fixture(),targets=retainedSourceDetails(f.index,0,[f.history()],[],f.entities,'owned'),calls:any[]=[];
 const runtime:any={setVerificationScope(){},async reviewCadView(question:string,_s:unknown,_p:unknown,_d:unknown,view:any){const q=JSON.parse(question),focused=q.requirements.some((r:any)=>r.id.startsWith('retained_detail_'));calls.push({focused,crop:view.sourceView.crop,requirements:q.requirements});const verdict=focused&&['fail','uncertain'].includes(detail)?detail:'pass';return {review_valid:!(focused&&detail==='invalid'),image_ref:'fixture-'+calls.length,evidence:{document:'owned',reference:{sha256:f.index.source.sha256},review_scope:q.review_scope,...fixtureWindowEvidence(q.review_scope)},structured:{verdict,defects:verdict==='fail'?[{type:'Still unresolved',source_bounds:[[.1,.1],[.8,.8]]}]:[],uncertainties:verdict==='uncertain'?['Still uncertain']:[],checklist:q.requirements.filter((r:any)=>!(focused&&detail==='missing-check'&&r.id.startsWith('retained_detail_'))).map((r:any)=>({requirement_id:r.id,status:'pass'}))}};}};
 const hash=sourceDigest(f.entities),bundle=await reviewSourceWindowPairs({runtime,index:f.index,tile:0,entities:f.entities,document:'owned',snapshot:hash,sourcePath:'offline-source',task:'generic diagram',requiredDetails:targets});
 return {...f,targets,calls,bundle,accept:(b=bundle,after=hash)=>sourceWindowPairsAccepted(b,f.index,0,f.entities,'owned',hash,after,targets)};
}

test('overview passes require a real independently scoped closeup and explicit retained-condition check',async()=>{
 const f=await pairFixture();assert.equal(sourceDetailCheckId(f.targets[0]!).length,64);assert.equal(f.calls.length,3);assert.equal(f.calls.filter(c=>c.focused).length,1);assert.deepEqual(f.calls.at(-1)!.crop,sourceDetailObservationCrop(f.crop,f.index.tiles[0].view));assert.equal(f.accept(),true);
 assert(f.bundle.required_details![0]!.bundle!.parts[0]!.review.structured!.checklist.some(c=>c.requirement_id===sourceDetailCheckId(f.targets[0]!)&&c.status==='pass'));
 const omitted=structuredClone(f.bundle);delete omitted.required_details;assert.equal(f.accept(omitted),false,'Old overview-only acceptance misses the known HD requirement');
 const parts=sourceWindowRepairParts(f.bundle);assert.equal(parts.length,3,'Retained detail is actionable repair input while original parts remain intact');
});

for(const kind of ['fail','uncertain','invalid','missing-check']as const)test('current overview pass cannot clear a retained detail: '+kind,async()=>{const f=await pairFixture(kind);assert(f.bundle.parts.every(p=>p.review.structured?.verdict==='pass'));assert.equal(f.accept(),false);});
for(const change of ['source','crop','snapshot','missing','recursive','focus','context']as const)test('retained detail rejects binding change '+change,async()=>{
 const f=await pairFixture(),b=structuredClone(f.bundle),d=b.required_details![0]!;
 if(change==='source')d.target.source_sha256='b'.repeat(64);if(change==='crop')d.target.crop.left++;if(change==='snapshot'){assert.equal(f.accept(b,'changed'),false);return;}if(change==='missing')delete d.bundle;if(change==='recursive')d.bundle!.required_details=[structuredClone(d)];
 if(change==='focus')d.bundle!.focus_target_keys=[];if(change==='context')d.bundle!.parent_scope.view.sourceView.crop.left++;
 assert.equal(f.accept(b),false);
});

test('old clipped detail resolution remains pending until a fresh bound contextual review',()=>{
 const f=fixture(),target=sourceDetailState(f.index,0,[f.history()],[],f.entities,'owned').targets[0]!;
 const old={key:target.key,claims_sha256:sourceDigest(target.claims),document:'owned',native_detail_sha256:sourceDetailNativeHash(f.index,0,target.crop,f.entities,'owned'),review_bundle_sha256:'e'.repeat(64)};
 assert.equal(retainedSourceDetails(f.index,0,[],[old],f.entities,'owned',[target]).length,1);
});
test('a change only in the actual observation context reopens a retained detail',()=>{
 const f=fixture(),target=sourceDetailState(f.index,0,[f.history()],[],f.entities,'owned').targets[0]!,observation_crop=sourceDetailObservationCrop(target.crop,f.index.tiles[0].view);
 const neighbor={object_id:2,type:'AcDbLine',start_point:[110,920,0],end_point:[115,925,0],bounding_box:{min:[110,920,0],max:[115,925,0]}},entities=[...f.entities,neighbor];
 const resolution={key:target.key,claims_sha256:sourceDigest(target.claims),document:'owned',native_detail_sha256:sourceDetailNativeHash(f.index,0,observation_crop,entities,'owned'),review_bundle_sha256:'e'.repeat(64),observation_crop};
 assert.equal(retainedSourceDetails(f.index,0,[],[resolution],entities,'owned',[target]).length,0);
 const changed=structuredClone(entities);changed[1]!.end_point[0]+=.5;
 assert.equal(sourceDetailNativeHash(f.index,0,target.crop,entities,'owned'),sourceDetailNativeHash(f.index,0,target.crop,changed,'owned'));
 assert.equal(retainedSourceDetails(f.index,0,[],[resolution],changed,'owned',[target]).length,1);
});
