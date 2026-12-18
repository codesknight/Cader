import test from'node:test';import assert from'node:assert/strict';
import{assertToolArguments,ToolArgumentsError,sourceGeometryPrimitiveSchema}from'@cader/dsh-adapter';
const schema={type:'object',properties:{shapes:{type:'array',items:sourceGeometryPrimitiveSchema}},required:['shapes'],additionalProperties:false};
test('known polyline errors identify its actual bad endpoint instead of other primitive branches',()=>{
 const before=structuredClone(schema),args={shapes:[{kind:'polyline',closed:false,points:[[1,1],[2,2],[{protected_port:0}]]}]},original=structuredClone(args);
 assert.throws(()=>assertToolArguments({name:'generic-shapes',parameters:schema},args),(e:unknown)=>{assert(e instanceof ToolArgumentsError);assert(e.issues.some(i=>i.path.startsWith('/shapes/0/points/2')));assert(!e.issues.some(i=>/\/(start|end|radius|center)$/.test(i.path)));return true;});assert.deepEqual(schema,before);assert.deepEqual(args,original);
});
for(const closed of [false,true])test('same kind alternatives retain closure and coordinate validation: '+closed,()=>{
 const valid={shapes:[{kind:'polyline',closed,points:[[1,1],[2,2],{protected_port:0}]}]};assert.doesNotThrow(()=>assertToolArguments({name:'shapes',parameters:schema},valid));
 for(const bad of [{...valid.shapes[0],closed:'false'},{...valid.shapes[0],points:[]},{...valid.shapes[0],points:[[1,'bad'],[2,2],[3,3]]}])assert.throws(()=>assertToolArguments({name:'shapes',parameters:schema},{shapes:[bad]}),ToolArgumentsError);
});
test('literal const payloads and ambiguous untagged unions are never rewritten',()=>{
 const literal={oneOf:[{type:'object',properties:{kind:{type:'string',const:'a'}},required:['kind']},{type:'object',properties:{kind:{type:'string',const:'b'}},required:['kind']}]};
 assert.doesNotThrow(()=>assertToolArguments({name:'literal',parameters:{type:'object',properties:{value:{const:literal}},required:['value']}},{value:structuredClone(literal)}));
 assert.throws(()=>assertToolArguments({name:'ambiguous',parameters:{oneOf:[{type:'number'},{type:'integer'}]}},1),ToolArgumentsError);
});
test('unknown kinds are refused without any coercion or default argument repair',()=>assert.throws(()=>assertToolArguments({name:'shapes',parameters:schema},{shapes:[{kind:'unknown',points:[]}] }),ToolArgumentsError));
test('indexed schema references retain original authoritative semantics',()=>{
 const refSchema={...schema,properties:{...schema.properties,copy:{$ref:'#/properties/shapes/items/oneOf/5'}}};
 assert.doesNotThrow(()=>assertToolArguments({name:'indexed-ref',parameters:refSchema},{shapes:[{kind:'line',start:[0,0],end:[1,1]}],copy:{kind:'polyline',closed:true,points:[[0,0],[1,1],[1,0]]}}));
 assert.throws(()=>assertToolArguments({name:'indexed-ref',parameters:refSchema},{shapes:[],copy:{kind:'polyline',closed:false,points:[[0,0],[1,1],[1,0]]}}),ToolArgumentsError);
});
