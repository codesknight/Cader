import test from 'node:test';import assert from 'node:assert/strict';
import {sourceDetailReviewGroups,sourceDetailGroupImageResolved,sourceDetailObservationCrop,sourceDetailCheckId,sourceDigest,reviewSourceWindowPairs,sourceWindowPairsAccepted,sourceWindowRepairParts,sourceRetainedDetailAccepted} from '@cader/profile';
import {fixtureWindowEvidence} from './source-window-fixture.js';
const source='a'.repeat(64);
function target(left=100,width=80){const crop={left,top:100,width,height:40};return{key:sourceDigest({source,crop}),source_sha256:source,crop,claims:[{report_sha256:sourceDigest({failed_crop:crop}),defects:[{type:'Synthetic old unresolved condition'}],uncertainties:[]}]};}
test('bounded groups preserve every independent obligation and are input-order stable',()=>{
 const targets=Array.from({length:49},(_,i)=>target(100+i)),groups=sourceDetailReviewGroups(targets);
 assert.equal(groups.length,3);assert.deepEqual(groups.map(g=>g.target_keys.length).sort((a,b)=>a-b),[1,24,24]);
 assert.deepEqual(groups.flatMap(g=>g.target_keys).sort(),targets.map(t=>t.key).sort());
 assert.deepEqual(sourceDetailReviewGroups([...targets].reverse()),groups);
 assert(groups.every(g=>Math.max(g.crop.width,g.crop.height)<=256));
 assert.equal(sourceDetailReviewGroups([target(),target(100,300)]).length,2,'Large original window stays exact and individual');
 assert.throws(()=>sourceDetailReviewGroups([targets[0]!,targets[0]!]),/TARGETS_INVALID/);
 assert.throws(()=>sourceDetailReviewGroups([target(),{...target(140),source_sha256:'b'.repeat(64)}]),/TARGETS_INVALID/);
});
async function fixture(mode:'pass'|'localized'|'cancel'='pass',onPending?:(bundle:unknown)=>void){
 const index:any={source:{sha256:source,width:1600,height:1600},tiles:[{owner:[0,0,1600,1600],view:[0,0,1600,1600]}]},targets=[target(),target(140)],entities:any[]=[{object_id:1,type:'AcDbLine',bounding_box:{min:[0,0,0],max:[1000,1000,0]}}],calls:any[]=[];
 const byRef=new Map<string,any>();
 const runtime:any={setVerificationScope(){},...mode==='localized'?{async reassessCadView(question:string,ref:string){const old=byRef.get(ref),q=JSON.parse(question);return{...old,structured:{...old.structured,verdict:'pass',defects:[],checklist:q.requirements.map((r:any)=>({requirement_id:r.id,status:'pass'}))}};}}:{},async reviewCadView(question:string,_s:unknown,_p:unknown,_d:unknown,view:any){
  const q=JSON.parse(question),crop=view.sourceView.crop;calls.push({question:q,view});
  const focus=q.requirements.some((r:any)=>r.id.startsWith('retained_detail_')),local=q.review_scope.source_window.defect_index!==undefined;
  if(mode==='cancel'&&focus)throw Error('fixture cancelled shared capture');
  const fail=mode==='localized'&&focus&&!local,width=2400,height=Math.round(width*crop.height/crop.width),report={review_valid:true,image_ref:'fixture-'+calls.length,evidence:{document:'owned',reference:{sha256:source},review_scope:q.review_scope,...fixtureWindowEvidence(q.review_scope),width,height,plot_frame:{crop:{left:0,top:0,width,height},world_window:view.world_window}},structured:{verdict:fail?'fail':'pass',defects:fail?[{type:'Synthetic visible local difference',source_bounds:[[.27,.35],[.32,.65]]}]:[],uncertainties:[],checklist:q.requirements.map((r:any)=>({requirement_id:r.id,status:fail?'fail':'pass'}))}};
  byRef.set(report.image_ref,report);return report;
 }};
 const snapshot=sourceDigest(entities),bundle=await reviewSourceWindowPairs({runtime,index,tile:0,entities,document:'owned',snapshot,sourcePath:'fixture-only',task:'generic diagram',requiredDetails:targets,onReview:(_r,_p,b)=>onPending?.(structuredClone(b))});
 return{index,targets,entities,calls,snapshot,bundle,accept:(b=bundle)=>sourceWindowPairsAccepted(b,index,0,entities,'owned',snapshot,snapshot,targets)};
}
test('one actual shared scoped review covers each condition without copying or synthesizing its report',async()=>{
 const f=await fixture();assert.equal(f.calls.length,3);assert.equal(f.bundle.detail_groups?.length,1);assert(f.bundle.required_details!.every(d=>d.group_key&&!d.bundle));
 const group=f.bundle.detail_groups![0]!,view=f.calls.at(-1)!.view;
 assert.deepEqual(view.sourceView.crop,{left:36,top:36,width:248,height:168});assert.equal(view.sourceView.display_scale,4);
 assert.equal(f.calls.at(-1)!.question.requirements.length,3);assert.equal(f.accept(),true);assert.equal(sourceWindowRepairParts(f.bundle).length,3);
 for(const d of f.bundle.required_details!)assert.equal(sourceRetainedDetailAccepted(d,f.index,0,f.entities,'owned',f.snapshot,f.snapshot,f.bundle),true);
 assert(group.bundle!.focus_target_keys!.includes(f.targets[0]!.key));
});
test('localized followup only checks visible conditions in its own source frame',async()=>{
 const f=await fixture('localized'),local=f.calls.find(c=>c.question.review_scope.source_window.defect_index!==undefined)!;
 assert(local);assert.equal(local.question.requirements.filter((r:any)=>r.id.startsWith('retained_detail_')).length,1);
 assert(!local.question.requirements.some((r:any)=>r.id===sourceDetailCheckId(f.targets[1]!)));
 assert.equal(f.accept(),true,'Whole original group and local actual reports still independently pass');
});
test('cancelled shared capture preserves all original obligations without inventing a report',async()=>{
 let pending:any;await assert.rejects(fixture('cancel',b=>pending=b),/fixture cancelled shared capture/);
 assert.equal(pending.required_details.length,2);assert(pending.required_details.every((d:any)=>!d.bundle));assert(!pending.detail_groups?.some((g:any)=>g.bundle));
});
for(const fault of ['condition-missing','condition-uncertain','membership','crop','dangling','no-frame','padded-density','frame-window','nested']as const)test('shared detail binding refuses '+fault,async()=>{
 const f=await fixture(),b=structuredClone(f.bundle),g=b.detail_groups![0]!,report=g.bundle!.parts[0]!.review as any;
 if(fault==='condition-missing')report.structured.checklist=report.structured.checklist.filter((r:any)=>r.requirement_id!==sourceDetailCheckId(f.targets[0]!));
 if(fault==='condition-uncertain')report.structured.checklist.find((r:any)=>r.requirement_id===sourceDetailCheckId(f.targets[0]!)).status='uncertain';
 if(fault==='membership')g.group.target_keys.pop();if(fault==='crop')g.group.crop.width++;if(fault==='dangling')b.required_details![0]!.group_key='f'.repeat(64);
 if(fault==='no-frame')delete report.evidence.plot_frame;if(fault==='padded-density'){report.evidence.width=8192;report.evidence.height=8192;report.evidence.plot_frame.crop.width=100;}
 if(fault==='frame-window')report.evidence.plot_frame.world_window[0]++;if(fault==='nested')g.bundle!.detail_groups=[structuredClone(g)];
 assert.equal(f.accept(b),false);
});
test('shared detail needs actual calibrated content density, not an enlarged source PNG',()=>{
 assert.equal(sourceDetailGroupImageResolved({width:8192,height:8192},{left:0,top:0,width:200,height:200}),false);
});

test('small fragment observation includes real neighbours but leaves original obligations untouched',()=>{
 const targets=[target(100,20),target(150,20)],before=sourceDigest(targets),view=[0,0,800,800];
 const observed=sourceDetailObservationCrop(targets[0]!.crop,view);assert.deepEqual(observed,{left:60,top:60,width:100,height:120});
 assert.equal(sourceDigest(targets),before);
 for(const group of sourceDetailReviewGroups(targets,view))for(const key of group.target_keys){const t=targets.find(t=>t.key===key)!,c=sourceDetailObservationCrop(t.crop,view);assert(group.crop.left<=c.left&&group.crop.top<=c.top&&group.crop.left+group.crop.width>=c.left+c.width&&group.crop.top+group.crop.height>=c.top+c.height);assert(Math.max(group.crop.width,group.crop.height)<=256);}
});
test('observation context clamps to source owner and never reduces a large original target',()=>{
 const crop={left:2,top:3,width:20,height:10};assert.deepEqual(sourceDetailObservationCrop(crop,[0,0,80,70]),{left:0,top:0,width:54,height:45});
 const large={left:50,top:50,width:300,height:200};assert.deepEqual(sourceDetailObservationCrop(large,[0,0,500,500]),large);
 assert.throws(()=>sourceDetailObservationCrop(crop,[10,10,100,100]),/OBSERVATION_CROP_INVALID/);
});
test('context-aware grouping preserves every condition and partitions rather than exceeding256 pixels',()=>{
 const targets=Array.from({length:49},(_,i)=>target(100+i));const groups=sourceDetailReviewGroups(targets,[0,0,1600,1600]);
 assert.deepEqual(groups.flatMap(g=>g.target_keys).sort(),targets.map(t=>t.key).sort());assert.deepEqual(sourceDetailReviewGroups([...targets].reverse(),[0,0,1600,1600]),groups);assert(groups.every(g=>Math.max(g.crop.width,g.crop.height)<=256&&g.target_keys.length<=24));
});
