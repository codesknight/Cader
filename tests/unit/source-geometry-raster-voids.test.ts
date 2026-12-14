import test from 'node:test';
import assert from 'node:assert/strict';
import {parseSourceGeometrySupport} from '@cader/dsh-adapter';
import {sourceGeometrySupportInput} from '@cader/profile';
import {geometryFixture} from './source-geometry-fixture.js';

function fixture(){
    const f=geometryFixture(),input=sourceGeometrySupportInput(f.index,f.group,f.candidate.inside),r=structuredClone(f.support);
    r.source_topology.holes=2;r.proposal_topology.holes=1;r.geometry_supported=false;
    const small={bounds:[55,55,56,56],pixels:1,raster_seed:[55,55]},large={bounds:[65,65,68,68],pixels:9,raster_seed:[65,65]};
    r.topology_diagnostics={contract:'source-geometry-topology-diagnostics/1',coordinate_system:'original-source-pixels; half-open crop',sample_limit:16,failure_reasons:['HOLE_COUNT_CHANGED'],missing_source_contacts:{count:0,samples:[]},unexpected_proposal_contacts:{count:0,samples:[]},ambiguous_contacts:{count:0,samples:[]},protected_ports_observed_in_source:true,not_source_approval:true,scope:'Unchanged raster observations',raster_voids:{contract:'source-geometry-raster-voids/1',source:{count:2,samples:[small,structuredClone(large)],truncated:false},proposal:{count:1,samples:[large],truncated:false},not_source_approval:true,scope:'Enclosed raster white regions only; no semantic classification or write approval'}};
    return {r,input};
}

test('hole positions and single-pixel samples explain a refusal without changing it',()=>{
    const {r,input}=fixture();
    assert.equal(parseSourceGeometrySupport(r,input),r);
    assert.equal(r.geometry_supported,false);
    assert.equal(r.topology_diagnostics.raster_voids.source.samples[0].pixels,1);
    assert.throws(()=>parseSourceGeometrySupport({...r,geometry_supported:true},input),/FALSE_SUPPORT/);
    delete r.topology_diagnostics.raster_voids;
    assert.equal(parseSourceGeometrySupport(r,input).geometry_supported,false);
});

for(const fault of ['count','truncated','bounds','exterior-contact','seed','pixel-area','duplicate','order','capacity','authority','contract','null'] as const){
    test('reject malformed raster-void observations: '+fault,()=>{
        const {r,input}=fixture(),v=r.topology_diagnostics.raster_voids,s=v.source;
        switch(fault){
            case 'count':s.count=1;break;
            case 'truncated':s.truncated=true;break;
            case 'bounds':s.samples[0].bounds[0]=49;break;
            case 'exterior-contact':s.samples[0].bounds[0]=50;break;
            case 'seed':s.samples[0].raster_seed=[56,55];break;
            case 'pixel-area':s.samples[0].pixels=2;break;
            case 'duplicate':s.samples[1]=structuredClone(s.samples[0]);break;
            case 'order':s.samples.reverse();break;
            case 'capacity':s.samples=Array(17).fill(s.samples[0]);break;
            case 'authority':v.not_source_approval=false;break;
            case 'contract':v.contract='other';break;
            case 'null':r.topology_diagnostics.raster_voids=null;break;
        }
        assert.throws(()=>parseSourceGeometrySupport(r,input),/RASTER_VOIDS_INVALID/);
    });
}
