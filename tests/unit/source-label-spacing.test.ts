import test from 'node:test';import assert from 'node:assert/strict';
import {sameObservedSourceLiteral,SOURCE_LABEL_REPORT_REVISION,SOURCE_LABEL_ORIENTATION_REVISION} from '@cader/dsh-adapter';
import {pendingSourceLabelQuestions} from '@cader/profile';

test('only consecutive ASCII space count is presentation-equivalent',()=>{
 assert.equal(sameObservedSourceLiteral('10P/10P 100/1A','10P/10P  100/1A'),true);
 for(const [a,b] of [['0.2S','0.25'],['10kΩ','10KΩ'],['1µF','1mF'],['+1','-1'],['A B','AB'],['A B','A\tB'],['A B','A\u00a0B'],['A B','A\nB'],['A B',' A B'],['',''],[null,null]])assert.equal(sameObservedSourceLiteral(a,b),false,JSON.stringify([a,b]));
});
function questionFixture(){
 const evidence:any={method:'source-label-source-region/5',report_schema_revision:SOURCE_LABEL_REPORT_REVISION,orientation_revision:SOURCE_LABEL_ORIENTATION_REVISION,region_binding:{bounds:[10,10,30,20]},attempts:['a','b'].map((id,n)=>({id,reading:{status:'clear',text:n?'10P/10P  100/1A':'10P/10P 100/1A',rotation:0,pure_text_region:true,exclusively_label:true}}))};
 const work:any={source_sha256:'a'.repeat(64),index_sha256:'b'.repeat(64),source_label_rejections:[{source_sha256:'a'.repeat(64),evidence}],source_label_confirmations:[]};return {work,evidence};
}
test('historical spacing-only disagreement does not create a user fact or erase raw rejection',()=>{
 const {work}=questionFixture(),raw=JSON.stringify(work);assert.deepEqual(pendingSourceLabelQuestions(work),[]);assert.equal(JSON.stringify(work),raw);assert.equal(work.source_label_confirmations.length,0);
});
for(const fault of ['value','direction','uncertain','legacy','zero-gap']as const)test('genuine or unproven source disagreement still requires clarification: '+fault,()=>{
 const {work,evidence}=questionFixture();if(fault==='value')evidence.attempts[1].reading.text='10P/10P 200/1A';if(fault==='direction')evidence.attempts[1].reading.rotation=90;if(fault==='uncertain')evidence.attempts[1].reading.status='uncertain';if(fault==='legacy')delete evidence.report_schema_revision;if(fault==='zero-gap')evidence.attempts[1].reading.text='10P/10P100/1A';
 assert.equal(pendingSourceLabelQuestions(work).length,1);
});
