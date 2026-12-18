import test from 'node:test';import assert from 'node:assert/strict';
import {mkdtemp}from'node:fs/promises';import{resolve}from'node:path';
import {MAX_REFERENCE_PATH_POINTS}from'@cader/dsh-adapter';
import {sourceDigest,sourceGeometryGroup,sourceGeometryTargets,reconcileSourceBatch,prepareSourceGeometryRevision,finalizeSourceGeometryRevision,verifySourceCheckpoint,createSourceWorklist,splitSourceGeometry}from'@cader/profile';
import {geometryFixture}from'./source-geometry-fixture.js';

test('preserved long exterior keeps exact vertices, width and bounded Patch prefix recovery',async()=>{
 const f=geometryFixture({crossing:true,longExterior:true,historicalWidth:1.25}),prior=sourceDigest(f.work);
 const exterior=f.group.outside.find((x:any)=>x.target.points.length>256);assert(exterior);assert.equal(exterior.target.points.length,501);
 assert.deepEqual(exterior.target.points,[...f.index.items[0].points.slice(0,500),[50,60]]);assert.equal(exterior.target.stroke_width,1.25);assert(f.group.exterior_certificate.equivalent);assert.equal(sourceDigest(f.work),prior);
 assert.throws(()=>f.prepare(f.entities,3),/SOURCE_GEOMETRY_PATCH_CAPACITY/);assert.equal(sourceDigest(f.work),prior);
 const leaves=f.prepare(f.entities,4).operations;assert.equal(leaves.length,4);assert.equal(leaves[1].arguments.points.length,501);assert.deepEqual(leaves.map((x:any)=>x.tool.split('__').at(-1)),['draw_polyline','draw_polyline','draw_polyline','delete_entity']);
 const first=f.ack(0);reconcileSourceBatch(f.work,[first]);const pending=f.work.pending_source_geometry;assert.equal(pending.complete,false);assert.equal(pending.targets.filter((t:any)=>t.entity_id).length,1);
 const prefix=[...f.entities,f.native(pending.targets[0].item,pending.targets[0].state,8)];assert.equal(verifySourceCheckpoint(f.index,f.work,prefix).ok,true);assert.equal(pending.unknown,false);
 // Fixture models the existing Scheduler retiring the stopped, known prefix.
 // Production still requires its own no-unknown/undispatched-suffix review.
 f.work.active_batch=null;
 const suffix:any[]=prepareSourceGeometryRevision(f.index,f.work,f.group,f.proposal,f.evidence,prefix,'geom-resumed',1,3).operations;assert.equal(suffix.length,3);assert.equal(suffix[0].arguments.points.length,501);
 // Original immutable request hashes/receipts govern reconciliation; no replay
 // of the acknowledged create. Native evidence, not the fixture votes, releases
 // the prefix. Final quality remains unaccepted.
 const receipts=suffix.map((leaf:any,i:number)=>({operation_id:'suffix-'+i,tool_call_id:'geom-resumed:patch:'+i,tool:leaf.tool,outcome:'committed',request_arguments_sha256:f.work.active_batch.arguments_sha256[i],created_entity_ids:leaf.tool.endsWith('__draw_polyline')?[20+i]:[],execution_receipt:{status:'succeeded',native_acknowledged:true,affected_entities:{complete:true,created:leaf.tool.endsWith('__draw_polyline')?[String(20+i)]:[],deleted:leaf.tool.endsWith('__delete_entity')?[String(leaf.arguments.object_id)]:[],modified:[]}}}));
 reconcileSourceBatch(f.work,receipts as any);assert.equal(f.work.pending_source_geometry.complete,true);const current=f.current();assert.equal(verifySourceCheckpoint(f.index,f.work,current).ok,true);assert.equal(f.work.pending_source_geometry.quality_accepted,false);
 const changed=structuredClone(current),long=changed.find((e:any)=>e.coordinates?.length>256*3);long.coordinates[0]+=.1;assert.equal(verifySourceCheckpoint(f.index,f.work,changed).ok,false);
 const migration=await finalizeSourceGeometryRevision(f.index,f.work,current,await mkdtemp(resolve('.cader/tests/long-exterior-')));assert.equal(migration.quality_accepted,false);assert.equal(verifySourceCheckpoint(f.index,f.work,current).ok,true);assert.equal(f.work.items.old,undefined);assert(f.index.items.some((i:any)=>i.points?.length===501));
});

for(const closed of [false,true])test('long preserved '+(closed?'closed':'open')+' exterior uses exact existing index geometry',()=>{
 const points=Array.from({length:500},(_,i)=>[250+150*Math.cos(i*2*Math.PI/500),250+100*Math.sin(i*2*Math.PI/500)]as[number,number]);
 const item:any={id:'long',kind:'path',status:'proposal',points,closed,stroke_width:1.625,bounds:[100,150,400,350],pixel_length:1000};const index:any={source:{sha256:'a'.repeat(64),width:600,height:500},tiles:[{owner:[0,0,600,500],view:[0,0,600,500]}],items:[item]},work=createSourceWorklist(index,'sealed');Object.assign(work.items.long!,{status:'committed',entity_ids:[1],operation_ids:['old']});
 const bounds:[number,number,number,number]=[385,230,410,270],scope={tile:0,crop:{left:380,top:220,width:40,height:60},source_ids:['long']},before=sourceDigest({index,work}),expected=splitSourceGeometry(item,bounds),g=sourceGeometryGroup(index,work,bounds,scope);
 assert(g.outside.some(x=>x.target.points.length>256));assert.deepEqual(g.outside.map(x=>({points:x.target.points,closed:x.target.closed,stroke_width:x.target.stroke_width})),expected.outside);assert.equal(g.exterior_certificate.before_sha256,g.exterior_certificate.after_sha256);assert.equal(sourceDigest({index,work}),before);assert(g.outside.every(x=>x.target.points.length<=MAX_REFERENCE_PATH_POINTS));
 item.points=Array.from({length:MAX_REFERENCE_PATH_POINTS+1},(_,i)=>[i%2?390:420,250]);work.index_sha256=sourceDigest(index);assert.throws(()=>sourceGeometryGroup(index,work,bounds,scope),/SOURCE_GEOMETRY/);
});

test('model authored new primitives retain the 256 point bound',()=>{
 const f=geometryFixture();assert.throws(()=>sourceGeometryTargets(f.index.source,[50,50,90,90],[{kind:'polyline',points:Array.from({length:257},(_,i)=>[55+i/10,60] as[number,number]),closed:false}]),/SOURCE_GEOMETRY/);
});
