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

function compound() {
  const {info,model,route}=specimen();
  const linked={inserts:1,attributes:2,seqends:1,seqend_owner:'insert_in_source_block_record_on_load'};
  const block_index={...info,types:{INSERT:1,POINT:1},linked};
  const next={...route,block_index};
  const member={owner:'AA',layout:null,editable:[]};
  const attrib={...member,owner:'AC',parent:'ac',type:'ATTRIB',text:'PRIVATE'};
  const rows=[
    {...member,type:'POINT',handle:'AB',geometry:{location:[1,2,3]},anchor:[1,2,3]},
    {...member,type:'INSERT',handle:'AC',geometry:{attributes:['be','BF']}},
    {...attrib,handle:'BE'}, {...attrib,handle:'BF'},
    ...model.drawing.entities.slice(2),
  ];
  const validate=()=>validateBlockIndex(block_index,{...model,route:next,drawing:{...model.drawing,entities:rows}},
    next,source,dxf,rows.length);
  return {validate,rows,block_index,linked};
}

test('separate direct POINT and INSERT membership from linked attributes and physical terminators',()=>{
  const {validate,block_index}=compound();
  const result=validate();
  assert.deepEqual(result,block_index);
  assert.doesNotMatch(JSON.stringify(result),/PRIVATE|BE|BF|AC|handle|location/);
  for (const extra of [{inserts:2},{attributes:1},{seqends:0},{seqends:2},{seqend_owner:'insert'},
    {attributes:9998},{handle:'AC'}]) {
    const sample=compound();
    Object.assign(sample.linked,extra);
    assert.throws(sample.validate);
  }
  const missing=compound();
  Reflect.deleteProperty(missing.block_index,'linked');
  assert.throws(missing.validate);
});

test('reject mismatched point coordinates and unlisted, displaced or misowned attribute children',()=>{
  for (const extra of [{anchor:[1,2,4]},{anchor:[1,2]},{geometry:{location:[1,2,Infinity]}}]) {
    const sample=compound();
    Object.assign(sample.rows[0]!,extra);
    assert.throws(sample.validate);
  }
  for (const extra of [{handle:'AD'},{layout:'Model'},{parent:'BE'},{owner:'aa'},{owner:'AB'},
    {editable:['move']},{type:'SEQEND'},{type:'TEXT'}]) {
    const sample=compound();
    Object.assign(sample.rows[2]!,extra);
    assert.throws(sample.validate);
  }
  for (const attributes of [[],['BF','BE'],['BE','BE'],['BE'],['BE','AD']]) {
    const sample=compound();
    Object.assign(sample.rows[1]!,{geometry:{attributes}});
    assert.throws(sample.validate);
  }
  const stray=compound();
  stray.rows.unshift({...stray.rows[2]!,handle:'CC'});
  assert.throws(stray.validate);
});
