import test from 'node:test';
import assert from 'node:assert/strict';
import {sourceQueryBounds,sourceQueryFrame,sourceNormalizedPorts,sourceGeometryPixelShapes,sourceGeometryCandidate,sourceGeometryGroup,sourceDigest} from '@cader/profile';
import {geometryFixture} from './source-geometry-fixture.js';

test('repair queries explicitly map the actual displayed source frame, not the smaller defect or CAD pixels',()=>{
 const frame={left:100,top:200,width:200,height:100},defect={left:140,top:220,width:20,height:30};
 assert.deepEqual(sourceQueryBounds([.2,.2,.3,.5],'repair-normalized',frame),[140,220,160,250]);
 assert.deepEqual(sourceQueryFrame(frame,defect).current_defect_normalized,[.2,.2,.3,.5]);
 assert.deepEqual(sourceQueryBounds([140,220,160,250],undefined,frame),[140,220,160,250]);
 assert.deepEqual(sourceQueryBounds([0,0,1,1],'source-pixels',frame),[0,0,1,1],'Never infer normalization from small original coordinates');
});
for(const bounds of [[-.01,0,.5,.5],[0,0,1.001,1],[.5,.5,.4,.8],[0,0,NaN,1]])test('unsupported normalized query is refused, not clamped: '+JSON.stringify(bounds),()=>assert.throws(()=>sourceQueryBounds(bounds,'repair-normalized',{left:100,top:200,width:200,height:100}),/SOURCE_QUERY/));
test('exact source-pixel edges round-trip without a one-pixel enlargement from floating point',()=>{const f={left:2339,top:1252,width:136,height:227},b=[2404,1300,2432,1436];assert.deepEqual(sourceQueryBounds([(b[0]!-f.left)/f.width,(b[1]!-f.top)/f.height,(b[2]!-f.left)/f.width,(b[3]!-f.top)/f.height],'repair-normalized',f),b);});
test('normalized geometry converts every primitive but preserves width units and angles',()=>{
 const bounds:any=[100,200,300,300],shapes:any=[{kind:'line',start:[.1,.2],end:[.9,.8],width:2},{kind:'rectangle',bounds:[.1,.2,.8,.9]},{kind:'circle',center:[.5,.5],radius:.1},{kind:'arc',center:[.5,.5],radius:.2,start_degrees:30,sweep_degrees:60},{kind:'polyline',points:[[.1,.2],[.8,.6]],closed:false}];
 const actual:any=sourceGeometryPixelShapes(bounds,shapes,'group-normalized');
 assert.deepEqual(actual[0],{kind:'line',start:[120,220],end:[280,280],width:2});assert.deepEqual(actual[1].bounds,[120,220,260,290]);assert.deepEqual(actual[2],{kind:'circle',center:[200,250],radius:10});assert.equal(actual[3].radius,20);assert.equal(actual[3].start_degrees,30);assert.equal(actual[3].sweep_degrees,60);assert.deepEqual(actual[4].points,[[120,220],[260,260]]);assert.deepEqual(shapes[0].start,[.1,.2]);
});
test('source-pixel proposals remain unchanged and do not get normalized heuristically',()=>{const shape:any={kind:'line',start:[.1,.2],end:[.9,.8]};assert.deepEqual(sourceGeometryPixelShapes([0,0,50,60],[shape]),[shape]);});
test('normalized proposals produce the same canonical source targets through the existing compiler',()=>{const f=geometryFixture();const proposal={...f.proposal,coordinate_space:'group-normalized',shapes:[{kind:'line',start:[.25,.25],end:[.75,.25]}]};assert.deepEqual(sourceGeometryCandidate(f.index,f.work,f.group,proposal as any).inside,f.candidate.inside);assert.equal(f.work.pending_source_geometry,undefined);});
test('normalized metadata preserves exact protected endpoints under the unchanged port gate',()=>{
 const f=geometryFixture();Object.assign(f.index.items[0],{points:[[30,60],[110,60]],bounds:[30,60,110,60],pixel_length:80});f.work.index_sha256=sourceDigest(f.index);const g=sourceGeometryGroup(f.index,f.work,[50,50,90,90],{tile:0,crop:{left:50,top:50,width:40,height:40},source_ids:['old']});
 const ports=sourceNormalizedPorts(g.bounds,g.protected_ports);assert.equal(ports.length,2);const p:any={group_ref:g.group_ref,bounds:g.bounds,coordinate_space:'group-normalized',shapes:[{kind:'line',start:ports[0]!.point,end:ports[1]!.point}]};assert.equal(sourceGeometryCandidate(f.index,f.work,g,p).targets.length,3);p.shapes[0].start[1]+=.001;assert.throws(()=>sourceGeometryCandidate(f.index,f.work,g,p),/EXTERIOR_CONNECTION_REQUIRED/);
});
for(const shape of [{kind:'line',start:[-1,0],end:[1,1]},{kind:'circle',center:[.5,.5],radius:2},{kind:'rectangle',bounds:[.8,.1,.2,.9]}])test('invalid normalized primitive is refused before any Native work: '+shape.kind,()=>{const f=geometryFixture();assert.throws(()=>sourceGeometryCandidate(f.index,f.work,f.group,{...f.proposal,coordinate_space:'group-normalized',shapes:[shape]}as any),/SOURCE_GEOMETRY/);assert.equal(f.work.active_batch,undefined);assert.equal(f.work.pending_source_geometry,undefined);});

test('unknown coordinate spaces are refused rather than interpreted as another image or CAD frame',()=>{assert.throws(()=>sourceQueryBounds([0,0,1,1],'cad' as any,{left:0,top:0,width:100,height:100}),/SOURCE_QUERY_FRAME_INVALID/);assert.throws(()=>sourceGeometryPixelShapes([0,0,50,60],[],'cad' as any),/SOURCE_GEOMETRY_FRAME_INVALID/);});
