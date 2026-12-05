import test from 'node:test';
import assert from 'node:assert/strict';
import {sourceWindowReviewScope,sourceBatchReviewAccepted,scopedNativeWindowContainsTargets} from '@cader/profile';

function fixture(width=1600,height=1600){
 const index:any={source:{width,height,sha256:'a'.repeat(64)},tiles:[{owner:[0,0,width,height],view:[0,0,width,height]}]};
 const scoped=sourceWindowReviewScope(index,0,[{object_id:1,type:'AcDbPolyline',bounding_box:{min:[10,10,0],max:[20,20,0]}}],'owned','state');
 const evidence:any={document:'owned',reference:{sha256:index.source.sha256},review_scope:scoped.binding,view_request:scoped.view,view_evidence:{configuration_verified:true,projection:'WCS_XY_TOP',world_window:scoped.view.world_window},image_bounds:{possible_clipping:false},local_details:(scoped.view.details??[]).map(d=>({entity_ids:[],sourceView:d.sourceView,evidence:{document:'owned',sha256:'b'.repeat(64),width:2560,height:1440,view_request:d.request,view_evidence:{configuration_verified:true,projection:'WCS_XY_TOP',world_window:d.request.world_window},capture_receipt:{stage:'complete',cleanup_verified:true,restoration_verified:true,mutation_uncertain:false}}}))};
 const accepted=(e=evidence)=>sourceBatchReviewAccepted({review_valid:true,evidence:e,structured:{verdict:'pass',checklist:[{requirement_id:'indexed_region_fidelity',status:'pass'}]}},index.source.sha256,'owned','state','state','indexed_region_fidelity');
 return {index,scoped,evidence,accepted};
}
test('full-window HD partitions cover original source with overlap and real paired native views',()=>{
 const f=fixture();assert.equal(f.scoped.binding.source_window.detail_partition?.axis,'y');assert.equal(f.scoped.view.details?.length,2);assert.equal(f.accepted(),true);
 const [a,b]=f.scoped.view.details!;assert.equal(a!.sourceView.crop!.top,0);assert.equal(b!.sourceView.crop!.top+b!.sourceView.crop!.height,1600);assert.equal(a!.sourceView.crop!.top+a!.sourceView.crop!.height-b!.sourceView.crop!.top,32);
 assert.deepEqual(f.scoped.binding.entity_ids,[]);assert.ok(JSON.stringify(f.scoped.binding).length<6000);
});
test('wide windows split across width; small windows avoid extra captures',()=>{
 const wide=fixture(2400,800);assert.equal(wide.scoped.binding.source_window.detail_partition?.axis,'x');assert.ok(wide.accepted());
 const small=fixture(100,100);assert.equal(small.scoped.view.details,undefined);assert.ok(small.accepted());
});
for(const change of ['missing','source-crop','native-window','wrong-document','restore','resolution','coverage','rotation']as const)test('HD evidence rejects '+change+' even when coarse visual says pass without clipping',()=>{
 const f=fixture(),e=structuredClone(f.evidence),d=e.local_details[0];
 if(change==='missing')e.local_details.pop();if(change==='source-crop')d.sourceView.crop.left++;if(change==='native-window')d.evidence.view_request.world_window[0]+=.1;if(change==='wrong-document')d.evidence.document='other';if(change==='restore')d.evidence.capture_receipt.restoration_verified=false;if(change==='resolution'){d.evidence.width=800;d.evidence.height=600;}if(change==='coverage')e.review_scope.view.details[1].sourceView.crop.top+=100;
 if(change==='rotation')d.sourceView.rotation=90;
 assert.equal(scopedNativeWindowContainsTargets(e),false);assert.equal(f.accepted(e),false);
});
