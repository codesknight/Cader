import test from 'node:test';import assert from 'node:assert/strict';
import {scopedSourceUserFacts,sourceDigest,reviewSourceWindowPairs,sourceWindowPairsAccepted,sourceDetailState,sourceDetailNativeHash,sourceDetailObservationCrop} from '@cader/profile';
import {labelFact,geometryFact} from './source-user-fact-fixture.js';import {fixtureWindowEvidence} from './source-window-fixture.js';
const source='a'.repeat(64),crop={left:50,top:50,width:40,height:40};
const work=()=>({source_sha256:source,source_label_confirmations:[labelFact(source,[55,55,65,65])],source_geometry_confirmations:[geometryFact(source,[70,70,80,80])]});
test('only validated visible user facts are assembled; no CAD or quality authority is granted',()=>{
 const w=work(),raw=sourceDigest(w),facts=scopedSourceUserFacts(w,source,crop)!;assert.equal(facts.labels[0]!.text,'R1');assert.equal(facts.geometry[0]!.classification,'nonliteral-graphic');assert.equal(facts.quality_accepted,false);assert.doesNotMatch(JSON.stringify(facts),/raw_input|manifest_sha256|task_id/);
 facts.labels[0]!.bounds[0]=0;facts.crop.left=0;assert.equal(sourceDigest(w),raw);
 assert.equal(scopedSourceUserFacts(w,source,{left:0,top:0,width:10,height:10}),undefined);
 const changed=work();changed.source_label_confirmations[0]!.text='invented';assert.throws(()=>scopedSourceUserFacts(changed,source,crop),/CONFIRMATION_INVALID/);assert.throws(()=>scopedSourceUserFacts(w,'d'.repeat(64),crop),/SOURCE_USER_FACT_SOURCE_CHANGED/);
});
test('superseded receipts stay historical while only the current literal enters a new scope',()=>{
 const w=work(),first=w.source_label_confirmations[0]!,next=labelFact(source,first.bounds,'R2',first.receipt_id);w.source_label_confirmations.push(next);const facts=scopedSourceUserFacts(w,source,crop)!;assert.deepEqual(facts.labels.map(f=>f.text),['R2']);assert.equal(w.source_label_confirmations[0]!.text,'R1');
});
test('pair and required-closeup questions carry actual scoped facts and stale fact context cannot be accepted',async()=>{
 const w=work(),index:any={source:{sha256:source,width:200,height:200},tiles:[{owner:[0,0,200,200],view:[0,0,200,200]}]},entities:any[]=[],snapshot=sourceDigest(entities),questions:any[]=[];
 const runtime:any={setVerificationScope(){},async reviewCadView(question:string){const q=JSON.parse(question);questions.push(q);return{review_valid:true,image_ref:'fixture',evidence:{document:'owned',reference:{sha256:source},review_scope:q.review_scope,...fixtureWindowEvidence(q.review_scope)},structured:{verdict:'pass',defects:[],uncertainties:[],checklist:q.requirements.map((r:any)=>({requirement_id:r.id,status:'pass'}))}};}};
 const target={key:sourceDigest({source,crop}),source_sha256:source,crop,claims:[{report_sha256:'f'.repeat(64),defects:[],uncertainties:['Synthetic pending source question']}]};
 const bundle=await reviewSourceWindowPairs({runtime,index,tile:0,entities,document:'owned',snapshot,sourcePath:'fixture',task:'generic drawing',requiredDetails:[target],sourceUserFacts:w});
 assert.equal(questions.length,2);assert(questions.every(q=>q.source_user_facts),'Every current source/CAD question must carry its validated scoped user facts');assert(questions.every(q=>q.source_user_facts.labels[0].text==='R1'));assert(questions.every(q=>q.source_user_facts.geometry[0].classification==='nonliteral-graphic'));
 assert.equal(sourceWindowPairsAccepted(bundle,index,0,entities,'owned',snapshot,snapshot,[target],w),true);assert.equal(sourceWindowPairsAccepted(bundle,index,0,entities,'owned',snapshot,snapshot,[target]),false);
 const changed=work(),first=changed.source_label_confirmations[0]!;changed.source_label_confirmations.push(labelFact(source,first.bounds,'R2',first.receipt_id));assert.equal(sourceWindowPairsAccepted(bundle,index,0,entities,'owned',snapshot,snapshot,[target],changed),false);
});
test('a changed scoped user fact invalidates a detail resolution even when Native records are unchanged',()=>{
 const w=work(),index:any={source:{sha256:source,width:200,height:200},tiles:[{owner:[0,0,200,200],view:[0,0,200,200]}]},target={key:sourceDigest({source,crop}),source_sha256:source,crop,claims:[{report_sha256:'f'.repeat(64),defects:[],uncertainties:[]}]},observation_crop=sourceDetailObservationCrop(crop,index.tiles[0].view),native=sourceDetailNativeHash(index,0,observation_crop,[],'owned'),resolution={key:target.key,claims_sha256:sourceDigest(target.claims),document:'owned',native_detail_sha256:native,review_bundle_sha256:'d'.repeat(64),observation_crop,source_user_facts_sha256:scopedSourceUserFacts(w,source,observation_crop)!.sha256};
 assert.equal(sourceDetailState(index,0,[],[resolution],[],'owned',[target],w).pending.length,0);
 const outside=work();outside.source_label_confirmations.push(labelFact(source,[15,15,25,25]));
 assert.equal(scopedSourceUserFacts(outside,source,crop)!.sha256,scopedSourceUserFacts(w,source,crop)!.sha256,'The new fact lies outside the original target');
 assert.equal(sourceDetailState(index,0,[],[resolution],[],'owned',[target],outside).pending.length,1,'Context facts remain part of the actual interpretation evidence');
 const first=w.source_label_confirmations[0]!;w.source_label_confirmations.push(labelFact(source,first.bounds,'R2',first.receipt_id));assert.equal(sourceDetailState(index,0,[],[resolution],[],'owned',[target],w).pending.length,1);
});
