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
