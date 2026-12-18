import test from 'node:test';
import assert from 'node:assert/strict';
import {createSourceWorklist,sourceLabelGroup,sourceLabelQueryFeedback} from '@cader/profile';

function rejected(paths:number,vertices=2,empty=false){
 const index:any={version:1,source:{sha256:'a'.repeat(64),width:100,height:100},engine:{coordinate_system:'original-pixels-top-left-y-down'},coverage:{},semantics:'not_verified',quality_accepted:false,tiles:[{owner:[0,0,100,100],view:[0,0,100,100]}],items:Array.from({length:paths},(_,n)=>({id:'p'+n,kind:'path',status:'proposal',bounds:[10,10,11,11],points:Array.from({length:vertices},(_,j)=>[10+j%2,10+j%2]),closed:false,pixel_length:2,stroke_width:1}))};
 const work=createSourceWorklist(index,'fixture');for(const [n,state] of Object.values(work.items).entries())Object.assign(state,{status:'committed',entity_ids:[n+1],operation_ids:['ack'+n]});
 const before=JSON.stringify({index,work}),bounds=empty?[80,80,90,90]:[9,9,12,12];
 let error:unknown;try{sourceLabelGroup(index,work,bounds,{tile:0,crop:{left:0,top:0,width:100,height:100},source_ids:index.items.map((p:any)=>p.id)});}catch(e){error=e;}
 assert.ok(error instanceof Error);assert.equal(error.message,'SOURCE_LABEL_GROUP_CAPACITY_OR_INCOMPLETE');assert.equal(JSON.stringify({index,work}),before,'Read-only refusal preserves index, Native history and pending state');return error;
}
test('empty membership is distinguished from an oversized label without claiming blank source',()=>{
 const feedback=sourceLabelQueryFeedback(rejected(1,2,true),true)!;
 assert.deepEqual(feedback.membership_diagnostic,{contained_path_count:0,contained_vertex_count:0,path_limit:63,vertex_limit:4096,reason:'no-contained-paths',not_source_approval:true});
 assert.deepEqual(feedback.next_readonly_action?.arguments,{});assert.equal(feedback.next_readonly_action?.tool,'cader_locate_source_labels');
});
test('actual 70-path refusal keeps the 63-path gate and suggests a separate read-only query',()=>{
 const feedback=sourceLabelQueryFeedback(rejected(70),true)!;
 assert.equal(feedback.membership_diagnostic.reason,'path-capacity');assert.equal(feedback.membership_diagnostic.contained_path_count,70);assert.equal(feedback.membership_diagnostic.path_limit,63);
 assert.match(feedback.next_readonly_action!.purpose,/does not permit dropping paths/);
});
test('vertex capacity is separate from path count and does not advertise an unavailable localizer',()=>{
 const feedback=sourceLabelQueryFeedback(rejected(1,4097),false)!;
 assert.equal(feedback.membership_diagnostic.reason,'vertex-capacity');assert.equal(feedback.membership_diagnostic.contained_vertex_count,4097);assert.equal(feedback.next_readonly_action,undefined);
});
test('unrelated, malformed or inconsistent causes are not reflected to the model',()=>{
 for(const error of [new Error('SECRET'),new Error('SOURCE_LABEL_GROUP_CAPACITY_OR_INCOMPLETE'),...[-1,NaN,Infinity,1.5,'70',70n].map(path_count=>new Error('SOURCE_LABEL_GROUP_CAPACITY_OR_INCOMPLETE',{cause:{path_count,vertex_count:140,secret:'PRIVATE'}})),new Error('SOURCE_LABEL_GROUP_CAPACITY_OR_INCOMPLETE',{cause:{path_count:2,vertex_count:4}})])assert.equal(sourceLabelQueryFeedback(error,true),undefined);
 const result=sourceLabelQueryFeedback(new Error('SOURCE_LABEL_GROUP_CAPACITY_OR_INCOMPLETE',{cause:{path_count:70,vertex_count:140,secret:'PRIVATE'}}),true);
 assert.doesNotMatch(JSON.stringify(result),/PRIVATE|secret/);
});
