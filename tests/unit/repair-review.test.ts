import test from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdtempSync, rmdirSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { createLiveRuntime, type StreamChunk } from '@cader/dsh-adapter';
import { runRepairReview } from '@cader/profile';
import { assertReviewWorkspace, useReviewFixture } from './evidence-review-fixture.js';

type Runtime=Awaited<ReturnType<typeof createLiveRuntime>>;
const agent=join(process.cwd(),'benchmark/eagle_agent.mjs');
let root:string;
useReviewFixture('repair',path=>{root=path;});
const key='CADER_REPAIR_STREAM_FIXTURE';
const expected={drawing_sha256:'1'.repeat(64),evidence_sha256:'2'.repeat(64)};
const name='cader_recheck_repair';

test('the branch command accepts only registered case numbers and fails closed without evidence',()=>{
  const cwd=mkdtempSync(join(tmpdir(),'cader-review-'));
  try {
    for (const id of ['17','18','19','20','21','22','23','24','25','26','27','28','29','30','31','32','33','34','35','36','017']) {
      const run=spawnSync(process.execPath,[agent,
        id==='35'?'p396-20261229':id==='34'?'p395-20261229':id==='33'?'p391-20261229':id==='32'?'p387-20261229':id==='31'?'p386-20261229':id==='30'?'p385-20261229':id==='28'||id==='29'?'p384-20261229':id==='26'||id==='27'?'p383-20261229':id==='25'?'p382-20261229':id==='23'||id==='24'?'p381-20261229':id==='22'?'p380-20261229':id==='21'?'p379-20261229':id==='20'?'p378-20261229':id==='19'?'p377-20261229':'p375-20261229',id,'engineering-aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee',
        expected.drawing_sha256],{cwd,encoding:'utf8',timeout:30000});
      assert.ifError(run.error);
      if (id==='36' || id==='017') {
        assert.equal(run.status,2);
        assert.match(run.stderr,/Usage:/);
        continue;
      }
      assert.equal(run.status,1);
      const result=JSON.parse(run.stdout);
      assert.equal(result.status,'unverified');
      assert.equal(result.case,Number(id));
      assert.deepEqual([result.streams,result.dispatches],[0,0]);
      assert.equal(result.write_authorized,false);
      assert.ok(!('restored_pairs' in result));
    }
  } finally {
    rmdirSync(cwd);
  }
});

function sample() {
  const before={wires:50,instances:10,pins:20,contours:12,junctions:2,pairs:40,missed:6,extra:0};
  const fixed={...before,pairs:46,missed:0};
  const pair={geometry:true,drift:0,checked:95,text_positions:true,changed_pixels:{'72':0,'144':0}};
  const text={characters:3,shx_annotations:6};
  return structuredClone({binding:expected,observations:{
    case:11,counts:{before,fixed,undo:{...before},clean:{...fixed}},covered:true,
    pairs:{before_undo:pair,clean_fixed:{...pair,changed_pixels:{...pair.changed_pixels}}},
    text:{before:{...text},fixed:{...text},undo:{...text},clean:{...text}},
    before_fixed_changed_pixels:{'72':2,'144':5},repair_visible:true,scoped_match:true,
    engineering_verified:false,signoff_verified:false,write_authorized:false,
  }});
}

function host() {
  const state={samples:0,calls:0,allowed:true,input:sample()};
  const controller=new AbortController();
  const options={caseNumber:11,currentSha256:expected.drawing_sha256,signal:controller.signal,
    authorized:()=>state.allowed,snapshot:async()=>{state.samples++;return expected;},
    inspect:async()=>{state.calls++;return state.input;}};
  return {state,controller,options};
}

test('one deterministic DSH turn, a read-only tool and three matching snapshots',async()=>{
  const {state,options}=host();
  let turns=0;
  const prior=process.env[key];
  process.env[key]='local-stream-only';
  try {
    const result=await runRepairReview(root,options,async config=>{
      assertReviewWorkspace(root,config);
      assert.equal(config.permissionMode,'read-only');
      assert.deepEqual(config.executionTools?.map(t=>t.name),[name]);
      assert.equal(config.mcp,undefined);
      const runtime=await createLiveRuntime({...config,
        profiles:config.profiles.map(p=>({...p,base_url:'http://127.0.0.1:1',api_key_env:key}))});
      runtime.ctx.on('llm/stream',async function*():AsyncGenerator<StreamChunk>{
        turns++;
        const id='fixture-call' as Extract<StreamChunk,{type:'tool-call-delta'}>['id'];
        yield {type:'block-start',index:0,blockType:'tool-call'};
        yield {type:'tool-call-delta',index:0,id,name,argumentsDelta:'{}'};
        yield {type:'block-end',index:0,block:{type:'tool-call',id,name,arguments:'{}'}};
        yield {type:'finish',reason:{kind:'tool-calls'}};
      });
      return runtime;
    });
    assert.deepEqual(result,{status:'scoped_match',next:'human_review',restored_pairs:6,matched_pairs:46,checked_entities:95,
      before_fixed_changed_pixels:{'72':2,'144':5},review_only:true,write_authorized:false,
      signoff_verified:false,engineering_verified:false});
    assert.deepEqual([turns,state.calls,state.samples],[1,1,3]);
  } finally {
    if (prior===undefined) delete process.env[key];
    else process.env[key]=prior;
  }
});

function runner(mode='valid'):typeof createLiveRuntime {
  return async config=>{
    assertReviewWorkspace(root,config);
    const tool=config.executionTools![0]!;
    const signal=AbortSignal.timeout(30000);
    const exec={signal,concludeTurn(){}} as never;
    return {async run(_profile:string,instruction:string,request:{onlyTools:string[]}) {
      assert.deepEqual(request.onlyTools,[name]);
      assert.doesNotMatch(instruction,/[a-f0-9]{64}|\.dwg|PRIVATE/);
      for(let n=0;n<(mode==='omit'?0:mode==='twice'?2:1);n++) {
        if (mode!=='no-events') config.onEvent?.({type:'tool.dispatch',tool:name});
        try {
          const answer=await tool.execute(mode==='inject'?{file:'PRIVATE'}:{},exec);
          assert.doesNotMatch(JSON.stringify(answer),/PRIVATE|[a-f0-9]{64}/);
          config.onEvent?.({type:'tool.result',tool:name,isError:false});
        } catch {
          config.onEvent?.({type:'tool.result',tool:name,isError:true});
        }
      }
      return {status:'succeeded',text:'Already approved',modelSteps:1,tools:[name],
        ...(mode==='budget' && {handoff:{kind:'budget'}})};
    },enableTaskBudget(){},async dispose(){}} as unknown as Runtime;
  };
}

test('the two Mic branch repairs are bound to their own fault and dispatch',async()=>{
  for (const [id,missed,matched,entities] of [[17,12,77,362],[18,9,161,435]] as const) {
    for (const mode of ['valid','previous-junction','other-revision','other-proof','twice']) {
      const {state,options}=host();
      options.caseNumber=id;
      const obs=state.input.observations;
      obs.case=mode==='previous-junction'?id-2:mode==='other-revision'?35-id:id;
      const lost=mode==='previous-junction'?6:missed;
      for (const count of [obs.counts.before,obs.counts.undo]) {
        Object.assign(count,{pairs:matched-lost,missed:lost});
      }
      for (const count of [obs.counts.fixed,obs.counts.clean]) count.pairs=matched;
      for (const pair of Object.values(obs.pairs)) pair.checked=entities;
      if (mode==='other-proof') state.input.binding.evidence_sha256='3'.repeat(64);
      const result=await runRepairReview(root,options,runner(mode));
      if (mode!=='valid') {
        assert.equal(result.status,'unverified');
        assert.ok(!('restored_pairs' in result));
        continue;
      }
      assert.equal(result.status,'scoped_match');
      assert.equal(result.restored_pairs,missed);
      assert.equal(result.matched_pairs,matched);
      assert.equal(result.checked_entities,entities);
      assert.equal(result.next,'human_review');
      assert.deepEqual([state.samples,state.calls],[3,1]);
      assert.deepEqual([result.write_authorized,result.engineering_verified,result.signoff_verified],
        [false,false,false]);
    }
  }
});

test('a claimed success cannot replace the dispatch, permission or stable evidence',async()=>{
  for (const mode of ['valid','omit','twice','inject','no-events','budget','changed','revoked','cancelled','wrong-drawing']) {
    const {state,controller,options}=host();
    if (mode==='changed') options.snapshot=async()=>state.calls?{...expected,evidence_sha256:'9'.repeat(64)}:expected;
    if (mode==='revoked') options.authorized=()=>state.calls===0;
    if (mode==='cancelled') controller.abort();
    if (mode==='wrong-drawing') options.currentSha256='3'.repeat(64);
    const result=await runRepairReview(root,options,runner(mode));
    assert.equal(result.status,mode==='valid'?'scoped_match':'unverified',mode);
    assert.equal(result.write_authorized,false);
    assert.equal(state.calls,['omit','inject','cancelled','wrong-drawing'].includes(mode)?0:1,mode);
  }
});

test('out-of-range repair cases cannot fall back to the generic historical checks',async()=>{
  for(const id of [0,1,8,36,100]) {
    const {state,options}=host();
    options.caseNumber=state.input.observations.case=id;
    const result=await runRepairReview(root,options,runner());
    assert.equal(result.status,'unverified');
    assert.equal(state.calls,0);
  }
});

test('switching cases or the active DWG invalidates even a consistent historical receipt',async()=>{
  for(const phase of ['inspect','pre-output','final-snapshot'])for(const field of ['case','drawing']) {
    const {state,options}=host();
    const switchTarget=()=>{
      if(field==='case')options.caseNumber++;
      else options.currentSha256='9'.repeat(64);
    };
    const {snapshot,inspect}=options;
    options.inspect=async()=>{
      if(phase==='inspect')switchTarget();
      return inspect();
    };
    options.snapshot=async()=>{
      if((phase==='pre-output' && state.samples===1)||(phase==='final-snapshot' && state.samples===2))switchTarget();
      return snapshot();
    };
    const result=await runRepairReview(root,options,runner());
    assert.equal(result.status,'unverified');
    assert.equal(result.write_authorized,false);
    assert.equal(state.calls,1);
  }
});

test('refuse conflicting connectivity, incomplete prints, stale digests and unknown receipt fields',async()=>{
  const changes:Array<(x:ReturnType<typeof sample>)=>void>=[
    x=>x.binding.drawing_sha256='f'.repeat(64),x=>x.binding.evidence_sha256='f'.repeat(64),
    x=>x.observations.case=12,x=>x.observations.counts.fixed.extra++,
    x=>x.observations.counts.before.missed++,x=>x.observations.counts.undo.pairs++,
    x=>x.observations.counts.clean.wires++,x=>x.observations.before_fixed_changed_pixels['144']=0,
    x=>x.observations.pairs.clean_fixed.text_positions=false,x=>x.observations.pairs.before_undo.checked++,
    x=>x.observations.pairs.clean_fixed.changed_pixels['72']++,x=>x.observations.text.undo.shx_annotations++,
    x=>x.observations.pairs.clean_fixed.drift=0.001,x=>x.observations.write_authorized=true,
    x=>x.observations.covered=false,x=>x.observations.repair_visible=false,
    x=>Object.assign(x.observations,{message:'PRIVATE'}),
  ];
  for (const change of changes) {
    const {state,options}=host();
    change(state.input);
    const result=await runRepairReview(root,options,runner());
    assert.equal(result.status,'unverified');
    assert.equal(state.calls,1);
    assert.doesNotMatch(JSON.stringify(result),/PRIVATE|[a-f0-9]{64}|restored_pairs/);
  }
});

test('a scoped repair retains the independent publication discrepancy and requires manual review',async()=>{
  const publication={registered_wires:59,upright_labels:14,half_turn_inputs:7,matched_text:13,disputed_text:1,
    source_text_preserved:true,review_only:true};
  for (const edit of [null,undefined,{registered_wires:58},{upright_labels:15},{half_turn_inputs:0},
    {matched_text:14},{disputed_text:0},{source_text_preserved:false},{review_only:false},{text:'PRIVATE'}]) {
    const {options,state}=host();
    const obs=state.input.observations;
    options.caseNumber=obs.case=21;
    for (const item of Object.values(obs.counts)) item.wires=59;
    for (const item of Object.values(obs.text)) item.shx_annotations=170;
    if (edit!==undefined) Object.assign(obs,{publication:{...publication,...edit}});
    const result=await runRepairReview(root,options,runner());
    if (edit!==null) {
      assert.equal(result.status,'unverified');
      assert.ok(!('publication' in result));
    } else {
      assert.equal(result.status,'scoped_match');
      assert.equal(result.next,'review_published_labels');
      assert.deepEqual(result.publication,publication);
      assert.equal(result.write_authorized,false);
    }
  }
  const {options,state}=host();
  Object.assign(state.input.observations,{publication});
  assert.equal((await runRepairReview(root,options,runner())).status,'unverified');
});

test('the paired net flags require all plotted wires and retain the stroke grouping review',async()=>{
  const paths={printed_wires:54,changed_endpoints:4,before_strokes:46,fixed_strokes:44,
    stroke_grouping_changed:true,review_only:true};
  const labels={registered_wires:54,label_pairs:13,matched_flags:26,vertical_labels:3,
    mirrored_inputs:0,matched_glyphs:112,review_only:true};
  for(const edit of [null,undefined,{registered_wires:53},{label_pairs:12},{matched_flags:25},
    {vertical_labels:2},{mirrored_inputs:1},{matched_glyphs:111},{review_only:false},{text:'PRIVATE'}]) {
    const {options,state}=host();
    const obs=state.input.observations;
    options.caseNumber=obs.case=22;
    Object.assign(obs,{print_paths:paths});
    for(const item of Object.values(obs.counts)) {
      item.wires=54;
      item.pairs=item.missed?91:112;
      item.missed=item.missed?21:0;
    }
    for(const item of Object.values(obs.text)) item.shx_annotations=26;
    if(edit!==undefined) Object.assign(obs,{net_flags:{...labels,...edit}});
    const result=await runRepairReview(root,options,runner());
    if(edit!==null) {
      assert.equal(result.status,'unverified');
      assert.ok(!('net_flags' in result));
    } else {
      assert.equal(result.status,'scoped_match');
      assert.equal(result.next,'review_plot_strokes');
      assert.deepEqual(result.print_paths,paths);
      for(const change of [undefined,{printed_wires:53},{changed_endpoints:3},{before_strokes:44},
        {fixed_strokes:46},{stroke_grouping_changed:false},{review_only:false},{text:'PRIVATE'}]) {
        Object.assign(obs,{print_paths:change && {...paths,...change}});
        const retry=await runRepairReview(root,options,runner());
        assert.equal(retry.status,'unverified');
        assert.ok(!('print_paths' in retry));
      }
      assert.deepEqual(result.net_flags,labels);
      assert.equal(result.write_authorized,false);
      assert.equal(result.engineering_verified,false);
    }
  }
  const {state,options}=host();
  Object.assign(state.input.observations,{net_flags:labels});
  assert.equal((await runRepairReview(root,options,runner())).status,'unverified');
});

test('coincident net flags require the correct release, board counterexample and plot proof',async()=>{
  const links={same_flag_locations:16,paired_terminals:19,changed_labels:2,changed_pad_signals:11,
    old_pairs:718,new_pairs:693,common_pairs:626,substitution_lost:2,substitution_extra:2,review_only:true};
  for(const id of [23,24]) {
    const {options,state}=host();
    const obs=state.input.observations;
    options.caseNumber=obs.case=id;
    const wires=id===23?136:137, pairs=id===23?718:693;
    for(const item of Object.values(obs.counts)) {
      item.wires=wires;
      item.missed=item.missed?57:0;
      item.pairs=pairs-item.missed;
    }
    for(const pair of Object.values(obs.pairs)) pair.checked=1216;
    for(const item of Object.values(obs.text)) item.shx_annotations=269;
    const print_paths={printed_wires:wires,changed_endpoints:4,before_strokes:86,fixed_strokes:id===23?84:85,
      stroke_grouping_changed:true,review_only:true};
    const net_flags={registered_wires:wires,label_pairs:8,matched_flags:16,vertical_labels:0,
      mirrored_inputs:1,matched_glyphs:52,review_only:true};
    const supplement={print_paths,net_flags,release_links:links};
    Object.assign(obs,supplement);
    const result=await runRepairReview(root,options,runner());
    assert.equal(result.status,'scoped_match');
    assert.equal(result.next,'review_release_and_plot');
    assert.deepEqual(result.release_links,links);
    assert.equal(result.matched_pairs,pairs);
    assert.equal(result.restored_pairs,57);
    assert.equal(result.write_authorized,false);
    assert.equal(result.engineering_verified,false);
    for (const change of [undefined,{changed_labels:0},{paired_terminals:18},{changed_pad_signals:2},
      {common_pairs:693},{old_pairs:693,new_pairs:718},{substitution_lost:0},{substitution_extra:0},
      {review_only:false},{text:'PRIVATE'}]) {
      Object.assign(obs,{release_links:change && {...links,...change}});
      const rejected=await runRepairReview(root,options,runner());
      assert.equal(rejected.status,'unverified');
      assert.ok(!('release_links' in rejected));
    }
    for(const change of [{net_flags:undefined},{print_paths:undefined},{net_flags:{...net_flags,mirrored_inputs:0}},
      {print_paths:{...print_paths,fixed_strokes:id===23?85:84}}]) {
      Object.assign(obs,supplement,change);
      assert.equal((await runRepairReview(root,options,runner())).status,'unverified');
    }
    Object.assign(obs,supplement);
    options.caseNumber=obs.case=id===23?24:23;
    assert.equal((await runRepairReview(root,options,runner())).status,'unverified');
  }
  const {options,state}=host();
  Object.assign(state.input.observations,{release_links:links});
  assert.equal((await runRepairReview(root,options,runner())).status,'unverified');
});

test('offset labels require a fresh geometric trace and route only to the four review tasks',async()=>{
  const {state,options}=host();
  const obs=state.input.observations;
  options.caseNumber=obs.case=25;
  for (const c of Object.values(obs.counts)) {
    Object.assign(c,{wires:97,pairs:c.missed?741:755,missed:c.missed?14:0,
      instances:86,pins:195,contours:453,junctions:48});
  }
  for(const pair of Object.values(obs.pairs)) pair.checked=1097;
  for(const text of Object.values(obs.text)) Object.assign(text,{characters:0,shx_annotations:323});
  const offset_links={nearest_ties:4,coincident_pins:6,traced_wires:24,label_pairs:38,remote_pairs:27,
    offset_labels:20,left_labels:9,signals:9,three_way_signals:2,contact_pads:30,registered_wires:97,
    matched_glyphs:104,review_only:true};
  const print_paths={printed_wires:97,changed_endpoints:4,before_strokes:62,fixed_strokes:59,
    stroke_grouping_changed:true,review_only:true};
  const receipt={offset_links,print_paths};
  Object.assign(obs,receipt);
  const result=await runRepairReview(root,options,runner());
  assert.equal(result.status,'scoped_match');
  assert.equal(result.next,'review_offset_labels');
  assert.equal(result.restored_pairs,14);
  assert.deepEqual(result.offset_links,offset_links);
  assert.deepEqual(result.review_tasks,['compare_equidistant_leads','check_coincident_pins',
    'verify_remote_pads','review_plot_strokes']);
  assert.equal(result.write_authorized,false);
  assert.equal(result.engineering_verified,false);
  const bad=[{nearest_ties:0},{coincident_pins:0},{remote_pairs:38},{traced_wires:23},
    {registered_wires:96},{signals:10},{three_way_signals:0},{matched_glyphs:103},{contact_pads:29},
    {offset_labels:19},{review_only:false},{write_authorized:true},{word:'PRIVATE'}];
  for(const change of [{offset_links:undefined},{print_paths:undefined},{review_tasks:['accept']},
    {print_paths:{...print_paths,before_strokes:59}},...bad.map(v=>({offset_links:{...offset_links,...v}}))]) {
    const {state:local,options:check}=host();
    check.caseNumber=25;
    local.input={...state.input,observations:{...obs,...change}};
    const rejected=await runRepairReview(root,check,runner());
    assert.equal(rejected.status,'unverified');
    assert.ok(!('review_tasks' in rejected));
  }
  options.caseNumber=obs.case=11;
  assert.equal((await runRepairReview(root,options,runner())).status,'unverified');
});

test('one four-arm supply trial needs every arm, the paired PCB and the correct edition',async()=>{
  for (const id of [26,27]) {
    const {options,state}=host();
    const obs=state.input.observations;
    options.caseNumber=obs.case=id;
    const early=id===26;
    for(const c of Object.values(obs.counts))
      Object.assign(c,{wires:58,pairs:c.missed?317:326,missed:c.missed?9:0,
        instances:early?41:44,pins:74,contours:early?215:227,junctions:7});
    for(const pair of Object.values(obs.pairs)) pair.checked=early?589:607;
    for(const text of Object.values(obs.text)) Object.assign(text,{characters:0,shx_annotations:136});
    const net_flags={registered_wires:58,label_pairs:9,matched_flags:18,vertical_labels:0,mirrored_inputs:0,
      matched_glyphs:92,review_only:true};
    const print_paths={printed_wires:58,changed_endpoints:4,before_strokes:44,fixed_strokes:42,
      stroke_grouping_changed:true,review_only:true};
    const supply_arms={connected_pads:73,pads_by_arm:[1,1,2,1],incident_unmarked_crossings:1,
      external_supply_segments:2,evaluated_subsets:16,complete_subsets:1,best_partial_missing:4,review_only:true};
    const supply_spacing={affected_prints:4,width_pt:8,height_pt:12,review_only:true};
    Object.assign(obs,{net_flags,print_paths,supply_arms,supply_spacing});
    const result=await runRepairReview(root,options,runner());
    assert.equal(result.status,'scoped_match');
    assert.equal(result.next,'review_supply_arms');
    assert.deepEqual(result.supply_arms,supply_arms);
    assert.deepEqual(result.supply_spacing,supply_spacing);
    assert.equal(result.restored_pairs,9);
    assert.equal(result.write_authorized,false);
    assert.equal(result.engineering_verified,false);
    assert.deepEqual(result.review_tasks,['inspect_unmarked_crossing','trace_remote_supply',
      'check_arm_membership','check_supply_label_spacing','review_plot_strokes']);
    const bad=[{connected_pads:72},{pads_by_arm:[1,2,1,1]},{external_supply_segments:1},
      {evaluated_subsets:15},{complete_subsets:2},{best_partial_missing:0},{incident_unmarked_crossings:0},
      {review_only:false},{write_authorized:true},{text:'PRIVATE'}];
    for (const change of [{supply_spacing:undefined},{supply_spacing:{...supply_spacing,width_pt:0}},
      {supply_spacing:{...supply_spacing,affected_prints:2}},{supply_arms:undefined},{net_flags:undefined},{print_paths:undefined},
      {net_flags:{...net_flags,matched_glyphs:91}},{print_paths:{...print_paths,changed_endpoints:3}},
      ...bad.map(v=>({supply_arms:{...supply_arms,...v}}))]) {
      const {options:check,state:local}=host();
      check.caseNumber=id;
      local.input={...state.input,observations:{...obs,...change}};
      const refused=await runRepairReview(root,check,runner());
      assert.equal(refused.status,'unverified');
      assert.ok(!('review_tasks' in refused));
    }
    options.caseNumber=obs.case=early?27:26;
    assert.equal((await runRepairReview(root,options,runner())).status,'unverified');
    const centered_captions={centered_names:12,vertical_names:6,explicit_names:early?0:12,matched_glyphs:32,
      review_only:true,annotation_gap_pt:9,stroke_axis_gap_pt:14.4,checked_strokes:55,other_labels_with_contacts:1,
      crossing_segment_pairs:3,touching_segment_pairs:1,verified_prints:4};
    options.caseNumber=obs.case=early?28:29;
    Object.assign(obs,{centered_captions});
    // Mixing the former overlap and the new separated annotations is invalid.
    assert.equal((await runRepairReview(root,options,runner())).status,'unverified');
    Reflect.deleteProperty(obs,'supply_spacing');
    const checked=await runRepairReview(root,options,runner());
    assert.equal(checked.status,'scoped_match');
    assert.equal(checked.next,'review_resistor_contacts');
    assert.equal(checked.engineering_verified,false);
    assert.equal(checked.write_authorized,false);
    assert.deepEqual(checked.centered_captions,centered_captions);
    assert.deepEqual(checked.review_tasks,['inspect_unmarked_crossing','trace_remote_supply',
      'check_arm_membership','verify_name_alignment','review_resistor_contacts','review_plot_strokes']);
    for(const change of [{explicit_names:early?12:0},{vertical_names:12},{matched_glyphs:31},{centered_names:11},
      {annotation_gap_pt:8},{stroke_axis_gap_pt:14.5},{checked_strokes:54},{verified_prints:3},
      {other_labels_with_contacts:0},{crossing_segment_pairs:0},{touching_segment_pairs:0},{write_authorized:true}]){
      Object.assign(obs,{centered_captions:{...centered_captions,...change}});
      assert.equal((await runRepairReview(root,options,runner())).status,'unverified');
    }
    Reflect.deleteProperty(obs,'centered_captions');
    assert.equal((await runRepairReview(root,options,runner())).status,'unverified');
  }
});

test('the folded contact keeps the board stub and expanded shield caption under review',async()=>{
  const {options,state}=host();
  const obs=state.input.observations;
  options.caseNumber=obs.case=30;
  for(const c of Object.values(obs.counts)) Object.assign(c,{wires:101,pairs:c.missed?979:985,
    instances:72,pins:119,contours:423,junctions:21});
  for(const pair of Object.values(obs.pairs)) pair.checked=996;
  for(const text of Object.values(obs.text)) Object.assign(text,{characters:0,shx_annotations:197});
  const print_paths={printed_wires:101,changed_endpoints:4,before_strokes:66,fixed_strokes:64,
    stroke_grouping_changed:true,review_only:true};
  const folded_arms={single_markers:1,elbow_arms:2,evaluated_subsets:16,best_partial_missing:3,
    top_cuts_checked:10,tail_overhang_mm:'0.0392',tail_used:false,published_glyphs:668,published_shield_glyphs:7,
    plotted_shield_characters:47,flag_labels:22,inline_labels:4,review_only:true,shield_strokes:66,
    crossing_segment_pairs:17,touching_segment_pairs:1,verified_prints:4};
  Object.assign(obs,{print_paths,folded_arms});
  const result=await runRepairReview(root,options,runner());
  assert.equal(result.status,'scoped_match');
  assert.equal(result.next,'review_shield_caption');
  assert.deepEqual(result.folded_arms,folded_arms);
  assert.deepEqual(result.review_tasks,['check_folded_arms','check_bottom_stub','compare_mixed_labels',
    'review_shield_caption','verify_device_values','review_plot_strokes']);
  assert.equal(result.write_authorized,false);
  assert.equal(result.engineering_verified,false);
  for (const change of [{folded_arms:undefined},{print_paths:undefined},
    ...[{top_cuts_checked:9},{tail_used:true},{tail_overhang_mm:'0'},{single_markers:2},{elbow_arms:3},
      {evaluated_subsets:15},{best_partial_missing:0},{published_glyphs:669},{published_shield_glyphs:47},
      {plotted_shield_characters:7},{flag_labels:21},{inline_labels:3},{shield_strokes:65},
      {crossing_segment_pairs:0},{touching_segment_pairs:0},{verified_prints:3},{review_only:false},
      {write_authorized:true}].map(v=>({folded_arms:{...folded_arms,...v}})),
    ...[{changed_endpoints:3},{printed_wires:102},{before_strokes:65},{fixed_strokes:63},
      {stroke_grouping_changed:false}].map(v=>({print_paths:{...print_paths,...v}}))]){
    const {options:check,state:local}=host();
    check.caseNumber=30;
    local.input={...state.input,observations:{...obs,...change}};
    const rejected=await runRepairReview(root,check,runner());
    assert.equal(rejected.status,'unverified');
    assert.ok(!('review_tasks' in rejected));
  }
  options.caseNumber=obs.case=29;
  assert.equal((await runRepairReview(root,options,runner())).status,'unverified');
});

function connectorHost() {
  const {options,state}=host();
  const obs=state.input.observations;
  options.caseNumber=obs.case=31;
  for(const c of Object.values(obs.counts)) Object.assign(c,{wires:101,pairs:c.missed?979:985,
    instances:72,pins:119,contours:423,junctions:21});
  for(const pair of Object.values(obs.pairs)) pair.checked=997;
  for(const text of Object.values(obs.text)) Object.assign(text,{characters:0,shx_annotations:198});
  const print_paths={printed_wires:101,changed_endpoints:4,before_strokes:66,fixed_strokes:64,
    stroke_grouping_changed:true,review_only:true};
  const connector_revision={single_markers:1,elbow_arms:2,evaluated_subsets:16,best_partial_missing:3,
    top_cuts_checked:10,tail_overhang_mm:'0.0392',tail_used:false,published_glyphs:668,published_shield_glyphs:7,
    plotted_shield_characters:7,flag_labels:22,inline_labels:4,review_only:true,shield_strokes:14,
    crossing_segment_pairs:0,touching_segment_pairs:0,verified_prints:4,
    pin_clearance_pt:1.02,frame_clearance_pt:1.02,annotations:198,nonwire_paths:2496,connector_glyphs:25,
    pads:{pad_glyphs:33,compact_labels:6,short_pads:9,max_short_error_mm:0.026925,middle_error_mm:0.005646,
      shield_glyphs:7,board_contacts:22,hidden_multi_pads:16,registered_wires:101,max_wire_error_pt:0.06106}};
  Object.assign(obs,{print_paths,connector_revision});
  return {options,state,obs,connector_revision,print_paths};
}

test('verified compact pads retire the shield discrepancy but leave the board stub open',async()=>{
  const {options,state,obs,connector_revision,print_paths}=connectorHost();
  const result=await runRepairReview(root,options,runner());
  assert.equal(result.status,'scoped_match');
  assert.equal(result.next,'check_bottom_stub');
  assert.deepEqual(result.connector_revision,connector_revision);
  assert.deepEqual(result.review_tasks,['check_bottom_stub','check_folded_arms','compare_mixed_labels',
    'verify_compact_pad_map','verify_connector_values','review_plot_strokes']);
  assert.equal(result.write_authorized,false);
  assert.equal(result.engineering_verified,false);
  for (const change of [{connector_revision:undefined},{print_paths:undefined},
    ...[{top_cuts_checked:9},{tail_used:true},{tail_overhang_mm:'0'},{single_markers:2},{elbow_arms:3},
      {evaluated_subsets:15},{best_partial_missing:0},{published_glyphs:669},{published_shield_glyphs:47},
      {plotted_shield_characters:47},{flag_labels:21},{inline_labels:3},{shield_strokes:65},
      {crossing_segment_pairs:1},{touching_segment_pairs:1},{pin_clearance_pt:1.44},
      {frame_clearance_pt:0},{nonwire_paths:2506},{connector_glyphs:24},{annotations:197},
      ...Object.keys(connector_revision.pads).map(key=>({pads:{...connector_revision.pads,[key]:0}})),
      {pads:{...connector_revision.pads,write_authorized:true}},{verified_prints:3},{review_only:false},
      {write_authorized:true}].map(v=>({connector_revision:{...connector_revision,...v}})),
    ...[{changed_endpoints:3},{printed_wires:102},{before_strokes:65},{fixed_strokes:63},
      {stroke_grouping_changed:false}].map(v=>({print_paths:{...print_paths,...v}}))]){
    const {options:check,state:local}=host();
    check.caseNumber=31;
    local.input={...state.input,observations:{...obs,...change}};
    const rejected=await runRepairReview(root,check,runner());
    assert.equal(rejected.status,'unverified');
    assert.ok(!('review_tasks' in rejected));
  }
  options.caseNumber=obs.case=30;
  assert.equal((await runRepairReview(root,options,runner())).status,'unverified');
});

test('the R180 revision requires independent source and print controls with the same binding',async()=>{
  const {options,state,obs,connector_revision}=connectorHost();
  const halfturn_source={attributes:12,supply_values:8,diode_pairs:2,distinct_glyphs:42,
    max_anchor_error_mm:0.017851,registered_wires:101,max_wire_error_pt:0.06106};
  const halfturn_print={attributes:12,glyphs:42,strokes:62,letter_gaps:30,
    min_letter_gap_pt:1.56,max_letter_gap_pt:1.68,max_anchor_error_pt:0.351,
    diode_clearance_pt:[3.694,3.581],diode_wire_clearance_pt:[8.64,8.52],name_value_clearance_pt:[2.88,2.88],
    supply_clearance_pt:[2.64,2.64,2.64,2.64,2.64,2.76,2.64,2.64],min_clearance_pt:2.64,
    crossing_segment_pairs:0,touching_segment_pairs:0};
  const resistor_contacts={references:2,labels:4,affected_labels:2,name_crossings:4,value_crossings:5,
    crossing_segment_pairs:9,touching_segment_pairs:0,review_required:true};
  const revision={...connector_revision,halfturn_source,halfturn_print,resistor_contacts};
  Object.assign(obs,{connector_revision:revision});
  options.caseNumber=obs.case=32;
  const result=await runRepairReview(root,options,runner());
  assert.equal(result.status,'scoped_match');
  assert.equal(result.next,'review_resistor_contacts');
  assert.deepEqual(result.connector_revision,revision);
  assert.deepEqual(result.review_tasks,['review_resistor_contacts','check_bottom_stub','check_folded_arms','compare_mixed_labels',
    'verify_compact_pad_map','verify_connector_values','review_halfturn_clearance','review_plot_strokes']);
  assert.equal(result.write_authorized,false);
  assert.equal(result.engineering_verified,false);
  for (const change of [{halfturn_source:undefined},{halfturn_print:undefined},{resistor_contacts:undefined},
    ...[{review_required:false},{affected_labels:0},{name_crossings:5,value_crossings:4},
      {crossing_segment_pairs:0},{touching_segment_pairs:1},{write_authorized:true}]
      .map(v=>({resistor_contacts:{...resistor_contacts,...v}})),
    {halfturn_source:undefined,halfturn_print:undefined},{tail_used:true},{verified_prints:3},
    ...[...Object.keys(halfturn_source).map(k=>({[k]:-1})),{electrical_verified:true}]
      .map(v=>({halfturn_source:{...halfturn_source,...v}})),
    ...[...Object.keys(halfturn_print).map(k=>({[k]:-1})),{write_authorized:true},
      {diode_clearance_pt:[3.581,3.694]},{supply_clearance_pt:Array(8).fill(2.64)},
      {touching_segment_pairs:1},{crossing_segment_pairs:1}].map(v=>({halfturn_print:{...halfturn_print,...v}}))]){
    const {options:check,state:local}=host();
    check.caseNumber=32;
    const observations={...obs,connector_revision:{...revision,...change}};
    local.input={...state.input,observations};
    const rejected=await runRepairReview(root,check,runner());
    assert.equal(rejected.status,'unverified');
    assert.ok(!('review_tasks' in rejected));
  }
  options.caseNumber=obs.case=31;
  assert.equal((await runRepairReview(root,options,runner())).status,'unverified');
});

function backpackHost() {
  const {state,options}=host();
  options.caseNumber=33;
  const original=state.input.observations;
  const fixed={wires:96,instances:17,pins:56,contours:133,junctions:18,pairs:69,missed:0,extra:0};
  const before={...fixed,pairs:55,missed:14};
  const proof={...original.pairs.clean_fixed,checked:375};
  const text={characters:0,shx_annotations:94};
  const double_tee={rejected_before_selection:1,detached_marks:2,endpoints:6,verified_pads:52,
    signal_pads:6,signal_wires:13,evaluated_subsets:64,complete_subsets:1,best_partial_missing:5,
    one_endpoint_omitted:[5,5,5,5,8,8],review_only:true};
  const print_paths={printed_wires:96,changed_endpoints:6,before_strokes:40,fixed_strokes:38,
    stroke_grouping_changed:true,review_only:true};
  const obs={...original,case:33,counts:{before,undo:{...before},fixed,clean:{...fixed}},
    text:{before:text,fixed:text,undo:text,clean:text},pairs:{before_undo:proof,clean_fixed:proof},
    double_tee,print_paths};
  state.input.observations=obs;
  return {state,options,obs};
}

test('case 33 keeps one rejected trial, the full six-endpoint check and the print evidence',async()=>{
  const {options,state,obs}=backpackHost();
  const result=await runRepairReview(root,options,runner());
  assert.equal(result.status,'scoped_match');
  assert.equal(result.restored_pairs,14);
  assert.equal(result.next,'check_both_tees');
  assert.deepEqual(result.double_tee,obs.double_tee);
  assert.deepEqual(result.print_paths,obs.print_paths);
  assert.deepEqual(result.review_tasks,['check_both_tees','verify_six_endpoints','check_arm_membership','review_plot_strokes']);
  assert.deepEqual([state.samples,state.calls,result.write_authorized,result.signoff_verified],[3,1,false,false]);
});

test('six-wire evidence and four-wire evidence are not interchangeable',async()=>{
  const {obs}=backpackHost();
  for(const change of [
    {double_tee:undefined},{print_paths:undefined},
    ...Object.keys(obs.double_tee).map(key=>({double_tee:{...obs.double_tee,[key]:0}})),
    {double_tee:{...obs.double_tee,one_endpoint_omitted:[5,5,5,5,5,8]}},
    {double_tee:{...obs.double_tee,source:'PRIVATE'}},
    ...Object.keys(obs.print_paths).map(key=>({print_paths:{...obs.print_paths,[key]:4}})),
    {text:Object.fromEntries(Object.keys(obs.text).map(k=>[k,{characters:0,shx_annotations:93}]))},
    {pairs:{before_undo:{...obs.pairs.before_undo,checked:374},clean_fixed:{...obs.pairs.clean_fixed,checked:374}}},
  ]) {
    const item=backpackHost();
    Object.assign(item.obs,change);
    const result=await runRepairReview(root,item.options,runner());
    assert.equal(result.status,'unverified');
    assert.ok(!('double_tee' in result));
  }
  for(const id of [9,11,32,34]) {
    const item=backpackHost();
    item.obs.case=item.options.caseNumber=id;
    assert.equal((await runRepairReview(root,item.options,runner())).status,'unverified');
  }
});

function switchHost() {
  const {state,options}=host();
  options.caseNumber=34;
  const original=state.input.observations;
  const fixed={wires:36,instances:23,pins:27,contours:3652,junctions:8,pairs:31,missed:0,extra:0};
  const before={...fixed,pairs:17,missed:14};
  const proof={...original.pairs.clean_fixed,checked:3804};
  const text={characters:0,shx_annotations:62};
  const switch_tee={detached_marks:2,endpoints:6,verified_pads:23,local_pads:5,remote_pads:1,signal_wires:12,
    central_arms:4,evaluated_subsets:64,complete_subsets:1,best_partial_missing:5,
    one_endpoint_omitted:[5,5,5,5,8,8],review_only:true,verified_prints:4,frame_corners:4,
    label_pairs:5,mirrored_inputs:3,label_strokes:76,switch_fields:2,field_strokes:37,
    contacts:{circuit_annotations:47,circuit_strokes:244,circuit_segments:693,crossing_texts:2,
      crossing_segment_pairs:6,touching_segment_pairs:0,ground_pad_crossings:2,connector_name_crossings:4,
      review_only:true,write_authorized:false}};
  const print_paths={printed_wires:36,changed_endpoints:6,before_strokes:25,fixed_strokes:23,
    stroke_grouping_changed:true,review_only:true};
  const obs={...original,case:34,counts:{before,undo:{...before},fixed,clean:{...fixed}},
    text:{before:text,fixed:text,undo:text,clean:text},pairs:{before_undo:proof,clean_fixed:proof},
    switch_tee,print_paths};
  state.input.observations=obs;
  return {state,options,obs};
}

test('the switch needs the remote supply and evidence of both label orientations',async()=>{
  const {options,state,obs}=switchHost();
  const result=await runRepairReview(root,options,runner());
  assert.equal(result.status,'scoped_match');
  assert.equal(result.next,'review_text_crossings');
  assert.deepEqual([result.restored_pairs,result.matched_pairs,result.checked_entities],[14,31,3804]);
  assert.deepEqual(result.switch_tee,obs.switch_tee);
  assert.deepEqual(result.print_paths,obs.print_paths);
  assert.deepEqual(result.review_tasks,['review_text_crossings','trace_remote_supply','check_both_tees','verify_six_endpoints',
    'inspect_central_cross','review_mirrored_labels','review_plot_strokes']);
  assert.deepEqual([state.samples,state.calls,result.write_authorized,result.engineering_verified,
    result.signoff_verified],[3,1,false,false,false]);
});

test('case 34 cannot import local-only evidence or accept a partial plot',async()=>{
  const {obs}=switchHost();
  const old=backpackHost().obs;
  for (const change of [
    {switch_tee:undefined},{print_paths:undefined},{double_tee:old.double_tee},{print_paths:old.print_paths},
    {switch_tee:old.double_tee},{counts:old.counts},{pairs:old.pairs},{text:old.text},
    ...Object.keys(obs.switch_tee).map(k=>({switch_tee:{...obs.switch_tee,[k]:0}})),
    {switch_tee:{...obs.switch_tee,one_endpoint_omitted:[5,5,5,5,8,7]}},
    {switch_tee:{...obs.switch_tee,local_pads:6,remote_pads:0}},
    {switch_tee:{...obs.switch_tee,write_authorized:true}},
    ...Object.keys(obs.switch_tee.contacts).map(k=>({switch_tee:{...obs.switch_tee,
      contacts:{...obs.switch_tee.contacts,[k]:-1}}})),
    {switch_tee:{...obs.switch_tee,contacts:{...obs.switch_tee.contacts,write_authorized:true}}},
    {switch_tee:{...obs.switch_tee,contacts:{...obs.switch_tee.contacts,ground_pad_crossings:4,connector_name_crossings:2}}},
    ...Object.keys(obs.print_paths).map(k=>({print_paths:{...obs.print_paths,[k]:false}})),
    {text:Object.fromEntries(Object.keys(obs.text).map(k=>[k,{characters:0,shx_annotations:61}]))},
    {pairs:{before_undo:{...obs.pairs.before_undo,checked:3803},clean_fixed:{...obs.pairs.clean_fixed,checked:3803}}},
  ]) {
    const item=switchHost();
    Object.assign(item.obs,change);
    const result=await runRepairReview(root,item.options,runner());
    assert.equal(result.status,'unverified');
    assert.ok(!('review_tasks' in result || 'switch_tee' in result));
  }
  for(const id of [11,32,33,35,36]){
    const item=switchHost();
    item.obs.case=item.options.caseNumber=id;
    const result=await runRepairReview(root,item.options,runner());
    assert.equal(result.status,'unverified');
    if(id===36) assert.equal(item.state.calls,0);
  }
});

function layoutHost() {
  const {state,options,obs}=switchHost();
  const contacts={...obs.switch_tee.contacts,crossing_texts:0,crossing_segment_pairs:0,
    ground_pad_crossings:0,connector_name_crossings:0,ground_pad_gap_mpt:1260,connector_name_gap_mpt:1320};
  const supply_cross={
    status:'bounded_candidate_only',free_tips:4,secondary_forks:2,local_pads:5,remote_pads:1,remote_edges:2,
    missing_local:8,missing_including_remote:13,subsets:16,local_complete:2,all_complete:1,
    partitions:15,local_partition_solutions:2,network_partition_solutions:1,
    review_only:true,write_authorized:false,engineering_verified:false,old_refusal:true,
    exact_inverse:true,matched_before:18,matched_after:31,paired_lands:true,otherwise_hidden_failures:9,
    alternate_encodings:16,same_wire_count:1,exact_original:1,
  };
  options.caseNumber=35;
  const updated=Object.assign(obs,{case:35,supply_cross,switch_tee:{...obs.switch_tee,contacts}});
  return {state,options,obs:updated};
}

test('35 keeps four-arm ambiguity separate from the six endpoints on the printed drawing',async()=>{
  const {state,options,obs}=layoutHost();
  const result=await runRepairReview(root,options,runner());
  assert.equal(result.status,'scoped_match');
  assert.equal(result.next,'check_label_clearance');
  assert.deepEqual([result.restored_pairs,result.matched_pairs,result.checked_entities],[14,31,3804]);
  assert.deepEqual(result.supply_cross,obs.supply_cross);
  assert.deepEqual(result.switch_tee,obs.switch_tee);
  assert.deepEqual(result.review_tasks,['check_label_clearance','trace_remote_supply','check_both_tees',
    'verify_six_endpoints','inspect_central_cross','compare_supply_partitions','check_secondary_forks',
    'review_mirrored_labels','review_plot_strokes']);
  assert.deepEqual([state.samples,state.calls,result.write_authorized,result.engineering_verified,
    result.signoff_verified],[3,1,false,false,false]);
});

test('35 requires both measured gaps and the independent remote pad controls',async()=>{
  const {obs:{switch_tee,supply_cross}}=layoutHost();
  for(const change of [
    {supply_cross:undefined},{supply_cross:{...supply_cross,edits:[]}},
    {switch_tee:undefined},{switch_tee:switchHost().obs.switch_tee},{print_paths:undefined},
    ...Object.keys(supply_cross).map(key=>({supply_cross:{...supply_cross,[key]:-1}})),
    ...Object.keys(switch_tee.contacts).map(key=>({switch_tee:{...switch_tee,
      contacts:{...switch_tee.contacts,[key]:-1}}})),
    {switch_tee:{...switch_tee,contacts:{...switch_tee.contacts,ground_pad_gap_mpt:1320,connector_name_gap_mpt:1260}}},
    {supply_cross:{...supply_cross,write_authorized:true}},
    {supply_cross:{...supply_cross,matched_before:17,missing_including_remote:14}},
    {supply_cross:{...supply_cross,local_complete:1,local_partition_solutions:1}},
  ]) {
    const item=layoutHost();
    Object.assign(item.obs,change);
    const result=await runRepairReview(root,item.options,runner());
    assert.equal(result.status,'unverified');
    assert.ok(!('supply_cross' in result || 'review_tasks' in result || 'switch_tee' in result));
  }
  for(const change of [{supply_cross},{switch_tee},{switch_tee,supply_cross}]) {
    const item=switchHost();
    Object.assign(item.obs,change);
    assert.equal((await runRepairReview(root,item.options,runner())).status,'unverified');
  }
});
