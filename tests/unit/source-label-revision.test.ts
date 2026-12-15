import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtemp,readFile} from 'node:fs/promises';
import {resolve} from 'node:path';
import {sourceLabelRegionBinding,sourceLabelOrientationContext,SOURCE_LABEL_CONTEXT_REVISION,SOURCE_LABEL_ORIENTATION_REVISION} from '@cader/dsh-adapter';
import {assertSourceLabelEvidence,sourceLabelSpacingRecheck} from '@cader/profile';
import {createSourceWorklist,sourceItemOperation,sourceDigest,sourceLabelCandidate,sourceLabelGroup,prepareSourceLabelRevision,reconcileSourceBatch,verifySourceCheckpoint,finalizeSourceLabelRevision,reconcileKnownSourceCheckpoint} from '@cader/profile';

function fixture(){
 const paths=Array.from({length:3},(_,i)=>({id:'p'+i,kind:'path',status:'proposal',bounds:[10+i*10,10,15+i*10,20],points:[[10+i*10,10],[15+i*10,20]],closed:false,pixel_length:12,stroke_width:1})),index:any={version:1,source:{sha256:'a'.repeat(64),width:100,height:100},engine:{coordinate_system:'original-pixels-top-left-y-down'},coverage:{},semantics:'not_verified',quality_accepted:false,tiles:[{owner:[0,0,50,100],view:[0,0,60,100]},{owner:[50,0,100,100],view:[40,0,100,100]}],items:paths},work=createSourceWorklist(index,'immutable-original');
 const entities=paths.map((p,i)=>{const state=work.items[p.id]!;Object.assign(state,{status:'committed',entity_ids:[i+1],operation_ids:['original-'+i]});const a:any=sourceItemOperation(index,p as any,state).arguments;return {object_id:i+1,type:'AcDb2dPolyline',coordinates:a.points.flat(),coordinate_dimension:3,constant_width:a.width,normal:[0,0,1],elevation:0,closed:a.closed,bulges:a.points.map(()=>0)};});
 const proposal:any={ids:['p0','p1'],bounds:[9,9,26,21],text:'10kΩ',rotation:0};
 const evidence:any={contract:'cader-source-label-observation/1',source_sha256:index.source.sha256,proposal_sha256:sourceDigest(proposal),quality_accepted:false,attempts:['first','second'].map(id=>({id,reading:{status:'clear',text:'10kΩ',rotation:0,exclusively_label:true,evidence:'Independently observed exact glyphs'},view:{crop:{left:8,top:8,width:20,height:15},display_scale:8}}))};
 const prepare=(native:any[]=entities,capacity=3)=>prepareSourceLabelRevision(index,work,proposal,evidence,undefined,native,'group-root',0,capacity);
 const ack=(i:number,kind='ok')=>{const leaf=work.active_batch!.label_operations![i]!,create=leaf.tool.endsWith('__draw_text'),id=leaf.arguments.object_id;return {operation_id:'ack-'+i,tool_call_id:'group-root:patch:'+i,tool:leaf.tool,outcome:kind==='unknown'?'unknown':'committed',created_entity_ids:create?[8]:[],request_arguments_sha256:work.active_batch!.arguments_sha256[i],execution_receipt:{status:'succeeded',native_acknowledged:true,affected_entities:{complete:true,created:create?['8']:[],deleted:create?[]:[String(id)],modified:[]}}}as any;};
 const textNative=()=>{const r=work.pending_source_label!,a:any=sourceItemOperation(index,r.target,r.target_state).arguments;return {object_id:8,type:'AcDbText',text_string:a.text,rotation_radians:0,bounding_box:{min:[a.fit_box[0],a.fit_box[1],0],max:[a.fit_box[2],a.fit_box[3],0]}};};
 return {index,work,entities,proposal,evidence,prepare,ack,textNative};
}

test('new report-format clear votes alone cannot compile a destructive label migration',()=>{
 const f=fixture();f.evidence.report_schema_revision='clear-without-relocation/3';
 assert.throws(()=>f.prepare(),/SOURCE_LABEL_REGION_INK_PROOF_REQUIRED/);assert.equal(f.work.active_batch,undefined);assert.equal(f.work.pending_source_label,undefined);
});

for(const fault of ['none','case','unit','reader','duplicate-reader','diagram','source','proposal','native','capacity','foreign','outside']as const)test('group label preflight refuses unsupported source/Native authority: '+fault,()=>{
 const f=fixture();let capacity=3;
 if(fault==='case')f.evidence.attempts[1].reading.text='10KΩ';if(fault==='unit')f.evidence.attempts[1].reading.text='10kV';if(fault==='reader')f.evidence.attempts[1].reading.status='uncertain';if(fault==='duplicate-reader')f.evidence.attempts[1].id='first';if(fault==='diagram')f.evidence.attempts[1].reading.exclusively_label=false;if(fault==='source')f.evidence.source_sha256='b'.repeat(64);if(fault==='proposal')f.evidence.proposal_sha256='b'.repeat(64);if(fault==='native')f.entities[0]!.constant_width++;if(fault==='capacity')capacity=2;if(fault==='foreign')f.proposal.ids[1]='foreign';if(fault==='outside')f.proposal.bounds=[0,0,4,4];
 if(fault==='none'){assert.equal(f.prepare(f.entities,capacity).operations.length,3);assert.equal(f.work.pending_source_label!.quality_accepted,false);}else{assert.throws(()=>f.prepare(f.entities,capacity),/SOURCE_LABEL_/);assert.equal(f.work.active_batch,undefined);assert.equal(f.work.pending_source_label,undefined);}
});

for(const prefix of [0,1,2,3])test('group known prefix '+prefix+' preserves Native truth and resumes only missing leaves',async()=>{
 const f=fixture(),before=sourceDigest(f.index),other=sourceDigest(f.work.items.p2),oldStates=sourceDigest(f.work.items);f.prepare();const ops=Array.from({length:prefix},(_,i)=>f.ack(i));reconcileSourceBatch(f.work,ops);reconcileSourceBatch(f.work,ops);
 const current=[...f.entities.filter(e=>!f.work.pending_source_label!.deleted_entity_ids.includes(e.object_id)),...prefix?[f.textNative()]:[]];assert.equal(verifySourceCheckpoint(f.index,f.work,current).ok,true);assert.equal(sourceDigest(f.index),before);assert.equal(sourceDigest(f.work.items),oldStates,'Active old hypotheses stay immutable until complete receipt migration');
 if(prefix<3){f.work.active_batch=null;const rest=f.prepare(current,3-prefix);assert.equal(rest.operations.length,3-prefix);assert.equal(rest.operations.some(o=>o.tool.endsWith('__draw_text')),prefix===0);return;}
 const directory=await mkdtemp(resolve('.cader/tests/label-migration-')),migration=await finalizeSourceLabelRevision(f.index,f.work,current,directory);assert.equal(migration.prior.length,2);assert.equal(migration.quality_accepted,false);assert.equal(f.index.items.length,2);assert.equal(sourceDigest(f.work.items.p2),other);assert.equal(f.work.items.p0,undefined);assert.equal(f.work.items.p1,undefined);assert.equal(f.work.pending_source_label,undefined);assert.equal(verifySourceCheckpoint(f.index,f.work,current).ok,true);assert.deepEqual(f.work.pending_review_ids,[migration.target.id]);assert.equal(f.work.items[migration.target.id]!.status,'committed');assert.equal(sourceDigest(JSON.parse(await readFile(f.work.index_path,'utf8'))),f.work.index_sha256);assert.equal(migration.parent_index_sha256,before);
});

for(const fault of ['unknown','hash','wrong-delete','duplicate','missing-completeness']as const)test('group receipt '+fault+' cannot promote or replay a partial migration',()=>{
 const f=fixture();f.prepare();const op=f.ack(0,fault==='unknown'?'unknown':'ok');if(fault==='hash')op.request_arguments_sha256='bad';if(fault==='wrong-delete'){op.execution_receipt.affected_entities.created=[];op.execution_receipt.affected_entities.deleted=['2'];}if(fault==='missing-completeness')delete op.execution_receipt.affected_entities.complete;
 if(fault==='unknown')reconcileSourceBatch(f.work,[op]);else assert.throws(()=>reconcileSourceBatch(f.work,fault==='duplicate'?[op,{...op,operation_id:'duplicate'}]:[op]),/SOURCE_LABEL_/);
 assert.equal(f.work.pending_source_label!.unknown,true);assert.equal(f.work.pending_source_label!.complete,false);assert.throws(()=>verifySourceCheckpoint(f.index,f.work,f.entities),/SOURCE_LABEL_/);
});

test('group cannot be finalized while its acknowledged new TEXT is missing or literal changed',async()=>{
 const f=fixture();f.prepare();reconcileSourceBatch(f.work,[f.ack(0),f.ack(1),f.ack(2)]);const directory=await mkdtemp(resolve('.cader/tests/label-bad-final-'));
 await assert.rejects(finalizeSourceLabelRevision(f.index,f.work,[f.entities[2]!],directory),/SOURCE_LABEL_FINAL_NATIVE_MISMATCH/);const wrong={...f.textNative(),text_string:'100kΩ'};await assert.rejects(finalizeSourceLabelRevision(f.index,f.work,[f.entities[2]!,wrong],directory),/SOURCE_LABEL_FINAL_NATIVE_MISMATCH/);assert.equal(f.work.items.p0!.entity_ids[0],1);assert.equal(f.work.source_label_revisions,undefined);
});

test('a stale source checkpoint reconciles only the exact acknowledged label prefix from its journal',()=>{
 const f=fixture();f.prepare();const created=f.ack(0),previous:any={operation_id:'previous',tool:'fork_checkpoint',outcome:'committed'},native=[...f.entities,f.textNative()];
 const proof=reconcileKnownSourceCheckpoint(f.index,f.work,['previous'],[previous,created],native);assert.equal(proof.native.ok,true);assert.equal(f.work.pending_source_label!.created_entity_id,8);assert.equal(f.work.pending_source_label!.complete,false);assert.deepEqual(f.work.items.p0!.entity_ids,[1]);
});

for(const fault of ['proposal','target','prior','deleted','collision','owner']as const)test('persisted group projection rejects '+fault+' drift before continuation',()=>{
 const f=fixture();f.prepare();const r=f.work.pending_source_label!;if(fault==='proposal')r.proposal.text='10KΩ';if(fault==='target')r.target.text='100kΩ';if(fault==='prior')r.prior[0]!.state.operation_ids=['tampered'];if(fault==='deleted')r.deleted_entity_ids=[3];if(fault==='collision')r.created_entity_id=3;if(fault==='owner')r.target.owner_point=[75,50];
 assert.throws(()=>verifySourceCheckpoint(f.index,f.work,f.entities),/SOURCE_LABEL_/);
});

for(const prefix of [0,1,3])test('label inherits an imported parent owner across overlapping views, prefix '+prefix,async()=>{
 const f=fixture();f.index.tiles[1].view=[0,0,100,100];for(const i of f.index.items.slice(0,2))i.owner_point=[55,50];f.work.index_sha256=sourceDigest(f.index);
 assert.ok((f.proposal.bounds[0]+f.proposal.bounds[2])/2<50);
 const target=sourceLabelCandidate(f.index,f.work,f.proposal).target;assert.deepEqual(target.owner_point,[55,50]);assert.ok(target.owner_point![0]>=50);
 f.prepare();reconcileSourceBatch(f.work,Array.from({length:prefix},(_,i)=>f.ack(i)));const current=[...f.entities.filter(e=>!f.work.pending_source_label!.deleted_entity_ids.includes(e.object_id)),...prefix?[f.textNative()]:[]];
 assert.equal(verifySourceCheckpoint(f.index,f.work,current).ok,true);
 if(prefix<3){f.work.active_batch=null;assert.equal(f.prepare(current,3-prefix).operations.length,3-prefix);return;}
 await finalizeSourceLabelRevision(f.index,f.work,current,await mkdtemp(resolve('.cader/tests/label-inherited-owner-')));assert.deepEqual(f.index.items.find((i:any)=>i.kind==='text').owner_point,[55,50]);assert.equal(verifySourceCheckpoint(f.index,f.work,current).ok,true);
});

test('owner inheritance cannot move a label outside its parent perception view',()=>{
 const f=fixture();for(const i of f.index.items.slice(0,2))i.owner_point=[55,50];f.work.index_sha256=sourceDigest(f.index);
 assert.throws(()=>sourceLabelCandidate(f.index,f.work,f.proposal),/SOURCE_LABEL_TARGET_OUTSIDE_OWNER_VIEW/);assert.equal(f.work.active_batch,undefined);
});

test('complete label membership cannot omit a contained fragment from another owner',()=>{
 const f=fixture();Object.assign(f.index.items[2],{bounds:[11,11,14,19],points:[[11,11],[14,19]],owner_point:[75,50]});f.work.index_sha256=sourceDigest(f.index);
 assert.throws(()=>sourceLabelCandidate(f.index,f.work,f.proposal),/SOURCE_LABEL_GROUP_INCOMPLETE/);
});

function crossOwnerFixture(){
 const f=fixture();f.index.tiles[1].view=[0,0,100,100];f.index.items[1].owner_point=[55,50];f.work.index_sha256=sourceDigest(f.index);return f;
}

test('label lookup returns complete cross-owner membership and dispatch uses the identical group',()=>{
 const f=crossOwnerFixture(),scope={tile:0,crop:{left:10,top:10,width:10,height:10},source_ids:['p0']};
 const original=sourceDigest(f.index),items=sourceLabelGroup(f.index,f.work,f.proposal.bounds,scope);
 assert.deepEqual(items.map(i=>i.id),f.proposal.ids);assert.equal(sourceDigest(f.index),original);assert.equal(sourceLabelCandidate(f.index,f.work,f.proposal,scope).paths.length,2);assert.equal(f.prepare().operations.length,3);
 assert.deepEqual(f.work.pending_source_label!.prior[1]!.item.owner_point,[55,50]);assert.equal(f.work.pending_source_label!.quality_accepted,false);
});

for(const prefix of [0,1,2,3])test('cross-owner label known ACK prefix '+prefix+' resumes without replay and retains both origins',async()=>{
 const f=crossOwnerFixture();f.prepare();reconcileSourceBatch(f.work,Array.from({length:prefix},(_,i)=>f.ack(i)));
 const current=[...f.entities.filter(e=>!f.work.pending_source_label!.deleted_entity_ids.includes(e.object_id)),...prefix?[f.textNative()]:[]];assert.equal(verifySourceCheckpoint(f.index,f.work,current).ok,true);
 if(prefix<3){f.work.active_batch=null;assert.equal(f.prepare(current,3-prefix).operations.length,3-prefix);return;}
 const migration=await finalizeSourceLabelRevision(f.index,f.work,current,await mkdtemp(resolve('.cader/tests/label-cross-owner-')));assert.deepEqual(migration.prior.map(p=>p.item.owner_point),[undefined,[55,50]]);assert.equal(verifySourceCheckpoint(f.index,f.work,current).ok,true);assert.equal(migration.quality_accepted,false);
});

for(const fault of ['outside-owner-view','unknown','pending','missing-anchor']as const)test('complete cross-owner lookup refuses '+fault+' before any mutation',()=>{
 const f=crossOwnerFixture(),scope={tile:0,crop:{left:10,top:10,width:10,height:10},source_ids:['p0']};
 if(fault==='outside-owner-view'){f.index.tiles[1].view=[40,0,100,100];f.work.index_sha256=sourceDigest(f.index);}
 if(fault==='unknown')f.work.items.p1!.status='unknown';
 if(fault==='pending')f.work.items.p1!.pending_path_revision={} as any;
 if(fault==='missing-anchor')scope.source_ids=['p2'];
 assert.throws(()=>sourceLabelGroup(f.index,f.work,f.proposal.bounds,scope));assert.equal(f.work.active_batch,undefined);assert.equal(f.work.pending_source_label,undefined);
});

test('legacy same-owner labels retain their exact target projection without an added anchor',()=>{
 const f=fixture();assert.equal(sourceLabelCandidate(f.index,f.work,f.proposal).target.owner_point,undefined);
});

test('a complete label may expand a tight defect crop while retaining an owned reported fragment',()=>{
 const f=fixture(),scope={tile:0,crop:{left:12,top:11,width:10,height:7},source_ids:['p0']};
 assert.equal(sourceLabelCandidate(f.index,f.work,f.proposal,scope).paths.length,2);
 for(const bad of [{...scope,source_ids:['p2']},{...scope,crop:{left:35,top:30,width:5,height:5}},{...scope,tile:1}])assert.throws(()=>sourceLabelCandidate(f.index,f.work,f.proposal,bad),/SOURCE_LABEL_OUTSIDE_REPAIR_SCOPE/);
 assert.throws(()=>sourceLabelCandidate(f.index,f.work,{...f.proposal,ids:['p0','p1','p2'],bounds:[9,9,70,21]},scope),/SOURCE_LABEL_OUTSIDE_REPAIR_SCOPE/);
});

test('one complete glyph path uses the same two-reader proof, Native prefix and immutable index migration',async()=>{
 const f=fixture();Object.assign(f.proposal,{ids:['p0'],bounds:[9,9,16,21],text:'3'});f.evidence.proposal_sha256=sourceDigest(f.proposal);for(const a of f.evidence.attempts)a.reading.text='3';
 assert.equal(f.prepare(f.entities,2).operations.length,2);reconcileSourceBatch(f.work,[f.ack(0),f.ack(1)]);const current=[f.entities[1]!,f.entities[2]!,f.textNative()];assert.equal(verifySourceCheckpoint(f.index,f.work,current).ok,true);
 const migration=await finalizeSourceLabelRevision(f.index,f.work,current,await mkdtemp(resolve('.cader/tests/label-single-glyph-')));assert.equal(migration.prior.length,1);assert.equal(f.index.items.length,3);assert.equal(f.work.items.p0,undefined);assert.deepEqual(f.work.items.p1!.entity_ids,[2]);assert.equal(migration.quality_accepted,false);
});

for(const fault of ['none','paths','bounds','pure','orientation','missing-view','crop','preview','literal','duplicate','mixed','no-paths']as const)test('damaged owned label region still requires bound independent source evidence: '+fault,()=>{
 const f=fixture(),paths=f.proposal.ids.map((id:string)=>f.index.items.find((i:any)=>i.id===id));f.evidence.method='source-label-pure-region/4';f.evidence.region_binding=sourceLabelRegionBinding(f.index.source.sha256,f.proposal,paths);
 f.evidence.attempts=f.evidence.attempts.map((a:any,i:number)=>{const b=f.proposal.bounds,pad=i===0?3:1,crop={left:b[0]-pad,top:b[1]-pad,width:b[2]-b[0]+2*pad,height:b[3]-b[1]+2*pad};return {...a,view:{crop,display_scale:8},reading:{...a.reading,pure_text_region:true,orientation_view:'BASE',baseline_direction:'right'},numeric_preview:{source_sha256:f.index.source.sha256,paths_sha256:sourceDigest(paths),path_ids:paths.map((p:any)=>p.id)}};});
 if(fault==='paths')f.evidence.region_binding.paths_sha256='e'.repeat(64);if(fault==='bounds')f.evidence.region_binding.bounds[0]--;if(fault==='pure')f.evidence.attempts[1].reading.pure_text_region=false;if(fault==='orientation')f.evidence.attempts[1].reading.baseline_direction='up';if(fault==='missing-view'){f.evidence.attempts[1].reading.orientation_view='READING_90';f.evidence.attempts[1].reading.baseline_direction='down';}if(fault==='crop')f.evidence.attempts[1].view.crop.left--;if(fault==='preview')f.evidence.attempts[0].numeric_preview.paths_sha256='e'.repeat(64);if(fault==='literal')f.evidence.attempts[1].reading.text='10KΩ';if(fault==='duplicate')f.evidence.attempts[1].id=f.evidence.attempts[0].id;if(fault==='mixed')f.evidence.attempts[0].reading.status='reject';if(fault==='no-paths')f.evidence.region_binding=undefined;
 if(fault==='none'){assert.equal(f.prepare().operations.length,3);assert.equal(f.work.pending_source_label!.evidence.method,'source-label-pure-region/4');assert.equal(f.work.pending_source_label!.quality_accepted,false);}else{assert.throws(()=>f.prepare(),/SOURCE_LABEL_/);assert.equal(f.work.pending_source_label,undefined);assert.equal(f.work.active_batch,undefined);}
});

for(const visible of [false,true,undefined])test('source-only region evidence never reuses numeric images as reader input: '+visible,()=>{
 const f=fixture(),paths=f.proposal.ids.map((id:string)=>f.index.items.find((i:any)=>i.id===id));f.evidence.method='source-label-source-region/5';f.evidence.region_binding=sourceLabelRegionBinding(f.index.source.sha256,f.proposal,paths);
 f.evidence.attempts=f.evidence.attempts.map((a:any,i:number)=>{const b=f.proposal.bounds,pad=i===0?3:1;return {...a,view:{crop:{left:b[0]-pad,top:b[1]-pad,width:b[2]-b[0]+2*pad,height:b[3]-b[1]+2*pad},display_scale:8},reading:{...a.reading,pure_text_region:true,orientation_view:'BASE',baseline_direction:'right'},numeric_preview:{source_sha256:f.index.source.sha256,paths_sha256:sourceDigest(paths),path_ids:paths.map((p:any)=>p.id),supplied_to_reader:visible}};});
 if(visible===false){assert.equal(f.prepare().operations.length,3);assert.equal(f.work.pending_source_label!.quality_accepted,false);}else assert.throws(()=>f.prepare(),/SOURCE_LABEL_REGION_PROOF_REQUIRED/);
});

for(const fault of ['relocation','unknown-version','bad-attempts'])test('canonical clear evidence cannot retain contradictory localization metadata: '+fault,()=>{
 const f=fixture();f.evidence.report_schema_revision=fault==='unknown-version'?'future/999':'clear-without-relocation/3';
 if(fault==='relocation')f.evidence.attempts[0].reading.candidates=[{bounds:[0,0,1,1],text:'OTHER',rotation:0}];
 if(fault==='bad-attempts')f.evidence.attempts={};
 assert.throws(()=>f.prepare(),/SOURCE_LABEL_INDEPENDENT_PROOF_REQUIRED/);assert.equal(f.work.pending_source_label,undefined);assert.equal(f.work.active_batch,undefined);
});

for(const fault of ['none','unknown-revision','opposite-view','extra-view','incompatible-method']as const)test('single-frame source evidence binds its report to the supplied image: '+fault,()=>{
 const f=fixture(),paths=f.proposal.ids.map((id:string)=>f.index.items.find((i:any)=>i.id===id));f.evidence.report_schema_revision='clear-without-relocation/3';f.evidence.method='source-label-source-region/5';f.evidence.orientation_revision=fault==='unknown-revision'?'future/99':'single-source-frame/1';f.evidence.region_binding=sourceLabelRegionBinding(f.index.source.sha256,f.proposal,paths);
 f.evidence.attempts=f.evidence.attempts.map((a:any,i:number)=>{const b=f.proposal.bounds,pad=i===0?3:1;return {...a,view:{crop:{left:b[0]-pad,top:b[1]-pad,width:b[2]-b[0]+2*pad,height:b[3]-b[1]+2*pad},display_scale:8},reading:{...a.reading,pure_text_region:true,orientation_view:'BASE',baseline_direction:'right'},numeric_preview:{source_sha256:f.index.source.sha256,paths_sha256:sourceDigest(paths),path_ids:paths.map((p:any)=>p.id),supplied_to_reader:false}};});
 if(fault==='incompatible-method')f.evidence.method='source-label-context/2';
 if(fault==='opposite-view')Object.assign(f.evidence.attempts[0].reading,{orientation_view:'READING_270',baseline_direction:'down'});if(fault==='extra-view')f.evidence.attempts[0].reading_views=[{id:'READING_270'}];
 if(fault==='none')assert.throws(()=>f.prepare(),/SOURCE_LABEL_REGION_INK_PROOF_REQUIRED/,'Valid frame still requires independent ink proof');else{assert.throws(()=>f.prepare(),/SOURCE_LABEL_REGION_PROOF_REQUIRED/);assert.equal(f.work.pending_source_label,undefined);assert.equal(f.work.active_batch,undefined);}
});

test('empty label membership reports zero paths for the Native-context fallback',()=>{const f=fixture();assert.throws(()=>sourceLabelGroup(f.index,f.work,[1,1,4,4],{tile:0,crop:{left:0,top:0,width:40,height:30},source_ids:['p0']}),error=>{assert.equal((error as Error).message,'SOURCE_LABEL_GROUP_CAPACITY_OR_INCOMPLETE');assert.deepEqual((error as Error).cause,{path_count:0,vertex_count:0});return true;});});

function spacingEvidence(){
 const f=fixture(),paths=f.proposal.ids.map((id:string)=>f.index.items.find((p:any)=>p.id===id));f.proposal.text='10P/10P 100/1A';
 Object.assign(f.evidence,{method:'source-label-source-region/5',report_schema_revision:'clear-without-relocation/3',orientation_revision:'single-source-frame/1',proposal_sha256:sourceDigest(f.proposal),region_binding:sourceLabelRegionBinding(f.index.source.sha256,f.proposal,paths)});
 f.evidence.attempts=f.evidence.attempts.map((a:any,n:number)=>{const b=f.proposal.bounds,pad=n===0?3:1;return {...a,view:{crop:{left:b[0]-pad,top:b[1]-pad,width:b[2]-b[0]+2*pad,height:b[3]-b[1]+2*pad},display_scale:8},reading:{...a.reading,text:n?'10P/10P  100/1A':f.proposal.text,pure_text_region:true,orientation_view:'BASE',baseline_direction:'right'},numeric_preview:{source_sha256:f.index.source.sha256,paths_sha256:sourceDigest(paths),path_ids:paths.map((p:any)=>p.id),supplied_to_reader:false}};});
 return {...f,paths};
}
test('current pure-source spacing agreement preserves raw proof and does not release missing ink/Native gates',()=>{
 const f=spacingEvidence(),raw=JSON.stringify(f.evidence);assert.doesNotThrow(()=>assertSourceLabelEvidence(f.index,f.proposal,f.evidence,f.paths));assert.equal(JSON.stringify(f.evidence),raw);
 assert.throws(()=>f.prepare(),/SOURCE_LABEL_REGION_INK_PROOF_REQUIRED/);assert.equal(f.work.pending_source_label,undefined);assert.equal(f.work.active_batch,undefined);assert.equal(f.proposal.text,'10P/10P 100/1A');
});

test('only a fully bound spacing-only rejection is eligible for fresh source recheck',()=>{
 const f=spacingEvidence();assert.equal(sourceLabelSpacingRecheck(f.index,f.proposal,f.evidence,f.paths),true);
 for(const mutate of [(e:any)=>e.attempts[1].reading.text='OTHER',(e:any)=>e.attempts[1].reading.status='uncertain',(e:any)=>e.region_binding.paths_sha256='0'.repeat(64),(e:any)=>e.proposal_sha256='0'.repeat(64),(e:any)=>delete e.report_schema_revision,(e:any)=>e.attempts[1].reading.text=f.proposal.text]){
  const evidence=structuredClone(f.evidence);mutate(evidence);assert.equal(sourceLabelSpacingRecheck(f.index,f.proposal,evidence,f.paths),false);
 }
 assert.equal(f.work.pending_source_label,undefined);
});
for(const fault of ['value','direction','uncertain','legacy','impure']as const)test('spacing comparison cannot release a changed literal or unproven reader: '+fault,()=>{
 const f=spacingEvidence();if(fault==='value')f.evidence.attempts[1].reading.text='10P/10P 200/1A';if(fault==='direction')f.evidence.attempts[1].reading.rotation=90;if(fault==='uncertain')f.evidence.attempts[1].reading.status='uncertain';if(fault==='legacy')delete f.evidence.report_schema_revision;if(fault==='impure')f.evidence.attempts[1].reading.pure_text_region=false;
 assert.throws(()=>assertSourceLabelEvidence(f.index,f.proposal,f.evidence,f.paths),fault==='legacy'?/SOURCE_LABEL_REGION_PROOF_REQUIRED/:/SOURCE_LABEL_INDEPENDENT_PROOF_REQUIRED/);assert.equal(f.work.pending_source_label,undefined);
});

async function generatedNativeLabel(){
 const f=fixture();f.prepare();reconcileSourceBatch(f.work,[f.ack(0),f.ack(1),f.ack(2)]);const native=[f.entities[2]!,f.textNative()];await finalizeSourceLabelRevision(f.index,f.work,native,await mkdtemp(resolve('.cader/tests/native-label-reread-')));return {...f,native,id:f.index.items.find((i:any)=>i.kind==='text').id};
}
function nativeLabelEvidence(f:Awaited<ReturnType<typeof generatedNativeLabel>>,text='X7'){
 const old=f.index.items.find((i:any)=>i.id===f.id),proposal:any={ids:[f.id],bounds:[...old.bounds],text,rotation:0},paths=[old];
 const evidence:any={contract:'cader-source-label-observation/1',source_sha256:f.index.source.sha256,proposal_sha256:sourceDigest(proposal),quality_accepted:false,method:'source-label-source-region/5',report_schema_revision:'clear-without-relocation/3',orientation_revision:SOURCE_LABEL_ORIENTATION_REVISION,context_revision:SOURCE_LABEL_CONTEXT_REVISION,region_binding:sourceLabelRegionBinding(f.index.source.sha256,proposal,paths),attempts:[0,1].map(n=>{const pad=n?1:3,b=proposal.bounds;return{id:'new-independent-native-source-'+n,view:{crop:{left:b[0]-pad,top:b[1]-pad,width:b[2]-b[0]+2*pad,height:b[3]-b[1]+2*pad},display_scale:8},orientation_context_view:sourceLabelOrientationContext(f.index.source,b),reading:{status:'clear',text,pure_text_region:true,exclusively_label:true,orientation_view:'BASE',baseline_direction:'right',rotation:0,evidence:'Synthetic complete source-only unit evidence; not real-model evaluation'}};})};
 const target=sourceLabelCandidate(f.index,f.work,proposal).target;
 const ink:any={source_sha256:f.index.source.sha256,method:'isolated-ocr-ink-bounds/1',report_sha256:'b'.repeat(64),proposal:{id:target.id,status:'clear',rotation:0,original_bounds:[...old.bounds],ink_bounds:[...old.bounds],rectangle_sha256:'c'.repeat(64),foreground_pixels:25,reason:'Synthetic unit ink proof'}};
 return{proposal,evidence,ink};
}
test('a machine-generated Native label can be replaced only after fresh bound independent source proof',async()=>{
 const f=await generatedNativeLabel(),d=nativeLabelEvidence(f);const before=f.work.index_sha256,old=f.native.find(e=>e.object_id===8)!;
 assert.equal(sourceLabelGroup(f.index,f.work,d.proposal.bounds,{tile:0,crop:{left:0,top:0,width:40,height:30},source_ids:[f.id]})[0]!.id,f.id);
 const prepared=prepareSourceLabelRevision(f.index,f.work,d.proposal,d.evidence,d.ink,f.native,'native-correction',0,2);assert.deepEqual(prepared.operations.map(o=>o.tool.split('__').at(-1)),['draw_text','delete_entity']);
 const r=f.work.pending_source_label!;assert.equal(r.prior[0]!.item.kind,'text');assert.equal(r.prior[0]!.state.entity_ids[0],old.object_id);assert.equal(r.parent_index_sha256,before);
 const a:any=sourceItemOperation(f.index,r.target,r.target_state).arguments,newNative={object_id:9,type:'AcDbText',text_string:a.text,rotation_radians:0,bounding_box:{min:[a.fit_box[0],a.fit_box[1],0],max:[a.fit_box[2],a.fit_box[3],0]}};
 const ops=prepared.operations.map((leaf,i)=>({operation_id:'new-native-ack-'+i,tool_call_id:'native-correction:patch:'+i,tool:leaf.tool,outcome:'committed',created_entity_ids:i?[]:[9],request_arguments_sha256:f.work.active_batch!.arguments_sha256[i],execution_receipt:{status:'succeeded',native_acknowledged:true,affected_entities:{complete:true,created:i?[]:['9'],deleted:i?['8']:[],modified:[]}}}));
 reconcileSourceBatch(f.work,ops as any);assert(r.complete);const result=await finalizeSourceLabelRevision(f.index,f.work,[f.entities[2]!,newNative],await mkdtemp(resolve('.cader/tests/native-label-corrected-')));assert.equal(result.quality_accepted,false);assert.equal(f.work.source_label_revisions!.length,2);assert.equal(f.work.items[f.id],undefined);assert.equal(verifySourceCheckpoint(f.index,f.work,[f.entities[2]!,newNative]).ok,true);
});
for(const fault of ['context','disagree','uncertain','literal-unchanged','user-ancestor','unknown-ancestor','legacy-native']as const)test('Native literal replacement refuses '+fault+' without CAD effects',async()=>{
 const f=await generatedNativeLabel();const d=nativeLabelEvidence(f,fault==='literal-unchanged'?'10kΩ':'X7');
 if(fault==='context')delete d.evidence.context_revision;if(fault==='disagree')d.evidence.attempts[1].reading.text='OTHER';if(fault==='uncertain')d.evidence.attempts[1].reading.status='uncertain';
 if(fault==='user-ancestor')f.work.source_label_revisions![0]!.evidence.user_resolution={source:'explicit_user_confirmation',confirmation_id:'protected'};
 if(fault==='unknown-ancestor')f.work.source_label_revisions![0]!.unknown=true;if(fault==='legacy-native')f.work.source_label_revisions=[];
 assert.throws(()=>prepareSourceLabelRevision(f.index,f.work,d.proposal,d.evidence,d.ink,f.native,'refused',0,2),/SOURCE_LABEL_/);assert.equal(f.work.active_batch,null);assert.equal(f.work.pending_source_label,undefined);
});

test('an acknowledged machine-label fixture fact binds padded pure-source evidence without converting disagreement into OCR consensus',async()=>{
 const f=await generatedNativeLabel(),d=nativeLabelEvidence(f,'Q7'),originalBounds=[...d.proposal.bounds],input={bounds:originalBounds,text:'Q7',rotation:0},body={contract:'cader-source-label-confirmation/1',origin:'interactive-user-command',task_id:'synthetic-only',request_sha256:'b'.repeat(64),manifest_sha256:'c'.repeat(64),source_sha256:f.index.source.sha256,bounds:input.bounds,text:input.text,rotation:0,raw_input:JSON.stringify(input),at:'2026-01-01T00:00:00Z',quality_accepted:false,not_ocr_success:true},fact:any={...body,receipt_id:sourceDigest(body)};
 f.work.source_label_confirmations=[fact];d.proposal.bounds=[8,7,28,23];const member=f.index.items.find((i:any)=>i.id===f.id);Object.assign(d.evidence,{proposal_sha256:sourceDigest(d.proposal),region_binding:sourceLabelRegionBinding(f.index.source.sha256,d.proposal,[member]),user_resolution:{source:'explicit_user_confirmation',confirmation_id:fact.receipt_id}});
 d.evidence.attempts=d.evidence.attempts.map((a:any,n:number)=>{const b=d.proposal.bounds,pad=n?1:3;return{...a,view:{crop:{left:b[0]-pad,top:b[1]-pad,width:b[2]-b[0]+2*pad,height:b[3]-b[1]+2*pad},display_scale:8},orientation_context_view:sourceLabelOrientationContext(f.index.source,b),reading:{...a.reading,text:n?'SECOND_DISAGREEMENT':'FIRST_DISAGREEMENT',rotation:n?90:0,baseline_direction:n?'up':'right'}};});
 const target=sourceLabelCandidate(f.index,f.work,d.proposal).target;d.ink.proposal.id=target.id;d.ink.proposal.original_bounds=[...d.proposal.bounds];
 const result=prepareSourceLabelRevision(f.index,f.work,d.proposal,d.evidence,d.ink,f.native,'synthetic-bounded-user-fact',0,2);assert.equal(result.operations.length,2);assert.equal(f.work.pending_source_label!.evidence.user_resolution!.confirmation_id,fact.receipt_id);assert.equal(f.work.pending_source_label!.quality_accepted,false);assert.deepEqual(f.work.pending_source_label!.evidence.attempts.map(a=>a.reading.text),['FIRST_DISAGREEMENT','SECOND_DISAGREEMENT']);assert.deepEqual(fact.bounds,originalBounds);
});


for(const mode of ['isolated-unreadable','mixed-unreadable','old-report']as const)test('explicit source fact does not turn uncertain fixture OCR into consensus or waive geometry: '+mode,async()=>{
 const f=await generatedNativeLabel(),d=nativeLabelEvidence(f,'Q7'),input={bounds:[...d.proposal.bounds],text:'Q7',rotation:0},body={contract:'cader-source-label-confirmation/1',origin:'interactive-user-command',task_id:'synthetic-only',request_sha256:'b'.repeat(64),manifest_sha256:'c'.repeat(64),source_sha256:f.index.source.sha256,bounds:input.bounds,text:input.text,rotation:0,raw_input:JSON.stringify(input),at:'2026-01-01T00:00:00Z',quality_accepted:false,not_ocr_success:true},fact:any={...body,receipt_id:sourceDigest(body)};
 f.work.source_label_confirmations=[fact];d.evidence.user_resolution={source:'explicit_user_confirmation',confirmation_id:fact.receipt_id};
 d.evidence.attempts=d.evidence.attempts.map((a:any)=>({...a,reading:{...a.reading,status:'uncertain',text:null,rotation:null,baseline_direction:null,pure_text_region:mode!=='mixed-unreadable',exclusively_label:mode!=='mixed-unreadable'}}));
 if(mode==='old-report')d.evidence.report_schema_revision='clear-without-relocation/2';
 const action=()=>prepareSourceLabelRevision(f.index,f.work,d.proposal,d.evidence,d.ink,f.native,'synthetic-uncertain-membership',0,2);
 if(mode!=='isolated-unreadable'){assert.throws(action,/SOURCE_LABEL_/);assert.equal(f.work.pending_source_label,undefined);return;}
 const result=action();assert.equal(result.operations.length,2);assert.equal(f.work.pending_source_label!.evidence.user_resolution!.confirmation_id,fact.receipt_id);assert.deepEqual(f.work.pending_source_label!.evidence.attempts.map(a=>a.reading.text),[null,null]);assert.equal(f.work.pending_source_label!.quality_accepted,false);
});
