import test from 'node:test';
import assert from 'node:assert/strict';
import {sourceDigest,sourceLabelConfirmationMemberships,matchingSourceLabelConfirmation,createSourceWorklist,sourceLabelCandidate} from '@cader/profile';

function fixture(){
 const source='a'.repeat(64),input={bounds:[8,8,22,22],text:'Q7',rotation:90},body={contract:'cader-source-label-confirmation/1',origin:'interactive-user-command',task_id:'synthetic-only',request_sha256:'b'.repeat(64),manifest_sha256:'c'.repeat(64),source_sha256:source,bounds:input.bounds,text:input.text,rotation:input.rotation,raw_input:JSON.stringify(input),at:'2026-01-01T00:00:00Z',quality_accepted:false,not_ocr_success:true},fact:any={...body,receipt_id:sourceDigest(body)};
 const label:any={id:'native',kind:'text',status:'proposal',text:'OLD',bounds:[10,10,20,20],quad:[[10,10],[20,10],[20,20],[10,20]],score:0,alternatives:[]},index:any={version:1,source:{sha256:source,width:100,height:100},engine:{},coverage:{},semantics:'not_verified',quality_accepted:false,tiles:[{owner:[0,0,100,100],view:[0,0,100,100]}],items:[label]};
 return{fact,index,label,source};
}
test('one current Native-only source member retains a confirmed fact across bounded crop padding',()=>{
 const f=fixture(),before=sourceDigest(f.fact),members=sourceLabelConfirmationMemberships(f.index,[f.fact]);
 assert.deepEqual(members[0]!.ids,['native']);assert.equal(members[0]!.historical_membership_not_claimed,true);assert.equal(members[0]!.quality_accepted,false);
 assert.equal(matchingSourceLabelConfirmation([f.fact],f.source,[7,7,23,23],{ids:['native'],memberships:members,index_sha256:sourceDigest(f.index)})?.receipt_id,f.fact.receipt_id);assert.equal(sourceDigest(f.fact),before);
});
for(const fault of ['foreign-id','duplicate-id','stale-index','too-far','no-overlap','wrong-source']as const)test('Native fact binding still refuses '+fault,()=>{
 const f=fixture(),members=sourceLabelConfirmationMemberships(f.index,[f.fact]),ids=fault==='foreign-id'?['other']:fault==='duplicate-id'?['native','native']:['native'],bounds=fault==='too-far'?[0,0,31,31]:fault==='no-overlap'?[40,40,50,50]:[7,7,23,23];
 assert.equal(matchingSourceLabelConfirmation([f.fact],fault==='wrong-source'?'d'.repeat(64):f.source,bounds,{ids,memberships:members,index_sha256:fault==='stale-index'?'0'.repeat(64):sourceDigest(f.index)}),undefined);
});
test('an ambiguous Native pair or a partial outside Native object cannot bind one selected label',()=>{
 for(const items of ['pair','outside']){const f=fixture();if(items==='pair')f.index.items.push({...f.label,id:'another'});else f.index.items[0].bounds=[0,0,50,50];const members=sourceLabelConfirmationMemberships(f.index,[f.fact]);assert.deepEqual(members[0]!.ids,[]);assert.equal(matchingSourceLabelConfirmation([f.fact],f.source,[7,7,23,23],{ids:['native'],memberships:members,index_sha256:sourceDigest(f.index)}),undefined);}
});
test('existing path membership is unchanged when contextual Native text is also present',()=>{
 const f=fixture();f.index.items.push({id:'path',kind:'path',status:'proposal',bounds:[10,10,20,20],points:[[10,10],[20,20]],closed:false,pixel_length:14});assert.deepEqual(sourceLabelConfirmationMemberships(f.index,[f.fact])[0]!.ids,['path']);
});
test('a Native membership observation grants no edit authority to an unrelated legacy object',()=>{
 const f=fixture(),work=createSourceWorklist(f.index,'synthetic-index-only');Object.assign(work.items.native!,{status:'committed',entity_ids:[42],operation_ids:['observed-only']});const members=sourceLabelConfirmationMemberships(f.index,[f.fact]);assert.deepEqual(members[0]!.ids,['native']);assert.throws(()=>sourceLabelCandidate(f.index,work,{ids:['native'],bounds:[7,7,23,23],text:'Q7',rotation:90}),/SOURCE_LABEL_OWNED_PATH_REQUIRED/);assert.equal(work.active_batch,undefined);
});
