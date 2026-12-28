import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { mkdir, mkdtemp, rm, writeFile } from 'node:fs/promises';
import { join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';
import test from 'node:test';
import { runEngineering } from '@cader/profile';

const { checkTerminalReview } = await import(pathToFileURL(resolve('packages/profile/dist/engineering.js')).href);

test('terminal review requires copy permission and excludes every other engineering option',async()=>{
  const opts={input:'fixture.dxf',authorizeWrite:true,terminalReview:true};
  await assert.rejects(runEngineering('.', {...opts,authorizeWrite:false}),/WRITE_DENIED/);
  for (const change of [{input:'scan.png'}, {input:'sheet.pdf'}, {network:'nets.json'}, {edits:'plan.json'},
    {repairBranch:1}, {repairTerminal:1}, {repairMultiple:1}, {input:'x.dwg',proofWindow:'0,0,1,1'},
    {proofMonochrome:true}, {saveDwg:true}, {page:1}, {smallText:true}, {smallTextTrial:true}]) {
    await assert.rejects(runEngineering('.', {...opts,...change}),/USAGE_ERROR/);
  }
});

test('terminal review binds the private evidence, counters and read-only verdict to both drawings',async()=>{
  const parent=resolve('.cader/tests');
  await mkdir(parent,{recursive:true});
  const dir=await mkdtemp(join(parent,'terminal-review-'));
  try {
    const source='a'.repeat(64),dxf='b'.repeat(64),file='terminal-review.json';
    const summary={review_only:true,engineering_verified:false,write_authorized:false,status:'review',
      rows:1,contacts:2,schedule_entries:1,ground_bars:0,annotation_paths:0,candidates:1,unresolved:0};
    const detail={schema:'cader.terminal-review.v1',source_sha256:source,dxf_sha256:dxf,
      summary,status:summary.status,signoff_verified:false,engineering_verified:false,write_authorized:false,
      rows:[{contacts:[{},{}]}],tables:[{rows:[{}]}],ground_bars:[],annotation_paths:[],
      candidates:[{fault:'gap',marker:'F1',line:'AB',side:'start',support:['F2']}],unresolved:[]};
    async function validate(change:object,extra:object={}) {
      const raw=JSON.stringify({...detail,...change});
      const sha256=createHash('sha256').update(raw).digest('hex');
      await writeFile(join(dir,file),raw);
      return checkTerminalReview(dir,{...summary,file,sha256,...extra},source,dxf);
    }
    await validate({});
    const empty={...summary,status:'no_proposal',candidates:0};
    await validate({summary:empty,status:empty.status,candidates:[]},empty);
    const unavailable={...empty,status:'unavailable',rows:0,contacts:0,schedule_entries:0,unresolved:1};
    await validate({summary:unavailable,status:unavailable.status,rows:[],tables:[],candidates:[],
      unresolved:[{reason:'index_only_fallback'}]},unavailable);
    for (const bad of [{source_sha256:dxf}, {dxf_sha256:source}, {schema:'wrong'}, {signoff_verified:true},
      {engineering_verified:true}, {write_authorized:true}, {edits:[]}, {status:'blocked'}, {summary:empty},
      {candidates:[]}, {candidates:[{edit:{}}]}, {rows:[{contacts:[{}]}]}, {tables:[]}, {unresolved:[{}]}]) {
      await assert.rejects(validate(bad));
    }
    for (const bad of [{file:'../terminal-review.json'}, {sha256:source}, {extra:'private detail'},
      {review_only:false}, {write_authorized:true}, {engineering_verified:true}, {rows:-1}, {status:'approved'}]) {
      await assert.rejects(validate({},bad));
    }
  } finally { await rm(dir,{recursive:true,force:true}); }
});
