import assert from 'node:assert/strict';
import test from 'node:test';
import { createHash } from 'node:crypto';
import { mkdir,mkdtemp,rm,writeFile } from 'node:fs/promises';
import { join,resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

const {checkEditPlans}=await import(pathToFileURL(resolve('packages/profile/dist/engineering.js')).href);

test('DWG and DXF inverses are bound to distinct files and checked before returning success', async()=>{
  const parent=resolve('.cader/tests');
  await mkdir(parent,{recursive:true});
  const dir=await mkdtemp(join(parent,'inverse-check-'));
  try {
    const dxf='d'.repeat(64), dwg='e'.repeat(64), restore='a'.repeat(64);
    async function inverse(folder:string,digest:string,rollback:boolean) {
      const before='b'.repeat(64);
      const raw=JSON.stringify({sha256:digest,restore:before,edits:[{}]});
      await mkdir(folder,{recursive:true});
      await writeFile(join(folder,'rollback.json'),raw);
      return {before,after:restore,inverse_checked:true,rollback_verified:rollback,
        rollback:{file:'rollback.json',sha256:createHash('sha256').update(raw).digest('hex')}};
    }
    const revision=await inverse(dir,dxf,false);
    const verification={verified:true,edits:1,sha256:dxf,revision};
    const model=join(dir,'model.json');
    await writeFile(model,JSON.stringify({verification}));
    const input={edits:[{}],restore};
    await checkEditPlans(dir,dxf,null,1,{edits:[{}]});
    await assert.rejects(checkEditPlans(dir,dxf,dwg,1,input));
    const binary=join(dir,'dwg-save');
    const dwg_revision=await inverse(binary,dwg,true);
    await writeFile(model,JSON.stringify({verification:{...verification,dwg_revision}}));
    await checkEditPlans(dir,dxf,dwg,1,input);
    await assert.rejects(checkEditPlans(dir,dxf,dxf,1,input));
    await assert.rejects(checkEditPlans(dir,dxf,dwg,1,{...input,restore:dxf}));
    await assert.rejects(checkEditPlans(dir,dxf,dwg,2,input));
    await writeFile(join(binary,'rollback.json'),'{}');
    await assert.rejects(checkEditPlans(dir,dxf,dwg,1,input));
  } finally {
    await rm(dir,{recursive:true});
  }
});
