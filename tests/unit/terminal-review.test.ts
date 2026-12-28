import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { mkdir, mkdtemp, rm, writeFile } from 'node:fs/promises';
import { join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';
import test from 'node:test';
import { runEngineering } from '@cader/profile';

const { checkTerminalReview, checkTerminalPlan, checkTerminalCopy } = await import(pathToFileURL(resolve('packages/profile/dist/engineering.js')).href);

test('terminal review requires copy permission and excludes every other engineering option',async()=>{
  const opts={input:'fixture.dxf',authorizeWrite:true,terminalReview:true};
  await assert.rejects(runEngineering('.', {...opts,authorizeWrite:false}),/WRITE_DENIED/);
  for (const change of [{input:'scan.png'}, {input:'sheet.pdf'}, {network:'nets.json'}, {edits:'plan.json'},
    {repairBranch:1}, {repairTerminal:1}, {repairMultiple:1}, {input:'x.dwg',proofWindow:'0,0,1,1'},
    {proofMonochrome:true}, {saveDwg:true}, {page:1}, {smallText:true}, {smallTextTrial:true}]) {
    await assert.rejects(runEngineering('.', {...opts,...change}),/USAGE_ERROR/);
    await assert.rejects(runEngineering('.', {...opts,terminalReview:false,terminalPlan:true,...change}),/USAGE_ERROR/);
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

test('device source failures remain one explicit blocker even with no multi-lead markers',async()=>{
  const parent=resolve('.cader/tests');
  await mkdir(parent,{recursive:true});
  const dir=await mkdtemp(join(parent,'device-blocker-'));
  try {
    const file='terminal-plan.json';
    const source='a'.repeat(64),dxf='b'.repeat(64);
    const review={sha256:'c'.repeat(64),status:'no_proposal',unresolved:1,candidates:0};
    const summary={source_sha256:source,write_authorized:false,engineering_verified:false,
      status:'needs_evidence'};
    const followup={status:'needs_evidence',device_evidence_unverified:true,markers:0,paths:0,
      stopped_paths:0,paths_with_device_clues:0,incomplete_device_scans:0,lateral_pairs:0,lateral_lines:0,
      pairs_for_review:0,tasks:['check_device_source','verify_endpoints_and_cores','repeat_diagnosis'],
      review_only:true,electrical_verified:false,device_identity_verified:false,write_authorized:false};
    async function verify(count:number,reported:number,omit=false,extra={}) {
      const unresolved=Array.from({length:count},()=>({reason:'device_evidence_unverified',...extra}));
      const raw=JSON.stringify({...summary,schema:'cader.terminal-plan.v1',dxf_sha256:dxf,
        review_sha256:review.sha256,signoff_verified:false,blockers:{no_proposal:1,
          ...(reported && {device_evidence_unverified:reported})},tasks:followup.tasks});
      await writeFile(join(dir,file),raw);
      return checkTerminalPlan(dir,{...summary,file,sha256:createHash('sha256').update(raw).digest('hex')},
        source,dxf,review,{multi_stem_paths:[],unresolved},omit?undefined:followup);
    }
    await verify(1,1);
    await assert.rejects(verify(1,1,true));
    await assert.rejects(verify(1,1,false,{count:1}));
    for (const [actual,reported] of [[1,0],[0,1],[1,2],[2,2]] as const)
      await assert.rejects(verify(actual,reported));
    followup.tasks.reverse();
    await assert.rejects(verify(1,1));
  } finally { await rm(dir,{recursive:true,force:true}); }
});

test('terminal planning rejects unbound, unauthorized and stale handoffs before dispatch',async()=>{
  const parent=resolve('.cader/tests');
  await mkdir(parent,{recursive:true});
  const dir=await mkdtemp(join(parent,'terminal-plan-'));
  try {
    const sum=(raw:string)=>createHash('sha256').update(raw).digest('hex');
    const source=sum('original'),dxf=sum('dxf');
    const review={unresolved:0,candidates:1,status:'review',sha256:sum('review')};
    const evidence={grid_axes:[],multi_stem_paths:[],shared_transverse:[],candidates:[{line:'AA',side:'end',marker:'CD',fault:'gap'}]};
    const edits_file='terminal-edits.json';
    const content=JSON.stringify({sha256:source,edits:[{handle:'AA',expected:[[1,1,0],[1,4,0]],endpoint:{end:[1,5,0]}}]});
    const edits_sha256=sum(content);
    await writeFile(join(dir,edits_file),content);
    const summary={source_sha256:source,status:'ready_for_review',write_authorized:false,
      identity_sha256:sum(JSON.stringify([['AA','end','CD','gap']])),
      engineering_verified:false,edits_file,edits_sha256};
    const simulation={scoped_entities:1,before:source,after:dxf,unchanged_sha256:source};
    const file='terminal-plan.json';
    async function check(change:object={},extra:object={},flags:object={}) {
      const raw=JSON.stringify({...summary,schema:'cader.terminal-plan.v1',dxf_sha256:dxf,
        review_sha256:review.sha256,signoff_verified:false,blockers:{},simulation,unchanged_sha256:dxf,
        tasks:['verify_markers_and_cores','approve_new_copy','reopen_and_review','verify_full_sheet','check_rollback_copy'],...change});
      await writeFile(join(dir,file),raw);
      return checkTerminalPlan(dir,{...summary,file,sha256:sum(raw),...extra},source,dxf,review,{...evidence,...flags});
    }
    await check();
    for(const bad of [{signoff_verified:true},{review_sha256:source},{write_authorized:true},{dxf_sha256:source},
      {tasks:[]},{blockers:{ambiguous:1}},{simulation:{...simulation,scoped_entities:2}},{edits_sha256:dxf}])
      await assert.rejects(check(bad));
    for(const flags of [{grid_axes:[{}]},{multi_stem_paths:[{}]},{device_wire_links:[{}]},{candidates:[{line:'AB',side:'end'}]}])
      await assert.rejects(check({},{},flags));
    await assert.rejects(check({},{edits_file:'../terminal-edits.json'}));
    await writeFile(join(dir,edits_file),content+' ');
    await assert.rejects(check());
    await writeFile(join(dir,'control.dxf'),'original');
    for (const binding of [{source,edits:edits_sha256},{source:dxf,edits:sum(content+' ')}])
      await assert.rejects(runEngineering(dir,{workspace:dir,input:'control.dxf',authorizeWrite:true,
        edits:edits_file,terminalApproval:binding}),/TERMINAL_PLAN_CHANGED/);
  } finally {await rm(dir,{recursive:true,force:true});}
});

test('terminal postcheck requires the right edit direction, targets and native evidence',async()=>{
  const parent=resolve('.cader/tests');
  await mkdir(parent,{recursive:true});
  const dir=await mkdtemp(join(parent,'terminal-check-'));
  try {
    const sum=(raw:string)=>createHash('sha256').update(raw).digest('hex');
    const source=sum('original'), output=sum('result'), rollback=sum('rollback'), other=sum('other');
    const targets=[{line:'A1',marker:'CD',side:'start',fault:'gap'}];
    const identity=sum(JSON.stringify([['A1','start','CD','gap']]));
    const summary={status:'leads_restored',identity_sha256:identity,candidates_before:1,candidates_after:0,
      matched:1,unresolved:0,unchanged_entities:25,write_authorized:false,engineering_verified:false};
    const plan={sha256:source,edits:[{handle:'A1',expected:[[0,3,0],[0,8,0]],endpoint:{start:[0,1,0]}}]};
    const file='terminal-check.json';
    await writeFile(join(dir,'model.json'),JSON.stringify({verification:{revision:{scoped_entities:1,
      unchanged_entities:25,unchanged_sha256:other,rollback:{sha256:rollback}}}}));
    async function validate(alter:object={},override:object={},req:object=plan) {
      const meta={...summary,...override};
      const raw=JSON.stringify({schema:'cader.terminal-check.v1',source_sha256:source,output_sha256:output,
        input_dxf_sha256:source,readback_sha256:output,unchanged_sha256:other,rollback_sha256:rollback,
        targets,summary:meta,signoff_verified:false,...alter});
      await writeFile(join(dir,file),raw);
      return checkTerminalCopy(dir,{...meta,file,sha256:sum(raw)},source,output,false,req,identity);
    }
    await validate();
    for (const bad of [{signoff_verified:true},{input_dxf_sha256:other},{readback_sha256:other},
        {source_sha256:output},{unchanged_sha256:rollback},{rollback_sha256:source},{targets:[]},
        {targets:[{...targets[0],marker:'C1'}]},{targets:[{...targets[0],line:'B1'}]}])
      await assert.rejects(validate(bad));
    for (const bad of [{status:'damage_reproduced'},{matched:2},{unchanged_entities:0},{unresolved:1},
        {engineering_verified:true},{write_authorized:true},{candidates_after:1},{identity_sha256:source}])
      await assert.rejects(validate({},bad));
    await assert.rejects(validate({},{},{...plan,restore:other}));
    await validate({},{status:'damage_reproduced',candidates_before:0,candidates_after:1},{...plan,restore:other});
    for (const patch of [{edits:undefined},{network:'file'},{terminalReview:true},{terminalPlan:true},
        {proofWindow:'0,0,1,1'},{saveDwg:true},{repairMultiple:1},{input:'sample.pdf'}])
      await assert.rejects(runEngineering(dir,{input:'a.dxf',edits:'edits.json',terminalCheck:true,
        authorizeWrite:true,...patch}),/USAGE_ERROR/);
  } finally {await rm(dir,{recursive:true,force:true});}
});
