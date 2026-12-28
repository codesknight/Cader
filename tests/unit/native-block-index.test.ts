import assert from 'node:assert/strict';
import { pathToFileURL } from 'node:url';
import { resolve } from 'node:path';
import test from 'node:test';

const {validateBlockIndex}=await import(pathToFileURL(resolve('packages/profile/dist/native-block-index.js')).href);
const source='1'.repeat(64), dxf='2'.repeat(64);
function specimen() {
  const info={scope:'unnamed_definition',members:2,types:{LINE:1,TEXT:1},
    review_only:true,write_authorized:false,complete_database:false};
  const route={strategy:'native',review:true,warnings:['unnamed_block_index_only'],block_index:info};
  const model={schema:'cader.engineering.v1',source:{sha256:source},route:structuredClone(route),
    backing:{file:'drawing.dxf',sha256:dxf},verification:{edits:0,sha256:dxf},
    drawing:{blocks:[{handle:'aa',name:'',count:2,xref:false}],entities:[
      {handle:'AB',owner:'AA',type:'LINE',layout:null,editable:[]},
      {handle:'AC',owner:'aa',type:'TEXT',layout:null,editable:[],text:'PRIVATE'},
      {handle:'AD',owner:'1',type:'LINE',layout:'Model',editable:[]},
    ]}};
  return {info,route,model};
}

test('unnamed block validation exposes only typed counts and requires the original model',()=>{
  const {info,model,route}=specimen();
  const safe=validateBlockIndex(info,model,route,source,dxf,3);
  assert.deepEqual(safe,info);
  assert.doesNotMatch(JSON.stringify(safe),/aa|PRIVATE|Model|owner|handle|\d{64}/);
  assert.throws(()=>validateBlockIndex(info,model,route,dxf,source,3));
  assert.throws(()=>validateBlockIndex(info,model,route,source,dxf,4));
  for(const extra of [{members:1},{types:{LINE:2}},{types:{LINE:1,PRIVATE:1}},{complete_database:true},
    {write_authorized:true},{review_only:false},{edits:[]},{handle:'AB'}]){
    const changed={...info,...extra};
    const next={...route,block_index:changed};
    assert.throws(()=>validateBlockIndex(changed,{...model,route:next},next,source,dxf,3));
  }
});

test('reject synthetic, editable and ambiguous unnamed block members',()=>{
  for(const extra of [{owner:'11'},{handle:'aC'},{layout:'Model'},{parent:'AD'},{editable:['move']},
      {type:'UNKNOWN'},{type:'TEXT'},{handle:'0'},{handle:'AA'}]) {
    const {info,route,model}=specimen();
    Object.assign(model.drawing.entities[0]!,extra);
    assert.throws(()=>validateBlockIndex(info,model,route,source,dxf,3));
  }
  for(const extra of [{name:'a'},{name:' '},{count:1},{xref:true},{handle:'0'}]) {
    const {info,route,model}=specimen();
    Object.assign(model.drawing.blocks[0]!,extra);
    assert.throws(()=>validateBlockIndex(info,model,route,source,dxf,3));
  }
  const {info,route,model}=specimen();
  assert.throws(()=>validateBlockIndex(info,model,{...route,warnings:[]},source,dxf,3));
  assert.throws(()=>validateBlockIndex(info,{...model,verification:{edits:1,sha256:dxf}},route,source,dxf,3));
  Object.assign(model.drawing.entities[2]!,{editable:['endpoint']});
  assert.throws(()=>validateBlockIndex(info,model,route,source,dxf,3));
});
