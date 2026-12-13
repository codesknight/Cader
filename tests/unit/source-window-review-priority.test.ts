import test from 'node:test';
import assert from 'node:assert/strict';
import {sourceWindowReviewPriority,sourceWindowVisitKey,rebindReviewedSourceWindowVisit} from '@cader/profile';
const identity=(region:string,connection='old')=>({region,view:[0,0,100,100],source:'a'.repeat(64),request:'original drawing',connection,native_target:{instance_id:connection+'-mcp',document_id:connection+'-doc'},document:connection+'.dwg'});
const fresh=(id:string)=>({binding_sha256:sourceWindowVisitKey(identity(id,'new')),review_sha256:'b'.repeat(64),observed_at:'2026-12-13T12:00:00Z',purpose:'scheduling-only' as const});
const rebound=(id:string)=>rebindReviewedSourceWindowVisit({...fresh(id),binding_sha256:sourceWindowVisitKey(identity(id))},identity(id),identity(id,'new'),'c'.repeat(64))!;
type Region={id:string;source_window_visit?:ReturnType<typeof fresh>;window_review?:unknown};
const order=(regions:Region[])=>[...regions].sort((a,b)=>sourceWindowReviewPriority(a,sourceWindowVisitKey(identity(a.id,'new')))-sourceWindowReviewPriority(b,sourceWindowVisitKey(identity(b.id,'new'))));

test('component scheduling fixture: restored 35 windows advance beyond three current failures',()=>{
 const ids=[9,10,15,...Array.from({length:35},(_,i)=>i).filter(i=>![9,10,15].includes(i))];
 const regions:Region[]=ids.map(i=>({id:'source_tile_'+i,source_window_visit:rebound('source_tile_'+i)}));
 for(const region of regions.slice(0,3)){region.window_review={passed:false};region.source_window_visit=fresh(region.id);}
 const before=JSON.stringify(regions),pending=order(regions);
 assert.equal(pending.length,35);assert.deepEqual(pending.slice(0,32).map(r=>r.id),regions.slice(3).map(r=>r.id));
 assert.deepEqual(pending.slice(32).map(r=>r.id),['source_tile_9','source_tile_10','source_tile_15']);
 assert.equal(JSON.stringify(regions),before,'ordering must not edit old reports or rebound provenance');
 const next=pending[0]!;next.window_review={passed:false};next.source_window_visit=fresh(next.id);
 assert.equal(order(regions)[0]!.id,regions[4]!.id,'a new failed report must yield to the remaining fresh inspections');
 assert.equal((next.window_review as {passed:boolean}).passed,false,'ordering does not grant acceptance');
});

test('fresh same-owner visit survives retiring visual acceptance after a representation revision',()=>{
 const seen:Region={id:'source_tile_9',source_window_visit:fresh('source_tile_9')};
 const uninspected:Region={id:'source_tile_10',source_window_visit:rebound('source_tile_10')};
 assert.deepEqual(order([seen,uninspected]).map(r=>r.id),['source_tile_10','source_tile_9']);
 assert.equal(seen.window_review,undefined);
});

test('never inspected, rebound hint and current inspection retain three distinct stable priorities',()=>{
 const regions:Region[]=[{id:'source_tile_9',source_window_visit:fresh('source_tile_9')},{id:'source_tile_10',source_window_visit:rebound('source_tile_10')},{id:'source_tile_11'}];
 assert.deepEqual(order(regions).map(r=>r.id),['source_tile_11','source_tile_10','source_tile_9']);
 assert.deepEqual(regions.map(r=>r.id),['source_tile_9','source_tile_10','source_tile_11']);
});

for(const change of ['connection','document','source','region']as const)test('a mismatched '+change+' binding is not a current inspection',()=>{
 const marker=fresh('source_tile_9'),expected={...identity('source_tile_9','new'),[change]:'different'};
 assert.equal(sourceWindowReviewPriority({source_window_visit:marker},sourceWindowVisitKey(expected)),0);
});

test('a current report takes precedence while rebound history remains available',()=>{
 const visit=rebound('source_tile_9'),before=JSON.stringify(visit);
 assert.equal(sourceWindowReviewPriority({window_review:{passed:false},source_window_visit:visit},sourceWindowVisitKey(identity('source_tile_9','new'))),2);
 assert.equal(JSON.stringify(visit),before);assert.equal(visit.reviewed_fork_origin?.acceptance_reused,false);
});
