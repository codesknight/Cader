import test from 'node:test';import assert from 'node:assert/strict';
import {sourceGeometryGroup,createSourceWorklist,sourceDigest} from '@cader/profile';

function fixture(){const index:any={source:{sha256:'a'.repeat(64),width:500,height:400},tiles:[{owner:[0,0,250,400],view:[0,0,346,400]},{owner:[250,0,500,400],view:[154,0,500,400]}],items:[{id:'crossing',kind:'path',status:'proposal',points:[[30,100],[400,100]],bounds:[30,100,400,100],closed:false,stroke_width:1,pixel_length:370},{id:'inside',kind:'path',status:'proposal',points:[[180,90],[200,90],[200,110]],bounds:[180,90,200,110],closed:false,stroke_width:1,pixel_length:40}]};const work=createSourceWorklist(index,'frozen');Object.values(work.items).forEach((s:any,i)=>Object.assign(s,{status:'committed',entity_ids:[i+1],operation_ids:['old-'+i]}));return{index,work,scope:{tile:0,crop:{left:160,top:70,width:80,height:60},source_ids:['inside']}};}
test('a bounded geometry group includes crossing paths and explicitly preserves both exteriors',()=>{
 const f=fixture(),before=sourceDigest(f),g=sourceGeometryGroup(f.index,f.work,[170,80,230,120],f.scope);assert.equal(sourceDigest(f),before);assert.deepEqual(g.prior.map(r=>r.item.id),['crossing','inside']);assert.equal(g.outside.length,2);assert.equal(g.exterior_certificate.before_sha256,g.exterior_certificate.after_sha256);assert.deepEqual(g.outside.map(r=>r.target.points),[[[30,100],[170,100]],[[230,100],[400,100]]]);assert.equal(g.quality_accepted,false);assert.equal(g.group_ref,sourceGeometryGroup(f.index,f.work,[170,80,230,120],f.scope).group_ref);
});
for(const fault of ['text','unknown','busy','foreign','outside','unconfirmed']as const)test('geometry membership query refuses unsafe context: '+fault,()=>{
 const f=fixture();if(fault==='text'){f.index.items.push({id:'label',kind:'text',status:'proposal',text:'literal',bounds:[190,90,210,110],quad:[[190,90],[210,90],[210,110],[190,110]],score:1,alternatives:[]});f.work.items.label={status:'committed',entity_ids:[3],operation_ids:['old-text']};f.work.index_sha256=sourceDigest(f.index);}if(fault==='unknown')f.work.items.inside!.status='unknown';if(fault==='busy')f.work.active_batch={root_call_id:'busy',ids:[],operation_mark:0,arguments_sha256:[]};if(fault==='foreign')f.scope.source_ids=['unrelated'];if(fault==='outside')f.scope.crop={left:350,top:200,width:20,height:20};if(fault==='unconfirmed')f.work.items.inside!.operation_ids=[];
 assert.throws(()=>sourceGeometryGroup(f.index,f.work,[170,80,230,120],f.scope),/SOURCE_/);
});
test('closed exterior rotation does not change the segment equivalence certificate',()=>{
 const f=fixture();Object.assign(f.index.items[0],{points:[[30,50],[300,50],[300,200],[30,200]],bounds:[30,50,300,200],closed:true,pixel_length:840});f.work.index_sha256=sourceDigest(f.index);const g=sourceGeometryGroup(f.index,f.work,[170,40,230,120],f.scope);assert.equal(g.exterior_certificate.equivalent,true);assert.equal(g.outside.filter(r=>r.parent_id==='crossing').length,1);
});


test('overlapping original perception can repair another administrative owner while preserving its exterior',()=>{const f=fixture();f.scope.tile=1;const g=sourceGeometryGroup(f.index,f.work,[170,80,230,120],f.scope);assert.equal(g.owner,1);assert.equal(g.exterior_certificate.equivalent,true);assert.equal(g.quality_accepted,false);});
