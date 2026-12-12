import assert from 'node:assert/strict';
import test from 'node:test';
import { createSourceWorklist, sourceItemOperation, prepareTextRefitBatch, reconcileSourceBatch, sourceDigest, verifySourceItem, reconcileKnownSourceCheckpoint, cadRequestDigest } from '@cader/profile';

function fixture() {
  const item:any={id:'label',kind:'text',bounds:[10,10,60,30],text:'LABEL'};
  const index:any={source:{sha256:'a'.repeat(64),width:100,height:100},items:[item]};
  const work=createSourceWorklist(index,'frozen'),state=work.items.label!;
  Object.assign(state,{status:'verified',text:'LABEL',rotation:0,entity_ids:[1],operation_ids:['create'],visual_evidence:{historical:true}});
  const box=(sourceItemOperation(index,item,state).arguments as any).fit_box;
  const entity:any={object_id:1,type:'AcDbText',text_string:'LABEL',rotation:0,bounding_box:{min:[box[0],box[1],0],max:[box[2],box[3],0]}};
  const report:any={contract:'cader-source-typography/1',source_sha256:index.source.sha256,method:'isolated-ocr-ink-bounds/1',items:[{id:'label',original_bounds:item.bounds,ink_bounds:[20,15,50,25],rotation:0,status:'clear',reason:'ISOLATED_SOURCE_INK',rectangle_sha256:'b'.repeat(64),foreground_pixels:100}]};
  return {index,item,work,state,entity,report};
}

test('acknowledged refit preserves literal/ID and requires NEW Native/visual verification',()=>{
  const f=fixture(),original=sourceItemOperation(f.index,f.item,f.state);
  const compiled=prepareTextRefitBatch(f.index,f.work,['label'],f.report,[f.entity],'root',1,'mcp__autocad__refit_text');
  assert.equal(f.state.typography,undefined);assert.equal(f.state.status,'verified');
  const op:any={operation_id:'fit',tool_call_id:'root:patch:0',tool:'refit_text',outcome:'committed',request_arguments_sha256:cadRequestDigest(compiled.operations[0]!.tool,compiled.operations[0]!.arguments),execution_receipt:{affected_entities:{modified:['1']}}};
  reconcileSourceBatch(f.work,[op]);
  assert.deepEqual(f.state.entity_ids,[1]);assert.equal(f.state.text,'LABEL');assert.equal(f.state.status,'committed');assert.equal(f.state.visual_evidence,undefined);assert.equal(f.state.history?.length,1);
  assert.equal(verifySourceItem(f.index,f.item,f.state,[f.entity])[0]!.status,'fail');
  const box=(sourceItemOperation(f.index,f.item,f.state).arguments as any).fit_box;
  const actual={...f.entity,bounding_box:{min:[box[0],box[1],0],max:[box[2],box[3],0]}};
  assert.equal(verifySourceItem(f.index,f.item,f.state,[actual])[0]!.status,'pass');
  const create:any={operation_id:'create',tool:'draw_text',outcome:'committed',created_entity_ids:[1],request_arguments_sha256:cadRequestDigest(original.tool,original.arguments)};
  const proof=reconcileKnownSourceCheckpoint(f.index,f.work,[],[create,op],[actual]);assert.equal(proof.native.ok,true);assert.equal(f.state.status,'committed','Native proof never creates visual acceptance');
});
for(const change of ['source','bounds','literal','uncertain','rotation'] as const)test('entire typography patch rejects '+change+' before pending/native mutation',()=>{
  const f=fixture();if(change==='source')f.report.source_sha256='c'.repeat(64);if(change==='bounds')f.report.items[0].ink_bounds=[0,0,100,100];if(change==='literal')f.entity.text_string='OTHER';if(change==='uncertain'){f.report.items[0].status='uncertain';f.report.items[0].ink_bounds=null;}if(change==='rotation')f.report.items[0].rotation=90;
  const before=sourceDigest(f.work);assert.throws(()=>prepareTextRefitBatch(f.index,f.work,['label'],f.report,[f.entity],'root',1,'mcp__autocad__refit_text'),/SOURCE_TEXT_/);assert.equal(sourceDigest(f.work),before);
});
test('unknown refit retains pending source proof without promoting it or recreating an entity',()=>{
  const f=fixture();prepareTextRefitBatch(f.index,f.work,['label'],f.report,[f.entity],'root',1,'mcp__autocad__refit_text');
  reconcileSourceBatch(f.work,[{operation_id:'unknown',tool_call_id:'root:patch:0',outcome:'unknown',request_arguments_sha256:f.work.active_batch!.arguments_sha256[0]} as any]);
  assert.equal(f.state.status,'unknown');assert.ok(f.state.pending_typography);assert.equal(f.state.typography,undefined);assert.deepEqual(f.state.entity_ids,[1]);
});

test('Native text rotation uses degrees, including equivalent full turns',()=>{
  const f=fixture();f.state.rotation=90;
  const box=(sourceItemOperation(f.index,f.item,f.state).arguments as any).fit_box;
  const native={...f.entity,rotation:90,bounding_box:{min:[box[0],box[1],0],max:[box[2],box[3],0]}};
  assert.equal(verifySourceItem(f.index,f.item,f.state,[native])[0]!.status,'pass');
  assert.equal(verifySourceItem(f.index,f.item,f.state,[{...native,rotation:450}])[0]!.status,'pass');
  assert.equal(verifySourceItem(f.index,f.item,f.state,[{...native,rotation:Math.PI/2}])[0]!.status,'fail');
  const {rotation:_,...com}=native;
  assert.equal(verifySourceItem(f.index,f.item,f.state,[{...com,rotation_radians:Math.PI/2}])[0]!.status,'pass','Actual COM Text projection exposes radians');
  assert.equal(verifySourceItem(f.index,f.item,f.state,[{...com,rotation_radians:90}])[0]!.status,'fail');
  assert.equal(verifySourceItem(f.index,f.item,f.state,[com])[0]!.status,'fail');
});
