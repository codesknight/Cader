import {fixtureWindowEvidence} from './source-window-fixture.js';
import test from 'node:test';
import assert from 'node:assert/strict';
import { parseReferenceIndex, sourceItemView, observedArguments } from '@cader/dsh-adapter';
import type { ReferenceIndex, SourceItem } from '@cader/dsh-adapter';
import { createSourceWorklist, assertSourceWorklist, sourceSelection, sourceItemOperation, reconcileSourceBatch, verifySourceItem, sourceWorklistPage, sourceDigest, cadRequestDigest, sourceBatchReviewAccepted,bindSourceReview,verifySourceGraph,sourceGroupReviewScope,sourceBatchSelection,sourceWindowReviewScope,scopedNativeWindowContainsTargets,runIndexedRegions,sourcePrimitiveCoverage,expandSourceIds,visualEvidenceSummary,qualityTaskContext,canReuseValidatedObservation,sourceRenderScope,reconcileKnownSourceCheckpoint } from '@cader/profile';
const path: SourceItem = { id: 'path_a', kind: 'path', status: 'proposal', bounds: [10, 20, 70, 60], points: [[10, 20], [70, 20], [70, 60]], closed: false, pixel_length: 100, stroke_width: 2 };
const text: SourceItem = { id: 'text_b', kind: 'text', status: 'proposal', bounds: [25, 70, 55, 80], text: '10kΩ', quad: [[25, 70], [55, 70], [55, 80], [25, 80]], score: .9, alternatives: [] };

function pausedSource(){
 const v=index();v.items=[v.items[0]!];const work=createSourceWorklist(v,'fixture'),state=work.items[path.id]!;state.status='committed';state.entity_ids=[123];state.operation_ids=['draw'];
 const expected=sourceItemOperation(v,path,state),rows=[{object_id:123,type:'AcDb2dPolyline',closed:false,coordinates:[100,800,0,700,800,0,700,400,0],coordinate_dimension:3,normal:[0,0,1],elevation:0,constant_width:20,bulges:[0,0,0]}];
 const ops:any[]=[{operation_id:'new',tool:'new_drawing',outcome:'committed'},{operation_id:'draw',tool:'draw_polyline',outcome:'committed',created_entity_ids:[123],request_arguments_sha256:cadRequestDigest(expected.tool,expected.arguments)},{operation_id:'save',tool:'save_drawing',outcome:'committed'}];return {v,work,rows,ops};
}
test('stale provider checkpoint reconciles only a known confirmed suffix without accepting a pending visual result',()=>{
 const f=pausedSource(),before=sourceDigest(f.work),proof=reconcileKnownSourceCheckpoint(f.v,f.work,['new'],f.ops,f.rows);
 assert.equal(proof.native.ok,true);assert.deepEqual(proof.confirmed_operation_ids,['new','draw','save']);assert.equal(proof.quality_accepted,false);assert.equal(sourceDigest(f.work),before);assert.equal(f.work.items.path_a!.status,'committed');
});
for(const change of ['unknown','foreign-prefix','arguments','unbound','destructive','extra-native','changed-native','duplicate-native','changed-index'] as const)test('stale source checkpoint refuses '+change,()=>{
 const f=pausedSource();let prefix=['new'];
 if(change==='unknown')f.ops[1].outcome='unknown';if(change==='foreign-prefix')prefix=['foreign'];if(change==='arguments')f.ops[1].request_arguments_sha256='foreign';if(change==='unbound')f.work.items.path_a!.operation_ids=[];if(change==='destructive')f.ops[2].tool='delete_entity';if(change==='extra-native')f.rows.push({...f.rows[0]!,object_id:456});if(change==='changed-native')f.rows[0]!.constant_width=0;if(change==='duplicate-native')f.rows.push(f.rows[0]!);if(change==='changed-index')f.v.source.sha256='b'.repeat(64);
 assert.throws(()=>reconcileKnownSourceCheckpoint(f.v,f.work,prefix,f.ops,f.rows),/SOURCE_/);assert.equal(f.work.items.path_a!.status,'committed');
});
test('full source window uses exact paired pixel edges; primitive passes cannot release full fidelity',()=>{
 const v=index(),crossing={object_id:7,type:'AcDbPolyline',bounding_box:{min:[0,300,0],max:[900,900,0]}};
 const scoped=sourceWindowReviewScope(v,0,[crossing],'owned','state');
 assert.deepEqual(scoped.view.world_window,[0,0,600,1000]);assert.deepEqual(scoped.view.sourceView.crop,{left:0,top:0,width:60,height:100});
 const evidence={document:'owned',reference:{sha256:v.source.sha256},review_scope:scoped.binding,view_request:scoped.view,view_evidence:{configuration_verified:true,projection:'WCS_XY_TOP',world_window:scoped.view.world_window},image_bounds:{possible_clipping:true}};
 assert.ok(scopedNativeWindowContainsTargets(evidence));assert.ok(!scopedNativeWindowContainsTargets({...evidence,view_evidence:{...evidence.view_evidence,world_window:[0,0,601,1000]}}));
 const report={review_valid:true,evidence,structured:{verdict:'pass',checklist:[{requirement_id:'indexed_region_fidelity',status:'pass'}]}};
 assert.ok(sourceBatchReviewAccepted(report,v.source.sha256,'owned','state','state','indexed_region_fidelity'));
 assert.ok(!sourceBatchReviewAccepted({...report,evidence:{...evidence,review_scope:{...scoped.binding,geometry_only:true}}},v.source.sha256,'owned','state','state','indexed_region_fidelity'));
 assert.ok(!sourceBatchReviewAccepted({...report,structured:{verdict:'pass',checklist:[{requirement_id:'indexed_batch_fidelity',status:'pass'}]}},v.source.sha256,'owned','state','state','indexed_region_fidelity'));
});
test('partial native dispatch includes acknowledged group prefix without replay and exposes pending siblings',()=>{
 const v=index();v.items=[{...path,id:'prefix',group_id:'unit'},{...text,id:'suffix',group_id:'unit'}];const w=createSourceWorklist(v,'fixture');w.items.prefix!.status='committed';w.items.prefix!.entity_ids=[1];
 assert.deepEqual(sourceBatchSelection(v.items,w,['prefix']).pending_ids,['suffix']);
 assert.deepEqual(sourceSelection(v,w,['suffix']).map(i=>i.id),['suffix']);w.items.prefix!.status='verified';w.items.suffix!.status='committed';w.items.suffix!.entity_ids=[2];
 const scope=sourceBatchSelection(v.items,w,['suffix']);assert.deepEqual(scope.items.map(i=>i.id),['suffix']);assert.deepEqual(scope.pending_ids,[]);assert.throws(()=>sourceSelection(v,w,['prefix']),/NOT_REPLAYABLE/);
});
test('source review binds actual entity IDs and attached crop coordinates, never offsets from a different view',()=>{
 const v=index(),work=createSourceWorklist(v,'fixture');work.items[path.id]!.entity_ids=[123];
 const scope:any={view:{sourceView:{crop:{left:0,top:10,width:100,height:80}}},binding:{id:'old',targets:[{entity_id:123,source_trace_ids:[]}],entity_ids:[123]}};
 const bound=bindSourceReview(scope,[path],work);assert.deepEqual(bound.binding.targets[0]!.source_trace_ids,[path.id]);assert.deepEqual((bound.binding.source_bindings[0]!.geometry as any).bounds[0],[.1,.125]);assert.notEqual(bound.binding.id,'old');
 assert.throws(()=>bindSourceReview({...scope,binding:{...scope.binding,targets:[{entity_id:456}]}},[path],work),/ENTITY_BINDING_INVALID/);
 assert.throws(()=>bindSourceReview({...scope,view:{}},[path],work),/CROP_BINDING_REQUIRED/);
});
test('trusted source groups larger than 32 stay whole within 64-leaf round capacity; native closeups include the full annotation unit',()=>{
 const v=index();v.items=Array.from({length:40},(_,i)=>({...path,id:'part_'+i,group_id:'unit',owner_point:[25,50] as [number,number]}));const w=createSourceWorklist(v,'fixture');assert.equal(sourceWorklistPage(v,w,0).recommended_ids.length,40);assert.equal(sourceSelection(v,w,v.items.map(i=>i.id)).length,40);assert.throws(()=>sourceSelection(v,w,Array.from({length:65},(_,i)=>'p'+i)),/BATCH_IDS/);
 const items=v.items.slice(0,2);w.items[items[0]!.id]!.entity_ids=[1];w.items[items[1]!.id]!.entity_ids=[2];
 const entities=[{object_id:1,type:'AcDb2dPolyline',bounding_box:{min:[100,400,0],max:[700,800,0]}},{object_id:2,type:'AcDbText',text_string:'fixture',bounding_box:{min:[250,200,0],max:[550,300,0]}}];
 const scoped=sourceGroupReviewScope({region:'fixture',mode:'affected-batch',document:'owned',snapshot_hash:'state',source_sha256:v.source.sha256,entities,bounds:[[0,0],[1000,1000]],image:v.source,source_bounds:[[0,0],[1,1]],toSource:p=>[p[0]!/1000,1-p[1]!/1000]},items,w);
 assert.deepEqual(scoped.view.details![0]!.entity_ids,[1,2]);assert.ok(scoped.view.details![0]!.sourceView);assert.ok(scoped.view.details![0]!.request.world_window![1]<200);
});
function index(): ReferenceIndex { return { version: 1, source: { sha256: 'a'.repeat(64), width: 100, height: 100 }, engine: { coordinate_system: 'original-pixels-top-left-y-down' }, tiles: [{ owner: [0, 0, 50, 100], view: [0, 0, 60, 100] }, { owner: [50, 0, 100, 100], view: [40, 0, 100, 100] }], items: [structuredClone(path), structuredClone(text)], coverage: { status: 'not_verified' }, semantics: 'not_verified', quality_accepted: false }; }

test('sheet leads are bounded observations and cannot expand worklist authority',()=>{
 const v=index(),work=createSourceWorklist(v,'fixture');
 const ids=sourceWorklistPage(v,work,0).recommended_ids;
 v.engine.sheet_hints=[{bounds:[12,15,36,42],reused:true,rotated:90,
   ports:[{start:[12,26],end:[0,26],branch:false,paired:true}]}];
 const page=sourceWorklistPage(parseReferenceIndex(v,v.source),work,0);
 assert.deepEqual(page.sheet_hints,v.engine.sheet_hints);
 v.engine.sheet_hints[0]!.device_hint={tag:'KA1',kind:'relay',score:0.97,label:[14,1,30,13]};
 const tagged=sourceWorklistPage(parseReferenceIndex(v,v.source),work,0);
 assert.equal(tagged.sheet_hints?.[0]?.device_hint?.tag,'KA1');
 assert.deepEqual(tagged.recommended_ids,ids);
 v.engine.sheet_hints[0]!.device_hint!.tag='KA1\ncommand';
 assert.throws(()=>parseReferenceIndex(v,v.source),/SHEET_HINT_INVALID/);
 delete v.engine.sheet_hints[0]!.device_hint;
 assert.deepEqual(page.recommended_ids,ids);
 v.engine.assembly_hints=[{bounds:[18,16,35,33],kind:'open_contact'}];
 const updated=sourceWorklistPage(parseReferenceIndex(v,v.source),work,0);
 assert.deepEqual(updated.assembly_hints,v.engine.assembly_hints);
 assert.deepEqual(updated.recommended_ids,ids);
 v.engine.assembly_hints[0]!.bounds[0]=-1;
 assert.throws(()=>parseReferenceIndex(v,v.source),/ASSEMBLY_HINT_INVALID/);
 delete v.engine.assembly_hints;
 assert.equal(sourceWorklistPage(v,work,1).sheet_hints,undefined);
 for(const end of [[12,26],[-1,26],[1,27],[25,26]] as [number,number][]){
   v.engine.sheet_hints[0]!.ports[0]!.end=end;
   assert.throws(()=>parseReferenceIndex(v,v.source),/SHEET_HINT_INVALID/);
 }
});

test('tiny source strokes retain original-pixel context in both batch and group detail without changing native geometry',()=>{
 const v=index();v.source={...v.source,width:5000,height:3500};
 const item:SourceItem={...path,id:'tiny',group_id:'mark',bounds:[3000,1200,3001,1200],points:[[3000,1200],[3001,1200]],pixel_length:1,stroke_width:1};
 v.items=[item,{...item,id:'sibling',points:[[3001,1200],[3002,1200]],bounds:[3001,1200,3002,1200]}];
 const w=createSourceWorklist(v,'fixture'),entities=v.items.map((i,n)=>{assert.equal(i.kind,'path');if(i.kind!=='path')throw new Error('fixture');return {object_id:n+1,type:'AcDb2dPolyline',constant_width:.2,coordinates:i.points.flatMap(([x,y])=>[x/5,(3500-y)/5,0]),bounding_box:{min:[i.bounds[0]/5,(3500-i.bounds[3])/5,0],max:[i.bounds[2]/5,(3500-i.bounds[1])/5,0]}};});
 for(const [n,i]of v.items.entries())w.items[i.id]!.entity_ids=[n+1];
 const original=structuredClone(entities),scope=sourceGroupReviewScope({region:'fixture',mode:'affected-batch',primitiveOnly:true,document:'owned',snapshot_hash:'state',source_sha256:v.source.sha256,entities,bounds:[[500,400],[700,500]],image:v.source,source_bounds:[[.5,2/7],[.7,3/7]],toSource:p=>[p[0]!/1000,1-p[1]!/700]},v.items,w);
 // Ten original pixels = two CAD units; the old 0.1-unit crop was all ink.
 for(const window of [scope.view.world_window!,scope.view.details![0]!.request.world_window!]){assert.ok(window[0]<=598);assert.ok(window[2]>=602.4);assert.ok(window[1]<=458);assert.ok(window[3]>=462);}
 assert.deepEqual(entities,original);assert.deepEqual(scope.binding.entity_ids,[1,2]);assert.deepEqual(scope.view.details![0]!.entity_ids,[1,2]);
 assert.equal(scope.binding.snapshot_hash,'state');assert.equal(scope.binding.source_sha256,v.source.sha256);assert.equal(scope.binding.geometry_only,true);
});
test('source ownership covers the original once while perception can overlap; corrupt source/tiles/width fail closed', () => {
    const v = index();
    assert.equal(parseReferenceIndex(v, v.source).items.length, 2);
    assert.throws(() => parseReferenceIndex({ ...v, source: { ...v.source, sha256: 'b'.repeat(64) } }, v.source), /INVALID/);
    assert.throws(() => parseReferenceIndex({ ...v, tiles: [v.tiles[0], v.tiles[0]] }, v.source), /OWNERSHIP/);
    assert.throws(() => parseReferenceIndex({ ...v, tiles: [v.tiles[0], { owner: [60, 0, 100, 100], view: [40, 0, 100, 100] }] }, v.source), /COVERAGE/);
    const bad = index();
    (bad.items[0] as any).stroke_width = -1;
    assert.throws(() => parseReferenceIndex(bad, bad.source), /PATH/);
    assert.throws(() => parseReferenceIndex({ ...v, items: [path, path] }, v.source), /ITEM/);
    assert.throws(()=>parseReferenceIndex({...v,engine:{...v.engine,annotation_blocks:[{bounds:[0,0,101,50]}]}},v.source),/ANNOTATION_BOUNDS/);
});
test('source groups stay in one owner and reject partial visual release; independent evidence must bind current source/document/state', () => {
    const v = index();
    v.items = [{ ...path, id: 'part_1', group_id: 'glyph', owner_point: [25, 50] }, { ...path, id: 'part_2', bounds: [60, 20, 80, 60], group_id: 'glyph', owner_point: [25, 50] }];
    const work = createSourceWorklist(v, 'fixture');
    assert.throws(() => sourceSelection(v, work, ['part_1']), /GROUP_INCOMPLETE/);
    assert.equal(sourceSelection(v, work, ['part_1', 'part_2']).length, 2);
    assert.deepEqual(sourceWorklistPage(v, work, 0).recommended_ids, ['part_1', 'part_2']);
    const report = { review_valid: true, evidence: { reference: { sha256: v.source.sha256 }, document: 'owned' }, structured: { verdict: 'pass', checklist: [{ requirement_id: 'indexed_batch_fidelity', status: 'pass' }] } };
    assert.ok(sourceBatchReviewAccepted(report, v.source.sha256, 'owned', 'state', 'state'));
    assert.ok(!sourceBatchReviewAccepted(report, 'wrong-source', 'owned', 'state', 'state'));
    assert.ok(!sourceBatchReviewAccepted(report, v.source.sha256, 'other-document', 'state', 'state'));
    assert.ok(!sourceBatchReviewAccepted(report, v.source.sha256, 'owned', 'old', 'new'));
    assert.ok(!sourceBatchReviewAccepted({ ...report, structured: { verdict: 'pass', checklist: [] } }, v.source.sha256, 'owned', 'state', 'state'));
});
test('source compilation retains exact original placement, axis direction, width and literal case', () => {
    const v = index(), work = createSourceWorklist(v, 'fixture-index');
    const operation = sourceItemOperation(v, path, work.items[path.id]!);
    assert.deepEqual(operation.arguments, { points: [[100, 800, 0], [700, 800, 0], [700, 400, 0]], closed: false, layer: 'CADER_SOURCE_GEOMETRY', width: 20 });
    const label = sourceItemOperation(v, text, { ...work.items[text.id]!, text: '10KΩ', rotation: 90 });
    assert.equal((label.arguments as any).text, '10KΩ');
    assert.deepEqual((label.arguments as any).fit_box, [250, 200, 550, 300]);
    assert.deepEqual(sourceItemView(v, [path]).crop, { left: 0, top: 0, width: 95, height: 85 });
    const changed = structuredClone(v);
    changed.items[0]!.bounds[0] = 11;
    assert.throws(() => assertSourceWorklist(changed, work), /INDEX_CHANGED/);
    assert.notEqual(cadRequestDigest(operation.tool, operation.arguments), sourceDigest(operation.arguments));
    assert.equal(cadRequestDigest(operation.tool, operation.arguments), cadRequestDigest('draw_polyline', { ...operation.arguments }));
});
test('exact acknowledged prefix is bound to IDs; unknowns never become retryable or verified', () => {
    const v = index(), work = createSourceWorklist(v, 'fixture-index'), op = sourceItemOperation(v, path, work.items[path.id]!);
    work.active_batch = { root_call_id: 'call', ids: [path.id, text.id], operation_mark: 0, arguments_sha256: [cadRequestDigest(op.tool, op.arguments), 'literal-hash'] };
    const first: any = { tool_call_id: 'call:patch:0', operation_id: 'ack1', tool: 'draw_polyline', request_arguments_sha256: work.active_batch.arguments_sha256[0], outcome: 'committed', created_entity_ids: [123] };
    const second: any = { tool_call_id: 'call:patch:1', operation_id: 'unknown2', tool: 'draw_text', request_arguments_sha256: 'literal-hash', outcome: 'unknown' };
    reconcileSourceBatch(work, [first, second]);
    reconcileSourceBatch(work, [first, second]);
    assert.deepEqual(work.items[path.id]!.operation_ids, ['ack1']);
    assert.equal(work.items[text.id]!.status, 'unknown');
    assert.throws(() => sourceSelection(v, work, [path.id]), /NOT_REPLAYABLE/);
    assert.throws(() => sourceSelection(v, work, [text.id]), /NOT_REPLAYABLE/);
    const tampered = createSourceWorklist(v, 'fixture-index');
    tampered.active_batch = work.active_batch;
    assert.throws(() => reconcileSourceBatch(tampered, [{ ...first, request_arguments_sha256: 'wrong' }]), /BINDING_MISMATCH/);
});
test('native acceptance checks vertices/OCS/width/text bbox rather than a successful tool or plausible bounds', () => {
    const v = index(), work = createSourceWorklist(v, 'fixture-index'), state = { ...work.items[path.id]!, entity_ids: [123] };
    const entity = { object_id: 123, type: 'AcDb2dPolyline', closed: false, coordinates: [100, 800, 0, 700, 800, 0, 700, 400, 0], coordinate_dimension: 3, normal: [0, 0, 1], elevation: 0, constant_width: 20, bulges: [0, 0, 0] };
    assert.equal(verifySourceItem(v, path, state, [entity])[0]!.status, 'pass');
    for (const patch of [{ coordinates: [100, 800, 0, 650, 800, 0, 700, 400, 0] }, { normal: [0, 1, 0] }, { constant_width: 0 }, { closed: true }, { bulges: [0, .1, 0] }])
        assert.equal(verifySourceItem(v, path, state, [{ ...entity, ...patch }])[0]!.status, 'fail');
    assert.equal(verifySourceItem(v, text, { ...work.items[text.id]!, entity_ids: [456] }, [{ object_id: 456, type: 'AcDbText', text_string: '10KΩ', bounding_box: { min: [250, 200, 0], max: [550, 300, 0] } }])[0]!.status, 'fail');
    work.items[path.id]!.status = 'uncertain';
    assert.equal(sourceWorklistPage(v, work, 0).items[0]!.id, text.id);
    const req = observedArguments('draw_polyline', { points: [[0, 0, 0], [1, 1, 0]], closed: false, layer: '0', width: .2 });
    assert.ok(req);
    assert.equal(req!.operation, 'draw_polyline');
});
test('graphical source connectivity rejects a detached bridge, invented entity or native arc',()=>{
 const v=index();v.items=[path];const w=createSourceWorklist(v,'fixture');w.items[path.id]!.entity_ids=[1];const entity={object_id:1,type:'AcDb2dPolyline',coordinates:[100,800,0,700,800,0,700,400,0],coordinate_dimension:3,closed:false,bulges:[0,0,0],normal:[0,0,1],elevation:0};
 assert.equal(verifySourceGraph(v,w,[entity]).status,'pass');
 assert.equal(verifySourceGraph(v,w,[{...entity,coordinates:[100,800,0,600,800,0,700,400,0]}]).status,'fail');
 assert.equal(verifySourceGraph(v,w,[entity,{object_id:2,type:'AcDbLine'}]).status,'fail');
 assert.equal(verifySourceGraph(v,w,[{...entity,bulges:[.1,0,0]}]).status,'fail');
});

// Deterministic Scheduler fixture, no real model/CAD result is claimed here.
test('Scheduler cannot promote primitive checkpoints without every full source-window review',async()=>{
 const v=index(),work=createSourceWorklist(v,'fixture');for(const state of Object.values(work.items))state.status='verified';
 const entities=[{object_id:1,type:'AcDbText',text_string:'fixture',bounding_box:{min:[250,200,0],max:[550,300,0]}}];
 const regions=v.tiles.map((_,i)=>({id:'source_tile_'+i,status:'partial_verified',failure:null,entity_ids:[1],batches:[],repairs:0}));
 const p:any={document:'owned',source_worklist:work,regions,plan:{regions:regions.map(r=>({id:r.id}))}};const questions:any[]=[];let modelCalls=0;
 const runtime:any={executionStop:()=>null,setVerificationScope:()=>{},async reviewCadView(question:string){const q=JSON.parse(question);questions.push(q);return {review_valid:true,image_ref:'fixture',evidence:{reference:{sha256:v.source.sha256},document:'owned',review_scope:q.review_scope,...fixtureWindowEvidence(q.review_scope)},structured:{verdict:questions.length===1?'uncertain':'pass',checklist:[{requirement_id:'indexed_region_fidelity',status:questions.length===1?'uncertain':'pass'}]}};}};
 await runIndexedRegions({runtime,owner:{definitions:()=>[],facts:()=>({native_target:{document_id:'identity'}})} as any,progressive:p,index:v,sourcePath:'fixture',task:'fixture',model:async()=>{modelCalls++;throw new Error('Unexpected model');},enter:async()=>{},persist:async()=>{},checkpoint:async()=>{},assertSource:async()=>{},observe:async()=>({entities,document:'owned',document_revision:null,observed_at:'fixture',scope:'full_document'}),emit:()=>{},onEvidenceError:()=>{},onVisual:()=>{}});
 assert.equal(questions.length,2);assert.equal(modelCalls,0);assert.equal(regions[0]!.status,'blocked');assert.equal(regions[1]!.status,'verified');assert.equal(regions[0]!.failure,'SOURCE_FULL_REGION_VISUAL_PENDING');assert.ok(questions.every(q=>q.review_scope.mode==='source-window'&&!q.review_scope.geometry_only));assert.ok(!regions.every(r=>r.status==='verified'));
});

test('per-target visual re-observation combines real rows only; one close-up cannot pass unobserved neighbors',()=>{
 const entities=[{object_id:1,type:'AcDbPolyline'},{object_id:2,type:'AcDbText',text_string:'A'}];
 const report=(ids:number[],failed:number[]=[])=>({review_valid:true,structured:{verdict:failed.length?'fail':'pass',checklist:[{requirement_id:'indexed_batch_fidelity',status:failed.length?'fail':'pass'}]},evidence:{reference:{sha256:'source'},document:'owned',review_scope:{id:'scope'+ids.join('-'),entity_ids:ids,geometry_only:true,source_sha256:'source',snapshot_hash:'state'}},scope_report:{scope_id:'scope'+ids.join('-'),checked_entity_ids:ids,geometry_checks:ids.flatMap(id=>[{entity_id:id,check:'primitive_visibility',status:failed.includes(id)?'uncertain':'pass'},...id===2?[{entity_id:id,check:'text_readability',status:'pass'}]:[]])}});
 const broad=report([1,2],[2]),close=report([2]);
 const pending=sourcePrimitiveCoverage([broad,close],entities,'source','owned','state');
 assert.equal(pending.observed_targets_complete,true);assert.equal(pending.pending_native_confirmation,true);assert.equal(pending.complete,false,'observations cannot accept without fresh native post-query');
 assert.equal(sourcePrimitiveCoverage([broad],entities,'source','owned','state','state').complete,false);
 assert.equal(sourcePrimitiveCoverage([close],entities,'source','owned','state','state').complete,false);
 assert.equal(sourcePrimitiveCoverage([broad,close],entities,'source','owned','state','state').complete,true);
 assert.equal(sourcePrimitiveCoverage([close,broad],entities,'source','owned','state','state').complete,false);
 assert.equal(sourcePrimitiveCoverage([broad,close],entities,'source','owned','state','changed').complete,false);
 assert.equal(sourcePrimitiveCoverage([broad,close],entities,'wrong-source','owned','state','state').complete,false);
 assert.equal(sourcePrimitiveCoverage([broad,{...close,scope_report:{...close.scope_report,geometry_checks:[]}}],entities,'source','owned','state','state').complete,false);
 assert.equal(broad.structured.verdict,'fail'); // Never rewrite the old model report.
});
test('Scheduler blocks geometry edits when native source coordinates already match despite a visual complaint',async()=>{
 const v=index();v.items=[path];const w=createSourceWorklist(v,'fixture');w.items[path.id]!.status='committed';w.items[path.id]!.entity_ids=[1];
 const entity={object_id:1,type:'AcDb2dPolyline',closed:false,coordinates:[100,800,0,700,800,0,700,400,0],coordinate_dimension:3,normal:[0,0,1],elevation:0,constant_width:20,bulges:[0,0,0]};
 let calls=0;const p:any={document:'owned',source_worklist:w,regions:[{id:'source_tile_0',status:'drawing',failure:null,entity_ids:[1],batches:[],repairs:0}],plan:{regions:[{id:'source_tile_0'}]}};
 await runIndexedRegions({runtime:{executionStop:()=>null} as any,owner:{definitions:()=>[],facts:()=>({operations:[]})} as any,progressive:p,index:v,sourcePath:'fixture',task:'fixture',model:async(_task,request)=>{calls++;await assert.rejects(request!.beforeCadOperation!('mcp__autocad__move_entity',{object_id:1}),/SOURCE_NATIVE_GEOMETRY_MATCHES/);return {} as any;},enter:async()=>{},persist:async()=>{},checkpoint:async()=>{},assertSource:async()=>{},observe:async()=>({entities:[entity],document:'owned',document_revision:null,observed_at:'fixture',scope:'full_document'}),emit:()=>{},onEvidenceError:()=>{},onVisual:()=>{}});
 assert.equal(calls,3);assert.equal(w.items[path.id]!.status,'committed');assert.equal(p.regions[0].status,'blocked');assert.equal(entity.coordinates[0],100);
});

test('Harness expands selected source groups across page boundaries without replay or exceeding the batch',()=>{
 const v=index();v.items=Array.from({length:43},(_,i)=>({...path,id:'glyph_'+i,group_id:'unit',owner_point:[25,50] as [number,number]}));const w=createSourceWorklist(v,'fixture');
 assert.equal(expandSourceIds(v,w,v.items.slice(0,32).map(i=>i.id)).length,43);assert.equal(expandSourceIds(v,w,['glyph_0'],8).length,8);assert.equal(expandSourceIds(v,w,['glyph_0'],32).length,32);assert.equal(sourceSelection(v,w,expandSourceIds(v,w,['glyph_0'],32),true).length,32);
 w.items.glyph_0!.status='verified';w.items.glyph_0!.entity_ids=[1];const next=expandSourceIds(v,w,['glyph_1']);assert.equal(next.length,42);assert.ok(!next.includes('glyph_0'));assert.throws(()=>expandSourceIds(v,w,['glyph_0']),/NOT_REPLAYABLE/);w.items.glyph_2!.status='unknown';assert.throws(()=>expandSourceIds(v,w,['glyph_1']),/NOT_REPLAYABLE/);
});
test('dynamic task context keeps image identity/uncertainty but not repeated native coordinate blobs',()=>{
 const evidence:any={source:'fixture',sha256:'image',document:'owned',reference:{sha256:'source'},image_bounds:{possible_clipping:true},review_scope:{id:'scope',mode:'affected-batch',geometry_only:true,entity_ids:[1],source_sha256:'source',snapshot_hash:'state',targets:[{coordinates:'NATIVE_PRIVATE_BLOB'.repeat(10000)}]},local_details:[{path:'fixture.png',entity_ids:[1],evidence:{sha256:'detail',geometry:'PRIVATE_DETAIL_BLOB'.repeat(10000)}}]};const saved:any={task_id:'fixture',phase:'drawing',original_request:'fixture',round:0,checks:[],visual_calls:[{review:{review_valid:true,image_ref:'view',evidence,structured:{verdict:'uncertain'}}}]};
 const old=JSON.stringify(saved),context=qualityTaskContext(saved),raw=JSON.stringify(context);assert.ok(raw.length<5000);assert.doesNotMatch(raw,/NATIVE_PRIVATE_BLOB|PRIVATE_DETAIL_BLOB/);assert.equal(JSON.stringify(saved),old);assert.equal(context.last_visual!.image_evidence!.sha256,'image');assert.ok(context.pending_reasons.includes('capture_bounds'));assert.equal(visualEvidenceSummary(evidence)!.full_evidence_sha256,sourceDigest(evidence));
});

test('oversized source groups produce bounded pending chunks, never a false completed group',()=>{
 const v=index();v.items=Array.from({length:197},(_,i)=>({...path,id:'large_'+i,group_id:'unit',owner_point:[25,50] as [number,number]}));const w=createSourceWorklist(v,'fixture');const first=sourceWorklistPage(v,w,0).recommended_ids;assert.equal(first.length,64);assert.equal(expandSourceIds(v,w,first).length,64);for(const id of first)w.items[id]!.status='verified';assert.equal(sourceWorklistPage(v,w,0).summary.all_verified,false);const second=sourceWorklistPage(v,w,0).recommended_ids;assert.equal(second.length,64);assert.ok(second.every(id=>!first.includes(id)));assert.equal(sourceSelection(v,w,second,true).length,64);
});

test('spatial recommendations fill the trusted 64-ID capacity beyond a compact 32-item display page',()=>{
 const v=index();v.items=Array.from({length:70},(_,i)=>({...path,id:'near_'+i,owner_point:[25,50] as [number,number]}));const w=createSourceWorklist(v,'fixture');
 const first=sourceWorklistPage(v,w,0);assert.equal(first.items.length,32);assert.equal(first.recommended_ids.length,64);assert.equal(first.next_cursor,32);assert.equal(new Set(first.recommended_ids).size,64);
 w.items.near_0!.status='unknown';w.items.near_1!.status='verified';assert.ok(sourceWorklistPage(v,w,0).recommended_ids.every(id=>!['near_0','near_1'].includes(id)));
});

test('checkpoint observation reuse requires the exact validated object and unchanged write/connection/native identity',()=>{
 const snapshot={document:'owned',entities:[]},token={snapshot,mark:4,connection:'conn',target:'native'},current={frozen:false,mark:4,connection:'conn',target:'native',document:'owned'};
 assert.equal(canReuseValidatedObservation(token,snapshot,current),true);
 const partial={...snapshot,scope:'entity_set'};assert.equal(canReuseValidatedObservation({...token,snapshot:partial},partial,current),false,'targeted native data can never be a full checkpoint');
 for(const [offset,expected]of [[-1000,true],[-60000,false],[60000,false]] as const){const recent={...snapshot,scope:'full_document',observed_at:new Date(Date.now()+offset).toISOString()};assert.equal(canReuseValidatedObservation({...token,snapshot:recent},recent,{...current,maxAgeMs:5000}),expected);}
 for(const changed of [{...current,mark:5},{...current,connection:'other'},{...current,target:'other'},{...current,document:'foreign'},{...current,frozen:true}])assert.equal(canReuseValidatedObservation(token,snapshot,changed),false);
 assert.equal(canReuseValidatedObservation(token,{...snapshot},current),false);assert.equal(canReuseValidatedObservation(null,snapshot,current),false);assert.equal(canReuseValidatedObservation(token,undefined,current),false);
});

test('CAD-only primitive rendering requires native source proof and can never satisfy full source fidelity',()=>{
 const v=index(),w=createSourceWorklist(v,'fixture');w.items[path.id]!.entity_ids=[1];
 const native={object_id:1,type:'AcDb2dPolyline',bounding_box:{min:[100,400,0],max:[700,800,0]},coordinates:[100,800,0,700,800,0,700,400,0],coordinate_dimension:3};
 const base=sourceGroupReviewScope({region:'fixture',mode:'affected-batch',primitiveOnly:true,document:'owned',snapshot_hash:'state',source_sha256:v.source.sha256,entities:[native],bounds:[[0,0],[1000,1000]],image:v.source,source_bounds:[[0,0],[1,1]],toSource:p=>[p[0]!/1000,1-p[1]!/1000]},[path],w);
 const checks:any=[{id:'source_'+path.id,status:'pass',evidence:'Independent source/native fixture'}];assert.throws(()=>sourceRenderScope(base,w.index_sha256,[{...checks[0],status:'fail'}]),/SOURCE_NATIVE_PROOF/);
 const scope=sourceRenderScope(base,w.index_sha256,checks);assert.ok(!('sourceView' in scope.view));assert.ok(scope.view.details?.every(d=>!('sourceView' in d))??true);assert.ok(!('source_bindings' in scope.binding));
 const report={review_valid:true,evidence:{document:'owned',reference:null,review_scope:scope.binding},structured:{verdict:'pass',checklist:[{requirement_id:'indexed_batch_fidelity',status:'pass'}]},scope_report:{scope_id:scope.binding.id,checked_entity_ids:[1],geometry_checks:[{entity_id:1,check:'primitive_visibility',status:'pass'}]}};
 assert.equal(sourcePrimitiveCoverage([report],[native],v.source.sha256,'owned','state','state',w.index_sha256).complete,true);
 assert.equal(sourcePrimitiveCoverage([report],[native],v.source.sha256,'owned','state','state','wrong-index').complete,false);
 assert.equal(sourcePrimitiveCoverage([report],[{...native,coordinates:[1,2,3]}],v.source.sha256,'owned','state','state',w.index_sha256).complete,false);
 assert.equal(sourceBatchReviewAccepted(report,v.source.sha256,'owned','state','state','indexed_region_fidelity'),false);
});

test('full-window visual metadata stays bounded for large Native catalogs without claiming per-entity observations',()=>{
 const v=index(),rows=Array.from({length:3620},(_,i)=>({object_id:i+1,type:'AcDbPolyline',bounding_box:{min:[0,300,0],max:[900,900,0]}}));
 const scope=sourceWindowReviewScope(v,0,rows,'owned','state');assert.equal(scope.entities.length,3620);assert.equal(scope.binding.native_window_catalog.count,3620);assert.match(scope.binding.native_window_catalog.sha256,/^[a-f0-9]{64}$/);assert.deepEqual(scope.binding.entity_ids,[]);assert.deepEqual(scope.binding.targets,[]);assert.ok(JSON.stringify(scope.binding).length<6000);
});
