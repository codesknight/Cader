import test from 'node:test';import assert from 'node:assert/strict';
import {splitSourceGeometry,sourceSegmentInterval,sourceExteriorSegments} from '@cader/profile';

test('local geometry split keeps crossing exterior coordinates and width without rounding',()=>{
 const source={points:[[0.125,5],[20.875,5]]as [number,number][],closed:false,stroke_width:1.25},prior=structuredClone(source),r=splitSourceGeometry(source,[8,0,12,10]);
 assert.deepEqual(source,prior);assert.equal(r.intersects,true);assert.deepEqual(r.outside,[{points:[[0.125,5],[8,5]],closed:false,stroke_width:1.25},{points:[[12,5],[20.875,5]],closed:false,stroke_width:1.25}]);
 assert.deepEqual(sourceExteriorSegments(source,[8,0,12,10]),r.outside.flatMap(p=>sourceExteriorSegments(p,[8,0,12,10])));
});
test('contained and disjoint paths do not invent boundary geometry',()=>{
 const p={points:[[2,2],[4,4]]as [number,number][],closed:false,stroke_width:1};assert.deepEqual(splitSourceGeometry(p,[0,0,10,10]),{intersects:true,outside:[]});assert.deepEqual(splitSourceGeometry(p,[10,10,20,20]),{intersects:false,outside:[p]});
});
test('closed path joining across its start preserves the external walk',()=>{
 const p={points:[[0,0],[20,0],[20,20],[0,20]]as [number,number][],closed:true,stroke_width:1},r=splitSourceGeometry(p,[8,-2,12,2]);assert.equal(r.outside.length,1);assert.deepEqual(r.outside[0]!.points,[[12,0],[20,0],[20,20],[0,20],[0,0],[8,0]]);assert.equal(r.outside[0]!.closed,false);
});
for(const [a,b,expected]of [[[0,5],[20,5],[.4,.6]],[[10,-5],[10,15],[.25,.75]],[[0,0],[20,20],[.4,.5]],[[0,-1],[20,-1],null]]as const)test('line/box interval '+JSON.stringify([a,b]),()=>{assert.deepEqual(sourceSegmentInterval([...a],[...b],[8,0,12,10]),expected);});
test('repeated graph walk outside the region remains in its original order',()=>{
 const p={points:[[0,0],[5,0],[0,0],[0,10],[20,10]]as [number,number][],closed:false,stroke_width:1},r=splitSourceGeometry(p,[8,8,12,12]);assert.deepEqual(r.outside[0]!.points,[[0,0],[5,0],[0,0],[0,10],[8,10]]);assert.deepEqual(r.outside[1]!.points,[[12,10],[20,10]]);
});
for(const box of [[0,0,0,1],[2,2,1,3],[0,0,Infinity,2]]as [number,number,number,number][])test('invalid clip box is rejected: '+box,()=>{assert.throws(()=>sourceSegmentInterval([0,0],[1,1],box),/CLIP_INVALID/);});
