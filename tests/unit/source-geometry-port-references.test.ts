import test from 'node:test';
import assert from 'node:assert/strict';
import {assertToolArguments,sourceGeometryPrimitiveSchema} from '@cader/dsh-adapter';
import {sourceGeometryPortReferences,sourceGeometryConnectionFeedback,sourceGeometryResolvedPixelShapes,sourceGeometryCandidate,sourceGeometryGroup,sourceDigest} from '@cader/profile';
import {geometryFixture} from './source-geometry-fixture.js';

const group:any={bounds:[100,200,180,260],protected_ports:[{side:'left',coordinate:217.25},{side:'right',coordinate:228.5},{side:'top',coordinate:135.5},{side:'bottom',coordinate:160.25}]};
test('named ports resolve geometric edges, not the final raster pixels, on all four sides',()=>{
    assert.deepEqual(sourceGeometryPortReferences(group).map(r=>r.source_point),[[100,217.25],[180,228.5],[135.5,200],[160.25,260]]);
    assert.deepEqual(sourceGeometryPortReferences(group).map(r=>r.reference),[0,1,2,3].map(protected_port=>({protected_port})));
});
for(const space of ['source-pixels','group-normalized']as const)test('port vertices retain exact coordinates in mixed '+space+' proposals',()=>{
    const shapes:any=[{kind:'line',start:{protected_port:1},end:space==='group-normalized'?[.5,.5]:[140,230],width:1.2},{kind:'polyline',points:[{protected_port:2},space==='group-normalized'?[.5,.5]:[140,230],{protected_port:3}],closed:false}];
    const before=structuredClone(shapes),actual:any=sourceGeometryResolvedPixelShapes(group,shapes,space);
    assert.deepEqual(actual[0],{kind:'line',start:[180,228.5],end:[140,230],width:1.2});
    assert.deepEqual(actual[1].points,[[135.5,200],[140,230],[160.25,260]]);
    assert.deepEqual(shapes,before,'Input and bound group remain unchanged');
});
for(const ref of [{protected_port:-1},{protected_port:4},{protected_port:.5},{protected_port:NaN},{protected_port:0,x:100},{port:0}])test('invalid/foreign endpoint reference is rejected: '+JSON.stringify(ref),()=>{
    assert.throws(()=>sourceGeometryResolvedPixelShapes(group,[{kind:'line',start:ref,end:[140,230]}]as any),/SOURCE_GEOMETRY_PORT_REFERENCE_INVALID/);
});
test('a source-observed raster port cannot be supplied as a trusted Native port reference',()=>{
    assert.throws(()=>sourceGeometryResolvedPixelShapes({...group,protected_ports:[]},[{kind:'line',start:{protected_port:0},end:[140,230]}]),/PORT_REFERENCE_INVALID/);
});
test('actual shared tool Schema accepts only line/polyline endpoint references',()=>{
    const tool={name:'geometry-input-fixture',parameters:sourceGeometryPrimitiveSchema};
    for(const shape of [{kind:'line',start:{protected_port:0},end:[120,220]},{kind:'polyline',points:[[110,220],{protected_port:1}],closed:false}])assert.doesNotThrow(()=>assertToolArguments(tool,shape));
    for(const shape of [{kind:'line',start:{protected_port:-1},end:[120,220]},{kind:'line',start:{protected_port:0,x:10},end:[120,220]},{kind:'circle',center:{protected_port:0},radius:5}])assert.throws(()=>assertToolArguments(tool,shape));
});
test('compiler binds references to the exact queried group and preserves exterior paths',()=>{
    const f=geometryFixture();Object.assign(f.index.items[0],{points:[[30,60],[110,60]],bounds:[30,60,110,60],pixel_length:80});f.work.index_sha256=sourceDigest(f.index);
    const g=sourceGeometryGroup(f.index,f.work,[50,50,90,90],{tile:0,crop:{left:50,top:50,width:40,height:40},source_ids:['old']});
    const p:any={group_ref:g.group_ref,bounds:g.bounds,shapes:[{kind:'line',start:{protected_port:0},end:{protected_port:1}}]};
    const actual=sourceGeometryCandidate(f.index,f.work,g,p);
    assert.equal(actual.targets.length,3);assert.equal(g.exterior_certificate.equivalent,true);
    assert.deepEqual(actual.inside[0]!.points,[[50,60],[90,60]]);
    assert.throws(()=>sourceGeometryCandidate(f.index,f.work,g,{...p,group_ref:'0'.repeat(64)}),/GROUP_CHANGED/);
    assert.throws(()=>sourceGeometryCandidate(f.index,f.work,g,{...p,shapes:[{kind:'line',start:[50,60],end:[89,60]}]}),error=>{
        assert.equal((error as Error).message,'SOURCE_GEOMETRY_EXTERIOR_CONNECTION_REQUIRED');
        assert.deepEqual((error as Error).cause,{missing_protected_port_indices:[1]});
        const feedback=sourceGeometryConnectionFeedback(error,g).connection_diagnostic!;
        assert.deepEqual(feedback.missing_protected_ports,[sourceGeometryPortReferences(g)[1]]);
        assert.equal(feedback.required_port_count,2);assert.equal(feedback.proposal_not_modified,true);return true;
    },'Numeric raster-edge coordinates are NOT silently snapped');
    assert.throws(()=>sourceGeometryCandidate(f.index,f.work,g,{...p,shapes:[{kind:'line',start:{protected_port:0},end:[91,60]}]}),/TARGET_OUTSIDE_SCOPE/);
    assert.equal(f.work.pending_source_geometry,undefined);assert.equal(f.work.active_batch,undefined);
});

for(const indices of [[],[0,0],[-1],[4],[.5],[NaN],['0']]as const)test('connection feedback refuses invalid compiler indices '+JSON.stringify(indices),()=>{
    assert.deepEqual(sourceGeometryConnectionFeedback(Error('SOURCE_GEOMETRY_EXTERIOR_CONNECTION_REQUIRED',{cause:{missing_protected_port_indices:indices}}),group),{});
});
test('all missing protected vertices are reported without inventing a line proposal',()=>{
    const error=Error('SOURCE_GEOMETRY_EXTERIOR_CONNECTION_REQUIRED',{cause:{missing_protected_port_indices:[1,3]}}),before=structuredClone(group);
    assert.deepEqual(sourceGeometryConnectionFeedback(error,group).connection_diagnostic!.missing_protected_ports,[sourceGeometryPortReferences(group)[1],sourceGeometryPortReferences(group)[3]]);
    assert.deepEqual(group,before);assert.deepEqual(sourceGeometryConnectionFeedback(Error('OTHER'),group),{});
});
