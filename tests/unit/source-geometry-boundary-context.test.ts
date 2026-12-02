import test from 'node:test';
import assert from 'node:assert/strict';
import {sourceGeometryBoundaryContext,sourceGeometryGroup,sourceDigest} from '@cader/profile';
import {geometryFixture} from './source-geometry-fixture.js';

const scope={tile:0,crop:{left:50,top:50,width:40,height:40},source_ids:['old']};
function fixture(protectedText=false){
    const f=geometryFixture({protectedText});
    const report=structuredClone(f.support);
    report.source_topology={components:1,holes:1,ports:[{side:'right',coordinate:70}],port_groups:[[0]]};
    return {...f,report};
}

test('edge ink offers finite fresh complete queries without changing geometry, topology or approval',()=>{
    const f=fixture(),before=sourceDigest(f.work),reportBefore=sourceDigest(f.report);
    const r=sourceGeometryBoundaryContext(f.index,f.work,f.group,scope,f.report);
    assert.deepEqual(r.source_topology,f.report.source_topology);
    assert.deepEqual(r.raster_edges,{left:{x:50},right:{x:89},top:{y:50},bottom:{y:89}});
    assert.equal(r.raster_coordinate_system,'original-source-integer-pixel-indices; bounds right/bottom exclusive');
    assert.deepEqual(r.rejected_queries,[]);
    assert.deepEqual(r.suggestions.map(s=>s.padding),[1,2,4,8]);
    for(const s of r.suggestions){
        const group=sourceGeometryGroup(f.index,f.work,s.bounds,scope);
        assert.equal(s.path_count,group.prior.length);
        assert.deepEqual(s.next_readonly_action,{tool:'cader_source_geometry_group',arguments:{bounds:s.bounds,coordinate_space:'source-pixels'}});
    }
    assert.equal(r.read_only,true);assert.equal(r.native_writes_dispatched,0);assert.equal(r.quality_accepted,false);
    assert.equal(sourceDigest(f.work),before);assert.equal(sourceDigest(f.report),reportBefore);
    assert.equal(f.work.pending_source_geometry,undefined);
});

test('a larger box may reach literal text or an invalid halo; those boxes are never offered',()=>{
    const f=fixture(true);
    const result=sourceGeometryBoundaryContext(f.index,f.work,f.group,scope,f.report);
    assert.equal(result.suggestions.length,0);
    assert.equal(result.rejected_queries.length,4);
    assert.ok(result.rejected_queries.every(r=>r.reason==='SOURCE_GEOMETRY_LITERAL_TEXT_PROTECTED'));
    const g=fixture();g.index.tiles[0].view[2]=105;g.work.index_sha256=sourceDigest(g.index);
    const group=sourceGeometryGroup(g.index,g.work,g.group.bounds,scope);
    assert.equal(sourceGeometryBoundaryContext(g.index,g.work,group,scope,g.report).suggestions.length,0);
});

test('a clear raster boundary provides no expansion advice',()=>{
    const f=fixture();f.report.source_topology={components:1,holes:1,ports:[],port_groups:[]};
    assert.equal(sourceGeometryBoundaryContext(f.index,f.work,f.group,scope,f.report).suggestions.length,0);
});

for(const fault of ['source','bounds','stale-group','changed-index','unknown','busy'] as const)test('boundary advice retains evidence/transaction gate: '+fault,()=>{
    const f=fixture();
    if(fault==='source')f.report.source_sha256='b'.repeat(64);
    if(fault==='bounds')f.report.bounds=[51,50,90,90];
    if(fault==='stale-group')f.work.items.old.entity_ids=[99];
    if(fault==='changed-index')f.work.index_sha256='b'.repeat(64);
    if(fault==='unknown')f.work.items.old.status='unknown';
    if(fault==='busy')f.work.active_batch={};
    assert.throws(()=>sourceGeometryBoundaryContext(f.index,f.work,f.group,scope,f.report),/SOURCE_/);
    assert.equal(f.work.pending_source_geometry,undefined);
});
