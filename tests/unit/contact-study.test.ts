import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { join } from 'node:path';
import test from 'node:test';
import { pathToFileURL } from 'node:url';
import type { createLiveRuntime } from '@cader/dsh-adapter';
import { runContactStudy } from '@cader/profile';
import { assertReviewWorkspace, useReviewFixture } from './evidence-review-fixture.js';

let root:string;
useReviewFixture('repair',path=>{root=path;});
const runtime=pathToFileURL(join(process.cwd(),'benchmark/eagle_review_runtime.mjs')).href;
const tool='cader_review_contact_study';
const selection={multi_sha256:'a'.repeat(64),remote_sha256:'b'.repeat(64)};
const argv=['p3113-20261230',selection.multi_sha256,selection.remote_sha256];
const safe={review_only:true,signoff_verified:false,engineering_verified:false,write_authorized:false};
const denied={...safe,status:'unverified',next:'check_evidence'};
const tasks=['verify_pin_to_land_mapping','check_drill_and_layer_connections',
  'review_remote_crossings_and_duplicate_marks','verify_target_pour','verify_physical_continuity','verify_wire_cores'];

function sample() {
  const currentStudy={...selection};
  const binding={scope:'branch_contacts',...selection};
  const multi={logical_pairs:314,logical_missing:42,terminal_pairs:985,terminal_missing:66,target_pins:16,
    target_terminals:24,three_key_pins:4,radial_hole_tracks:9,other_hole_tracks:1,target_pairs:276,
    explicit_pairs:71,within_pin_pairs:12,explicit_within_pin_pairs:4,source_difference_checked:true,
    board_continuity_verified:false};
  const remote={matched_before:40,matched_after:52,crossings:6,explicit_pairs:37,target_pairs:15,
    target_explicit_pairs:0,reference_byte_match:true,inverse_byte_match:true,pour_verified:false,
    marker_identity_unique:false};
  const data={multi,remote,...safe,post_reveal_only:true,repair_authorized:false,
    physical_continuity_verified:false,native_cycle_verified:false};
  const receipt={...data,binding:{...binding}};
  const trace:string[]=[];
  const controller=new AbortController();
  const state={access:true,preliminary:''};
  const host={currentStudy,signal:controller.signal,authorized:()=>state.access,
    async snapshot(){trace.push('snapshot');return binding;},
    async inspect(){trace.push('inspect');return receipt;}};
  return {host,receipt,binding,controller,trace,state,data};
}

type Sample=ReturnType<typeof sample>;
function fixture(s:Sample,mode='normal'):typeof createLiveRuntime {
  return async config=>{
    assertReviewWorkspace(root,config);
    assert.equal(config.permissionMode,'read-only');
    assert.deepEqual(config.executionTools?.map(t=>t.name),[tool]);
    const entry=config.executionTools![0]!;
    return {
      enableTaskBudget(){},
      async run(_profile:string,instruction:string,request:{onlyTools:string[],maxModelSteps:number}) {
        assert.doesNotMatch(instruction,/[a-f0-9]{64}|PRIVATE/);
        assert.deepEqual(request.onlyTools,[tool]);
        assert.equal(request.maxModelSteps,1);
        if (mode==='selection') s.host.currentStudy.multi_sha256='c'.repeat(64);
        const record={tool,callId:'bound',arguments:{}};
        if (mode!=='silent') config.onEvent?.({...record,type:'tool.dispatch',
          ...(mode==='poison' && {arguments:{private:'PRIVATE'}})});
        let isError=false;
        try {
          s.state.preliminary=String(await entry.execute(mode==='args'?{path:'PRIVATE'}:{},
            {callId:mode==='call'?'foreign':'bound',concludeTurn(){s.trace.push('conclude');}} as never));
        } catch {isError=true;}
        config.onEvent?.({...record,type:'tool.result',isError,...(mode==='foreign' && {callId:'foreign'})});
        if (mode==='repeated') config.onEvent?.({...record,type:'tool.result',isError});
        return {status:'succeeded',modelSteps:mode==='extra'?2:1,tools:[tool],text:'PRIVATE sign off'};
      },
      async dispose() {
        s.trace.push('dispose');
        if (mode==='revoke') s.state.access=false;
        if (mode==='cancel') s.controller.abort();
        if (mode==='swap') s.binding.remote_sha256='c'.repeat(64);
        if (mode==='scope') s.binding.scope='shared_ground';
        if (mode==='cleanup') throw Error('PRIVATE');
      },
    } as unknown as Awaited<ReturnType<typeof createLiveRuntime>>;
  };
}

test('contact study uses a single DSH call and distinguishes the two board deficits',async()=>{
  const {localReview}=await import(runtime);
  const s=sample();
  const key='CADER_LOCAL_REVIEW_FIXTURE',old=process.env[key];
  try {
    const {offline,stats}=localReview('contacts',argv);
    const actual=await runContactStudy(root,s.host,offline);
    assert.deepEqual(stats(),{model:'deterministic',streams:1,dispatches:1});
    assert.deepEqual(s.trace,['snapshot','inspect','snapshot','snapshot']);
    assert.deepEqual(actual,{...s.data,status:'needs_evidence',wire_cores_verified:false,next:tasks[0],
      review_tasks:tasks,unwitnessed_board_pairs:{multi:205,remote:15}});
    assert.doesNotMatch(JSON.stringify(actual),/PRIVATE|[a-f0-9]{64}/);
  } finally {
    if (old===undefined) delete process.env[key];
    else process.env[key]=old;
  }
});

test('contact study issues no tasks until after successful shutdown',async()=>{
  const s=sample();
  const actual=await runContactStudy(root,s.host,fixture(s));
  assert.equal(actual.status,'needs_evidence');
  assert.deepEqual(s.trace,['snapshot','inspect','snapshot','conclude','dispose','snapshot']);
  assert.doesNotMatch(s.state.preliminary,/review_tasks|next|PRIVATE|[a-f0-9]{64}/);
  assert.deepEqual(JSON.parse(s.state.preliminary),{...s.data,status:'needs_evidence',wire_cores_verified:false});
});

for (const mode of ['revoke','cancel','swap','scope','cleanup','selection','call','silent','poison',
                    'args','foreign','repeated','extra']) {
  test('contact study rejects '+mode+' without a task list',async()=>{
    const s=sample();
    assert.deepEqual(await runContactStudy(root,s.host,fixture(s,mode)),denied);
  });
}

test('contact study rejects receipt changes at any depth, including type substitutions',async()=>{
  const mutations=[
    (s:Sample)=>{s.receipt.multi.logical_missing=66;},
    (s:Sample)=>{s.receipt.multi.terminal_missing=42;},
    (s:Sample)=>{s.receipt.multi.explicit_pairs=276;},
    (s:Sample)=>{s.receipt.remote.pour_verified=true;},
    (s:Sample)=>{Object.assign(s.receipt,{engineering_verified:0});},
    (s:Sample)=>{Object.assign(s.receipt.remote,{extra:'PRIVATE'});},
    (s:Sample)=>{s.receipt.binding.multi_sha256=s.binding.remote_sha256;},
    (s:Sample)=>{s.host.currentStudy.remote_sha256=selection.multi_sha256;},
    (s:Sample)=>{s.binding.scope='shared_ground';},
  ];
  for(const mutate of mutations) {
    const s=sample();
    mutate(s);
    assert.deepEqual(await runContactStudy(root,s.host,fixture(s)),denied);
    assert.equal(s.state.preliminary,'');
  }
});

test('contact launcher accepts only two ordered registration digests',async()=>{
  const {localReview,contactStudyArgs}=await import(runtime);
  assert.equal(contactStudyArgs(argv),true);
  for(const bad of [['../PRIVATE',...argv.slice(1)],argv.slice(0,2),[...argv,'--ground'],
    [argv[0],argv[1],argv[1]],[argv[0],selection.multi_sha256.toUpperCase(),argv[2]]]) {
    assert.equal(contactStudyArgs(bad),false);
    assert.throws(()=>localReview('contacts',bad));
  }
  const agent=join(process.cwd(),'benchmark/eagle_contact_study.mjs');
  const help=spawnSync(process.execPath,[agent,'--help'],{encoding:'utf8'});
  assert.equal(help.status,0);
  assert.match(help.stdout,/p3113-20261230 <multi-sha256> <remote-sha256>/);
  const invalid=spawnSync(process.execPath,[agent,'PRIVATE'],{encoding:'utf8'});
  assert.equal(invalid.status,2);
  assert.doesNotMatch(invalid.stderr,/PRIVATE/);
});
