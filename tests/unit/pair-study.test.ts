import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { join } from 'node:path';
import test from 'node:test';
import { pathToFileURL } from 'node:url';
import type { createLiveRuntime } from '@cader/dsh-adapter';
import { runPairStudy } from '@cader/profile';
import { assertReviewWorkspace, useReviewFixture } from './evidence-review-fixture.js';

let root:string;
useReviewFixture('repair',path=>{root=path;});
const runtime=pathToFileURL(join(process.cwd(),'benchmark/eagle_review_runtime.mjs')).href;
const tool='cader_review_pair_study';
const selection={first_sha256:'a'.repeat(64),second_sha256:'b'.repeat(64)};
const argv=['p3119-20261230',selection.first_sha256,selection.second_sha256];
const safe={review_only:true,signoff_verified:false,engineering_verified:false,write_authorized:false};
const denied={...safe,status:'unverified',next:'check_evidence'};
const tasks=['check_octagonal_vias','check_unrouted_connection','verify_copper_pours',
  'review_first_branch_paths','review_second_branch_paths','verify_independent_path_evidence',
  'verify_electrical_isolation','verify_physical_continuity','verify_wire_cores'];

function sample() {
  const currentStudy={...selection};
  const binding={scope:'branch_pair',...selection};
  // Use independent per-trial counts, not any aggregate sum.
  const first={
    center_records:1,changed_endpoints:4,changed_markers:0,classes:12,complete_subsets:1,endpoint_pairs:6,
    inverse_byte_match:true,local_terminals:4,matched_after:833,matched_before:827,minimum_classes:6,
    minimum_full:2,minimum_single_query_loss:4,missing_pairs:6,partition_solutions:1,partitions:15,
    reference_byte_match:true,single_edge_loss_tolerated:false,subsets:16,track_edges:14,unchanged_wires:172,
  };
  const second={...first,track_edges:8};
  const study={
    airwires:1,blocked_refusals:2,board_map_matched:true,combined_damage_refused:true,connected_devices:48,
    declared_pairs:833,devices:49,mapped_pins:114,mapped_terminals:116,multi_terminal_pins:2,
    original_refused:true,polygons:2,separate_samples:2,shared_devices:1,shared_edit_wires:0,shared_terminals:0,
    signals:18,simultaneous_repair_verified:false,strict_routes_rejected:true,unsupported_vias:15,
  };
  const data={...safe,first,second,study,electrical_isolation_verified:false,native_cycle_verified:false,
    physical_continuity_verified:false,post_reveal_only:true,pour_verified:false,repair_authorized:false,
    whole_board_routes_verified:false,wire_cores_verified:false};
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
        if (mode==='selection') s.host.currentStudy.first_sha256='c'.repeat(64);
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
        if (mode==='swap') s.binding.second_sha256='c'.repeat(64);
        if (mode==='scope') s.binding.scope='shared_ground';
        if (mode==='cleanup') throw Error('PRIVATE');
      },
    } as unknown as Awaited<ReturnType<typeof createLiveRuntime>>;
  };
}

test('pair study uses a single DSH call and keeps both ordered trials separate',async()=>{
  const {localReview}=await import(runtime);
  const s=sample();
  const key='CADER_LOCAL_REVIEW_FIXTURE',old=process.env[key];
  try {
    const {offline,stats}=localReview('pair',argv);
    const actual=await runPairStudy(root,s.host,offline);
    assert.deepEqual(stats(),{model:'deterministic',streams:1,dispatches:1});
    assert.deepEqual(s.trace,['snapshot','inspect','snapshot','snapshot']);
    assert.deepEqual(actual,{...s.data,status:'needs_evidence',next:tasks[0],
      review_tasks:tasks});
    assert.doesNotMatch(JSON.stringify(actual),/PRIVATE|[a-f0-9]{64}/);
  } finally {
    if (old===undefined) delete process.env[key];
    else process.env[key]=old;
  }
});

test('pair study issues no tasks until after successful shutdown',async()=>{
  const s=sample();
  const actual=await runPairStudy(root,s.host,fixture(s));
  assert.equal(actual.status,'needs_evidence');
  assert.deepEqual(s.trace,['snapshot','inspect','snapshot','conclude','dispose','snapshot']);
  assert.doesNotMatch(s.state.preliminary,/review_tasks|next|PRIVATE|[a-f0-9]{64}/);
  assert.deepEqual(JSON.parse(s.state.preliminary),{...s.data,status:'needs_evidence'});
});

for (const mode of ['revoke','cancel','swap','scope','cleanup','selection','call','silent','poison',
                    'args','foreign','repeated','extra']) {
  test('pair study rejects '+mode+' without a task list',async()=>{
    const s=sample();
    assert.deepEqual(await runPairStudy(root,s.host,fixture(s,mode)),denied);
  });
}

test('paired evidence rejects reordered trials, broader claims and unbound receipt fields',async()=>{
  const mutations=[
    (s:Sample)=>{[s.receipt.first,s.receipt.second]=[s.receipt.second,s.receipt.first];},
    (s:Sample)=>{s.receipt.second.missing_pairs=12;},
    (s:Sample)=>{s.receipt.first.single_edge_loss_tolerated=true;},
    (s:Sample)=>{s.receipt.study.simultaneous_repair_verified=true;},
    (s:Sample)=>{s.receipt.study.strict_routes_rejected=false;},
    (s:Sample)=>{s.receipt.study.mapped_pins=116;},
    (s:Sample)=>{s.receipt.study.unsupported_vias=0;},
    (s:Sample)=>{s.receipt.native_cycle_verified=true;},
    (s:Sample)=>{s.receipt.wire_cores_verified=true;},
    (s:Sample)=>{s.receipt.whole_board_routes_verified=true;},
    (s:Sample)=>{Object.assign(s.receipt,{repair_authorized:0});},
    (s:Sample)=>{Object.assign(s.receipt.second,{path:'PRIVATE'});},
    (s:Sample)=>{s.receipt.binding.first_sha256=s.binding.second_sha256;},
    (s:Sample)=>{s.host.currentStudy.second_sha256=selection.first_sha256;},
    (s:Sample)=>{s.binding.scope='branch_contacts';},
  ];
  for(const mutate of mutations) {
    const s=sample();
    mutate(s);
    assert.deepEqual(await runPairStudy(root,s.host,fixture(s)),denied);
    assert.equal(s.state.preliminary,'');
  }
});

test('pair launcher accepts only two ordered registration digests',async()=>{
  const {localReview,pairStudyArgs}=await import(runtime);
  assert.equal(pairStudyArgs(argv),true);
  for(const bad of [['../PRIVATE',...argv.slice(1)],argv.slice(0,2),[...argv,'--ground'],
    [argv[0],argv[1],argv[1]],[argv[0],selection.first_sha256.toUpperCase(),argv[2]]]) {
    assert.equal(pairStudyArgs(bad),false);
    assert.throws(()=>localReview('pair',bad));
  }
  const agent=join(process.cwd(),'benchmark/eagle_pair_study.mjs');
  const help=spawnSync(process.execPath,[agent,'--help'],{encoding:'utf8'});
  assert.equal(help.status,0);
  assert.match(help.stdout,/p3119-20261230 <first-sha256> <second-sha256>/);
  const invalid=spawnSync(process.execPath,[agent,'PRIVATE'],{encoding:'utf8'});
  assert.equal(invalid.status,2);
  assert.doesNotMatch(invalid.stderr,/PRIVATE/);
});

for (const mode of ['revoke','swap','throw']) {
  test('paired evidence withholds tasks on '+mode+' inside the final snapshot',async()=>{
    const s=sample();
    const original=s.host.snapshot;
    s.host.snapshot=async()=>{
      const value=await original();
      if (s.trace.includes('dispose')) {
        if (mode==='revoke') s.state.access=false;
        if (mode==='swap') s.host.currentStudy.second_sha256='c'.repeat(64);
        if (mode==='throw') throw Error('PRIVATE');
      }
      return value;
    };
    assert.deepEqual(await runPairStudy(root,s.host,fixture(s)),denied);
    assert.equal(s.trace.at(-1),'snapshot');
    assert.doesNotMatch(s.state.preliminary,/next|review_tasks|PRIVATE/);
  });
}
