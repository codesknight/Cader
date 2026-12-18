import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtemp,copyFile,writeFile,readFile} from 'node:fs/promises';
import {resolve,join} from 'node:path';
import {createHash} from 'node:crypto';
import {readReferenceImage} from '@cader/config';
import {scopedGeometryClassifications,assertSourceFrameTargetReport,parseSourceGeometrySupport} from '@cader/dsh-adapter';
import {sourceRectangle,sourceFrameTarget,assertSourceFrameCandidate,sourceFrameIntentChecks,sourceFrameRepairState,sourceFrameClearance,activeSourceFrameTarget,sourceFrameVisualRequirements,scopedSourceUserFacts,sourceDigest,assertSourceGeometryConfirmation,pendingConfirmedSourceGeometryOwner,recordSourceGeometryConfirmation,recordSourceLabelConfirmation,loadSourceGeometryConfirmations,sourceGeometryCandidate,sourceGeometrySupportInput,assertSourceGeometryEvidence,reconcileSourceBatch,finalizeSourceGeometryRevision} from '@cader/profile';
import {geometryFixture} from './source-geometry-fixture.js';
import {frameFact} from './source-user-fact-fixture.js';

async function stored(){
 const root=await mkdtemp(resolve('.cader/tests/frame-intent-'));await copyFile('benchmark/fixtures/vision-calibration.png',join(root,'source.png'));const image=await readReferenceImage(root,'source.png'),sha=createHash('sha256').update(image.data).digest('hex');
 const index:any={source:{sha256:sha,width:image.width,height:image.height},tiles:[{owner:[0,0,image.width,image.height],view:[0,0,image.width,image.height]}],items:[{id:'path',kind:'path',bounds:[11,11,18,18],points:[[11,11],[18,18]],closed:false}]};await writeFile(join(root,'index.json'),JSON.stringify(index));
 const saved:any={task_id:'fixture',request_sha256:'b'.repeat(64),phase:'pending_verification',round:3,quality_accepted:false,budget:{reported_tokens:42,model_steps:7},reference_task:{image:{path:join(root,'source.png'),sha256:sha,width:image.width,height:image.height}},progressive:{source_worklist:{source_sha256:sha,index_sha256:sourceDigest(index),index_path:join(root,'index.json'),items:{path:{status:'committed',entity_ids:[1],operation_ids:['ack']}}},regions:[{id:'source_tile_0'}]}};
 const manifest=join(root,'quality.json');await writeFile(manifest,JSON.stringify(saved));const sample=frameFact(sha,[10,10,25,25]);return{root,manifest,saved,input:JSON.parse(sample.raw_input)};
}
test('frame intent is an immutable user receipt, not a glyph classification or budget mutation',async()=>{
 const f=await stored(),raw=await readFile(f.manifest,'utf8');await recordSourceLabelConfirmation(f.root,f.manifest,{bounds:[10,10,25,25],text:'A',rotation:0});
 const fact=await recordSourceGeometryConfirmation(f.root,f.manifest,f.input),loaded=await loadSourceGeometryConfirmations(f.manifest,f.saved);
 assert.equal(await readFile(f.manifest,'utf8'),raw);assert.equal(fact.classification,'frame-outline-intent');assert.equal(fact.restoration?.expected_count,1);assert.equal(fact.quality_accepted,false);assert.deepEqual(loaded.budget,f.saved.budget);
 assert.equal((await recordSourceGeometryConfirmation(f.root,f.manifest,f.input)).receipt_id,fact.receipt_id);
 const facts=scopedSourceUserFacts(loaded.progressive.source_worklist,fact.source_sha256,{left:10,top:10,width:20,height:20});assert.equal(facts?.geometry[0]?.restoration?.kind,'complete-frames');assert.match(facts!.authority,/does not classify enclosed glyphs/);
 await assert.rejects(recordSourceGeometryConfirmation(f.root,f.manifest,{...f.input,restoration:{...f.input.restoration,expected_count:2}}),/CONFIRMATION_CONFLICT/);
});
test('restoration fields must bind to raw actual user input and cannot be added to a graphic fact',()=>{
 const f=frameFact('a'.repeat(64),[40,40,95,95]);assert.doesNotThrow(()=>assertSourceGeometryConfirmation(f));
 const changed=structuredClone(f);changed.restoration.expected_count=2;const{receipt_id:_,...body}=changed;changed.receipt_id=sourceDigest(body);assert.throws(()=>assertSourceGeometryConfirmation(changed),/CONFIRMATION_INVALID/);
 assert.throws(()=>scopedGeometryClassifications([{...f,classification:'nonliteral-graphic'}],'a'.repeat(64),[40,40,95,95]),/CONFIRMATION_INVALID/);
});
test('only whole bounded axis-aligned candidates receive a scoped target, never an arbitrary polygon or external wire',()=>{
 const f=geometryFixture(),fact=frameFact(f.index.source.sha256,[45,45,95,95]),rectangle:any={id:'frame',kind:'path',closed:true,points:[[60,60],[80,60],[80,80],[60,80]],stroke_width:1};
 assert.deepEqual(sourceRectangle(rectangle),[60,60,80,80]);assert.equal(sourceFrameTarget(f.index,f.group.bounds,[rectangle]),undefined);
 const target=sourceFrameTarget(f.index,f.group.bounds,[rectangle],[fact]);assert.equal(target?.frames.length,1);assert.equal(target?.frames[0]?.confirmation_id,fact.receipt_id);
 const narrow=frameFact(f.index.source.sha256,[55,55,85,85]);assert.equal(sourceFrameTarget(f.index,f.group.bounds,[rectangle],[narrow])?.frames.length,1,'broader Native context grants no wider target mask');
 assert.equal(sourceFrameTarget(f.index,f.group.bounds,[{...rectangle,points:[[50,50],[80,50],[80,80],[50,80]]}],[narrow]),undefined);
 assert.equal(sourceFrameTarget(f.index,[100,100,130,130],[rectangle],[fact]),undefined);
 assert.equal(sourceFrameTarget(f.index,f.group.bounds,[{...rectangle,closed:false}],[fact]),undefined);
 assert.equal(sourceFrameTarget(f.index,f.group.bounds,[{...rectangle,points:[[60,60],[80,60],[75,80],[60,80]]}],[fact]),undefined);
 assert.equal(sourceFrameTarget(f.index,f.group.bounds,[{...rectangle,stroke_width:20}],[fact]),undefined);
 assert.equal(sourceRectangle({...rectangle,points:[[NaN,60],[80,60],[80,80],[NaN,80]]}),null);
 assert.equal(sourceFrameTarget(f.index,f.group.bounds,[{...rectangle,stroke_width:NaN}],[fact]),undefined);
 assert.throws(()=>sourceFrameTarget(f.index,f.group.bounds,[rectangle,{...rectangle,id:'extra',points:[[62,60],[82,60],[82,80],[62,80]]}],[fact]),/TARGET_COUNT/);
 assert.throws(()=>sourceFrameTarget(f.index,f.group.bounds,[rectangle],[{receipt_id:'f'.repeat(64),source_sha256:f.index.source.sha256,bounds:fact.bounds,classification:'frame-outline-intent',restoration:fact.restoration} as any]),/CONFIRMATION_INVALID/);
});

function framed(){
 const f=geometryFixture(),fact=frameFact(f.index.source.sha256,[45,45,95,95]);f.work.source_geometry_confirmations=[fact];f.proposal.shapes=[{kind:'rectangle',bounds:[60,60,80,80],width:1}];f.candidate=sourceGeometryCandidate(f.index,f.work,f.group,f.proposal);
 const input=sourceGeometrySupportInput(f.index,f.group,f.candidate.inside,[fact]),frame=input.frame_completion!;
 Object.assign(f.support,{input_sha256:sourceDigest(input),proposed_item_ids:f.candidate.inside.map((i:any)=>i.id),source_pixels:80,proposal_pixels:80,path_checks:f.candidate.inside.map((i:any)=>({id:i.id,source_supported:true,rendered_pixels:80,unexplained_pixels:0,width_envelope_pixels:80,width_envelope_unexplained_pixels:0})),frame_completion:{...structuredClone(frame),contract:'source-confirmed-frame-target/1',eligible:true,raw_source_pixels:60,added_pixels:20,quality_accepted:false,witnesses:frame.frames.map(r=>({item_id:r.item_id,corner_max_distance:0,edge_support:[1,1,1,0],measured_width:1,width_supported:true,anchored:true}))}});
 f.support.source_topology.holes=1;f.support.proposal_topology.holes=1;f.roles.user_source_facts=scopedGeometryClassifications([fact],f.index.source.sha256,f.group.bounds);f.evidence.targets_sha256=sourceDigest(f.candidate.inside);return{...f,fact,input};
}
for(const kind of ['unrequested','receipt','frames','witness','width','eligible']as const)test('forged frame report rejected: '+kind,()=>{
 const f=framed(),r=structuredClone(f.support);if(kind==='unrequested'){assert.throws(()=>parseSourceGeometrySupport(r,{...f.input,frame_completion:undefined}),/UNREQUESTED/);return;}
 if(kind==='receipt')r.frame_completion.confirmations[0].receipt_id='f'.repeat(64);if(kind==='frames')r.frame_completion.frames[0].bounds[0]++;if(kind==='witness')r.frame_completion.witnesses[0].corner_max_distance=10;if(kind==='width')r.frame_completion.witnesses[0].measured_width=.1;if(kind==='eligible')r.frame_completion.eligible=false;
 assert.throws(()=>assertSourceFrameTargetReport(r.frame_completion,f.input.frame_completion!,f.index.source),/FRAME_TARGET_REPORT_INVALID/);
});
test('same validated target survives serial ACK/index migration; pending or retired history cannot satisfy final count',async()=>{
 const f=framed();assert.doesNotThrow(()=>assertSourceGeometryEvidence(f.index,f.group,f.candidate.inside,f.evidence,[f.fact]));assert.equal(sourceFrameIntentChecks(f.index,f.work)[0]?.status,'fail');assert.equal(sourceFrameRepairState(f.index,f.work,f.group.bounds)[0]?.status,'pending');assert.equal(sourceFrameClearance(f.index,f.work,f.group.bounds,f.group.bounds,[{requirement_id:'source_frames_intent_'+f.fact.receipt_id.slice(0,16),status:'pass'}]),false,'Visual pass cannot create acknowledged frame targets');
 const patch=f.prepare();assert.equal(patch.operations.length,2);const first=f.ack(0);reconcileSourceBatch(f.work,[first]);assert.equal(activeSourceFrameTarget(f.index,f.work),undefined,'pending evidence is not a saved target');const second=f.ack(1);reconcileSourceBatch(f.work,[first,second]);
 const dir=await mkdtemp(resolve('.cader/tests/frame-ack-'));await finalizeSourceGeometryRevision(f.index,f.work,f.current(),dir);assert.equal(activeSourceFrameTarget(f.index,f.work)?.frames.length,1);assert.equal(sourceFrameIntentChecks(f.index,f.work)[0]?.status,'pass');assert.equal(sourceFrameClearance(f.index,f.work,f.group.bounds,f.group.bounds,[]),false,'Acknowledged target still needs explicit visual condition');assert.equal(sourceFrameClearance(f.index,f.work,f.group.bounds,f.group.bounds,[{requirement_id:'source_frames_intent_'+f.fact.receipt_id.slice(0,16),status:'unknown'}]),false);assert.equal(sourceFrameClearance(f.index,f.work,f.group.bounds,f.group.bounds,[{requirement_id:'source_frames_intent_'+f.fact.receipt_id.slice(0,16),status:'pass'}]),true);assert.equal(sourceFrameClearance(f.index,f.work,[110,110,120,120],[110,110,120,120],[]),true,'Unrelated scope is not blocked');
 const id=f.candidate.inside[0].id;f.index.items=f.index.items.filter((i:any)=>i.id!==id);delete f.work.items[id];assert.equal(sourceFrameIntentChecks(f.index,f.work)[0]?.status,'fail');
});
test('frame-intent visual requirements stay distinct from a user or Native completion assertion',()=>{
 const f=frameFact('a'.repeat(64),[40,40,95,95],4),facts=scopedSourceUserFacts({source_sha256:f.source_sha256,source_geometry_confirmations:[f]},f.source_sha256,{left:50,top:50,width:20,height:20});
 const checks=sourceFrameVisualRequirements(facts);assert.equal(checks.length,1);assert.match(checks[0]!.description,/当前可见交集/);assert.match(checks[0]!.description,/其它导线/);assert.match(checks[0]!.description,/共4框/);
});


test('complete intent preflight rejects an incomplete count before expensive source/Native checks, without modifying targets',()=>{
 const f=geometryFixture(),fact=frameFact(f.index.source.sha256,[55,55,85,85],2),rect:any={id:'one',kind:'path',closed:true,points:[[60,60],[68,60],[68,80],[60,80]],stroke_width:1},targets=[rect],before=structuredClone(targets);
 let diagnostic:any;try{assertSourceFrameCandidate(f.index,[50,50,90,90],targets,[fact]);assert.fail('Must refuse incomplete full-scope target');}catch(error){diagnostic=JSON.parse((error as Error).message);}
 assert.equal(diagnostic.code,'SOURCE_FRAME_INTENT_INCOMPLETE');assert.equal(diagnostic.dispatched,false);assert.equal(diagnostic.proposal_not_modified,true);assert.equal(diagnostic.frame_intent_counts[0].expected_closed_frames,2);assert.equal(diagnostic.frame_intent_counts[0].proposed_closed_frames,1);assert.deepEqual(targets,before);
 const second={...rect,id:'two',points:[[72,60],[80,60],[80,80],[72,80]]};assert.doesNotThrow(()=>assertSourceFrameCandidate(f.index,[50,50,90,90],[rect,second],[fact]));
 assert.throws(()=>assertSourceFrameCandidate(f.index,[50,50,90,90],[{...rect,closed:false},second],[fact]),/SOURCE_FRAME_INTENT_INCOMPLETE/);
 assert.doesNotThrow(()=>assertSourceFrameCandidate(f.index,[58,58,70,82],targets,[fact]),'Partial progress remains legal; final count is separate');
 assert.doesNotThrow(()=>assertSourceFrameCandidate(f.index,[50,50,90,90],targets,[]),'No new restrictions on unconfirmed ordinary tasks');
});


test('legacy raw-pass clearance requeues its confirmed frame goal exactly once without a new fact or budget reset',async()=>{
 const f=await stored();await recordSourceGeometryConfirmation(f.root,f.manifest,f.input);const initial=await loadSourceGeometryConfirmations(f.manifest,f.saved),legacy=structuredClone(initial),region=legacy.progressive.regions[0];
 delete legacy.progressive.source_worklist.source_frame_goal_routing_revision;region.source_path_repair_requested=false;region.status='awaiting_region_review';region.source_path_group_state.attempted=region.source_path_group_state.groups.map((_:any,i:number)=>i);region.source_path_group_state.pass_attempts=7;
 const budget=structuredClone(legacy.budget),ids=[...legacy.progressive.source_worklist.source_geometry_confirmation_applied_ids],before=await readFile(f.manifest,'utf8');
 const next=await loadSourceGeometryConfirmations(f.manifest,legacy),current=next.progressive.regions[0];assert.equal(current.source_path_repair_requested,true);assert.equal(pendingConfirmedSourceGeometryOwner(next.progressive.regions,next.progressive.source_worklist),'source_tile_0');assert.equal(current.source_path_group_history.at(-1).reason,'frame_goal_clearance_routing_migration');assert.equal(current.source_path_group_state.pass_attempts,7);assert.deepEqual(next.budget,budget);assert.deepEqual(next.progressive.source_worklist.source_geometry_confirmation_applied_ids,ids);assert.equal(next.progressive.source_worklist.source_geometry_confirmations.length,1);assert.equal(await readFile(f.manifest,'utf8'),before);
 const count=current.source_path_group_history.length;current.source_path_repair_requested=false;current.source_path_group_state.attempted=current.source_path_group_state.groups.map((_:any,i:number)=>i);const again=await loadSourceGeometryConfirmations(f.manifest,next);assert.equal(again.progressive.regions[0].source_path_repair_requested,false);assert.equal(again.progressive.regions[0].source_path_group_history.length,count);assert.deepEqual(again.budget,budget);
 const pending=structuredClone(legacy);pending.progressive.source_worklist.pending_source_geometry={complete:false};await assert.rejects(loadSourceGeometryConfirmations(f.manifest,pending),/SOURCE_GEOMETRY_CONFIRMATION_PREFIX_PENDING/);
});
test('frame routing migration does not reopen an already applied nonliteral classification',async()=>{
 const f=await stored();await recordSourceGeometryConfirmation(f.root,f.manifest,{kind:'geometry',bounds:f.input.bounds,classification:'nonliteral-graphic'});const first=await loadSourceGeometryConfirmations(f.manifest,f.saved),region=first.progressive.regions[0];region.source_path_repair_requested=false;region.source_path_group_state.attempted=region.source_path_group_state.groups.map((_:any,i:number)=>i);const history=region.source_path_group_history.length;const again=await loadSourceGeometryConfirmations(f.manifest,first);assert.equal(again.progressive.regions[0].source_path_repair_requested,false);assert.equal(again.progressive.regions[0].source_path_group_history.length,history);assert.equal(again.progressive.source_worklist.source_frame_goal_routing_revision,undefined);assert.deepEqual(again.budget,first.budget);
});
