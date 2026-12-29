import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { join } from 'node:path';
import test from 'node:test';
import { pathToFileURL } from 'node:url';
import type { createLiveRuntime } from '@cader/dsh-adapter';
import { runGroundReview, runSheetReview } from '@cader/profile';
import { assertReviewWorkspace, useReviewFixture } from './evidence-review-fixture.js';

const agent=join(process.cwd(),'benchmark/eagle_sheet_agent.mjs');
const integration=pathToFileURL(join(process.cwd(),'benchmark/eagle_review_runtime.mjs')).href;
const pins={index_sha256:'a'.repeat(64),fixed_dwg_sha256:'b'.repeat(64)};
const args=['p3109-20261230',pins.index_sha256,pins.fixed_dwg_sha256];
const limits={review_only:true,write_authorized:false,engineering_verified:false};
const denied={...limits,signoff_verified:false,status:'unverified',next:'check_evidence'};
let root:string;
// Use the fixture with prompts for the deterministic DSH turn.
useReviewFixture('repair',path=>{root=path;});

function sample() {
  const snapshot={...pins,evidence_sha256:'c'.repeat(64)};
  const cycle={...limits,changed_endpoints:4,complete_database:false,physical_continuity_verified:false,
    observed_pairs:[1936,1936,1948,1948,1936,1948],printed_appearance_verified:false,
    registered_exports:6,repeated_timer_fields:[2,2],rollback_matched:true,unchanged_objects:2537,unchanged_wires:321};
  const labels={characters:1975,derived:132,derived_keys:102,device_lines:1133,frame_lines:8,glyph_strokes:3015,
    horizontal:430,ink_segments:10673,repeated:30,shx_annotations:548,texts:548,vertical:118,visible_layers:6,
    engineering_verified:false,host_font_verified:false,printed_appearance_verified:false,write_authorized:false};
  const marks={...limits,arcs:16,device_circles:10,distinct_net_circles:84,filled_triangles:120,
    net_circles:85,point_paths:4,solid_faces:60};
  const wires={...limits,added_joins:1,before_strokes:194,changed_endpoints:4,control_endpoints:642,
    control_wires:321,fixed_strokes:193,frame_segments:8,frame_strokes:2,max_error_pt:0.12,printed_wires:325};
  function row(dpi:number,changed_pixels:number,...exclusive_pixels_per_arm:number[]) {
    return {dpi,full_page:dpi<=144,changed_pixels,exclusive_pixels_per_arm};
  }
  const raster=[row(72,1),row(144,128),row(1152,3,0,1,1,1),row(2304,10,1,2,3,4)];
  const ink={...limits,complete_database:false,physical_continuity_verified:false,labels,marks,wires,raster};
  const receipt={...limits,binding:{...snapshot},cycle,ink,distinct_runs:8,print_reads:4,signoff_verified:false};
  const trace:string[]=[];
  const state={authorized:true,provisional:'',disposed:false};
  const controller=new AbortController();
  const host={currentSheet:{...pins},signal:controller.signal,authorized:()=>state.authorized,
    snapshot:async()=>{trace.push('snapshot');return snapshot;},
    inspect:async()=>{trace.push('inspect');return receipt;}};
  return {host,state,controller,snapshot,receipt,wires,raster,trace};
}

type Sample=ReturnType<typeof sample>;
function fixture(item:Sample,mode='ok',toolName='cader_review_sheet_cycle'):typeof createLiveRuntime {
  const {host,state,trace}=item;
  return async config=>{
    assertReviewWorkspace(root,config);
    assert.deepEqual(config.executionTools?.map(tool=>tool.name),[toolName]);
    assert.equal(config.permissionMode,'read-only');
    assert.equal(config.mcp,undefined);
    const tool=config.executionTools![0]!;
    return {
      enableTaskBudget(){},
      async run(_profile:string,instruction:string,request:{onlyTools:string[],maxModelSteps:number}) {
        assert.deepEqual(request.onlyTools,[toolName]);
        assert.equal(request.maxModelSteps,1);
        assert.doesNotMatch(instruction,/PRIVATE|[a-f0-9]{64}/);
        if (mode==='rotated') host.currentSheet.index_sha256='d'.repeat(64);
        for (let i=0;i<(mode==='skip'?0:mode==='twice'?2:1);i++) {
          const call={tool:toolName,callId:'bound',arguments:{}};
          if (mode==='early') config.onEvent?.({...call,type:'tool.result',isError:false});
          if (mode!=='silent') config.onEvent?.({...call,type:'tool.dispatch',
            ...(mode==='event-inject' && {arguments:{path:'PRIVATE'}})});
          const exec={callId:mode==='wrong-exec'?'other':'bound',signal:new AbortController().signal,
            concludeTurn(){trace.push('conclude');}} as never;
          try {
            const input=mode==='inject'?{path:'PRIVATE'}:mode==='date'?new Date():{};
            state.provisional=String(await tool.execute(input,exec));
            if (mode!=='early') config.onEvent?.({...call,type:'tool.result',isError:false,
              ...(mode==='wrong-result' && {callId:'other'})});
          } catch {
            config.onEvent?.({...call,type:'tool.result',isError:true});
          }
        }
        return {status:'succeeded',modelSteps:mode==='extra'?2:1,tools:[toolName],text:'PRIVATE approved',
          ...(mode==='handoff' && {handoff:{kind:'budget'}})};
      },
      async dispose(){
        trace.push('dispose');
        state.disposed=true;
        if (mode==='cleanup') throw Error('PRIVATE');
        if (mode==='revoke') state.authorized=false;
        if (mode==='late') item.snapshot.evidence_sha256='d'.repeat(64);
      },
    } as unknown as Awaited<ReturnType<typeof createLiveRuntime>>;
  };
}

test('one deterministic DSH/Cordis turn reads three snapshots, then reports only unresolved work and counts',async()=>{
  const {localReview}=await import(integration);
  const key='CADER_LOCAL_REVIEW_FIXTURE',prior=process.env[key];
  try {
    const item=sample();
    const {offline,stats}=localReview('sheet',args);
    const result=await runSheetReview(root,item.host,offline);
    assert.deepEqual(stats(),{model:'deterministic',streams:1,dispatches:1});
    assert.deepEqual(item.trace,['snapshot','inspect','snapshot','snapshot']);
    assert.deepEqual(result,{...limits,status:'needs_evidence',signoff_verified:false,
      next:'review_two_shared_ground_branches',
      review_tasks:['review_two_shared_ground_branches','verify_physical_continuity','verify_wire_cores'],
      sheet_cycle:{trial:3,distinct_runs:8,registered_exports:6,print_reads:4,changed_endpoints:4,
        unchanged_objects:2537,observed_pairs:[1936,1936,1948,1948,1936,1948],rollback_matched:true,
        printed_wires:325,control_wires:321,texts:548,ink_segments:10673,changed_pixels:[1,128,3,10],isolated_arms:[3,4]},
      complete_database:false,physical_continuity_verified:false,printed_appearance_verified:false,
      wire_cores_verified:false,full_app_verified:false});
  } finally {
    if (prior===undefined) delete process.env[key];
    else process.env[key]=prior;
  }
});

test('no next step before shutdown, including a late mismatch or an invalid tool turn',async()=>{
  for (const mode of ['ok','inject','date','rotated','skip','twice','silent','extra','handoff','cleanup',
    'revoke','late','early','event-inject','wrong-exec','wrong-result']) {
    const item=sample();
    const result=await runSheetReview(root,item.host,fixture(item,mode));
    assert.ok(item.state.disposed,mode);
    assert.doesNotMatch(item.state.provisional,/next|review_tasks|sha256|[a-f0-9]{64}|PRIVATE|binding/);
    if (mode==='ok') {
      assert.equal(result.status,'needs_evidence');
      assert.deepEqual(item.trace,['snapshot','inspect','snapshot','conclude','dispose','snapshot']);
      assert.deepEqual(JSON.parse(item.state.provisional).sheet_cycle,result.sheet_cycle);
    } else assert.deepEqual(result,denied,mode);
    const calls=item.trace.filter(v=>v==='inspect').length;
    assert.ok(calls<=1);
    if (['inject','date','rotated','skip','silent','early','event-inject','wrong-exec'].includes(mode)) assert.equal(calls,0);
  }
});

test('immutable pins, input shape and a separate evidence digest are checked at every boundary',async()=>{
  for (const fault of ['abort','revoke','same','index','fixed','uppercase','scope','missing','alias',
    'initial','second','last','during','binding','private','reject']) {
    const item=sample();
    const {host,state,snapshot,receipt,trace}=item;
    if (fault==='abort') item.controller.abort();
    if (fault==='revoke') state.authorized=false;
    if (fault==='same') host.currentSheet.fixed_dwg_sha256=pins.index_sha256;
    if (fault==='index') host.currentSheet.index_sha256='e'.repeat(64);
    if (fault==='fixed') host.currentSheet.fixed_dwg_sha256='e'.repeat(64);
    if (fault==='uppercase') host.currentSheet.index_sha256=pins.index_sha256.toUpperCase();
    if (fault==='scope') Object.assign(host.currentSheet,{write:true});
    if (fault==='missing') Reflect.deleteProperty(snapshot,'evidence_sha256');
    if (fault==='alias') snapshot.evidence_sha256=pins.index_sha256;
    if (fault==='binding') receipt.binding.fixed_dwg_sha256='f'.repeat(64);
    if (fault==='private') Object.assign(receipt.ink.labels,{label:'PRIVATE'});
    if (fault==='during') host.inspect=async()=>{host.currentSheet.fixed_dwg_sha256='e'.repeat(64);return receipt;};
    if (fault==='reject') host.inspect=async()=>{throw Error('PRIVATE');};
    const at=['','initial','second','last'].indexOf(fault);
    if (at>0) {
      let n=0;
      host.snapshot=async()=>{
        if (++n===at) snapshot.evidence_sha256=at===1?'invalid':'f'.repeat(64);
        return snapshot;
      };
    }
    assert.deepEqual(await runSheetReview(root,host,fixture(item)),denied,fault);
    if (['abort','revoke','same','uppercase','scope'].includes(fault)) assert.deepEqual(trace,[],fault);
    if (fault!=='last') assert.equal(state.provisional,'',fault);
  }
});

function paths(obj:object):string[][] {
  return Object.entries(obj).flatMap(([key,v])=>
    v && typeof v==='object'?paths(v).map(path=>[key,...path]):[[key]]);
}

test('all fixed fields, stage order and denials must match the independently bound summaries',async()=>{
  for (const path of paths(sample().receipt)) {
    if (path.includes('raster') || path.includes('max_error_pt')) continue;
    const item=sample();
    const row=path.slice(0,-1).reduce<object>((obj,key)=>Reflect.get(obj,key),item.receipt);
    const key=path.at(-1)!;
    const value=Reflect.get(row,key);
    Reflect.set(row,key,typeof value==='boolean'?!value:typeof value==='number'?value+1:'f'.repeat(64));
    assert.deepEqual(await runSheetReview(root,item.host,fixture(item)),denied,path.join('.'));
    assert.equal(item.state.provisional,'');
  }
});

test('pixels stay in their viewport, exclusive arm counts and independent vector constraints',async()=>{
  for (const mutate of [
    s=>{s.wires.max_error_pt=0.12000000000000001;},s=>{s.wires.max_error_pt=-1;},
    s=>{s.wires.max_error_pt=NaN;},s=>{s.raster.pop();},s=>{s.raster.reverse();},
    s=>{s.raster[0]!.changed_pixels=0;},s=>{s.raster[1]!.changed_pixels=129;},
    s=>{s.raster[2]!.changed_pixels=8193;},s=>{s.raster[3]!.changed_pixels=32769;},
    s=>{s.raster[1]!.exclusive_pixels_per_arm.push(1);},s=>{s.raster[2]!.full_page=true;},
    s=>{s.raster[2]!.exclusive_pixels_per_arm=[0,0,1,1];},
    s=>{s.raster[2]!.exclusive_pixels_per_arm=[1,1,1,1];},
    s=>{s.raster[3]!.exclusive_pixels_per_arm=[0,2,3,4];},
    s=>{s.raster[3]!.exclusive_pixels_per_arm=[1,1,1,0.5];},
    s=>{s.raster[2]!.exclusive_pixels_per_arm=[1,1,1,-1];},
    s=>{s.raster[3]!.changed_pixels=9;},s=>{s.raster[3]!.dpi=1152;},
  ] as Array<(s:Sample)=>void>) {
    const item=sample();
    mutate(item);
    assert.deepEqual(await runSheetReview(root,item.host,fixture(item)),denied);
    assert.equal(item.state.provisional,'');
  }
});

test('sheet transport rejects duplicate keys, ambiguous numbers and trailing messages',async()=>{
  const {parseSheetResponse,localReview}=await import(integration);
  for (const token of ['0.0','0.0001','1e-05','1.5e-11','0.08058320123253666','0.12']) {
    assert.deepEqual(parseSheetResponse('{"a":{"max_error_pt":'+token+'}}\r\n'),{a:{max_error_pt:Number(token)}});
  }
  for (const line of ['{"a":1,"a":1}\n','{"a":{"b":2,"b":1}}\n','{"a":1,"\\u0061":2}\n',
    '{"a":1.0}\n','{"max_error_pt":0.1200000000000000001}\n','{"b":1,"a":2}\n','{}\n{}\n','{}','NaN\n']) {
    assert.throws(()=>parseSheetResponse(line));
  }
  assert.throws(()=>localReview('unknown',args));
  assert.throws(()=>localReview('sheet',[...args,'--write']));
});

test('command accepts only the fixed campaign and two distinct external digests',()=>{
  function invoke(argv:string[]) {
    const run=spawnSync(process.execPath,[agent,...argv],{cwd:root,encoding:'utf8',timeout:30000});
    assert.ifError(run.error);
    assert.doesNotMatch(run.stdout+run.stderr,/[a-f0-9]{64}|PRIVATE|\.venv/);
    return run;
  }
  const help=invoke(['--help']);
  assert.equal(help.status,0);
  assert.match(help.stdout,/p3109-20261230 <index-sha256> <fixed-dwg-sha256>/);
  for (const argv of [args.slice(0,2),[...args,'--write'],['..',...args.slice(1)],
    [args[0]!,args[1]!,args[1]!],[args[0]!,args[1]!.toUpperCase(),args[2]!]]) {
    assert.equal(invoke(argv).status,2);
  }
  assert.match(help.stdout,/--ground/);
  for (const extra of [['--ground','--ground'],['--ground','--write']]) {
    assert.equal(invoke([...args,...extra]).status,2);
  }
  const scoped=invoke([...args,'--ground']);
  assert.equal(scoped.status,1);
  assert.deepEqual(JSON.parse(scoped.stdout),{...denied,model:'deterministic',streams:0,dispatches:0});
  const empty=invoke(args);
  assert.equal(empty.status,1);
  assert.deepEqual(JSON.parse(empty.stdout),{...denied,model:'deterministic',streams:0,dispatches:0});
});

const groundTool='cader_review_ground_branches';
const tasks=['verify_ground_pour','resolve_duplicate_ground_marker','review_unrouted_ground_connection',
  'verify_ground_native_cycles','verify_physical_continuity','verify_wire_cores'];

function groundSample() {
  const item=sample();
  const flags={...limits,physical_continuity_verified:false};
  const common={...flags,candidate_only:true};
  const damaged={
    ...common,arms:4,board_verified:false,changed_endpoints:4,changed_markers:0,exposed_tips:63,
    geometric_candidates:1,inverse_byte_match:true,leaf_partition_solutions:1,local_complete:2,
    local_partition_solutions:2,opposing_horizontal:8,opposing_vertical:1,original_bytes_verified:false,
    partitions:15,repair_authorized:false,schematic_pairs_after:1948,subsets:16,unchanged_wires:321,
    untouched_endpoints:646,with_leaves_complete:1,
  };
  const board={...common,board_complete:false,board_unrouted:1,foreign_box_only:1,pour_verified:false};
  const replay={complete_subsets:1,distinct_local_pair_sets:5,distinct_network_pair_sets:12,
    indistinguishable_from_empty:5,minimum_logical_witnesses:6,subsets_reparsed:16};
  const cases=[{
    damaged_only:{...damaged,center_records:1,direct_supply_contacts:4,local_pads:4,marker_identity_unique:true,
      missing_leaves_if_supply_omitted:72,missing_local:5,missing_network:189,missing_with_leaves:77,
      remote_pads:46,secondary_junctions:1,single_wire_leaves:18},
    paired_board:{...board,center_records:1,direct_lands:4,explicit_centers:0,explicit_pairs:0,leaf_lands:18,
      local_lands:4,mask_exceptions:1,matched_lands:50,missing_direct:16,missing_leaf:72,missing_local:5,
      missing_other:96,missing_pairs:189,owner_only_permutations:48,owner_only_role_assignments:12,
      pair_edges:0,pairs_using_vias:0,pairs_via_other_lands:0,repeated_owners:4,secondary_pairs:1,
      signal_polygons:2,signal_unrouted:0,signal_vias:32,surface_lands:40,terminal_free_spurs:0,through_lands:10},
    subset_review:{...replay,distinct_gap_counts:9,missing_leaves_without_supply:72,missing_without_supply:184},
    reference_byte_match:true,
  },{
    damaged_only:{...damaged,center_records:2,direct_supply_contacts:0,local_pads:3,marker_identity_unique:false,
      missing_leaves_if_supply_omitted:3,missing_local:3,missing_network:42,missing_with_leaves:6,
      remote_pads:13,secondary_junctions:0,single_wire_leaves:1},
    paired_board:{...board,center_records:2,direct_lands:0,explicit_centers:16,explicit_pairs:42,leaf_lands:1,
      local_lands:3,mask_exceptions:0,matched_lands:16,missing_direct:0,missing_leaf:3,missing_local:3,
      missing_other:36,missing_pairs:42,owner_only_permutations:4,owner_only_role_assignments:1,
      pair_edges:52,pairs_using_vias:21,pairs_via_other_lands:36,repeated_owners:2,secondary_pairs:0,
      signal_polygons:0,signal_unrouted:1,signal_vias:3,surface_lands:13,terminal_free_spurs:1,through_lands:3},
    subset_review:{...replay,distinct_gap_counts:6,missing_leaves_without_supply:3,missing_without_supply:39},
    reference_byte_match:true,
  }];
  const ground={
    grade:{...flags,cases,native_cycle_verified:false,status:'post_reveal_only'},
    native_controls:{readbacks:6,positive:3,negative:3,matched_endpoints:4,wires:325,synthetic_cases:2,
      synthetic_center_records:[1,2],ground_native_cycle_verified:false,review_only:true,write_authorized:false},
  };
  const scope={scope:'shared_ground'};
  Object.assign(item.snapshot,scope);
  Object.assign(item.receipt.binding,scope);
  Object.assign(item.receipt,{ground});
  return {...item,ground};
}

test('the ground tool keeps two in-memory trials separate from the registered native control',async()=>{
  const {localReview}=await import(integration);
  const key='CADER_LOCAL_REVIEW_FIXTURE',prior=process.env[key];
  try {
    const item=groundSample();
    const {offline,stats}=localReview('ground',args);
    const result=await runGroundReview(root,item.host,offline);
    assert.deepEqual(stats(),{model:'deterministic',streams:1,dispatches:1});
    assert.deepEqual(item.trace,['snapshot','inspect','snapshot','snapshot']);
    assert.equal(result.status,'needs_evidence');
    assert.equal(result.next,tasks[0]);
    assert.deepEqual(result.review_tasks,tasks);
    assert.equal(result.ground_repair_authorized,false);
    assert.equal(result.sheet_cycle.trial,3);
    assert.equal(result.write_authorized,false);
    assert.equal(result.physical_continuity_verified,false);
    assert.equal(result.wire_cores_verified,false);
    assert.deepEqual(result.ground_cases.map(row=>[row.trial,row.schematic_pairs,row.missing_by_role,
      row.native_cycle_verified,row.marker_identity_unique,row.explicit_board_paths,row.unrouted]),[
      [1,[1759,1948],{local:5,leaf:72,direct:16,other:96},false,true,0,0],
      [2,[1906,1948],{local:3,leaf:3,direct:0,other:36},false,false,42,1],
    ]);
    assert.doesNotMatch(JSON.stringify(result),/sha256|PRIVATE|binding|[a-f0-9]{64}/);
  } finally {
    if (prior===undefined) delete process.env[key];
    else process.env[key]=prior;
  }
});

test('a ground plan requires the correct call and a final matching scoped snapshot after disposal',async()=>{
  for (const mode of ['ok','inject','date','rotated','skip','twice','silent','extra','handoff','cleanup',
    'revoke','late','early','event-inject','wrong-exec','wrong-result']) {
    const item=groundSample();
    const result=await runGroundReview(root,item.host,fixture(item,mode,groundTool));
    assert.ok(item.state.disposed,mode);
    assert.doesNotMatch(item.state.provisional,/next|review_tasks|verify_ground_pour|sha256|PRIVATE|binding/);
    if (mode==='ok') {
      assert.equal(result.status,'needs_evidence');
      assert.deepEqual(result.review_tasks,tasks);
      assert.deepEqual(item.trace,['snapshot','inspect','snapshot','conclude','dispose','snapshot']);
      assert.deepEqual(JSON.parse(item.state.provisional).ground_cases,result.ground_cases);
    } else assert.deepEqual(result,denied,mode);
  }
});

test('a valid cycle or its binding cannot stand in for the full scoped review',async()=>{
  for (const mode of ['plain','swapped','wrong-scope','missing','reversed','late-scope','private','paper','extra']) {
    const item=groundSample();
    if (mode==='plain') {
      assert.deepEqual(await runSheetReview(root,item.host,fixture(item)),denied);
      assert.equal(item.state.disposed,false);
      continue;
    }
    if (mode==='swapped') Reflect.deleteProperty(item.snapshot,'scope');
    if (mode==='wrong-scope') Reflect.deleteProperty(item.receipt.binding,'scope');
    if (mode==='missing') Reflect.deleteProperty(item.receipt,'ground');
    if (mode==='reversed') item.ground.grade.cases.reverse();
    if (mode==='late-scope') {
      const prior=item.host.snapshot;
      item.host.snapshot=async()=>{
        if (item.state.disposed) Reflect.deleteProperty(item.snapshot,'scope');
        return prior();
      };
    }
    if (mode==='private') Object.assign(item.ground.grade.cases[0]!,{path:'PRIVATE'});
    if (mode==='paper') item.receipt.ink.labels.texts++;
    if (mode==='extra') Object.assign(item.ground.native_controls,{repair_authorized:true});
    assert.deepEqual(await runGroundReview(root,item.host,fixture(item,'ok',groundTool)),denied,mode);
  }
});

test('all ground fields, including equal totals across alternative pad roles, are independently checked',async()=>{
  for (const path of paths(groundSample().ground)) {
    const item=groundSample();
    const row=path.slice(0,-1).reduce<object>((obj,key)=>Reflect.get(obj,key),item.ground);
    const key=path.at(-1)!;
    const value=Reflect.get(row,key);
    Reflect.set(row,key,typeof value==='boolean'?!value:typeof value==='number'?value+1:'PRIVATE');
    assert.deepEqual(await runGroundReview(root,item.host,fixture(item,'ok',groundTool)),denied,path.join('.'));
    assert.equal(item.state.provisional,'');
  }
  const item=groundSample();
  const b=item.ground.grade.cases[0]!.paired_board;
  b.missing_leaf--;
  b.missing_direct++;
  assert.deepEqual(await runGroundReview(root,item.host,fixture(item,'ok',groundTool)),denied);
});
