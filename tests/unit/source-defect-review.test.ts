import test from 'node:test';
import assert from 'node:assert/strict';
import {parseVisualReport} from '@cader/config';
import {sourceWindowPairScopes,sourceDefectScope,reviewSourceWindowPairs,sourceWindowPairsAccepted} from '@cader/profile';
import {fixtureWindowEvidence} from './source-window-fixture.js';

const index:any={source:{sha256:'a'.repeat(64),width:1600,height:1600},tiles:[{owner:[0,0,1600,1600],view:[0,0,1600,1600]}]},entities=[{object_id:1,bounding_box:{min:[10,10,0],max:[20,20,0]}}];
const defect={type:'candidate missing stroke',severity:'major',location:'source crop',evidence:'Unverified difference',suggestion:'Observe before editing',entity_ids:[],source_bounds:[[0.2,0.3],[0.4,0.5]]};
function report(scope:any,id:string,fail=false){return {image_ref:id,review_valid:true,evidence:{document:'owned',reference:{sha256:index.source.sha256},review_scope:scope,...fixtureWindowEvidence(scope)},structured:{verdict:fail?'fail':'pass',defects:fail?[defect]:[],checklist:[{requirement_id:'indexed_region_fidelity',status:fail?'fail':'pass',evidence:'fixture'}],uncertainties:[]}}as any;}

test('defect source crop converts exactly once through parent pixel edges and declared WCS',()=>{
 const parent=sourceWindowPairScopes(index,0,entities,'owned','state').parts[1]!.binding;
 const local=sourceDefectScope(index,0,entities,'owned','state',parent,defect.source_bounds,0),crop=local.view.sourceView.crop;
 assert.deepEqual(crop,{left:316,top:1024,width:328,height:172});
 assert.deepEqual(local.view.world_window,[197.5,252.5,402.5,360]);
 assert.equal(local.binding.source_window.parent_scope_id,parent.id);
 assert.equal(local.view.details,undefined);
 assert.equal(local.view.sourceView.display_scale,3);
 assert.deepEqual(local.binding.view,local.view);
});
test('tiny defect display enlargement is bounded and preserves source/WCS pixel edges',()=>{
 const parent=sourceWindowPairScopes(index,0,entities,'owned','state').parts[0]!.binding;
 const local=sourceDefectScope(index,0,entities,'owned','state',parent,[[0.2,0.3],[0.21,0.31]],0);
 assert.equal(local.view.sourceView.display_scale,8);
 assert.deepEqual(local.view.sourceView.crop,{left:316,top:240,width:24,height:17});
 assert.deepEqual(local.binding.view,local.view);
});
for(const box of [null,[[0,0],[0,1]],[[0,0],[2,1]],[[0,0],[NaN,1]],[[0,0],[1,Infinity]]])test('defect crop rejects invalid coordinates '+JSON.stringify(box),()=>{const parent=sourceWindowPairScopes(index,0,entities,'owned','state').parts[0]!.binding;assert.throws(()=>sourceDefectScope(index,0,entities,'owned','state',parent,box,0),/SOURCE_DEFECT_BOUNDS_INVALID/);});
test('visual schema rejects reversed boxes even when optional for non-window reviews',()=>{assert.throws(()=>parseVisualReport({verdict:'fail',defects:[{...defect,source_bounds:[[0.7,0.2],[0.4,0.3]]}],checklist:[],uncertainties:[]}));});

async function fixture(localFail=false,parentFail=false){
 let calls=0,reused=0;const runtime:any={setVerificationScope(){},async reviewCadView(question:string){const q=JSON.parse(question);calls++;return report(q.review_scope,'capture-'+calls,calls===1||(q.verification_scope==='source-defect-closeup'&&localFail));},async reassessCadView(question:string,image:string){reused++;return report(JSON.parse(question).review_scope,image,parentFail);}};
 const bundle=await reviewSourceWindowPairs({runtime,index,tile:0,entities,document:'owned',snapshot:'state',sourcePath:'fixture',task:'original'});
 return {bundle,calls,reused,accepted:(b=bundle)=>sourceWindowPairsAccepted(b,index,0,entities,'owned','state','state')};
}
test('Scheduler obtains local evidence and a real whole-pair reassessment, preserving initial failure',async()=>{const f=await fixture();assert.equal(f.calls,3);assert.equal(f.reused,1);assert.equal(f.bundle.parts[0]!.initial_review?.structured?.verdict,'fail');assert.equal(f.bundle.parts[0]!.local_reviews?.length,1);assert.ok(f.accepted());});
test('passing whole-pair reassessment cannot override failed local evidence',async()=>assert.equal((await fixture(true)).accepted(),false));
test('passing local evidence cannot override failed whole pair',async()=>assert.equal((await fixture(false,true)).accepted(),false));
for(const kind of ['missing-local','wrong-crop','foreign','changed-image','lost-original']as const)test('reconciled source acceptance rejects '+kind,async()=>{const f=await fixture(),b=structuredClone(f.bundle),part=b.parts[0]!;if(kind==='missing-local')part.local_reviews=[];if(kind==='wrong-crop')part.local_reviews![0]!.scope.view.sourceView.crop.left++;if(kind==='foreign')(part.local_reviews![0]!.review.evidence as any).document='foreign';if(kind==='changed-image')(part.review.evidence as any).sha256='f'.repeat(64);if(kind==='lost-original')delete part.initial_review;assert.equal(f.accepted(b),false);});
