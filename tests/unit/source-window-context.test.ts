import test from 'node:test';
import assert from 'node:assert/strict';
import {reviewSourceWindowPairs,sourceWindowPairsAccepted} from '@cader/profile';
import {fixtureWindowEvidence} from './source-window-fixture.js';

async function fixture(options:{outcome?:'pass'|'fail'|'uncertain';initial?:'fail'|'invalid'|'defect';neighbor?:'pass'|'uncertain'|'foreign'|'source'|'invalid';cancel?:boolean;salt?:string}={}){
 const index:any={source:{sha256:'a'.repeat(64),width:1600,height:1600},tiles:[{owner:[0,0,1600,1600],view:[0,0,1600,1600]}]},entities=[{object_id:1,bounding_box:{min:[10,10,0],max:[20,20,0]}}];
 let captures=0,reassessments=0;const scopes:string[]=[],questions:any[]=[];let pending:any;
 const report=(scope:any,id:string,verdict:string):any=>({review_valid:true,image_ref:id,evidence:{document:'owned',reference:{sha256:index.source.sha256},review_scope:scope,...fixtureWindowEvidence(scope)},structured:{verdict,defects:[],checklist:[{requirement_id:'indexed_region_fidelity',status:verdict,evidence:'Offline paired fixture'}],uncertainties:verdict==='uncertain'?['Boundary remainder not readable in this pair']:[]}});
 const runtime:any={setVerificationScope(s:string){scopes.push(s);},async reviewCadView(question:string){captures++;const q=JSON.parse(question);questions.push(q);const result=report(q.review_scope,'fixture-'+options.salt+'-'+captures,captures===1?(options.initial==='fail'?'fail':'uncertain'):options.neighbor==='uncertain'?'uncertain':'pass');if(captures===1){if(options.initial==='invalid')result.review_valid=false;if(options.initial==='defect')result.structured.defects=[{type:'actual unresolved defect',entity_ids:[]}];}if(captures===2){if(options.neighbor==='foreign')result.evidence.document='foreign';if(options.neighbor==='source')result.evidence.reference.sha256='f'.repeat(64);if(options.neighbor==='invalid')result.review_valid=false;}return result;},async reassessCadView(question:string,image:string,_signal:any,_source:any,_details:any,view:any){reassessments++;const q=JSON.parse(question);assert.equal(q.verification_scope,'independent-source-window-context-reconciliation');assert.deepEqual(q.requirements,questions[0].requirements);assert.deepEqual(q.review_scope,questions[0].review_scope);assert.deepEqual(view,q.review_scope.view);assert.equal(q.adjacent_evidence.length,1);assert.equal(q.adjacent_evidence[0].part,1);assert.equal(q.adjacent_evidence[0].report.verdict,'pass');if(options.cancel)throw Error('fixture interrupted context review');return report(q.review_scope,image,options.outcome??'pass');}};
 const bundle=await reviewSourceWindowPairs({runtime,index,tile:0,entities,document:'owned',snapshot:'state',sourcePath:'fixture',task:'Generic original source redraw',onReview:(_r,_p,b)=>{pending=structuredClone(b);}}).catch(error=>{if(!options.cancel)throw error;return pending;});
 return{bundle,captures,reassessments,scopes,accepted:(b=bundle,after='state')=>sourceWindowPairsAccepted(b,index,0,entities,'owned','state',after)};
}

test('uncertain pair reuses a passing adjacent current report and independently rechecks the same capture once',async()=>{
 const f=await fixture();assert.equal(f.captures,2);assert.equal(f.reassessments,1);assert.equal(f.bundle.parts[0].initial_context_review.structured.verdict,'uncertain');assert.equal(f.bundle.parts[0].review.image_ref,f.bundle.parts[0].initial_context_review.image_ref);assert.deepEqual(f.bundle.parts[0].context_reconciliation.neighbors.map((n:any)=>n.part),[1]);assert.equal(f.accepted(),true);
});
for(const outcome of ['uncertain','fail']as const)test('adjacent pass cannot override actual reconsideration '+outcome,async()=>assert.equal((await fixture({outcome})).accepted(),false));
for(const neighbor of ['uncertain','foreign','source','invalid']as const)test('unusable adjacent report never funds a reconsideration: '+neighbor,async()=>{const f=await fixture({neighbor});assert.equal(f.reassessments,0);assert.equal(f.accepted(),false);});
for(const initial of ['fail','invalid','defect']as const)test('context-only reconsideration does not override '+initial,async()=>{const f=await fixture({initial});assert.equal(f.reassessments,0);assert.equal(f.accepted(),false);});
test('cancelled context review keeps the original uncertainty and persisted provenance pending',async()=>{const f=await fixture({cancel:true});assert.equal(f.bundle.parts[0].review.structured.verdict,'uncertain');assert(f.bundle.parts[0].initial_context_review);assert.equal(f.accepted(),false);});
for(const fault of ['lost-original','changed-original','changed-image','changed-neighbor','missing-neighbor','foreign-scope','chained-context','native-change']as const)test('context reconciliation acceptance rejects '+fault,async()=>{
 const f=await fixture(),b=structuredClone(f.bundle),p=b.parts[0];
 if(fault==='lost-original')delete p.initial_context_review;
 if(fault==='changed-original')p.initial_context_review.structured.verdict='pass';
 if(fault==='changed-image')p.review.image_ref='other-capture';
 if(fault==='changed-neighbor')b.parts[1].review.structured.checklist[0].evidence='Changed report';
 if(fault==='missing-neighbor')p.context_reconciliation.neighbors=[];
 if(fault==='foreign-scope')p.context_reconciliation.neighbors[0].scope_id='f'.repeat(64);
 if(fault==='chained-context')b.parts[1].initial_context_review=structuredClone(p.initial_context_review);
 assert.equal(f.accepted(b,fault==='native-change'?'changed':'state'),false);
});
test('same-epoch retry scope cannot be renewed by fresh neighboring report IDs',async()=>{const a=await fixture({salt:'first'}),b=await fixture({salt:'second'});const key=(s:string[])=>s.find(k=>k.startsWith('source-context-reconciliation:'));assert.equal(key(a.scopes),key(b.scopes));assert.notEqual(a.bundle.parts[0].context_reconciliation.neighbors[0].review_sha256,b.bundle.parts[0].context_reconciliation.neighbors[0].review_sha256);});
