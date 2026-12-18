import assert from 'node:assert/strict';
import test from 'node:test';
import {parseSourceGeometrySupport} from '@cader/dsh-adapter';
import type {SourceGeometrySupportReport} from '@cader/dsh-adapter';
import {sourceGeometryCircleHypotheses,sourceGeometrySupportInput} from '@cader/profile';
import {geometryFixture} from './source-geometry-fixture.js';

type Measurements=NonNullable<SourceGeometrySupportReport['source_circle_observations']>;
const group={source_sha256:'a'.repeat(64),group_ref:'b'.repeat(64),bounds:[50,50,90,90] as [number,number,number,number]};
const measurements=():Measurements=>({contract:'source-circle-observations/1',coordinate_system:'original-source-pixels',sample_count:256,detected_count:1,evaluated_count:1,measured_count:1,truncated:false,candidates:[{center:[70.125,70.75],radius:10.125,effective_ink_width:.843781,observable_angles:256,supported_angles:252,support_fraction:252/256,fit_residual_pixels:.125,extent_inside_bounds:true}],not_source_approval:true,meaning:'Incomplete unclassified measurements, not approval.'});
function fixture(){
 const f=geometryFixture(),input={...sourceGeometrySupportInput(f.index,f.group,[]),observations_only:true as const};
 const report={...f.support,geometry_supported:false,proposed_item_ids:[],proposal_pixels:0,missing_pixels:f.support.source_pixels,unexplained_pixels:0,proposal_topology:{components:0,holes:0,ports:[],port_groups:[]},path_checks:[],source_circle_observations:measurements()};
 return {input,report};
}

test('circle hypotheses copy measured fractional geometry without granting or selecting a plan',()=>{
 const observed=measurements(),before=structuredClone(observed),r=sourceGeometryCircleHypotheses(group,observed);
 assert.deepEqual(r.hypotheses[0]!.shape,{kind:'circle',center:[70.125,70.75],radius:10.125,width:.843781});
 assert.equal(r.group_ref,group.group_ref);assert.equal(r.source_sha256,group.source_sha256);assert.equal(r.coordinate_space,'source-pixels');
 assert.equal(r.complete_drawing_plan,false);assert.equal(r.read_only,true);assert.equal(r.native_writes_dispatched,0);assert.equal(r.quality_accepted,false);
 r.hypotheses[0]!.shape.center[0]=99;assert.deepEqual(observed,before);
});
test('a partial circle is not clamped or moved inside its old certificate',()=>{
 const observed=measurements();Object.assign(observed.candidates[0]!,{center:[57,70],extent_inside_bounds:false});
 const before=structuredClone(observed),r=sourceGeometryCircleHypotheses(group,observed);
 assert.equal(r.offered_count,0);assert.match(r.omitted[0]!.reason,/EXTENT_OUTSIDE/);assert.deepEqual(observed,before);
});
for(const width of [undefined,NaN,.1,21])test('circle width is never guessed from an unavailable measurement: '+width,()=>{
 const observed=measurements();observed.candidates[0]!.effective_ink_width=width as number;
 assert.equal(sourceGeometryCircleHypotheses(group,observed).offered_count,0);
});
test('circle measurement omissions and capacity are explicit, with no complete-source claim',()=>{
 const observed=measurements();observed.candidates=Array.from({length:30},()=>structuredClone(observed.candidates[0]!));observed.truncated=true;
 const r=sourceGeometryCircleHypotheses(group,observed);assert.equal(r.offered_count,16);assert.equal(r.omitted.length,14);assert.equal(r.source_observations_truncated,true);
 assert.equal(sourceGeometryCircleHypotheses(group,undefined).offered_count,0);
 observed.candidates[0]!.support_fraction=.5;assert.equal(sourceGeometryCircleHypotheses(group,observed).omitted[0]!.reason,'INSUFFICIENT_OBSERVED_CIRCULAR_INK');
});
test('source-circle observations are accepted only as readonly measurements, never geometry approval',()=>{
 const {input,report}=fixture();assert.equal(parseSourceGeometrySupport(report,input).geometry_supported,false);
 assert.throws(()=>parseSourceGeometrySupport({...report,geometry_supported:true},input),/SOURCE_CIRCLE_OBSERVATIONS_INVALID/);
 assert.throws(()=>parseSourceGeometrySupport(report,{...input,observations_only:undefined}),/SOURCE_CIRCLE_OBSERVATIONS_INVALID/);
});
for(const fault of ['null','authority','coordinate','radius','extent','center','width','angles','support','residual','counts','capacity','truncation']as const)test('source circle protocol rejects '+fault,()=>{
 const {input,report}=fixture(),m:any=report.source_circle_observations,c=m.candidates[0];
 switch(fault){case'authority':m.not_source_approval=false;break;case'coordinate':m.coordinate_system='cad';break;case'radius':c.radius=0;break;case'extent':c.radius=30;break;case'center':c.center[0]=NaN;break;case'width':c.effective_ink_width=21;break;case'angles':c.observable_angles=0;break;case'support':c.support_fraction=NaN;break;case'residual':c.fit_residual_pixels=-1;break;case'counts':m.measured_count=2;break;case'capacity':m.candidates=Array.from({length:17},()=>c);break;case'truncation':m.truncated=true;break;}
 assert.throws(()=>parseSourceGeometrySupport({...report,source_circle_observations:fault==='null'?null:m},input),/SOURCE_CIRCLE_OBSERVATIONS_INVALID/);
});
