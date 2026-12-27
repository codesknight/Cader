import assert from 'node:assert/strict';
import test from 'node:test';
import { createHash } from 'node:crypto';
import { mkdir, mkdtemp, rm, writeFile } from 'node:fs/promises';
import { join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

const {checkEndpointRepair,runEngineering}=await import(pathToFileURL(resolve('packages/profile/dist/engineering.js')).href);
const sha=(data:string)=>createHash('sha256').update(data).digest('hex');

test('whole-drawing corrections require a separate authorized request for one repair mode', async()=>{
  const opts={input:'test.dxf',authorizeWrite:true,network:'net.json',repairMultiple:7};
  for(const change of [{repairTerminal:1},{repairBranch:2},{edits:'e.json'},{network:undefined},
    {input:'test.dwg',proofWindow:'0,0,420,297'},{input:'test.png'},
    ...[0,NaN,Infinity,-1,true,'1'].map(repairMultiple=>({repairMultiple}))]){
    await assert.rejects(runEngineering('.',{...opts,...change}),/USAGE_ERROR/);
  }
  await assert.rejects(runEngineering('.',{...opts,authorizeWrite:false}),/WRITE_DENIED/);
});

test('every endpoint must match its design group, pre-edit fault and exact inverse',async()=>{
  const base=resolve('.cader/tests');
  await mkdir(base,{recursive:true});
  const dir=await mkdtemp(join(base,'multiple-'));
  const folder=join(dir,'sheet-1');
  try{
    await mkdir(folder);
    const source='f'.repeat(64);
    const expected_nets=[['A:p','B:p'],['C:p','D:p']];
    const design=JSON.stringify({sha256:source,expected_nets});
    await writeFile(join(dir,'network.json'),design);
    const ports={'A:p':[0,0,0],'B:p':[10,0,0],'C:p':[0,8,0],'D:p':[10,8,0]};
    const handles={A:'1',B:'2',C:'3',D:'4'};
    const edits=[0,8].map((y,i)=>({handle:String(i+5),expected:[[0,y,0],[9,y,0]],endpoint:{end:[10,y,0]}}));
    const undo=edits.map(e=>({handle:e.handle,expected:[e.expected[0],e.endpoint.end],
      endpoint:{end:e.expected[1]}}));
    const before={
      ports,reference_handles:handles,reference_attribute:'REF',passed:false,false_pair_count:0,
      missed_pair_count:2,fault_groups:expected_nets.map((p,net)=>({code:'split_net',net,
        groups:p.map(v=>[v]),unknown:[]})),
      issues:edits.flatMap((e,i)=>[{code:'open_wire_end',point:e.expected[1]},
        {code:'open_port',port:expected_nets[i]![1]}]),
      networks:edits.map((e,i)=>({wires:[e.handle],ports:[expected_nets[i]![0]]})),
    };
    const simulated={ports,reference_handles:handles,passed:true,issues:[],fault_groups:[],
      false_pair_count:0,missed_pair_count:0,networks:edits.map((e,i)=>({wires:[e.handle],
        ports:expected_nets[i]}))};
    const resolutions=edits.map((e,net)=>({kind:'terminal',handle:e.handle,net,
      anchor:expected_nets[net]![0],terminal:expected_nets[net]![1],gap:1}));
    const proof={edits,resolutions,before,simulated,sha256:source,network_sha256:sha(design),
      missed_pairs:2,max_gap:2,gap:1};
    await writeFile(join(folder,'model.json'),JSON.stringify({verification:{network:simulated}}));
    await writeFile(join(folder,'rollback.json'),JSON.stringify({edits:undo}));
    async function verify(candidate:unknown) {
      const body=JSON.stringify(candidate);
      await writeFile(join(folder,'multiple-repair.json'),body);
      return checkEndpointRepair(folder,{sha256:sha(body),gap:1,missed_pairs:2},
        source,sha(design),2,'multiple');
    }
    assert.deepEqual((await verify(proof)).edits,edits);
    for(const change of [{resolutions:[resolutions[0],resolutions[0]]},
      {resolutions:[resolutions[0],{...resolutions[1],terminal:'B:p'}]},
      {before:{...before,issues:before.issues.slice(1)}},
      {edits:[edits[0],edits[0]]},{edits:[edits[0]]},
      {before:{...before,equipment:{C:{category:'different'}}}}]){
      await assert.rejects(verify({...proof,...change}));
    }
    await writeFile(join(folder,'rollback.json'),JSON.stringify({edits:undo.slice(1)}));
    await assert.rejects(verify(proof));
    await writeFile(join(folder,'rollback.json'),JSON.stringify({edits:undo}));
    await writeFile(join(dir,'network.json'),design+' ');
    await assert.rejects(verify(proof));
    await writeFile(join(dir,'network.json'),design);
    ports['A:p']=[-3,0,0];
    before.networks[0]!.wires.push('AB');
    simulated.networks[0]!.wires.push('AB');
    const route={type:'LINE',layout:'Model',handle:'AB',geometry:{start:[0,0,0],end:ports['A:p']}};
    const candidate={...proof,before:{...before,tolerance:1e-6},
      resolutions:[{...resolutions[0],arm_handles:['AB','5']},resolutions[1]]};
    await writeFile(join(folder,'model.json'),JSON.stringify({drawing:{entities:[route]},verification:{network:simulated}}));
    assert.deepEqual((await verify(candidate)).edits,edits);
    await assert.rejects(verify(proof));
    await assert.rejects(verify({...candidate,resolutions:[{...resolutions[0],arm_handles:['AB','6']},resolutions[1]]}));
    route.geometry.start=[1,0,0];
    await writeFile(join(folder,'model.json'),JSON.stringify({drawing:{entities:[route]},verification:{network:simulated}}));
    await assert.rejects(verify(candidate));
  }finally{await rm(dir,{recursive:true,force:true});}
});

test('two detached branches on a single stable backbone require three partition witnesses', async()=>{
  const parent=resolve('.cader/tests');
  await mkdir(parent,{recursive:true});
  const dir=await mkdtemp(join(parent,'same-net-'));
  const folder=join(dir,'sheet-1');
  try{
    await mkdir(folder);
    const source='a'.repeat(64);
    const names=['A:p','B:p','C:p','D:p'];
    const design=JSON.stringify({sha256:source,expected_nets:[names]});
    await writeFile(join(dir,'network.json'),design);
    const edits=[5,15].map((x,i)=>({handle:String(i+1),expected:[[x,0,0],[x,9,0]],endpoint:{end:[x,10,0]}}));
    const inverse=edits.map(e=>({handle:e.handle,expected:[e.expected[0],e.endpoint.end],endpoint:{end:e.expected[1]}}));
    await writeFile(join(folder,'rollback.json'),JSON.stringify({edits:inverse}));
    const shared={ports:{'A:p':[5,0,0],'B:p':[15,0,0],'C:p':[0,10,0],'D:p':[20,10,0]},
      reference_handles:{A:'4',B:'5',C:'6',D:'7'},reference_attribute:'REF',false_pair_count:0};
    const before={...shared,passed:false,missed_pair_count:5,
      fault_groups:[{code:'split_net',net:0,groups:[['A:p'],['B:p'],['C:p','D:p']],unknown:[]}],
      issues:edits.map(e=>({code:'open_wire_end',point:e.expected[1]})),
      networks:[{wires:['1'],ports:['A:p']},{wires:['2'],ports:['B:p']},{wires:['3'],ports:['C:p','D:p']}]};
    const simulated={...shared,passed:true,missed_pair_count:0,issues:[],fault_groups:[],
      networks:[{wires:['1','2','3'],ports:names}]};
    await writeFile(join(folder,'model.json'),JSON.stringify({verification:{network:simulated}}));
    const resolutions=edits.map((e,i)=>({kind:'branch',net:0,handle:e.handle,host:'3',anchor:names[i],gap:1}));
    const proof={before,simulated,edits,resolutions,sha256:source,network_sha256:sha(design),max_gap:2,gap:1,missed_pairs:5};
    async function verify(candidate:typeof proof) {
      const raw=JSON.stringify(candidate);
      await writeFile(join(folder,'multiple-repair.json'),raw);
      return checkEndpointRepair(folder,{sha256:sha(raw),gap:1,missed_pairs:5},source,sha(design),2,'multiple');
    }
    assert.deepEqual((await verify(proof)).edits,edits);
    const dependent=structuredClone(proof);
    dependent.resolutions[1]!.host='1';
    await assert.rejects(verify(dependent));
    const duplicate=structuredClone(proof);
    duplicate.before.fault_groups.push(duplicate.before.fault_groups[0]!);
    await assert.rejects(verify(duplicate));
    const invalid=structuredClone(proof);
    invalid.before.fault_groups[0]!.groups=[['A:p','C:p'],['B:p'],['D:p']];
    await assert.rejects(verify(invalid));
  } finally {await rm(dir,{recursive:true,force:true});}
});


test('paired leads require the same explicit pin, mark, two original arms and unique anchors',async()=>{
  const base=resolve('.cader/tests');
  await mkdir(base,{recursive:true});
  const dir=await mkdtemp(join(base,'joint-'));
  const folder=join(dir,'sheet-1');
  try{
    await mkdir(folder);
    const names=['A:p','B:p','C:p'],target=[10,10,0],source='7'.repeat(64);
    const fixed=[[0,10,0],[10,0,0]],tips=[[9,10,0],[10,9,0]];
    const edits=tips.map((tip,i)=>({handle:String(i+1),expected:[fixed[i],tip],endpoint:{end:target}}));
    const undo=edits.map((e,i)=>({handle:e.handle,expected:[fixed[i],target],endpoint:{end:tips[i]}}));
    await writeFile(join(folder,'rollback.json'),JSON.stringify({edits:undo}));
    const shared={ports:{'A:p':fixed[0],'B:p':fixed[1],'C:p':target},
      reference_handles:{A:'4',B:'5',C:'6'},reference_attribute:'REF',false_pair_count:0};
    const before={...shared,passed:false,missed_pair_count:3,
      fault_groups:[{code:'split_net',net:0,groups:names.map(n=>[n]),unknown:[]}],
      issues:[...tips.map(point=>({code:'open_wire_end',point})),{code:'open_port',port:'C:p'},
        {code:'unresolved_junction',point:target}],
      networks:[{wires:['1'],ports:['A:p']},{wires:['2'],ports:['B:p']}]};
    const simulated={...shared,passed:true,missed_pair_count:0,issues:[],fault_groups:[],
      networks:[{wires:['1','2'],ports:names}]};
    await writeFile(join(folder,'model.json'),JSON.stringify({verification:{network:simulated}}));
    const resolutions=edits.map((e,i)=>({kind:'joint',net:0,handle:e.handle,anchor:names[i],terminal:'C:p',gap:1}));
    async function check(arms= resolutions, junctions=[target], observations=before){
      const design=JSON.stringify({expected_nets:[names],junctions});
      await writeFile(join(dir,'network.json'),design);
      const raw=JSON.stringify({before:observations,simulated,edits,resolutions:arms,sha256:source,
        network_sha256:sha(design),max_gap:2,gap:1,missed_pairs:3});
      await writeFile(join(folder,'multiple-repair.json'),raw);
      return checkEndpointRepair(folder,{sha256:sha(raw),gap:1,missed_pairs:3},source,sha(design),2,'multiple');
    }
    assert.deepEqual((await check()).edits,edits);
    await assert.rejects(check(resolutions,[]));
    await assert.rejects(check(resolutions,[[10,11,0]]));
    await assert.rejects(check(resolutions,[target],{...before,issues:before.issues.slice(0,-1)}));
    await assert.rejects(check([resolutions[0]!,{...resolutions[1]!,terminal:'A:p'}]));
    await assert.rejects(check([resolutions[0]!,{...resolutions[1]!,anchor:'A:p'}]));
  }finally{await rm(dir,{recursive:true,force:true});}
});

test('three detached leads require the exact circle in model space and three distinct anchors',async()=>{
  const base=resolve('.cader/tests');
  await mkdir(base,{recursive:true});
  const dir=await mkdtemp(join(base,'three-arm-'));
  const folder=join(dir,'sheet-1');
  try{
    await mkdir(folder);
    const names=['A:p','B:p','C:p'],target=[10,10,0],source='7'.repeat(64);
    const fixed=[[0,10,0],[10,0,0],[20,10,0]],tips=[[9,10,0],[10,9,0],[11,10,0]];
    const edits=tips.map((tip,i)=>({handle:String(i+1),expected:[fixed[i],tip],endpoint:{end:target}}));
    const undo=edits.map((e,i)=>({handle:e.handle,expected:[fixed[i],target],endpoint:{end:tips[i]}}));
    await writeFile(join(folder,'rollback.json'),JSON.stringify({edits:undo}));
    const shared={ports:{'A:p':fixed[0],'B:p':fixed[1],'C:p':fixed[2]},
      reference_handles:{A:'4',B:'5',C:'6'},reference_attribute:'REF',false_pair_count:0};
    const before={...shared,passed:false,missed_pair_count:3,tolerance:1e-6,
      fault_groups:[{code:'split_net',net:0,groups:names.map(n=>[n]),unknown:[]}],
      issues:[...tips.map(point=>({code:'open_wire_end',point})),{code:'unresolved_junction',point:target}],
      networks:edits.map((e,i)=>({wires:[e.handle],ports:[names[i]]}))};
    const simulated={...shared,passed:true,missed_pair_count:0,issues:[],fault_groups:[],
      networks:[{wires:['1','2','3'],ports:names}]};
    const mark={type:'CIRCLE',layout:'Model',handle:'FA',geometry:{center:target,radius:0.4}};
    const resolutions=edits.map((e,i)=>({kind:'junction',net:0,handle:e.handle,anchor:names[i],
      point:target,marker:mark.handle,gap:1}));
    type Segment={type:string,layout:string,handle:string,geometry:{start:number[],end:number[]}};
    async function check(entities:(typeof mark|Segment)[]=[mark],arms=resolutions,junctions=[target]){
      // Block definitions can contain their own symbol circles outside model space.
      const block={...mark,handle:'BB',layout:null};
      await writeFile(join(folder,'model.json'),JSON.stringify({drawing:{entities:[block,...entities]},verification:{network:simulated}}));
      const design=JSON.stringify({expected_nets:[names],junctions});
      await writeFile(join(dir,'network.json'),design);
      const raw=JSON.stringify({before,simulated,edits,resolutions:arms,sha256:source,
        network_sha256:sha(design),max_gap:2,gap:1,missed_pairs:3});
      await writeFile(join(folder,'multiple-repair.json'),raw);
      return checkEndpointRepair(folder,{sha256:sha(raw),gap:1,missed_pairs:3},source,sha(design),2,'multiple');
    }
    assert.deepEqual((await check()).edits,edits);
    await assert.rejects(check([]));
    await assert.rejects(check([mark],resolutions,[]));
    await assert.rejects(check([{...mark,layout:'Layout1'}]));
    await assert.rejects(check([{...mark,type:'ARC'}]));
    await assert.rejects(check([{...mark,handle:'FB'}]));
    await assert.rejects(check([{...mark,geometry:{center:target,radius:1}}]));
    await assert.rejects(check([mark,{...mark,handle:'FB',geometry:{center:[10.0000001,10,0],radius:0.1}}]));
    await assert.rejects(check([mark],resolutions.map((r,i)=>i===0?{...r,marker:'FB'}:r)));
    await assert.rejects(check([mark],resolutions.map((r,i)=>i===0?{...r,anchor:'B:p'}:r)));
    const port=[-10,10,0],corner=[-5,10,0];
    const line={type:'LINE',layout:'Model',handle:'AB',geometry:{start:corner,end:port}};
    const next={...line,handle:'AC',geometry:{start:corner,end:fixed[0]!}};
    shared.ports['A:p']=port;
    before.networks[0]!.wires.push('AB','AC');
    simulated.networks[0]!.wires.push('AC','AB');
    const routed=(trace:string[])=>resolutions.map((r,i)=>i===0?{...r,arm_handles:trace}:r);
    const trace=routed(['AB','AC','1']);
    assert.deepEqual((await check([mark,line,next],trace)).edits,edits);
    await assert.rejects(check([mark,line,next]));
    await assert.rejects(check([mark,line],trace));
    await assert.rejects(check([mark,line,next],routed(['AC','AB','1'])));
    await assert.rejects(check([mark,line,next],routed(['AB','AB','1'])));
    await assert.rejects(check([mark,line,{...next,layout:'Layout1'}],trace));
    await assert.rejects(check([mark,line,{...next,geometry:{start:corner,end:[0,9,0]}}],trace));
    simulated.networks[0]!.wires.pop();
    await assert.rejects(check([mark,line,next],trace));
  }finally{await rm(dir,{recursive:true,force:true});}
});
