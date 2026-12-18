import test from 'node:test';import assert from 'node:assert/strict';
import {sourceGeometryGroup,sourceGeometryQueryAlternatives,sourceDigest,sourceGeometryCandidate} from '@cader/profile';
import {geometryFixture} from './source-geometry-fixture.js';
const scope={tile:0,crop:{left:50,top:50,width:60,height:40},source_ids:['old']};
const bounds=[50,50,110,90] as [number,number,number,number];

test('mixed ROI stays refused; alternative has complete original gate admission without text or widened scope',()=>{
 const f=geometryFixture({protectedText:true}),before=sourceDigest(f.work),reply=sourceGeometryQueryAlternatives(f.index,f.work,bounds,scope);
 assert.throws(()=>sourceGeometryGroup(f.index,f.work,bounds,scope),/LITERAL_TEXT_PROTECTED/);
 assert.equal(reply.original_query_still_refused,true);assert.equal(reply.native_writes_dispatched,0);assert.equal(reply.quality_accepted,false);assert.equal(reply.read_only,true);
 assert.deepEqual(reply.protected_source_text,[{id:'label',bounds:[90,50,110,90],editable:false}]);assert.equal(reply.suggestions.length,1);
 const selected=reply.suggestions[0]!;assert.deepEqual(selected.bounds,[50,50,90,90]);assert.equal(selected.group_ref,sourceGeometryGroup(f.index,f.work,selected.bounds,scope).group_ref);
 assert.deepEqual(selected.next_readonly_action,{tool:'cader_source_geometry_group',arguments:{bounds:[50,50,90,90],coordinate_space:'source-pixels'}});assert.equal(sourceDigest(f.work),before);
});
test('actual geometry compiler supports advertised original-pixel width boundaries; this grants no source proof',()=>{
 const f=geometryFixture({protectedText:true}),reply=sourceGeometryQueryAlternatives(f.index,f.work,bounds,scope),g=sourceGeometryGroup(f.index,f.work,reply.suggestions[0]!.bounds,scope);
 for(const width of [reply.source_geometry_capabilities.minimum,reply.source_geometry_capabilities.maximum]){
  const value=sourceGeometryCandidate(f.index,f.work,g,{...f.proposal,group_ref:g.group_ref,shapes:[{kind:'line',start:[60,60],end:[80,60],width}]});assert.equal(value.inside[0]!.stroke_width,width);
 }
 assert.throws(()=>sourceGeometryCandidate(f.index,f.work,g,{...f.proposal,shapes:[{kind:'line',start:[60,60],end:[80,60],width:.24}]}),/WIDTH/);
 assert.equal(f.work.pending_source_geometry,undefined);
});
for(const fault of ['busy','unknown','changed-index','outside','not-refused']as const)test('alternative planning cannot bypass '+fault,()=>{
 const f=geometryFixture({protectedText:true});let roi=bounds,request=scope;
 if(fault==='busy')f.work.active_batch={};if(fault==='unknown')f.work.items.old.status='unknown';if(fault==='changed-index')f.work.index_sha256='0'.repeat(64);
 if(fault==='outside')request={...scope,crop:{left:150,top:150,width:10,height:10}};if(fault==='not-refused')roi=[50,50,90,90];
 assert.throws(()=>sourceGeometryQueryAlternatives(f.index,f.work,roi,request),/SOURCE_/);assert.equal(f.work.pending_source_geometry,undefined);
});
test('fully blocked ROI and unrelated free areas return no admission, without masking text',()=>{
 const f=geometryFixture({protectedText:true});Object.assign(f.index.items[2],{bounds:[50,50,110,90]});f.work.index_sha256=sourceDigest(f.index);
 assert.equal(sourceGeometryQueryAlternatives(f.index,f.work,bounds,scope).suggestions.length,0);
 const g=geometryFixture({protectedText:true});assert.equal(sourceGeometryQueryAlternatives(g.index,g.work,bounds,{...scope,source_ids:['safe']}).suggestions.length,0);
});
test('multiple fractional source-text boxes are conservatively protected; suggestions still pass unchanged gate',()=>{
 const f=geometryFixture({protectedText:true});f.index.items[2].bounds=[95.2,70.2,110,90];f.index.items.push({id:'second',kind:'text',status:'proposal',text:'B',bounds:[100,50,110,65]});f.work.items.second={status:'pending',entity_ids:[],operation_ids:[]};f.work.index_sha256=sourceDigest(f.index);
 const reply=sourceGeometryQueryAlternatives(f.index,f.work,bounds,scope);assert.ok(reply.suggestions.length>0);assert.ok(reply.suggestions.length<=4);assert.ok(reply.examined_candidates<=12);
 for(const s of reply.suggestions){assert.ok(s.bounds.every(Number.isSafeInteger));assert.equal(s.group_ref,sourceGeometryGroup(f.index,f.work,s.bounds,scope).group_ref);assert.ok(s.bounds[0]>=50&&s.bounds[1]>=50&&s.bounds[2]<=110&&s.bounds[3]<=90);}
 assert.equal(reply.protected_source_text_count,2);
});
