import assert from 'node:assert/strict';
import test from 'node:test';
import { createHash } from 'node:crypto';
import { mkdir, mkdtemp, rm, writeFile } from 'node:fs/promises';
import { join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

const {checkEndpointRepair,runEngineering}=await import(pathToFileURL(resolve('packages/profile/dist/engineering.js')).href);

test('repair is a separate write request with a finite bound and an explicit reference', async()=>{
  const opts={input:'draft.dxf',authorizeWrite:true,network:'net.json',repairBranch:0.5};
  await assert.rejects(runEngineering('.', {...opts,authorizeWrite:false}),/WRITE_DENIED/);
  for (const bad of [{network:undefined},{edits:'edits.json'},{input:'scan.png'},
    ...[true,NaN,Infinity,-1,0,'5'].map(repairBranch=>({repairBranch}))]) {
    await assert.rejects(runEngineering('.', {...opts,...bad}),/USAGE_ERROR/);
  }
  const direct = {input:'draft.dwg',authorizeWrite:true,network:'net.json',repairTerminal:0.5};
  await assert.rejects(runEngineering('.', {...direct,authorizeWrite:false}),/WRITE_DENIED/);
  for(const bad of [{repairBranch:0.5},{network:undefined},{edits:'plan.json'},{repairTerminal:-1}]){
    await assert.rejects(runEngineering('.', {...direct,...bad}),/USAGE_ERROR/);
  }
});

test('terminal repair proof must join the named missing pair at the exact open terminal',async()=>{
  const parent=resolve('.cader/tests');
  await mkdir(parent,{recursive:true});
  const dir=await mkdtemp(join(parent,'terminal-check-'));
  try {
    const src='c'.repeat(64),net='d'.repeat(64);
    const old=[5,0,0],next=[5.5,0,0],fixed=[0,0,0];
    const terminal='B:p',anchor='A:p';
    const ports={[terminal]:next,[anchor]:fixed};
    const before={passed:false,reference_attribute:'REF',ports,missed_pair_count:1,
      false_pair_count:0,missed_pairs:[[anchor,terminal]],
      issues:[{code:'open_port',port:terminal},{code:'open_wire_end',point:old}]};
    const simulated={passed:true,ports,missed_pair_count:0,false_pair_count:0,
      actual_nets:[[anchor,terminal]]};
    const edit={handle:'AB',expected:[old,fixed],endpoint:{start:next}};
    const proof={sha256:src,network_sha256:net,max_gap:1,gap:0.5,missed_pairs:1,
      before,simulated,edits:[edit],terminal,anchor};
    const undo={handle:edit.handle,expected:[next,fixed],endpoint:{start:old}};
    await writeFile(join(dir,'rollback.json'),JSON.stringify({edits:[undo]}));
    async function validate(change:Partial<typeof proof>) {
      const value={...proof,...change};
      const body=JSON.stringify(value);
      await writeFile(join(dir,'terminal-repair.json'),body);
      await writeFile(join(dir,'model.json'),JSON.stringify({verification:{network:value.simulated}}));
      const summary={gap:0.5,missed_pairs:1,sha256:createHash('sha256').update(body).digest('hex')};
      return checkEndpointRepair(dir,summary,src,net,1,'terminal');
    }
    assert.deepEqual(await validate({}),{edits:[edit]});
    await assert.rejects(validate({terminal:'X:p'}));
    await assert.rejects(validate({anchor:'X:p'}));
    await assert.rejects(validate({before:{...before,missed_pairs:[['X:p',anchor]]}}));
    await assert.rejects(validate({simulated:{...simulated,actual_nets:[[anchor,'Y:p']]}}));
    await assert.rejects(validate({before:{...before,ports:{...ports,[terminal]:old}}}));
  } finally { await rm(dir,{recursive:true,force:true}); }
});

test('branch receipt binds the netlist, endpoint, simulated network and actual undo',async()=>{
  const parent=resolve('.cader/tests');
  await mkdir(parent,{recursive:true});
  const dir=await mkdtemp(join(parent,'branch-check-'));
  try {
    const src='a'.repeat(64),net='b'.repeat(64);
    const start=[0,0,0],tip=[0,9.5,0],target=[0,10,0];
    const simulated={passed:true,missed_pair_count:0,false_pair_count:0};
    const before={passed:false,reference_attribute:'REF',missed_pair_count:2,
      false_pair_count:0,issues:[{code:'open_wire_end',point:tip}]};
    const edit={handle:'50',expected:[start,tip],endpoint:{end:target}};
    const proof={sha256:src,network_sha256:net,max_gap:1,gap:0.5,missed_pairs:2,
      before,simulated,edits:[edit]};
    const undo={handle:'50',expected:[start,target],endpoint:{end:tip}};
    async function receipt(value:unknown) {
      const body=JSON.stringify(value);
      await writeFile(join(dir,'branch-repair.json'),body);
      return {gap:0.5,missed_pairs:2,sha256:createHash('sha256').update(body).digest('hex')};
    }
    const verify=(s:unknown)=>checkEndpointRepair(dir,s,src,net,1,'branch');
    await writeFile(join(dir,'rollback.json'),JSON.stringify({edits:[undo]}));
    await writeFile(join(dir,'model.json'),JSON.stringify({verification:{network:simulated}}));
    const summary=await receipt(proof);
    assert.deepEqual(await verify(summary),{edits:[edit]});
    await assert.rejects(verify({...summary,sha256:'0'.repeat(64)}));
    for(const change of [{sha256:net},{network_sha256:src},{max_gap:5},{missed_pairs:1},
      {before:{...before,false_pair_count:1}},{before:{...before,issues:[]}},
      {simulated:{...simulated,passed:false}},{edits:[edit,edit]},
      {edits:[{...edit,text:'other'}]},{edits:[{...edit,endpoint:{end:[0,10.1,0]}}]}]) {
      await assert.rejects(verify(await receipt({...proof,...change})));
    }
    await writeFile(join(dir,'rollback.json'),JSON.stringify({edits:[{...undo,handle:'51'}]}));
    await assert.rejects(verify(await receipt(proof)));
  } finally { await rm(dir,{recursive:true,force:true}); }
});
