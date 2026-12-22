import assert from 'node:assert/strict';
import test from 'node:test';
import {parseSourceGeometrySupport} from '@cader/dsh-adapter';
import {SourceStructureCatalog,sourceGeometrySupportInput} from '@cader/profile';
import {geometryFixture} from './source-geometry-fixture.js';

test('structural suggestions stay local, read-only and bound to measured topology',()=>{
    const f=geometryFixture({crossing:true});
    const input={...sourceGeometrySupportInput(f.index,f.group,[]),observations_only:true as const};
    const base={...f.support,geometry_supported:false,path_checks:[],proposed_item_ids:[]};
    const key='8'.repeat(64);
    const line={kind:'line',start:[0,10],end:[10,10],width:1};
    const arc={kind:'arc',center:[15,10],radius:5,start_degrees:180,sweep_degrees:-180,width:1};
    const hint={key,offset:[0,10],reused:false,not_source_approval:true,shapes:[line,arc]};
    const parse=(value:unknown)=>parseSourceGeometrySupport({...base,structure_hypothesis:value},input);
    const regions=(value:unknown)=>parseSourceGeometrySupport({...base,structure_regions:value},input);
    assert.equal(regions([[[50,50,65,80],[67,50,82,80]]]).structure_regions?.[0]?.length,2);
    for(const invalid of [[],[[]],[[[40,50,65,80]]],[[[50,50,65,80],[60,50,80,80]]]]){
        assert.throws(()=>regions(invalid),/STRUCTURE_REGIONS/);
    }
    const cache=new SourceStructureCatalog(input.source.sha256);
    assert.deepEqual(cache.known(),{});
    const original=cache.resolve(parse(hint))!;
    assert.deepEqual(original.shapes[0],{...line,start:[50,60],end:[60,60]});
    assert.deepEqual(cache.known(),{known_structure_keys:[key]});
    const hit={...hint,reused:true,shapes:[]};
    for(const fault of [hit,null,{...hint,not_source_approval:false},{...hint,offset:[-1,0]},
        {...hint,shapes:[line,{...arc,radius:21}]},{...hint,shapes:[line,{...arc,sweep_degrees:360}]},
        {...hint,shapes:[line,{...line,start:[0,40]}]},{...hint,shapes:Array(17).fill(line)},
        {...hint,shapes:[line,{...line,tool:'write'}]}]){
        assert.throws(()=>parse(fault),/STRUCTURE_HYPOTHESIS/);
    }
    const bounds:[number,number,number,number]=[90,80,130,120];
    const moved=structuredClone(base);
    moved.bounds=bounds;
    for(const p of moved.source_topology.ports)p.coordinate+=30;
    moved.proposal_topology=structuredClone(moved.source_topology);
    // The fixture has no independent diagnostics for the shifted box.
    delete moved.topology_diagnostics;
    delete moved.coverage_diagnostics;
    const report=parseSourceGeometrySupport({...moved,structure_hypothesis:hit},{...input,bounds,ports:moved.source_topology.ports,...cache.known()});
    const result=cache.resolve(report)!;
    assert.equal(result.reused,true);
    assert.deepEqual(result.shapes[1],{...arc,center:[105,90]});
    assert.equal(result.not_source_approval,true);
    assert.throws(()=>new SourceStructureCatalog(input.source.sha256).resolve(report),/REUSE_INVALID/);
    assert.throws(()=>cache.resolve({...report,source_sha256:'7'.repeat(64)}),/CONTEXT_INVALID/);
    assert.throws(()=>cache.resolve({...report,source_topology:{...report.source_topology,holes:1}}),/REUSE_INVALID/);
    assert.throws(()=>parseSourceGeometrySupport({...f.support,structure_hypothesis:hint},
        sourceGeometrySupportInput(f.index,f.group,f.candidate.inside)),/STRUCTURE_HYPOTHESIS/);
});
