import test from 'node:test';import assert from 'node:assert/strict';import {paletteOnlyNativeWmf,emptyNativeVisibilityFailure} from '@cader/dsh-adapter';
function wmf(paint=false){
 const record=(fn:number,values:number[]=[])=>{const b=Buffer.alloc(6+values.length*2);b.writeUInt32LE(3+values.length,0);b.writeUInt16LE(fn,4);values.forEach((v,i)=>b.writeUInt16LE(v,6+i*2));return b;};
 const body=Buffer.concat([record(0x20b,[0,0]),record(0x20c,[1000,1000]),...paint?[record(0x41b,[900,900,100,100])]:[],record(0)]),header=Buffer.alloc(40);header.writeUInt32LE(0x9ac6cdd7,0);header.writeInt16LE(1000,10);header.writeInt16LE(1000,12);header.writeUInt16LE(1440,14);let c=0;for(let i=0;i<20;i+=2)c^=header.readUInt16LE(i);header.writeUInt16LE(c,20);header.writeUInt16LE(1,22);header.writeUInt16LE(9,24);header.writeUInt16LE(0x300,26);header.writeUInt32LE((18+body.length)/2,28);return Buffer.concat([header,body]);
}
test('only a complete nonpainting Native metafile can be negative evidence',()=>{
 assert.equal(paletteOnlyNativeWmf(wmf()),true);assert.equal(paletteOnlyNativeWmf(wmf(true)),false);
 for(const b of [Buffer.alloc(10),wmf().subarray(0,-1),Buffer.concat([wmf(),Buffer.from([0,0])])])assert.equal(paletteOnlyNativeWmf(b),false);
 const corrupt=wmf();corrupt[20]=(corrupt[20]??0)^1;assert.equal(paletteOnlyNativeWmf(corrupt),false);
 const escape=wmf();escape.writeUInt16LE(0x626,44);assert.equal(paletteOnlyNativeWmf(escape),false);
});
test('empty actual selected export can only fail target visibility/readability',()=>{
 const result=emptyNativeVisibilityFailure({id:'scope',mode:'source-batch',geometry_only:true},[{object_id:17,text_string:'X'}],[{id:'required'}],[17]);
 assert.equal(result.structured.verdict,'fail');assert.equal(result.structured.defects[0]!.type,'primitive_not_visible');assert.deepEqual(result.structured.defects[0]!.entity_ids,[17]);assert(result.scope_report.geometry_checks.every(c=>c.status==='fail'));assert(result.structured.checklist.every(c=>c.status==='fail'));
});
test('negative evidence never promotes absence or foreign/incomplete target membership',()=>{
 const scope={id:'scope',mode:'source-batch',geometry_only:true},entities=[{object_id:17,text_string:'X'},{object_id:18,expected_absent:true}];
 assert.equal(emptyNativeVisibilityFailure(scope,entities,[{id:'required'}],[17]).scope_report.geometry_checks.find(c=>c.entity_id===18)!.status,'uncertain');
 for(const ids of [[99],[17,17],[]])assert.throws(()=>emptyNativeVisibilityFailure(scope,entities,[],ids),/NEGATIVE_SCOPE_INVALID/);
 assert.throws(()=>emptyNativeVisibilityFailure(scope,[{object_id:17},{object_id:19}],[],[17]),/NEGATIVE_SCOPE_INVALID/);
 assert.throws(()=>emptyNativeVisibilityFailure({...scope,geometry_only:false},entities,[],[17]),/NEGATIVE_SCOPE_INVALID/);
});
