import assert from 'node:assert/strict';
import test from 'node:test';
import { createHash } from 'node:crypto';
import { mkdir, mkdtemp, rm, writeFile } from 'node:fs/promises';
import { join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

const { checkNativePlot, runEngineering } =
  await import(pathToFileURL(resolve('packages/profile/dist/engineering.js')).href);

test('plotting requires a finite positive DWG window and a separate authorized request', async () => {
  const opts = {input:'example.dwg',authorizeWrite:true,proofWindow:'0,0,420,297'};
  await assert.rejects(runEngineering('.', {...opts,authorizeWrite:false}), /WRITE_DENIED/);
  for (const bad of [{input:'raster.png'}, {input:'pins.dxf'}, {saveDwg:true},
    {proofWindow:undefined,proofMonochrome:true},
    {edits:'plan.json'}, {repairBranch:1,network:'net.json'}, {repairTerminal:1,network:'net.json'},
    ...['',null,true,'0,0,1','1,1,1,2','0,1,3,0','1,2,3,NaN','1,2,3,4e6','0,0,1,2\n',
      '0,0,1000000001,2','0,0,2,0.0000001'].map(proofWindow=>({proofWindow}))]) {
    await assert.rejects(runEngineering('.', {...opts,...bad}), /USAGE_ERROR/);
  }
});

test('plot receipt must match actual PDF, DWG, exact window and review-only status', async () => {
  const parent = resolve('.cader/tests');
  await mkdir(parent,{recursive:true});
  const dir = await mkdtemp(join(parent,'native-proof-'));
  try {
    const request = '-2.5,0,417.5,297';
    const source = 'c'.repeat(64);
    const file = 'dwg-proof/proof.pdf';
    const bytes = '%PDF-1.7\nfixture';
    const sha = (data:string)=>createHash('sha256').update(data).digest('hex');
    const report = {source_sha256:source,sha256:sha(bytes),window:[-2.5,0,417.5,297],
      paper_mm:[420,297],file,review_only:true,monochrome:false};
    const validate = (change:object)=>checkNativePlot(dir,{...report,...change},source,request);
    await mkdir(join(dir,'dwg-proof'));
    await writeFile(join(dir,file),bytes);
    await validate({});
    for (const bad of [{file:'proof.pdf'}, {source_sha256:'d'.repeat(64)}, {review_only:false}, {monochrome:true},
      {window:[0,0,420,297]}, {paper_mm:[297,420]}, {extra:true}, {sha256:'0'.repeat(64)}]) {
      await assert.rejects(validate(bad));
    }
    await writeFile(join(dir,file),'different');
    await assert.rejects(validate({}));
    await assert.rejects(validate({sha256:sha('different')}));
  } finally { await rm(dir,{recursive:true,force:true}); }
});
