import test from 'node:test';import assert from 'node:assert/strict';import {resolve} from 'node:path';import {pathToFileURL} from 'node:url';
const {retainsSourceAnchors}=await import(pathToFileURL(resolve('packages/dsh-adapter/dist/reference-index.js')).href);
const item={kind:'path',points:[[10,10],[20,10],[20,20],[20,10],[30,10]],closed:false};
test('connected-stroke proposals preserve ordered repeated anchors while adding source-supported intermediate samples',()=>{
 assert.equal(retainsSourceAnchors(item,{closed:false,points:[[10,10],[15,10],[20,10],[20,15],[20,20],[20,15],[20,10],[25,10],[30,10]]}),true);
});
for(const mode of ['reordered','removed','lost-repeat','closure']as const)test('numeric helper cannot remove source topology anchors: '+mode,()=>{
 const proposal={closed:false,points:structuredClone(item.points)};
 if(mode==='reordered')proposal.points=[proposal.points[2]!,proposal.points[0]!,proposal.points[1]!,proposal.points[3]!,proposal.points[4]!];
 if(mode==='removed')proposal.points.splice(2,1);
 if(mode==='lost-repeat')proposal.points.splice(3,1);
 if(mode==='closure')proposal.closed=true;
 assert.equal(retainsSourceAnchors(item,proposal),false);
});

const {sourceChordPreservesScope}=await import(pathToFileURL(resolve('packages/dsh-adapter/dist/reference-index.js')).href);
for(const fault of ['none','endpoint','branch','backtrack','closed','width','extra-point','unchanged']as const)test('source chord parser preserves bounded endpoint/direction contract: '+fault,()=>{
 const source:any={kind:'path',points:[[10,20],[20,21],[30,20]],closed:false,stroke_width:1},proposal={points:[[10,20],[30,20]],closed:false,stroke_width:1};
 if(fault==='endpoint')proposal.points[0]![0]=proposal.points[0]![0]!+1;
 if(fault==='branch')source.points[1][1]=25;
 if(fault==='backtrack')source.points.splice(2,0,[15,20]);
 if(fault==='closed')proposal.closed=true;
 if(fault==='width')proposal.stroke_width=21;
 if(fault==='extra-point')proposal.points.splice(1,0,[20,20]);
 if(fault==='unchanged')source.points[1][1]=20;
 assert.equal(sourceChordPreservesScope(source,proposal),fault==='none');
});

test('source chord width-only proposal keeps both original endpoints',()=>{assert.equal(sourceChordPreservesScope({kind:'path',points:[[10,20],[30,20]],closed:false,stroke_width:3},{points:[[10,20],[30,20]],closed:false,stroke_width:1}),true);});
