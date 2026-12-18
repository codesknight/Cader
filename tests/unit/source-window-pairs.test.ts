import test from 'node:test';
import assert from 'node:assert/strict';
import {reviewSourceWindowPairs,sourceWindowPairsAccepted} from '@cader/profile';
import {fixtureWindowEvidence} from './source-window-fixture.js';

async function fixture(){
 const index:any={source:{sha256:'a'.repeat(64),width:1600,height:1600},tiles:[{owner:[0,0,1600,1600],view:[0,0,1600,1600]}]},entities=[{object_id:1,bounding_box:{min:[10,10,0],max:[20,20,0]}}];let calls=0;
 const runtime:any={setVerificationScope(){},async reviewCadView(question:string,_signal:unknown,_path:unknown,_details:unknown,view:any){calls++;assert.equal(view.details,undefined,'Each model sees only one pair');const q=JSON.parse(question);return {review_valid:true,image_ref:'actual-model-fixture-'+calls,evidence:{document:'owned',reference:{sha256:index.source.sha256},review_scope:q.review_scope,...fixtureWindowEvidence(q.review_scope)},structured:{verdict:'pass',checklist:[{requirement_id:'indexed_region_fidelity',status:'pass'}]}};}};
 const bundle=await reviewSourceWindowPairs({runtime,index,tile:0,entities,document:'owned',snapshot:'state',sourcePath:'fixture',task:'generic source fidelity'});
 return {index,entities,bundle,calls,accepted:(b=bundle,after='state')=>sourceWindowPairsAccepted(b,index,0,entities,'owned','state',after)};
}
test('Scheduler conjoins independently bound source/CAD pairs without synthesizing a model verdict',async()=>{const f=await fixture();assert.equal(f.calls,2);assert.ok(f.accepted());assert.equal('structured'in f.bundle,false);assert.equal('image_ref'in f.bundle,false);assert.ok(f.bundle.parts.every(p=>p.scope.source_window&&!p.scope.view.details));});
for(const kind of ['missing','uncertain','foreign','source','snapshot','resolution']as const)test('independent pair conjunction rejects '+kind,async()=>{const f=await fixture(),b=structuredClone(f.bundle);if(kind==='missing')b.parts.pop();if(kind==='uncertain')b.parts[1]!.review.structured!.verdict='uncertain';if(kind==='foreign')(b.parts[1]!.review.evidence as any).document='other';if(kind==='source')(b.parts[1]!.review.evidence as any).reference.sha256='f'.repeat(64);if(kind==='snapshot'){assert.equal(f.accepted(b,'changed'),false);return;}if(kind==='resolution'){(b.parts[1]!.review.evidence as any).width=640;(b.parts[1]!.review.evidence as any).height=480;}assert.equal(f.accepted(b),false);});
