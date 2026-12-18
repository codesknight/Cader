import test from 'node:test';
import assert from 'node:assert/strict';
import {createSourceWorklist,sourceDigest,sourceLabelGroup,sourceLabelCandidate,sourceGeometryGroup,sourcePathRepairContext,sourceRepairQueryScope} from '@cader/profile';

// Synthetic diagram only. No source reading, model or real CAD is claimed.
function fixture(){
 const item=(id:string,x:number,y:number)=>({id,kind:'path',status:'proposal',points:[[x,y],[x+2,y+4]],bounds:[x,y,x+2,y+4],closed:false,pixel_length:5,stroke_width:1});
 const index:any={version:1,source:{sha256:'a'.repeat(64),width:120,height:100},tiles:[{owner:[0,0,100,100],view:[0,0,110,100]},{owner:[100,0,120,100],view:[90,0,120,100]}],items:[...Array.from({length:16},(_,n)=>item('hint'+n,10+n,10)),item('child0',68,55),item('child1',72,55),item('outside',95,85),item('otherOwner',104,55)]};
 const work=createSourceWorklist(index,'frozen-synthetic-index');
 for(const [n,state] of Object.values(work.items).entries())Object.assign(state,{status:'committed',entity_ids:[n+1],operation_ids:['original-'+n]});
 const hints=index.items.slice(0,16).map((p:any)=>p.id),repair={key:sourceDigest(hints),crop:{left:5,top:5,width:85,height:75},defect:{synthetic:true},source_ids:hints};
 return {index,work,repair,bounds:[67,54,75,60] as [number,number,number,number]};
}

test('complete child beyond first16 planning hints is queried through the same full scoped membership used at dispatch',()=>{
 const f=fixture(),before=sourceDigest({index:f.index,work:f.work,repair:f.repair});
 const oldScope={tile:0,crop:f.repair.crop,source_ids:f.repair.source_ids};
 assert.throws(()=>sourceLabelGroup(f.index,f.work,f.bounds,oldScope),/SOURCE_LABEL_OUTSIDE_REPAIR_SCOPE/);
 const scope=sourceRepairQueryScope(f.index,f.work,0,f.repair);
 assert.equal(scope.source_ids.length,18);
 const paths=sourceLabelGroup(f.index,f.work,f.bounds,scope);
 assert.deepEqual(paths.map(p=>p.id),['child0','child1']);
 const candidate=sourceLabelCandidate(f.index,f.work,{ids:paths.map(p=>p.id),bounds:f.bounds,text:'AB',rotation:0},scope);
 assert.deepEqual(candidate.paths.map(p=>p.id),['child0','child1']);
 assert.equal(sourceGeometryGroup(f.index,f.work,f.bounds,scope).prior.length,2);
 assert.equal(sourceDigest({index:f.index,work:f.work,repair:f.repair}),before,'Readonly query cannot mutate frozen hint keys, work or source');
 const context=sourcePathRepairContext(f.index,f.work,0,{},0,[],[f.repair]);
 assert.equal(context.paths.length,16,'Model hint limit remains16');assert.equal(context.group_scopes[0]!.key,f.repair.key);
});

test('empty path hints preserve Native TEXT-only diagnostics without granting unrelated path membership',()=>{
 const f=fixture(),scope=sourceRepairQueryScope(f.index,f.work,0,{...f.repair,source_ids:[]});
 assert.deepEqual(scope.source_ids,[]);
 assert.throws(()=>sourceLabelGroup(f.index,f.work,f.bounds,scope),/SOURCE_LABEL_OUTSIDE_REPAIR_SCOPE/);
 assert.throws(()=>sourceGeometryGroup(f.index,f.work,f.bounds,scope),/SOURCE_GEOMETRY_GROUP_CAPACITY_OR_UNRELATED/);
});

test('an unlocalized fallback view does not expand the existing path hints',()=>{
 const f=fixture(),scope=sourceRepairQueryScope(f.index,f.work,0,{...f.repair,defect:null});
 assert.deepEqual(scope.source_ids,f.repair.source_ids);
 assert.throws(()=>sourceLabelGroup(f.index,f.work,f.bounds,scope),/SOURCE_LABEL_OUTSIDE_REPAIR_SCOPE/);
});

for(const fault of ['outside','other-owner','unknown','incomplete','missing-anchor','outside-view']as const)test('expanded internal query membership still refuses '+fault,()=>{
 const f=fixture();let scope=sourceRepairQueryScope(f.index,f.work,0,f.repair);
 switch(fault){
  case 'outside':assert(!scope.source_ids.includes('outside'));assert.throws(()=>sourceLabelGroup(f.index,f.work,[94,84,98,90],scope),/SOURCE_LABEL_OUTSIDE_REPAIR_SCOPE/);break;
  case 'other-owner':assert(!scope.source_ids.includes('otherOwner'));assert.throws(()=>sourceLabelGroup(f.index,f.work,[103,54,107,60],scope),/SOURCE_LABEL_OUTSIDE_REPAIR_SCOPE/);break;
  case 'unknown':f.work.items.child0!.status='unknown';scope=sourceRepairQueryScope(f.index,f.work,0,f.repair);assert.throws(()=>sourceLabelGroup(f.index,f.work,f.bounds,scope),/SOURCE_LABEL_OWNED_PATH_REQUIRED/);break;
  case 'incomplete':assert.throws(()=>sourceLabelCandidate(f.index,f.work,{ids:['child0'],bounds:f.bounds,text:'AB',rotation:0},scope),/SOURCE_LABEL_GROUP_INCOMPLETE/);break;
  case 'missing-anchor':assert.throws(()=>sourceRepairQueryScope(f.index,f.work,0,{...f.repair,source_ids:['outside']}),/SOURCE_REPAIR_QUERY_ANCHOR_INVALID/);break;
  case 'outside-view':assert.throws(()=>sourceRepairQueryScope(f.index,f.work,0,{...f.repair,crop:{...f.repair.crop,width:115}}),/SOURCE_REPAIR_QUERY_SCOPE_INVALID/);break;
 }
});
