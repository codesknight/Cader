import assert from 'node:assert/strict';
import test from 'node:test';
import { createHash } from 'node:crypto';
import { mkdir, mkdtemp, rm, writeFile } from 'node:fs/promises';
import { join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

const {checkBranchRepair,runEngineering}=await import(pathToFileURL(resolve('packages/profile/dist/engineering.js')).href);

test('repair is a separate write request with a finite bound and an explicit reference', async()=>{
  const opts={input:'draft.dxf',authorizeWrite:true,network:'net.json',repairBranch:0.5};
  await assert.rejects(runEngineering('.', {...opts,authorizeWrite:false}),/WRITE_DENIED/);
  for (const bad of [{network:undefined},{edits:'edits.json'},{input:'scan.png'},
    ...[true,NaN,Infinity,-1,0,'5'].map(repairBranch=>({repairBranch}))]) {
    await assert.rejects(runEngineering('.', {...opts,...bad}),/USAGE_ERROR/);
  }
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
    const verify=(s:unknown)=>checkBranchRepair(dir,s,src,net,1);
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
