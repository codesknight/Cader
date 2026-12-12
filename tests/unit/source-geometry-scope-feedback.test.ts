import test from 'node:test';
import assert from 'node:assert/strict';
import {sourceGeometryTargets,sourceGeometryScopeFeedback,sourceGeometryPixelShapes} from '@cader/profile';
import type {PixelBox} from '@cader/dsh-adapter';
const source={sha256:'a'.repeat(64),width:500,height:400};
const bounds:PixelBox=[50,50,110,100];
function refusal(shapes:Parameters<typeof sourceGeometryTargets>[2]){
    try { sourceGeometryTargets(source,bounds,shapes); } catch(error) { return error; }
    throw Error('Expected existing scope guard to refuse proposal');
}
test('scope rejection identifies the first offending primitive and centreline point without changing input',()=>{
    const shapes:any=[{kind:'line',start:[60,60],end:[90,90]},{kind:'circle',center:[100,80],radius:12}];
    const before=structuredClone(shapes),error=refusal(shapes),d=sourceGeometryScopeFeedback(error,bounds).scope_diagnostic!;
    assert.equal((error as Error).message,'SOURCE_GEOMETRY_TARGET_OUTSIDE_SCOPE');
    assert.equal(d.primitive_index,1);assert.equal(d.primitive_kind,'circle');assert.equal(d.violation,'centreline');
    assert.deepEqual(d.first_outside_point,{index:0,point:[112,80]});
    assert.deepEqual(d.allowed_centreline_bounds,bounds);assert.deepEqual(d.allowed_pen_bounds,[36,36,124,114]);
    assert.equal(d.not_source_approval,true);assert.deepEqual(shapes,before);
});
test('pen envelope outside its original guard has a distinct diagnosis even when every vertex is inside',()=>{
    const d=sourceGeometryScopeFeedback(refusal([{kind:'polyline',points:[[60,60],[100,60],[61,68]],closed:false,width:20}]),bounds).scope_diagnostic!;
    assert.equal(d.violation,'pen-envelope');assert.equal(d.first_outside_point,null);
    assert.ok(d.actual_pen_bounds[2]!>d.allowed_pen_bounds[2]!);
});
test('normalized proposals diagnose resolved original-source pixels and are still rejected',()=>{
    const shapes=sourceGeometryPixelShapes(bounds,[{kind:'circle',center:[.95,.5],radius:.2}],'group-normalized');
    const d=sourceGeometryScopeFeedback(refusal(shapes),bounds).scope_diagnostic!;
    assert.equal(d.coordinate_system,'original-source-pixels');assert.deepEqual(d.first_outside_point!.point,[117,75]);
});
test('feedback never reflects arbitrary causes, foreign bounds or non-finite numbers',()=>{
    const error=refusal([{kind:'line',start:[49,60],end:[90,60]}]) as Error;
    assert.deepEqual(sourceGeometryScopeFeedback(error,[51,50,110,100]),{});
    assert.deepEqual(sourceGeometryScopeFeedback(Error('unrelated',{cause:error.cause}),bounds),{});
    assert.deepEqual(sourceGeometryScopeFeedback(Error('SOURCE_GEOMETRY_TARGET_OUTSIDE_SCOPE',{cause:{hidden:'private response'}}),bounds),{});
    const cause=structuredClone(error.cause) as any;cause.pen_bounds[0]=NaN;
    assert.deepEqual(sourceGeometryScopeFeedback(Error(error.message,{cause}),bounds),{});
});
test('valid input stays byte-equivalent and an out-of-bounds input is never clamped',()=>{
    const valid:any=[{kind:'line',start:[50,60],end:[110,60]}],before=structuredClone(valid);
    const first=sourceGeometryTargets(source,bounds,valid);assert.deepEqual(sourceGeometryTargets(source,bounds,valid),first);assert.deepEqual(valid,before);
    const error=refusal([{kind:'line',start:[49.999,60],end:[110,60]}]);
    assert.deepEqual(sourceGeometryScopeFeedback(error,bounds).scope_diagnostic!.first_outside_point!.point,[49.999,60]);
});
