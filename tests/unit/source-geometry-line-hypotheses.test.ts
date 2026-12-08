import assert from 'node:assert/strict';import test from 'node:test';
import {sourceGeometryLineHypotheses} from '@cader/profile';
import type {SourceGeometrySupportReport}from'@cader/dsh-adapter';
const group={source_sha256:'a'.repeat(64),group_ref:'b'.repeat(64),bounds:[0,0,20,20]as[number,number,number,number],protected_ports:[{side:'right' as const,coordinate:10}]};
const observations=():NonNullable<SourceGeometrySupportReport['source_observations']>=>({contract:'source-axis-observations/1',coordinate_system:'original-source-pixels',min_run_pixels:7,truncated:false,runs:[{axis:'horizontal',start:[4,10.5],end:[19,10.5],thickness:3,pixels:30,effective_ink_width:1.3712418300653593}],not_source_approval:true});
test('measured shapes preserve exact source values; optional explicit port variant grants no authority',()=>{
 const o=observations(),before=structuredClone(o),r=sourceGeometryLineHypotheses(group,o),h=r.hypotheses[0]!;
 assert.deepEqual(h.shape,{kind:'line',start:[4,10.5],end:[19,10.5],width:o.runs[0]!.effective_ink_width});
 assert.deepEqual(h.port_bound_shape,{...h.shape,end:{protected_port:0}});assert.deepEqual(h.port_bindings,[{endpoint:'end',protected_port:0}]);
 assert.deepEqual(o,before);assert.equal(r.group_ref,group.group_ref);assert.equal(r.coordinate_space,'source-pixels');assert.equal(r.complete_drawing_plan,false);assert.equal(r.native_writes_dispatched,0);assert.equal(r.quality_accepted,false);
 h.shape.start=[99,99];assert.deepEqual(o,before);
});
for(const width of [undefined,NaN,.1,21])test('unavailable/unrepresentable effective width is omitted without binary fallback: '+width,()=>{const o=observations();o.runs[0]!.effective_ink_width=width;const r=sourceGeometryLineHypotheses(group,o);assert.equal(r.offered_count,0);assert.equal(r.not_offered_count,1);assert.match(r.omitted_preview[0]!.reason,/WIDTH/);});
test('line hypotheses do not connect an interior endpoint or choose among ambiguous ports',()=>{
 const o=observations();o.runs[0]!.end[0]=18;assert.equal(sourceGeometryLineHypotheses(group,o).hypotheses[0]!.port_bound_shape,undefined);
 o.runs[0]!.end[0]=19;const r=sourceGeometryLineHypotheses({...group,protected_ports:[...group.protected_ports,{side:'right',coordinate:11}]},o);assert.equal(r.hypotheses[0]!.port_binding_ambiguous,true);assert.equal(r.hypotheses[0]!.port_bound_shape,undefined);
});
test('readonly hints preserve both explicit crossing choices without altering literal coordinates',()=>{
 const o=observations();o.runs[0]!.start[0]=0;const r=sourceGeometryLineHypotheses({...group,protected_ports:[{side:'left',coordinate:10},...group.protected_ports]},o),h=r.hypotheses[0]!;
 assert.deepEqual(h.shape.start,[0,10.5]);assert.deepEqual(h.port_bound_shape?.start,{protected_port:0});assert.deepEqual(h.port_bound_shape?.end,{protected_port:1});
});
test('bounded line hypotheses expose omissions and never promise complete geometry',()=>{
 const o=observations();o.runs=Array.from({length:30},()=>structuredClone(o.runs[0]!));o.truncated=true;const r=sourceGeometryLineHypotheses(group,o);assert.equal(r.offered_count,16);assert.equal(r.not_offered_count,14);assert.equal(r.source_observations_truncated,true);assert.equal(r.complete_drawing_plan,false);
 assert.equal(sourceGeometryLineHypotheses(group,undefined).offered_count,0);
});
test('non-axis or out-of-box measurements are not repaired into a guessed candidate',()=>{const o=observations();o.runs[0]!.end[1]=11;assert.equal(sourceGeometryLineHypotheses(group,o).offered_count,0);o.runs[0]!.end=[25,10.5];assert.equal(sourceGeometryLineHypotheses(group,o).offered_count,0);o.runs[0]!.end=[19,10.5];o.runs[0]!.axis='diagonal' as any;assert.equal(sourceGeometryLineHypotheses(group,o).offered_count,0);});
