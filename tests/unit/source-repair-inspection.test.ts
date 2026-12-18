import test from'node:test';import assert from'node:assert/strict';
import {inspectSourceRepair,sourceRepairPlanningViews,sourceWindowReviewScope,sourceDigest,sourceDetailTargetsByRegion}from'@cader/profile';
import{geometryFixture}from'./source-geometry-fixture.js';import{fixtureWindowEvidence}from'./source-window-fixture.js';
import{labelFact,frameFact}from'./source-user-fact-fixture.js';

function fixture(){const f=geometryFixture(),history:any[]=[],reports:any[]=[];let captures=0,reads=0,mutable=structuredClone(f.entities),pixelCurrent=true;const crop={left:50,top:50,width:40,height:40};
 const make=(scope:any,verdict='fail')=>({image_ref:'actual-fixture-'+captures,review_valid:true,evidence:{document:'owned',reference:{sha256:f.index.source.sha256},review_scope:scope,...fixtureWindowEvidence(scope)},structured:{verdict,defects:[],checklist:[{requirement_id:'indexed_repair_observation',status:verdict}]},scope_report:{scope_id:scope.id,checked_entity_ids:[],geometry_checks:[]}});
 const runtime:any={setVerificationScope(){},async isCadReviewCurrent(){return pixelCurrent;},async reviewCadView(question:string){captures++;const q=JSON.parse(question);assert.equal(q.purpose,'bounded-repair-observation-only');assert.ok(!q.entity_snapshot.length);return {...make(q.review_scope),requirements:question};}};
 const options:any={index:f.index,work:f.work,tile:0,crop,document:'owned',sourcePath:'explicitly-synthetic-fixture',task:'generic local repair',runtime,reports,history,async observe(){reads++;return{entities:structuredClone(mutable)};},async assertSource(){},guard:()=>()=>{},onReview(){}};
 return{...f,history,reports,runtime,options,make,get captures(){return captures;},get reads(){return reads;},setPixel(v:boolean){pixelCurrent=v;},mutate(){mutable[1].constant_width++;}};
}
test('small repair observation includes context without changing candidate or acceptance scope',async()=>{
 const f=fixture(),before=sourceDigest(f.work),tile=structuredClone(f.index.tiles[0]),crop=structuredClone(f.options.crop);
 const result=await inspectSourceRepair(f.options),request=JSON.parse(result.review.requirements),observed=request.review_scope.view.sourceView.crop;
 assert(observed.left<crop.left&&observed.top<crop.top);assert(observed.width>crop.width&&observed.height>crop.height);
 assert.deepEqual(request.observation_target_source_crop,crop);assert.match(request.requirements[0].description,/不扩大修改权限或最终验收/);
 assert.equal(request.review_scope.view.sourceView.display_scale,Math.min(8,Math.ceil(768/Math.max(observed.width,observed.height))));
 assert.deepEqual(f.history[0].crop,observed);assert.deepEqual(f.history[0].target_crop,crop);
 const targets=sourceDetailTargetsByRegion(f.index,[{id:'source_tile_0',source_path_inspection_history:f.history}])[0]!.targets;
 assert.equal(targets.length,1);assert.deepEqual(targets[0]!.crop,crop,'Context must neither discard nor enlarge the original pending target');
 assert.deepEqual(f.options.crop,crop);assert.deepEqual(f.index.tiles[0],tile);assert.equal(sourceDigest(f.work),before);assert.equal(f.history[0].quality_accepted,false);
});
test('context history rejects a target that does not match its original request',async()=>{
 const f=fixture();await inspectSourceRepair(f.options);f.history[0].target_crop.left--;
 assert.throws(()=>sourceDetailTargetsByRegion(f.index,[{id:'source_tile_0',source_path_inspection_history:f.history}]),/SOURCE_RETAINED_DETAIL_TARGET_INVALID/);
});
test('repair context is clamped to the existing parent window',async()=>{
 const f=fixture();f.options.crop={left:0,top:0,width:10,height:10};const r=await inspectSourceRepair(f.options),c=(r.review.evidence as any).review_scope.view.sourceView.crop,parent=f.index.tiles[0].view;
 assert.equal(c.left,parent[0]);assert.equal(c.top,parent[1]);assert(c.left+c.width<=parent[2]&&c.top+c.height<=parent[3]);
});
test('already broad repair observations retain their exact view',async()=>{
 const f=fixture();f.options.crop={left:0,top:0,width:128,height:128};const r=await inspectSourceRepair(f.options);assert.deepEqual((r.review.evidence as any).review_scope.view.sourceView.crop,f.options.crop);
});
test('a narrow legacy crop cannot suppress fresh contextual observation',async()=>{
 const f=fixture(),crop=f.options.crop,local={...f.index,tiles:f.index.tiles.map((t:any)=>({...t,view:[crop.left,crop.top,crop.left+crop.width,crop.top+crop.height]}))};
 f.reports.push(f.make(sourceWindowReviewScope(local,0,f.entities,'owned',sourceDigest(f.entities),false).binding));
 assert.equal((await inspectSourceRepair(f.options)).reused,false);assert.equal(f.captures,1);
});
test('context pixels do not extend the target coverage of a cached observation',async()=>{
 const f=fixture(),local={...f.index,tiles:f.index.tiles.map((t:any)=>({...t,view:[10,10,128,128]}))},old:any=f.make(sourceWindowReviewScope(local,0,f.entities,'owned',sourceDigest(f.entities),false).binding);
 old.requirements=JSON.stringify({observation_target_source_crop:f.options.crop});f.reports.push(old);f.options.crop={left:45,top:45,width:2,height:2};
 assert.equal((await inspectSourceRepair(f.options)).reused,false);assert.equal(f.captures,1);
});
test('a confirmed fact visible only in context invalidates its old observation',async()=>{
 const f=fixture();await inspectSourceRepair(f.options);f.work.source_label_confirmations=[labelFact(f.index.source.sha256,[20,20,30,30])];
 const r=await inspectSourceRepair(f.options);assert.equal(r.reused,false);assert.equal(f.captures,2);assert.equal(JSON.parse(r.review.requirements).source_user_facts.labels[0].text,'R1');
});

test('missing eligible repair evidence captures a real-interface pair once, then reuses it without acceptance',async()=>{const f=fixture(),before=sourceDigest(f.work),first=await inspectSourceRepair(f.options);assert.equal(first.reused,false);assert.equal(first.review.structured!.verdict,'fail');assert.equal(f.captures,1);assert.equal(f.reads,2);assert.equal(f.history[0].usable_for_replanning,true);assert.equal(f.history[0].quality_accepted,false);assert.equal(sourceDigest(f.work),before);const second=await inspectSourceRepair(f.options);assert.equal(second.reused,true);assert.equal(f.captures,1);assert.equal(f.reads,3);assert.equal(f.history.length,1);});

test('new actual user fact forces a scoped reassessment instead of reusing old ambiguous source interpretation',async()=>{
 const f=fixture(),base=f.runtime.reviewCadView;let latest:any;
 f.runtime.reviewCadView=async(question:string)=>{latest=JSON.parse(question);return{...await base(question),requirements:question};};
 const first=await inspectSourceRepair(f.options);assert.equal(first.reused,false);assert.equal(latest.source_user_facts,undefined);
 f.work.source_label_confirmations=[labelFact(f.index.source.sha256,[55,55,65,65])];
 const next=await inspectSourceRepair(f.options);assert.equal(next.reused,false);assert.equal(f.captures,2);assert.equal(latest.source_user_facts.labels[0].text,'R1');assert.equal(latest.source_user_facts.quality_accepted,false);
 const again=await inspectSourceRepair(f.options);assert.equal(again.reused,true);assert.equal(f.captures,2);assert.equal(f.work.active_batch,undefined);
});
for(const fault of ['native','crop','resolution','render-only']as const)test('ineligible '+fault+' cache triggers fresh bounded source/CAD inspection',async()=>{const f=fixture(),local={...f.index,tiles:f.index.tiles.map((t:any,i:number)=>i===0?{...t,view:[50,50,90,90]}:t)},scope=sourceWindowReviewScope(local,0,f.entities,'owned',sourceDigest(f.entities),false).binding,old:any=f.make(scope);if(fault==='native')old.evidence.review_scope.snapshot_hash='old';if(fault==='crop')old.evidence.review_scope.view.sourceView.crop={left:1,top:1,width:4,height:4};if(fault==='resolution'){old.evidence.width=80;old.evidence.height=80;}if(fault==='render-only'){old.evidence.reference=null;old.evidence.review_scope.evidence_mode='cad-render-only';old.evidence.review_scope.source_verification={source_sha256:f.index.source.sha256};}f.reports.push(old);const result=await inspectSourceRepair(f.options);assert.equal(result.reused,false);assert.equal(f.captures,1);assert.equal(f.history[0].usable_for_replanning,true);});
for(const fault of ['native-changed','pixels-changed','invalid','quota']as const)test('fresh inspection '+fault+' cannot become usable or authorize drawing',async()=>{const f=fixture(),base=f.runtime.reviewCadView;f.runtime.reviewCadView=async(q:string)=>{if(fault==='quota')throw Error('QUOTA');const r=await base(q);if(fault==='native-changed')f.mutate();if(fault==='pixels-changed')f.setPixel(false);if(fault==='invalid')r.review_valid=false;return r;};await assert.rejects(inspectSourceRepair(f.options),fault==='quota'?/QUOTA/:/SOURCE_REPAIR_INSPECTION_/);assert.ok(f.history.every((h:any)=>h.usable_for_replanning===false&&h.quality_accepted===false));assert.equal(f.work.pending_source_geometry,undefined);assert.equal(f.work.active_batch,undefined);});
test('inspection cannot expand outside the existing parent source perception',async()=>{const f=fixture();f.options.crop={left:120,top:50,width:40,height:40};await assert.rejects(inspectSourceRepair(f.options),/SOURCE_REPAIR_INSPECTION_SCOPE_INVALID/);assert.equal(f.captures,0);assert.equal(f.reads,0);});

for(const fault of ['none','missing-file','missing-frame','missing-world','missing-dimensions','world','crop','source','invalid']as const)test('repair planning receives the observed paired image frame: '+fault,()=>{
 const f=fixture(),local={...f.index,tiles:f.index.tiles.map((t:any,i:number)=>i===0?{...t,view:[45,45,95,95]}:t)},scope=sourceWindowReviewScope(local,0,f.entities,'owned',sourceDigest(f.entities),false).binding;
 const review:any=f.make(scope);review.evidence.capture_receipt.file_path='explicitly-offline-current-cad.png';review.evidence.plot_frame={world_window:scope.view.world_window,crop:{left:0,top:165,width:2560,height:1110}};
 if(fault==='missing-file')delete review.evidence.capture_receipt.file_path;
 if(fault==='missing-frame')delete review.evidence.plot_frame;
 if(fault==='missing-world')delete review.evidence.plot_frame.world_window;
 if(fault==='missing-dimensions')delete review.evidence.width;
 if(fault==='world')review.evidence.plot_frame.world_window=[0,0,1,1];
 if(fault==='crop')review.evidence.plot_frame.crop.top=1000;
 if(fault==='source')scope.view.sourceView!.crop={left:1,top:1,width:4,height:4};
 if(fault==='invalid')review.review_valid=false;
 if(fault!=='none'){assert.throws(()=>sourceRepairPlanningViews(review,f.options.crop),/SOURCE_REPAIR_PLANNING_IMAGES_UNBOUND/);return;}
 const result=sourceRepairPlanningViews(review,f.options.crop);
 assert.equal(result.comparisonImage,'explicitly-offline-current-cad.png');assert.deepEqual(result.comparisonImageView.crop,{left:0,top:165,width:2560,height:1110});
 assert.deepEqual(result.imageView.crop,{left:45,top:45,width:50,height:50},'A follows the observed wider window, not the smaller historical repair box');assert.notDeepEqual(result.imageView.crop,result.comparisonImageView.crop,'Source and CAD use their own pixel coordinate systems');
 assert.equal(f.captures,0);assert.equal(f.reads,0);
});


test('old inspection with the same frame fact but missing its visual condition is not reused',async()=>{
 const f=fixture();f.work.source_geometry_confirmations=[frameFact(f.index.source.sha256,[55,55,85,85],2)];const original=f.runtime.reviewCadView;
 f.runtime.reviewCadView=async(q:string)=>{const review=await original(q),request=JSON.parse(q);review.structured.checklist=request.requirements.map((r:any)=>({requirement_id:r.id,status:'pass'}));return review;};
 const first=await inspectSourceRepair(f.options),parsed=JSON.parse(first.review.requirements);assert(parsed.requirements.some((r:any)=>r.id.startsWith('source_frames_intent_')));
 const old=structuredClone(first.review);parsed.requirements=parsed.requirements.filter((r:any)=>!r.id.startsWith('source_frames_intent_'));old.requirements=JSON.stringify(parsed);old.structured!.checklist=old.structured!.checklist.filter((r:any)=>!r.requirement_id.startsWith('source_frames_intent_'));
 f.history[0].review=old;const second=await inspectSourceRepair(f.options);assert.equal(second.reused,false);assert.equal(f.captures,2);assert.equal((await inspectSourceRepair(f.options)).reused,true);assert.equal(f.captures,2);assert.equal(f.work.pending_source_geometry,undefined);
});
