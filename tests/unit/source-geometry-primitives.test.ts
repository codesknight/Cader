import test from 'node:test';import assert from 'node:assert/strict';
import {sourcePrimitivePath,sourceGeometryTargets,sourceGeometryPenBounds} from '@cader/profile';
const source={sha256:'a'.repeat(64),width:500,height:400};
test('geometric primitives compile into bounded editable paths without task-specific symbols',()=>{
 const targets=sourceGeometryTargets(source,[50,50,200,200],[{kind:'line',start:[50,80],end:[200,80]},{kind:'rectangle',bounds:[70,90,120,180]},{kind:'circle',center:[155,140],radius:30}]);
 assert.equal(targets.length,3);assert.deepEqual(targets.map(p=>p.closed),[false,true,true]);assert.ok(targets[2]!.points.length>=24);assert.ok(targets[2]!.points.every(([x,y])=>Math.abs(Math.hypot(x-155,y-140)-30)<1e-8));assert.equal(new Set(targets.map(p=>p.id)).size,3);
});
test('circle chord approximation error stays below 0.15 source pixels',()=>{
 for(const radius of [1,7,30,200]){const p=sourcePrimitivePath({kind:'circle',center:[250,250],radius}),n=p.points.length;assert.ok(n<=256);assert.ok(radius*(1-Math.cos(Math.PI/n))<=.15+1e-9);}
});
test('arc direction is defined in source pixel coordinates, without a CAD-angle guess',()=>{
 const p=sourcePrimitivePath({kind:'arc',center:[50,50],radius:20,start_degrees:0,sweep_degrees:90});assert.deepEqual(p.points[0],[70,50]);assert.ok(Math.abs(p.points.at(-1)![0]-50)<1e-8);assert.equal(p.points.at(-1)![1],70);assert.equal(p.closed,false);
});
test('semantically equal primitive inputs have stable proposal IDs',()=>{
 const a=sourceGeometryTargets(source,[50,50,200,200],[{kind:'line',start:[60,60],end:[180,180],width:1}]);
 const b=sourceGeometryTargets(source,[50,50,200,200],[{width:1,end:[180,180],start:[60,60],kind:'line'}]);assert.deepEqual(a,b);
});
test('rectangle pen bounds include its join offsets',()=>{assert.deepEqual(sourceGeometryPenBounds(sourcePrimitivePath({kind:'rectangle',bounds:[10,10,30,20],width:2})),[9,9,31,21]);});
for(const shape of [{kind:'circle',center:[10,10],radius:-1},{kind:'arc',center:[10,10],radius:5,start_degrees:0,sweep_degrees:360},{kind:'line',start:[10,10],end:[10,10]},{kind:'polyline',points:[[10,10],[20,10],[10,10]],closed:false},{kind:'line',start:[10,10],end:[20,10],approved:true},{kind:'line',start:[10,10],end:[20,10],width:NaN}]as any[])test('invalid or backtracking primitive is refused: '+JSON.stringify(shape),()=>assert.throws(()=>sourcePrimitivePath(shape),/SOURCE_GEOMETRY_/));
test('new target outside the source ROI or without a protected image margin is refused',()=>{
 assert.throws(()=>sourceGeometryTargets(source,[50,50,200,200],[{kind:'line',start:[40,60],end:[180,180]}]),/OUTSIDE_SCOPE/);assert.throws(()=>sourceGeometryTargets(source,[0,0,100,100],[{kind:'line',start:[1,1],end:[90,90]}]),/IMAGE_MARGIN/);
});
