import test from 'node:test';
import assert from 'node:assert/strict';
import {sourceNativeTextContext,sourceWindowReviewScope,reviewSourceWindowPairs,sourceWindowPairsAccepted,sourceDigest} from '@cader/profile';
import {fixtureWindowEvidence} from './source-window-fixture.js';

const row=(text:string,x=10)=>({object_id:x,type:'AcDbText',text_string:text,bounding_box:{min:[x,10,0],max:[x+5,20,0]}});
const index:any={source:{sha256:'a'.repeat(64),width:400,height:400},items:[{kind:'text',text:'PLANNED_SOURCE_LITERAL'}],tiles:[{owner:[0,0,400,400],view:[0,0,400,400]}]};

test('window facts come from current Native literals, never planned source readings or pixel/entity claims',()=>{
 const entities=[row('ACTUAL_CAD_LITERAL'),row('OUTSIDE_WINDOW',2000)],before=sourceDigest(entities);
 const scope=sourceWindowReviewScope(index,0,entities,'owned','fresh-native');
 const text=scope.binding.native_window_catalog.observed_text;
 assert.equal(text.observed_count,1);assert.deepEqual(text.records,[{literal:'ACTUAL_CAD_LITERAL',world_bounds:[[10,10],[15,20]]}]);
 assert.equal(text.records_sha256,sourceDigest(text.records));assert.deepEqual(scope.binding.entity_ids,[]);
 assert.doesNotMatch(JSON.stringify(text),/PLANNED_SOURCE_LITERAL|OUTSIDE_WINDOW|object_id/);
 assert.equal(sourceDigest(entities),before);assert.match(text.authority,/NOT original-source readings/);
 const changed=sourceWindowReviewScope(index,0,[row('OTHER_CAD_LITERAL')],'owned','fresh-native');
 assert.notEqual(changed.binding.id,scope.binding.id);
});

test('record/literal budgets disclose omitted Native text without accepting unreported content',()=>{
 for(const entities of [Array.from({length:40},(_,i)=>row('A',i)),Array.from({length:20},(_,i)=>row('B'.repeat(256),i))]){
  const r=sourceNativeTextContext(entities);
  assert.ok(r.records.length<=32);assert.ok(r.literal_characters<=2048);
  assert.equal(r.observed_count,entities.length);assert.equal(r.omitted_count,entities.length-r.records.length);
  assert.ok(r.omitted_count>0);assert.equal(r.literal_characters,r.records.reduce((n,r)=>n+r.literal.length,0));
 }
});

test('malformed or oversized optional Native text is omitted explicitly; returned boxes do not alias Native rows',()=>{
 const values:any[]=[row('X'.repeat(257)),row(''),{...row('B'),bounding_box:{}},{...row('C'),bounding_box:{min:[NaN,0],max:[1,1]}},{...row('D'),bounding_box:{min:[2,0],max:[1,1]}},row('GOOD')];
 const r=sourceNativeTextContext(values);assert.equal(r.records.length,1);assert.equal(r.omitted_count,5);
 r.records[0]!.world_bounds[0][0]=999;assert.equal(values.at(-1).bounding_box.min[0],10);
});

test('actual window verifier receives Native text facts but still rejects failed visual requirements',async()=>{
 const entities=[row('ACTUAL_CAD_LITERAL')];let calls=0;
 const runtime:any={setVerificationScope(){},async reviewCadView(question:string){calls++;const q=JSON.parse(question);
  assert.deepEqual(q.entity_snapshot,[]);assert.equal(q.native_snapshot_summary.observed_text.records[0].literal,'ACTUAL_CAD_LITERAL');
  assert.doesNotMatch(question,/PLANNED_SOURCE_LITERAL/);
  return {review_valid:true,image_ref:'offline-failed-pair',evidence:{document:'owned',reference:{sha256:index.source.sha256},review_scope:q.review_scope,...fixtureWindowEvidence(q.review_scope)},structured:{verdict:'fail',defects:[],checklist:[{requirement_id:'indexed_region_fidelity',status:'fail',evidence:'Actual pixel requirement remains failed despite Native string evidence'}]}};
 }};
 const bundle=await reviewSourceWindowPairs({runtime,index,tile:0,entities,document:'owned',snapshot:'fresh-native',sourcePath:'offline-fixture',task:'source fidelity'});
 assert.equal(calls,1);assert.equal(sourceWindowPairsAccepted(bundle,index,0,entities,'owned','fresh-native','fresh-native'),false);
});
