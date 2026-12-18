import test from 'node:test';
import assert from 'node:assert/strict';
import {pendingSourceLabelQuestions,sourceDigest} from '@cader/profile';
import {SOURCE_LABEL_REPORT_REVISION,SOURCE_LABEL_ORIENTATION_REVISION} from '@cader/dsh-adapter';

function fixture():any {
 const source='a'.repeat(64),paths='b'.repeat(64),ids=['p1','p2'],text='K1 12V';
 const reading=(id:string,rotation:number)=>({id,reading:{text,rotation,status:'clear',pure_text_region:true,exclusively_label:true},numeric_preview:{path_ids:[...ids]}});
 const proposal={ids,bounds:[11,11,29,89],text,rotation:90};
 const evidence={contract:'cader-source-label-observation/1',method:'source-label-source-region/5',report_schema_revision:SOURCE_LABEL_REPORT_REVISION,orientation_revision:SOURCE_LABEL_ORIENTATION_REVISION,source_sha256:source,proposal_sha256:sourceDigest(proposal),quality_accepted:false,region_binding:{source_sha256:source,bounds:proposal.bounds,paths_sha256:paths,path_count:2},attempts:[reading('new-a',90),reading('new-b',90)]};
 return {source_sha256:source,source_label_confirmations:[],source_label_rejections:[{source_sha256:source,evidence:{...evidence,region_binding:{...evidence.region_binding,bounds:[10,10,30,90]},attempts:[reading('old-a',0),reading('old-b',90)]}}],source_label_revisions:[{contract:'cader-source-label-revision/1',source_sha256:source,proposal,target:{kind:'text',text},evidence,complete:true,quality_accepted:false,native_snapshot_sha256:'c'.repeat(64)}]};
}

test('completed bound model repair retires only its old orientation question without fabricating a user fact',()=>{
 const work=fixture(),before=structuredClone(work);
 assert.deepEqual(pendingSourceLabelQuestions(work),[]);
 assert.deepEqual(work,before,'Question rendering cannot rewrite old rejections or create confirmations');
});

for(const fault of ['incomplete','unknown','missing-native-proof','foreign-source','different-members','changed-paths','far-box','stale-schema','one-reader','same-reader','uncertain-reader','impure-reader','rotation-disagreement','literal-disagreement','proposal-digest','target-text','old-literal-conflict','missing-bound-box','nonfinite-old-box','inverted-new-box','foreign-evidence-source','nonnative-id','accepted-revision']as const)test('completed model repair cannot hide an unresolved source question: '+fault,()=>{
 const work=fixture(),r=work.source_label_revisions[0],e=r.evidence;
 if(fault==='incomplete')r.complete=false;
 if(fault==='unknown')r.unknown=true;
 if(fault==='missing-native-proof')delete r.native_snapshot_sha256;
 if(fault==='foreign-source')r.source_sha256='d'.repeat(64);
 if(fault==='different-members')r.proposal.ids=['foreign'];
 if(fault==='changed-paths')e.region_binding.paths_sha256='d'.repeat(64);
 if(fault==='far-box')r.proposal.bounds=[100,100,120,180];
 if(fault==='stale-schema')e.orientation_revision='obsolete';
 if(fault==='one-reader')e.attempts.pop();
 if(fault==='same-reader')e.attempts[1].id=e.attempts[0].id;
 if(fault==='uncertain-reader')e.attempts[0].reading.status='uncertain';
 if(fault==='impure-reader')e.attempts[0].reading.pure_text_region=false;
 if(fault==='rotation-disagreement')e.attempts[0].reading.rotation=0;
 if(fault==='literal-disagreement')e.attempts[0].reading.text='K1 13V';
 if(fault==='proposal-digest')e.proposal_sha256='d'.repeat(64);
 if(fault==='target-text')r.target.text='K1 13V';
 if(fault==='old-literal-conflict')work.source_label_rejections[0].evidence.attempts[0].reading.text='K1 13V';
 if(fault==='missing-bound-box')delete e.region_binding.bounds;
 if(fault==='nonfinite-old-box')work.source_label_rejections[0].evidence.region_binding.bounds[0]=NaN;
 if(fault==='inverted-new-box'){r.proposal.bounds=[29,11,11,89];e.proposal_sha256=sourceDigest(r.proposal);}
 if(fault==='foreign-evidence-source')e.source_sha256='d'.repeat(64);
 if(fault==='nonnative-id'){r.proposal.ids=[1,2];e.proposal_sha256=sourceDigest(r.proposal);}
 if(fault==='accepted-revision')r.quality_accepted=true;
 assert.equal(pendingSourceLabelQuestions(work).length,1);
 assert.equal(work.source_label_confirmations.length,0);
});
