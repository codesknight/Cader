import test from 'node:test';import assert from 'node:assert/strict';
import {mkdtemp} from 'node:fs/promises';import {resolve} from 'node:path';
import {sourceGeometryGroup,sourceGeometryPreservationOptions,sourceGeometryCandidate,sourceGeometryMigrationBudget,sourceDigest,reconcileSourceBatch,verifySourceCheckpoint,finalizeSourceGeometryRevision} from '@cader/profile';
import {preservationFixture} from './source-geometry-preserve-fixture.js';

test('explicit interior preservation reduces leaves without waiving complete combined source evidence',()=>{
 const f=preservationFixture(),old=structuredClone(f.work.items.keep),native=structuredClone(f.entities.find((e:any)=>e.object_id===3)),options=sourceGeometryPreservationOptions(f.group);
 assert.deepEqual(options.eligible_source_ids,['old','keep']);assert.equal(options.quality_accepted,false);assert.deepEqual(f.candidate.preserved_source_ids,['keep']);assert.deepEqual(f.candidate.replaced_source_ids,['old']);assert(!f.candidate.lineage.includes('keep'));assert(f.candidate.inside.some((i:any)=>i.id==='keep'));assert(!f.candidate.targets.some((i:any)=>i.id==='keep'));
 const result=f.prepare();assert.equal(result.operations.length,2);assert.deepEqual(result.operations.map((o:any)=>o.tool),['mcp__autocad__draw_polyline','mcp__autocad__delete_entity']);assert(!result.operations.some((o:any)=>o.arguments.object_id===3));assert.deepEqual(f.work.items.keep,old);assert.deepEqual(f.entities.find((e:any)=>e.object_id===3),native);
});
for(const prefix of [0,1,2])test('retained Native ID/history survive exact acknowledged prefix '+prefix+' and continuation',async()=>{
 const f=preservationFixture(),old=structuredClone(f.work.items.keep);f.prepare();const ops=Array.from({length:prefix},(_,i)=>f.ack(i));reconcileSourceBatch(f.work,ops);reconcileSourceBatch(f.work,ops);assert(verifySourceCheckpoint(f.index,f.work,f.current()).ok);assert.deepEqual(f.work.items.keep,old);
 if(prefix<2){f.work.active_batch=null;const resumed=f.prepare(f.current(),2-prefix);assert.equal(resumed.operations.length,2-prefix);assert(!resumed.operations.some((o:any)=>o.arguments.object_id===3));assert.equal(resumed.operations.some((o:any)=>o.tool.endsWith('__draw_polyline')),prefix===0);return;}
 const migration=await finalizeSourceGeometryRevision(f.index,f.work,f.current(),await mkdtemp(resolve('.cader/tests/preserve-')));assert.equal(migration.quality_accepted,false);assert.deepEqual(f.work.items.keep,old);assert(f.index.items.some((i:any)=>i.id==='keep'));assert(!f.index.items.some((i:any)=>i.id==='old'));assert(!f.work.pending_review_ids.includes('keep'));assert.equal(f.work.source_geometry_revisions.length,1);assert(verifySourceCheckpoint(f.index,f.work,[f.entities[1],f.entities[2],f.native(migration.targets[0]!.item,migration.targets[0]!.state,8)]).ok);
});
for(const fault of ['foreign','duplicate','too-many','type','crossing','long','all-noop','all-addition','combined-capacity']as const)test('invalid retention '+fault+' is rejected before Native planning',()=>{
 const f=preservationFixture(fault==='crossing');
 if(fault==='foreign')f.proposal.preserve_ids=['safe'];if(fault==='duplicate')f.proposal.preserve_ids=['keep','keep'];if(fault==='too-many')f.proposal.preserve_ids=Array.from({length:17},(_,i)=>'p'+i);if(fault==='type')f.proposal.preserve_ids='keep';if(fault==='crossing')f.proposal.preserve_ids=['old'];
 if(fault==='long'){f.index.items.find((p:any)=>p.id==='keep').points=Array.from({length:257},(_,i)=>[55+30*i/256,80]);f.work.index_sha256=sourceDigest(f.index);f.group=sourceGeometryGroup(f.index,f.work,[50,50,90,90],{tile:0,crop:{left:50,top:50,width:40,height:40},source_ids:['old']});f.proposal.group_ref=f.group.group_ref;}
 if(fault==='all-noop'||fault==='all-addition'){f.proposal.preserve_ids=['old','keep'];if(fault==='all-noop')f.proposal.shapes=[];}
 if(fault==='combined-capacity')f.proposal.shapes=Array.from({length:16},()=>({kind:'line',start:[60,60],end:[80,60]}));
 if(fault==='combined-capacity'){
  assert.throws(()=>sourceGeometryCandidate(f.index,f.work,f.group,f.proposal),{
   message:'SOURCE_GEOMETRY_PRESERVE_CAPACITY',
   cause:{proposed_paths:16,preserved_paths:1,maximum_combined_paths:16},
  });
 }else assert.throws(()=>sourceGeometryCandidate(f.index,f.work,f.group,f.proposal),/SOURCE_GEOMETRY_PRESERVE/);
 assert(!f.work.active_batch&&!f.work.pending_source_geometry);
});
test('omitting preservation retains legacy complete-group replacement',()=>{const f=preservationFixture();delete f.proposal.preserve_ids;f.refresh();const result=f.prepare(f.entities,3);assert.equal(result.operations.length,3);assert(result.operations.some((o:any)=>o.arguments.object_id===3));});
for(const fault of ['evidence-omits-kept','native-kept','source-fail','literal','unknown-kept','capacity']as const)test('retention cannot bypass '+fault,()=>{
 const f=preservationFixture();if(fault==='evidence-omits-kept')f.evidence.targets_sha256=sourceDigest(f.candidate.targets);if(fault==='native-kept')f.entities.find((e:any)=>e.object_id===3).constant_width++;if(fault==='source-fail')f.support.geometry_supported=false;if(fault==='literal')f.roles.attempts[0].reading.contains_literal_text=true;if(fault==='unknown-kept')f.work.items.keep.status='unknown';
 assert.throws(()=>f.prepare(f.entities,fault==='capacity'?1:2),/SOURCE_GEOMETRY/);assert(!f.work.active_batch&&!f.work.pending_source_geometry);
});
test('retention leaves exact crossing exterior compiler and ports mandatory',()=>{const f=preservationFixture(true),result=f.prepare();assert.equal(result.operations.length,4);assert.equal(f.candidate.targets.length,3);assert.equal(f.group.outside.length,2);assert(!result.operations.some((o:any)=>o.arguments.object_id===3));f.work.active_batch=null;delete f.work.pending_source_geometry;f.proposal.shapes[0].start=[50,61];assert.throws(()=>f.refresh(),/SOURCE_GEOMETRY_EXTERIOR_CONNECTION_REQUIRED/);});
test('preserving members never resets the original geometry migration cap',()=>{const f=preservationFixture();f.work.source_geometry_revisions=Array.from({length:3},()=>({group:f.group}));assert.equal(sourceGeometryMigrationBudget(f.work,f.group).remaining,0);assert.throws(()=>f.prepare(),/SOURCE_GEOMETRY_MIGRATION_LIMIT/);});
test('unknown write remains frozen and cannot use preservation as a replay exemption',()=>{const f=preservationFixture();f.prepare();const op=f.ack(0);op.outcome='unknown';reconcileSourceBatch(f.work,[op]);assert.equal(f.work.pending_source_geometry.unknown,true);assert.throws(()=>f.prepare(f.current()),/SOURCE_GEOMETRY/);assert.deepEqual(f.work.items.keep.entity_ids,[3]);});
for(const fault of ['state','effective']as const)test('a retained member cannot use stale '+fault+' under an unchanged source index',()=>{const f=preservationFixture();if(fault==='state')f.work.items.keep.entity_ids=[90];else{f.group.prior.find((p:any)=>p.item.id==='keep').effective.points[0][1]++;const{group_ref:_old,...body}=f.group;f.group.group_ref=sourceDigest(body);f.proposal.group_ref=f.group.group_ref;}assert.throws(()=>f.prepare(),/SOURCE_GEOMETRY_GROUP_CHANGED/);assert(!f.work.pending_source_geometry&&!f.work.active_batch);});
test('forged delete of retained member cannot be reconciled as success',()=>{const f=preservationFixture();f.prepare();const first=f.ack(0);reconcileSourceBatch(f.work,[first]);const leaf=f.work.active_batch.geometry_operations[1];leaf.arguments.object_id=3;f.work.active_batch.arguments_sha256[1]=(f.ack(1).request_arguments_sha256);const wrong=f.ack(1);wrong.execution_receipt.affected_entities.deleted=['3'];assert.throws(()=>reconcileSourceBatch(f.work,[first,wrong]),/SOURCE_GEOMETRY_DELETE_RECEIPT/);assert.equal(f.work.pending_source_geometry.unknown,true);});

test('delete-only replacement retains supported graphic ink and exact Native identity',async()=>{
 const f=preservationFixture(),old=structuredClone(f.work.items.keep);f.proposal.shapes=[];f.refresh();assert.equal(f.candidate.targets.length,0);assert.deepEqual(f.candidate.inside.map((i:any)=>i.id),['keep']);const compiled=f.prepare(f.entities,1);assert.deepEqual(compiled.operations.map((o:any)=>o.tool),['mcp__autocad__delete_entity']);reconcileSourceBatch(f.work,[f.ack(0)]);assert(verifySourceCheckpoint(f.index,f.work,f.current()).ok);const migration=await finalizeSourceGeometryRevision(f.index,f.work,f.current(),await mkdtemp(resolve('.cader/tests/preserve-delete-')));assert.equal(migration.targets.length,0);assert.deepEqual(f.work.items.keep,old);assert(!f.index.items.some((i:any)=>i.id==='old'));assert.equal(migration.quality_accepted,false);
});
for(const prefix of [0,1])test('pending prefix '+prefix+' cannot change explicit preserved members',()=>{
 const f=preservationFixture();f.prepare();reconcileSourceBatch(f.work,Array.from({length:prefix},(_,i)=>f.ack(i)));f.work.active_batch=null;f.proposal.preserve_ids=[];assert.throws(()=>f.prepare(f.current()),/SOURCE_GEOMETRY_PENDING_CHANGED/);assert.deepEqual(f.work.items.keep.entity_ids,[3]);
});
