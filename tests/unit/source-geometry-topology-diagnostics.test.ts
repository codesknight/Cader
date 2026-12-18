import test from'node:test';import assert from'node:assert/strict';
import{parseSourceGeometrySupport}from'@cader/dsh-adapter';
import{sourceGeometrySupportInput}from'@cader/profile';import{geometryFixture}from'./source-geometry-fixture.js';
function fixture(){
 const f=geometryFixture({crossing:true}),input=sourceGeometrySupportInput(f.index,f.group,f.candidate.inside),r=structuredClone(f.support);
 r.proposal_topology={components:1,holes:0,ports:[{side:'left',coordinate:60}],port_groups:[[0]]};r.ports_match=false;r.port_groups_match=false;r.geometry_supported=false;
 r.topology_diagnostics={contract:'source-geometry-topology-diagnostics/1',coordinate_system:'original-source-pixels; half-open crop',sample_limit:16,failure_reasons:['MISSING_BOUNDARY_CONTACT'],missing_source_contacts:{count:1,samples:[{side:'right',coordinate:60,raster_contact:[input.bounds[2]-1,60]}]},unexpected_proposal_contacts:{count:0,samples:[]},ambiguous_contacts:{count:0,samples:[]},protected_ports_observed_in_source:true,not_source_approval:true,scope:'Raster evidence only, not connection instructions'};return{input,r};
}
test('boundary diagnostics reach caller unchanged but cannot promote refusal',()=>{
 const {r,input}=fixture(),parsed=parseSourceGeometrySupport(r,input);assert.equal(parsed,r);assert.equal(parsed.geometry_supported,false);assert.equal(parsed.protected_ports_match,true);assert.equal(parsed.topology_diagnostics!.missing_source_contacts.samples[0]!.raster_contact[0],input.bounds[2]-1);
 assert.throws(()=>parseSourceGeometrySupport({...r,geometry_supported:true},input),/FALSE_SUPPORT/);
 const old=structuredClone(r);delete old.topology_diagnostics;assert.equal(parseSourceGeometrySupport(old,input).geometry_supported,false);
});
for(const fault of['count','point','failure-code','authority','protected','capacity','contract','coordinate-frame','null']as const)test('reject tampered boundary diagnostic: '+fault,()=>{
 const{r,input}=fixture(),d=r.topology_diagnostics;
 switch(fault){case'count':d.missing_source_contacts.count=2;break;case'point':d.missing_source_contacts.samples[0].raster_contact[0]++;break;case'failure-code':d.failure_reasons=[];break;case'authority':d.not_source_approval=false;break;case'protected':d.protected_ports_observed_in_source=false;break;case'capacity':d.sample_limit=17;break;case'contract':d.contract='other';break;case'coordinate-frame':d.coordinate_system='CAD';break;case'null':r.topology_diagnostics=null;break;}
 assert.throws(()=>parseSourceGeometrySupport(r,input),/TOPOLOGY_DIAGNOSTICS_INVALID/);
});
