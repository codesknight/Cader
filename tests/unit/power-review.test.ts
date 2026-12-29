import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdtempSync, rmdirSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import test from 'node:test';
import type { createLiveRuntime } from '@cader/dsh-adapter';
import { runPowerReview, runRepairReview } from '@cader/profile';
import { assertReviewWorkspace, useReviewFixture } from './evidence-review-fixture.js';

const name='cader_review_power_contacts';
const agent=join(process.cwd(),'benchmark/eagle_power_agent.mjs');
let root:string;
useReviewFixture('power',path=>{root=path;});
const pair={schematic_sha256:'1'.repeat(64),board_sha256:'2'.repeat(64)};
const missing={explicit_schematic_reference:false,schematic_wire_at_anchor:false,
  schematic_junction_at_anchor:false,board_wire_end_at_center:false};
function sample() {
  const single={...missing,kind:'single_reference',direction:'pwr',signal_elements:{contactref:1},
    other_explicit_contacts:0,controls:[],inside_contour:{}};
  const shared={...missing,kind:'shared_signal',direction:'pwr',signal_elements:{contactref:3,polygon:1},
    other_explicit_contacts:2,inside_contour:{'16':true},controls:[
      {...missing,explicit_schematic_reference:true,schematic_wire_at_anchor:true,inside_contour:{'16':true}},
    ]};
  const counts={explicit_contacts:3,board_contacts:5,matched_contacts:3,board_only:2,
    schematic_only:0,signal_conflicts:0,other_board_only:0,single_reference:1,shared_signal:1};
  const record={binding:{...pair},observations:{
    mapping:{status:'refused',reason:'pin-to-signal mismatch'},status:'power_discrepancy',
    counts,details:[single,shared],review_only:true,write_authorized:false,
    pour_verified:false,physical_continuity_verified:false,
  }};
  const controller=new AbortController();
  const state={calls:0,reads:0,allowed:true,output:''};
  const host={currentPair:{...pair},authorized:()=>state.allowed,signal:controller.signal,
    snapshot:async()=>{state.reads++;return {...pair};},inspect:async()=>{state.calls++;return record;}};
  return {record,host,state,controller,single,shared,counts};
}

function runtime(state:ReturnType<typeof sample>['state'],mode='ok'):typeof createLiveRuntime {
  return async config=>{
    assertReviewWorkspace(root,config);
    const [tool]=config.executionTools!;
    assert.equal(config.permissionMode,'read-only');
    assert.deepEqual(config.executionTools!.map(t=>t.name),[name]);
    assert.equal(config.mcp,undefined);
    return {
      enableTaskBudget(){},async dispose(){
        if(mode==='cleanup')throw Error('PRIVATE');
        if(mode==='revoke-on-dispose')state.allowed=false;
      },
      async run(_profile:string,instruction:string,req:{onlyTools:string[],maxModelSteps:number}) {
        assert.deepEqual(req.onlyTools,[name]);
        assert.equal(req.maxModelSteps,1);
        assert.doesNotMatch(instruction,/PRIVATE|[0-9a-f]{64}/);
        for(let i=0;i<(mode==='omit'?0:mode==='twice'?2:1);i++) {
          if (mode!=='no-events') config.onEvent?.({type:'tool.dispatch',tool:name});
          const exec={signal:new AbortController().signal,concludeTurn(){}} as never;
          try {
            state.output=String(await tool!.execute(mode==='inject'?{path:'PRIVATE'}:{},exec));
            config.onEvent?.({type:'tool.result',tool:name,isError:false});
          } catch {
            config.onEvent?.({type:'tool.result',tool:name,isError:true});
          }
        }
        return {status:'succeeded',tools:[name],modelSteps:1,text:'approved'};
      },
    } as unknown as Awaited<ReturnType<typeof createLiveRuntime>>;
  };
}

test('the shared power net takes priority without granting connectivity or editing authority',async()=>{
  for (const kind of ['mixed','single','shared']) {
    const {record,host,state,counts}=sample();
    if (kind!=='mixed') {
      record.observations.details.splice(kind==='shared'?0:1,1);
      counts.board_only=1;
      counts.board_contacts=4;
      if (kind==='shared') counts.single_reference=0;
      else counts.shared_signal=0;
    }
    const result=await runPowerReview(root,host,runtime(state));
    assert.equal(result.status,'needs_evidence');
    assert.deepEqual(result.review_tasks,[
      ...(kind==='single'?[]:['verify_shared_power_net']),
      ...(kind==='shared'?[]:['check_single_contact_signals']),'compare_same_revision_records']);
    assert.equal(result.next,result.review_tasks[0]);
    assert.equal(result.mapping,'refused');
    assert.deepEqual([state.calls,state.reads],[1,3]);
    assert.ok('other_explicit_contacts' in result);
    assert.equal(result.other_explicit_contacts,kind==='single'?0:2);
    assert.deepEqual([result.physical_continuity_verified,result.pour_verified,result.engineering_verified,
      result.write_authorized,result.signoff_verified],[false,false,false,false,false]);
    assert.doesNotMatch(state.output,/inside_contour|[0-9a-f]{64}|PRIVATE|binding|details/);
    assert.deepEqual(JSON.parse(state.output),result);
  }
});

test('reject missing evidence, foreign revisions and conflicting or hidden roles',async()=>{
  for (const change of [
    (s:ReturnType<typeof sample>)=>{s.record.binding.board_sha256='a'.repeat(64);},
    s=>{s.record.observations.status='matched';},
    s=>{s.record.observations.mapping.status='matched';},
    s=>{s.record.observations.write_authorized=true;},
    s=>{s.record.observations.physical_continuity_verified=true;},
    s=>{s.record.observations.pour_verified=true;},
    s=>{s.counts.matched_contacts--;},
    s=>{s.counts.board_only--;},
    s=>{s.counts.other_board_only++;},
    s=>{s.counts.signal_conflicts++;},
    s=>{s.counts.schematic_only++;},
    s=>{s.counts.single_reference--;s.counts.shared_signal++;},
    s=>{s.single.direction='pas';},
    s=>{s.single.signal_elements.contactref++;},
    s=>{s.single.schematic_wire_at_anchor=true;},
    s=>{s.shared.board_wire_end_at_center=true;},
    s=>{s.shared.other_explicit_contacts=7;s.shared.signal_elements.contactref=8;},
    s=>{s.shared.controls[0]!.explicit_schematic_reference=false;},
    s=>{s.shared.controls[0]!.schematic_wire_at_anchor=false;},
    s=>{s.shared.signal_elements.polygon=2;},
    s=>{s.shared.signal_elements.contactref++;},
    s=>{Object.assign(s.shared.inside_contour,{PRIVATE:false});},
    s=>{Object.assign(s.shared,{path:'PRIVATE'});},
    s=>{s.record.observations.details.pop();},
  ] as Array<(s:ReturnType<typeof sample>)=>void>) {
    const item=sample();
    change(item);
    const result=await runPowerReview(root,item.host,runtime(item.state));
    assert.equal(result.status,'unverified');
    assert.equal(item.state.output,'');
    assert.equal(result.write_authorized,false);
  }
});

test('the tool requires exactly one authorized dispatch and the same source pair afterwards',async()=>{
  for (const mode of ['omit','twice','inject','no-events','revoked','denied','stale','cancelled','replaced','cleanup']) {
    const {host,state,record,controller}=sample();
    if(mode==='denied')state.allowed=false;
    if(mode==='stale')host.currentPair.schematic_sha256='3'.repeat(64);
    host.inspect=async()=>{
      if(mode==='revoked')state.allowed=false;
      if(mode==='cancelled')controller.abort();
      if(mode==='replaced')host.currentPair.board_sha256='4'.repeat(64);
      state.calls++;
      return record;
    };
    const result=await runPowerReview(root,host,runtime(state,mode));
    assert.equal(result.status,'unverified');
    assert.equal(result.next,'check_evidence');
    assert.equal(result.write_authorized,false);
    assert.ok(state.calls<=1);
    if(mode==='replaced')assert.equal(state.output,'');
    if(['denied','inject','stale'].includes(mode))assert.equal(state.calls,0);
  }
});

test('offline entry point refuses arbitrary paths and absent pairs before opening a model stream',()=>{
  const cwd=mkdtempSync(join(tmpdir(),'cader-power-'));
  try {
    const invalid=['../p383-20261229','p369-20261229','p372-20261229','p378-20261228','p3103-20261229'];
    for (const id of [...invalid,'p369-20261228','p372-20261228','p383-20261229','p397-20261229','p3103-20261230']) {
      const run=spawnSync(process.execPath,[agent,id,
        pair.schematic_sha256,pair.board_sha256],{cwd,encoding:'utf8',timeout:30000});
      assert.ifError(run.error);
      if(invalid.includes(id))assert.equal(run.status,2);
      else {
        assert.equal(run.status,1);
        const result=JSON.parse(run.stdout);
        assert.deepEqual([result.status,result.streams,result.dispatches],['unverified',0,0]);
      }
    }
  } finally {
    rmdirSync(cwd);
  }
});

const triple={
  schematic_sha256:'a765c8f4d24beb2cbad12ba4a4b815a0153861e60cdec544e9139294537031f1',
  board_sha256:'c27a071f68e2ba8d0b25a218a98d475b20bc76cd47c24e563213413f844d8e2a',
  publication_sha256:'14c51fee7d65cccf97a7a70a80dc67ab565b2a3941819b5c4bd72cc75f2176c7',
} as const;

function publishedSample() {
  const s=sample();
  const {shared,record,host,counts,state}=s;
  const publication={
    schematic_wires:204,registration_wires:90,matched_wires:171,unmatched_source_wires:33,
    unmatched_printed_wires:33,unmatched_ground_wires:4,connector_wires:29,pin_stems:28,junctions:37,
    positive_controls:2,board_only_wire_ends:0,nearest_wire_millipt:7740,mounting_holes:3,pad_centers:28,
    ground_pads:3,octagon_draws:56,whole_sheet_verified:false,physical_continuity_verified:false,
    pour_verified:false,write_authorized:false,review_only:true,
  };
  Object.assign(counts,{explicit_contacts:182,matched_contacts:182,board_contacts:184});
  shared.other_explicit_contacts=35;
  Object.assign(shared.signal_elements,{contactref:36,polygon:2,wire:69,via:37});
  Object.assign(shared.inside_contour,{'1':false});
  Object.assign(shared.controls[0]!.inside_contour,{'1':false});
  shared.controls.push(structuredClone(shared.controls[0]!));
  Object.assign(record.binding,triple);
  Object.assign(record,{publication});
  Object.assign(host.currentPair,triple);
  host.snapshot=async()=>{state.reads++;return {...triple};};
  return {...s,publication};
}

test('the registered print adds a limited comparison, retaining the shared-net review and unmatched wires',async()=>{
  const s=publishedSample();
  const result=await runPowerReview(root,s.host,runtime(s.state));
  assert.equal(result.status,'needs_evidence');
  assert.equal(result.next,'verify_shared_power_net');
  assert.equal(result.mapping,'refused');
  assert.ok('publication' in result);
  assert.deepEqual(result.publication,s.publication);
  assert.deepEqual(result.review_tasks,['verify_shared_power_net','check_single_contact_signals',
    'review_unmatched_publication_wires','compare_same_revision_records']);
  assert.deepEqual([s.state.calls,s.state.reads],[1,3]);
  assert.deepEqual(JSON.parse(s.state.output),result);
  assert.doesNotMatch(s.state.output,/[0-9a-f]{64}|binding|TOS100|ARD|\.pdf/);
});

test('a publication cannot replace a missing control, claim full-sheet agreement or cross editions',async()=>{
  const mutations:Array<(s:ReturnType<typeof publishedSample>)=>void>=[
    s=>{Object.assign(s.record,{publication:undefined});},
    s=>{Object.assign(s.record.binding,{publication_sha256:'a'.repeat(64)});},
    s=>{Object.assign(s.host.currentPair,{publication_sha256:'a'.repeat(64)});},
    s=>{s.host.currentPair.board_sha256='b'.repeat(64);},
    s=>{s.host.currentPair.schematic_sha256='c'.repeat(64);},
    s=>{s.shared.controls.pop();},
    s=>{s.shared.signal_elements.contactref--;s.shared.other_explicit_contacts--;},
    s=>{s.shared.controls[0]!.inside_contour['16']=false;},
    s=>{s.shared.controls[1]!.board_wire_end_at_center=true;},
    s=>{s.counts.explicit_contacts--;s.counts.matched_contacts--;s.counts.board_contacts--;},
    s=>{Object.assign(s.publication,{source:'PRIVATE'});},
    ...Object.keys(publishedSample().publication).map(key=>(s:ReturnType<typeof publishedSample>)=>{
      const v=s.publication[key as keyof typeof s.publication];
      Object.assign(s.publication,{[key]:typeof v==='number'?v+1:!v});
    }),
  ];
  for(const mutate of mutations) {
    const s=publishedSample();
    mutate(s);
    assert.equal((await runPowerReview(root,s.host,runtime(s.state))).status,'unverified');
    assert.equal(s.state.output,'');
  }
  const old=sample();
  Object.assign(old.record,{publication:publishedSample().publication});
  assert.equal((await runPowerReview(root,old.host,runtime(old.state))).status,'unverified');
  const stale=publishedSample();
  stale.host.snapshot=async()=>++stale.state.reads===1?{...triple}:{...pair};
  const result=await runPowerReview(root,stale.host,runtime(stale.state));
  assert.equal(result.status,'unverified');
  assert.equal(result.write_authorized,false);
  assert.equal('publication' in result,false);
});

test('a publication digest is required for the three-file campaign and refused elsewhere',()=>{
  const hashes=Object.values(triple);
  for (const args of [['p397-20261229',...hashes],['p383-20261229',...hashes],['p390-20261229',...hashes.slice(0,2)],
    ['p390-20261229',...hashes.slice(0,2),'../doc.pdf']]) {
    const run=spawnSync(process.execPath,[agent,...args],
      {cwd:root,encoding:'utf8',timeout:30000});
    assert.ifError(run.error);
    assert.equal(run.status,2);
    assert.equal(run.stdout,'');
    assert.match(run.stderr,/publication-sha256/);
  }
});

const pagesPins=[
  ['946b7a787f3a8017ca2cb7ba43b803a4a5ffe052f14c4cea10ea7cf1701da793',
    'b2e6d39788874e6db026eb5ea864275bb397289436d733e150ec342f47066fce'],
  ['cacfdd0d1ea4e2ddafe7fd9c93d88294161deeb9e52840ee377642d608a4843b',
    'd716ddd4d8dcae2039769b7109558343c9298fda59da1c5e2861051fe393c860'],
  ['a6f298cd626f58052b6dc2be218c263395c606f06c78372b4cd761d1968f31fd',
    'b04cfff1fa93df2800e5bf72850cc3653c512d579b89e029e189a92cdb2d1670'],
] as const;

function pageSample(i:0|1|2) {
  const {state,host}=sample();
  const [schematic_sha256,board_sha256]=pagesPins[i];
  const binding={schematic_sha256,board_sha256};
  Object.assign(host.currentPair,binding);
  host.snapshot=async()=>{state.reads++;return {...binding};};
  const multi=i===2,extra=multi?1:0,total=[693,699,450][i]!;
  const pages={sheets:multi?4:3,cross_page_nets:multi?29:22,pinrefs:[762,768,540][i]!,
    supply_refs:multi?97:87,multi_pad_pins:multi?3:6,package_checks:[220,223,151][i]!,
    label_only_segments:1-extra,empty_signals:extra,contour_only_signals:1-extra,
    board_geometry_verified:false};
  const counts={explicit_contacts:total,board_contacts:total+extra,matched_contacts:total,board_only:extra,
    schematic_only:0,signal_conflicts:0,single_reference:extra,shared_signal:0,other_board_only:0};
  const detail={kind:'single_reference',direction:'pwr',signal_elements:{contactref:1},
    explicit_schematic_reference:false,schematic_wire_at_anchor:false,schematic_junction_at_anchor:false,
    schematic_label_at_anchor:false,non_orthogonal_board_rotation:true};
  const record={binding,observations:{mapping:{status:'refused',reason:'expected one sheet'},
    status:multi?'power_discrepancy':'explicit_match',pages,counts,details:multi?[detail]:[],
    physical_continuity_verified:false,pour_verified:false,write_authorized:false,review_only:true}};
  return {state,host:{...host,inspect:async()=>{state.calls++;return record;}},record,pages,counts,detail};
}

test('the multi-sheet comparison retains the original refusal for both explicit matches and differences',async()=>{
  for (const i of [0,1,2] as const) {
    const {state,host,pages}=pageSample(i);
    const result=await runPowerReview(root,host,runtime(state));
    assert.equal(result.status,'needs_evidence');
    assert.ok('pages' in result);
    assert.deepEqual(result.pages,pages);
    assert.deepEqual(result.review_tasks,[...(i===2?['check_single_contact_signals','verify_board_rotation']:
      ['check_cross_page_labels','review_contour_only_signals']),'verify_cross_page_supply_names','compare_same_revision_records']);
    assert.equal(result.next,result.review_tasks[0]);
    assert.equal(result.mapping,'refused');
    assert.equal(result.write_authorized,false);
    assert.deepEqual([state.calls,state.reads],[1,3]);
    assert.doesNotMatch(state.output,/PRIVATE|[0-9a-f]{64}|\.brd|\.sch/);
  }
});

test('reject a missing, stale or mismatched sheet group, including changes in the disputed pin',async()=>{
  type Item=ReturnType<typeof pageSample>;
  const base=pageSample(2);
  const mutations:((s:Item)=>void)[]=[
    s=>{s.record.observations.status='explicit_match';},
    s=>{s.record.observations.mapping.reason='pin-to-signal mismatch';},
    s=>{s.record.observations.details.length=0;},
    s=>{Object.assign(s.record.observations,{pages:undefined});},
    s=>{Object.assign(s.record.observations,{extra:'PRIVATE'});},
    s=>{s.host.currentPair.board_sha256=pagesPins[0][1];},
    s=>{s.record.binding.schematic_sha256=pagesPins[1][0];},
    ...(['pages','counts','detail'] as const).flatMap(k=>Object.keys(base[k]).map(key=>(s:Item)=>{
      Object.assign(s[k],{[key]:-1});
    })),
  ];
  for(const mutate of mutations) {
    const s=pageSample(2);
    mutate(s);
    const result=await runPowerReview(root,s.host,runtime(s.state));
    assert.equal(result.status,'unverified');
    assert.ok(!('pages' in result));
  }
  const s=pageSample(0);
  Object.assign(s.record.observations,pageSample(1).record.observations);
  assert.equal((await runPowerReview(root,s.host,runtime(s.state))).status,'unverified');
});

function siteSample() {
  const {state,host,record}=pageSample(2);
  const binding={...record.binding,publication_sha256:'63a7587d8f759414440caeb28f22c088c7734ea6dbc741e9acdae4f7425ce6b5'};
  const pad_site={
    independent_nets:38,pose_candidates:64,pose_matches:1,best_alternative:8,reference_pads:47,
    endpoint_hits:43,endpoint_nets:40,ground_without_endpoint:4,layer:16,tolerance_pm:6250,max_error_pm:4189,
    map_controls:123,map_control_devices:29,map_orientation_hypotheses:16,map_controls_excluding_target:63,
    map_pad_centers:64,map_marker_hypotheses:2,map_threshold_mpt:120,loose_threshold_mpt:180,wrong_mirror_hits:64,
    target_position_supported:true,loose_threshold_swaps_target:true,review_only:true,
    board_geometry_verified:false,physical_continuity_verified:false,pour_verified:false,write_authorized:false,
  };
  const receipt={...record,binding:{...binding},pad_site};
  return {state,receipt,host:{...host,currentPair:{...binding},
    snapshot:async():Promise<unknown>=>{state.reads++;return {...binding};},
    inspect:async()=>{state.calls++;return receipt;}}};
}

test('a registered assembly map locates a pad but keeps all single-contact and continuity checks open',async()=>{
  const {host,state,receipt}=siteSample();
  const result=await runPowerReview(root,host,runtime(state));
  assert.ok(result.status==='needs_evidence' && 'pad_site' in result && result.pad_site);
  assert.deepEqual(result.pad_site,receipt.pad_site);
  assert.deepEqual(result.review_tasks,['check_single_contact_signals','compare_pin_one_orientation',
    'check_unmatched_ground_pads','verify_cross_page_supply_names','compare_same_revision_records']);
  assert.equal(result.mapping,'refused');
  assert.equal(result.pages.board_geometry_verified,false);
  assert.equal(result.write_authorized,false);
  assert.deepEqual([state.reads,state.calls],[3,1]);
  assert.doesNotMatch(state.output,/PRIVATE|[0-9a-f]{64}|\.pdf|\.brd|\.sch|VBAT|IC5/);
});

test('the paired review cannot lend evidence to a site review or accept unsupported pad claims',async()=>{
  const sample=siteSample();
  for(const field of [...Object.keys(sample.receipt.pad_site),'net']) {
    const {host,state,receipt}=siteSample();
    Object.assign(receipt.pad_site,{[field]:field==='net'?'PRIVATE':-1});
    const result=await runPowerReview(root,host,runtime(state));
    assert.equal(result.status,'unverified');
    assert.doesNotMatch(state.output,/PRIVATE/);
  }
  type Trial=ReturnType<typeof siteSample>;
  const changes:((s:Trial)=>void)[]=[
    s=>{s.host.currentPair.publication_sha256='0'.repeat(64);},
    s=>{s.receipt.binding.publication_sha256='0'.repeat(64);},
    s=>{s.receipt.observations.pages.board_geometry_verified=true;},
    s=>{s.receipt.observations.details.length=0;},
    s=>{Reflect.deleteProperty(s.receipt,'pad_site');},
    s=>{Reflect.deleteProperty(s.receipt.binding,'publication_sha256');},
    s=>{s.host.snapshot=async()=>++s.state.reads===1?s.host.currentPair:pageSample(2).record.binding;},
    s=>{Object.assign(s.receipt,{publication:s.receipt.pad_site});},
  ];
  for(const change of changes) {
    const s=siteSample();
    change(s);
    const result=await runPowerReview(root,s.host,runtime(s.state));
    assert.equal(result.status,'unverified');
    assert.ok(!('pad_site' in result));
  }
  const plain=pageSample(2);
  Object.assign(plain.record,{pad_site:sample.receipt.pad_site});
  assert.equal((await runPowerReview(root,plain.host,runtime(plain.state))).status,'unverified');
});

function groundSiteSample() {
  const {state,host,record,publication}=publishedSample();
  const binding={...triple,scope:'ground_sites'} as const;
  const ground_sites={
    schematic_wires:204,registration_wires:90,matched_wires:171,unmatched_source_wires:33,
    unmatched_printed_wires:33,unmatched_ground_wires:4,vertical_resistors:7,fixed_resistors:3,
    shifted_sites:4,site_permutations:24,body_assignments:6,name_assignments:1,name_strokes:70,
    value_strokes:24,ground_strokes:72,gray_close_pairs:0,overlap_control_mpt:2460,
    conditional_ground_wires:4,conditional_opposite_wires:4,board_contactrefs:8,
    conditional:true,wrong_name_rejected:true,half_turn_symmetric:true,printed_pin_order_verified:false,
    whole_sheet_verified:false,physical_continuity_verified:false,pour_verified:false,
    write_authorized:false,review_only:true,
  };
  const receipt={...record,binding:{...binding},publication,ground_sites};
  return {state,receipt,host:{...host,currentPair:{...binding},
    snapshot:async():Promise<unknown>=>{state.reads++;return {...binding};},
    inspect:async()=>{state.calls++;return receipt;}}};
}

function supplyAliasSample() {
  const {state,host}=sample();
  const binding={scope:'supply_alias',
    schematic_sha256:'2ea2a08fd765075f5003c33a75bd2b41e8843855b2edd43e0a7d7b6492649110',
    board_sha256:'2add0ca28950d72f27b56d1f2a5669498f76f8a3b40e21c4f6ae6af2311fd888',
  } as const;
  const observations={
    status:'counted',baseline:'wrong_supply',supply_references:117,conflicting_references:1,
    same_symbol_controls:17,local_pads:5,remote_pads:6,default_pads:38,connected_devices:157,
    connected_pins:559,multi_pad_pins:9,connected_pads:615,signals:139,terminal_pairs:21072,
    default_missing_pairs:30,default_extra_pairs:190,merged_extra_pairs:418,isolated_missing_pairs:30,
    indistinguishable_variants:4,review_only:true,write_authorized:false,repair_authorized:false,
    engineering_verified:false,electrical_verified:false,alias_verified:false,baseline_admitted:false,
  };
  const receipt={binding:{...binding},observations};
  return {state,receipt,host:{...host,currentPair:{...binding},
    snapshot:async():Promise<unknown>=>{state.reads++;return {...binding};},
    inspect:async()=>{state.calls++;return receipt;}}};
}

test('the publication review retains the original unpaired wires after a conditional site comparison',async()=>{
  const {host,receipt,state}=groundSiteSample();
  const result=await runPowerReview(root,host,runtime(state));
  assert.ok(result.status==='needs_evidence' && 'ground_sites' in result);
  assert.deepEqual(result.ground_sites,receipt.ground_sites);
  assert.deepEqual(result.publication,receipt.publication);
  assert.equal(result.next,'verify_shared_power_net');
  assert.deepEqual(result.review_tasks,['verify_shared_power_net','check_single_contact_signals',
    'review_unmatched_publication_wires','compare_shifted_ground_sites','verify_printed_pin_order',
    'compare_same_revision_records']);
  assert.deepEqual([state.calls,state.reads],[1,3]);
  assert.doesNotMatch(state.output,/PRIVATE|[0-9a-f]{64}|binding|\.pdf|TOS100/);
});

test('supply alias evidence compares four explanations without changing the mapping refusal',async()=>{
  const {host,state,receipt}=supplyAliasSample();
  const result=await runPowerReview(root,host,runtime(state));
  assert.ok(result.status==='needs_evidence' && 'supply_alias' in result);
  assert.deepEqual(result.supply_alias,receipt.observations);
  assert.equal(result.next,'check_supply_value_override');
  assert.equal(result.mapping,'refused');
  assert.deepEqual(result.review_tasks,['check_supply_value_override','compare_explicit_pad_assignments',
    'verify_published_supply_text','compare_same_revision_records']);
  assert.deepEqual([state.calls,state.reads,result.write_authorized],[1,3,false]);
  assert.doesNotMatch(state.output,/PRIVATE|[0-9a-f]{64}|binding|\.brd|boron/);
});

test('each difference is bound to its own evidence, controls and scope before and after inspection',async()=>{
  for (const make of [supplyAliasSample,groundSiteSample]) {
    const item=make();
    const fields='ground_sites' in item.receipt?item.receipt.ground_sites:item.receipt.observations;
    for(const key of [...Object.keys(fields),'source']) {
      const {host,receipt,state}=make();
      Object.assign('ground_sites' in receipt?receipt.ground_sites:receipt.observations,
        {[key]:key==='source'?'PRIVATE':-1});
      assert.equal((await runPowerReview(root,host,runtime(state))).status,'unverified');
      assert.equal(state.output,'');
    }
    for(const key of ['scope','board_sha256','schematic_sha256']) {
      for(const target of ['request','response','final'] as const) {
        const {host,receipt,state}=make();
        if(target==='final')host.snapshot=async()=>{
          const copy={...host.currentPair};
          if(++state.reads===2)Reflect.deleteProperty(copy,key);
          return copy;
        };
        else Reflect.deleteProperty(target==='request'?host.currentPair:receipt.binding,key);
        assert.equal((await runPowerReview(root,host,runtime(state))).status,'unverified');
        if(target==='request')assert.equal(state.calls,0);
      }
    }
  }
  const old=publishedSample();
  Object.assign(old.record,{ground_sites:groundSiteSample().receipt.ground_sites});
  assert.equal((await runPowerReview(root,old.host,runtime(old.state))).status,'unverified');
  for (const key of ['ground_sites','publication','observations']) {
    const {host,receipt,state}=groundSiteSample();
    Reflect.deleteProperty(receipt,key);
    assert.equal((await runPowerReview(root,host,runtime(state))).status,'unverified');
  }
  const stale=groundSiteSample();
  stale.receipt.publication.matched_wires=175;
  assert.equal((await runPowerReview(root,stale.host,runtime(stale.state))).status,'unverified');
});

function supplyPrintSample() {
  const {state,receipt:original,host}=supplyAliasSample();
  const binding={...original.binding,scope:'supply_print',
    publication_sha256:'bb144f4a39cadbd9b3c026e2b3245b3f0ab14abd78f4e3a0c1bdcfb46ae1af90',
  } as const;
  const supply_print={
    registration_wires:675,explicit_wires:21,default_wires:72,matched_wires:768,wire_tolerance_mpt:85,
    symbol_strokes:3,symbol_wire_ends:1,instance_paths:19,explicit_paths:19,default_paths:14,
    instance_segments:35,explicit_segments:35,default_segments:32,omissions_rejected:19,
    substitutions_rejected:342,same_symbol_controls:17,controls_upright:13,controls_rotated:1,
    controls_crossing_boundary:2,controls_mirrored:1,instance_matches_explicit:true,instance_matches_default:false,
    alias_verified:false,electrical_verified:false,engineering_verified:false,print_legibility_verified:false,
    whole_page_verified:false,baseline_admitted:false,review_only:true,write_authorized:false,repair_authorized:false,
  };
  const receipt={binding:{...binding},observations:original.observations,supply_print};
  return {state,receipt,host:{...host,currentPair:{...binding},
    snapshot:async():Promise<unknown>=>{state.reads++;return {...binding};},
    inspect:async()=>{state.calls++;return receipt;}}};
}

test('printed supply evidence adds symbol exceptions and intent checks while preserving the original refusal',async()=>{
  const {state,host,receipt}=supplyPrintSample();
  const result=await runPowerReview(root,host,runtime(state));
  assert.ok(result.status==='needs_evidence' && 'supply_print' in result);
  assert.deepEqual(result.supply_alias,receipt.observations);
  assert.deepEqual(result.supply_print,receipt.supply_print);
  assert.equal(result.next,'check_supply_value_override');
  assert.equal(result.mapping,'refused');
  assert.deepEqual(result.review_tasks,['check_supply_value_override','compare_explicit_pad_assignments',
    'verify_published_supply_text','review_excluded_supply_symbols','confirm_supply_intent','compare_same_revision_records']);
  assert.deepEqual([state.calls,state.reads,result.write_authorized,result.physical_continuity_verified],[1,3,false,false]);
  assert.doesNotMatch(state.output,/PRIVATE|[0-9a-f]{64}|binding|\.pdf|boron/);
});

test('the printed supply result binds every old and new control and rejects partial evidence',async()=>{
  for (const name of ['supply_print','observations'] as const) {
    const keys=Object.keys(supplyPrintSample().receipt[name]);
    for (const key of [...keys,'name','handle','text']) {
      const {host,state,receipt}=supplyPrintSample();
      const obj=receipt[name] as Record<string,unknown>;
      obj[key]=typeof obj[key]==='boolean'?!obj[key]:-1;
      assert.equal((await runPowerReview(root,host,runtime(state))).status,'unverified');
      assert.equal(state.output,'');
    }
    const {host,state,receipt}=supplyPrintSample();
    Reflect.deleteProperty(receipt,name);
    assert.equal((await runPowerReview(root,host,runtime(state))).status,'unverified');
  }
});

test('the print edition cannot be downgraded, transferred to two files or supplied with another PDF',async()=>{
  const older=supplyAliasSample();
  Object.assign(older.receipt,{supply_print:supplyPrintSample().receipt.supply_print});
  assert.equal((await runPowerReview(root,older.host,runtime(older.state))).status,'unverified');
  for (const key of ['publication_sha256','board_sha256','schematic_sha256','scope']) {
    for(const point of ['before','snapshot','inspect','after','host']) {
      const {host,state,receipt}=supplyPrintSample();
      const replace=(value:object)=>Object.assign(value,{[key]:key==='scope'?'supply_alias':'f'.repeat(64)});
      if(point==='before')replace(host.currentPair);
      if(point==='inspect')replace(receipt.binding);
      host.snapshot=async()=>{
        const copy={...host.currentPair};
        state.reads++;
        if(point==='snapshot'||(point==='after'&&state.reads===2))replace(copy);
        if(point==='host'&&state.reads===2)replace(host.currentPair);
        return copy;
      };
      assert.equal((await runPowerReview(root,host,runtime(state))).status,'unverified');
      if(point==='before'||point==='snapshot')assert.equal(state.calls,0);
      if (point==='after'||point==='host') assert.equal(state.calls,1);
      assert.equal(state.output,'');
    }
  }
  const downgraded=supplyPrintSample();
  downgraded.host.snapshot=async()=>supplyAliasSample().host.currentPair;
  assert.equal((await runPowerReview(root,downgraded.host,runtime(downgraded.state))).status,'unverified');
  assert.equal(downgraded.state.calls,0);
});

function peerSample(){
  const {host,state}=sample();
  const binding={scope:'supply_peer',schematic_sha256:'9e594315870e1755e1015b7adcb21a3a8eb64f1cac91eed09087e23f54461d7b',
    board_sha256:'62cf7bbb747ec8ddf0e51cee6b38c9bed7e8dd07b0756274c88e371646bab673'} as const;
  const observations={
    schematic:{
      status:'bounded_candidate_only',free_tips:4,secondary_forks:2,local_pads:5,remote_pads:1,remote_edges:2,
      missing_local:8,missing_including_remote:13,subsets:16,local_complete:2,all_complete:1,
      partitions:15,local_partition_solutions:2,network_partition_solutions:1,
      review_only:true,write_authorized:false,engineering_verified:false,
      remote_crossings:1,crossing_pads:1,crossing_edges:2,crossing_supplies:1,crossing_unmarked:true,
      crossing_same_device:true,crossing_signal_segments:22,crossing_signal_pads:33,
      crossing_signal_other_crossings:7,isolation_verified:false,
    },
    inventory:{
      status:'board_legends_only',board_elements:53,predicted_devices:51,board_only:2,legacy_omitted:1,
      legacy_device_delta:1,placed_pads:171,connected_pads:155,connected_pins:155,signals:44,
      polygons:1,vertices:33,wires:86,circles:38,dimensions:8,texts:3,legend_contacts:0,
      review_only:true,write_authorized:false,engineering_verified:false,electrical_verified:false,
    },
    traces:{
      supply_endpoints:6,supply_tracks:19,supply_vias:2,supply_cut_refusals:21,shared_tracks:29,shared_vias:18,
      shared_endpoints:19,shared_no_endpoint:14,single_pad_trees:17,two_pad_trees:1,unassigned_envelope_touches:1,
      foreign_zero_traces:1,supply_inside_chords:6,shared_inside_chords:33,opposite_endpoint:false,
      supply_endpoint:true,physical_continuity_verified:false,pour_verified:false,review_only:true,write_authorized:false,
    },
    trial:{
      prior_refused:true,crossing_unchanged:true,exact_inverse:true,matched_before:675,matched_after:688,
      checked_masks:16,alternate_encodings:16,same_wire_count:1,exact_original:1,
      repair_authorized:false,review_only:true,
    },
  };
  const receipt={binding:{...binding},observations};
  return {state,receipt,host:{...host,currentPair:{...binding},
    snapshot:async():Promise<unknown>=>{state.reads++;return {...binding};},
    inspect:async()=>{state.calls++;return receipt;}}};
}

test('the independent remote paths retain distinct evidence for the two terminals on one device',async()=>{
  const {state,receipt,host}=peerSample();
  const result=await runPowerReview(root,host,runtime(state));
  assert.ok(result.status==='needs_evidence' && 'supply_peer' in result);
  assert.deepEqual(result.supply_peer,receipt.observations);
  assert.deepEqual(result.review_tasks,['review_unassigned_pad_touch','verify_shared_power_net',
    'compare_remote_pin_endpoints','check_unmarked_supply_crossing','compare_supply_partitions',
    'review_board_legends','compare_same_revision_records']);
  assert.equal(result.next,'review_unassigned_pad_touch');
  assert.deepEqual([state.calls,state.reads,result.mapping],[1,3,'refused']);
  assert.deepEqual([result.physical_continuity_verified,result.pour_verified,result.engineering_verified,
    result.signoff_verified,result.write_authorized],[false,false,false,false,false]);
  assert.doesNotMatch(state.output,/binding|sha256|[0-9a-f]{64}|hothouse|PRIVATE/);
  assert.deepEqual(result,JSON.parse(state.output));
});

test('peer counts cannot be swapped or upgraded to authorize connectivity',async()=>{
  for(const part of ['schematic','traces','inventory','trial'] as const){
    for(const key of [...Object.keys(peerSample().receipt.observations[part]),'unbound']){
      const {state,receipt,host}=peerSample();
      const item=receipt.observations[part];
      const value=Reflect.get(item,key);
      Reflect.set(item,key,typeof value==='boolean'?!value:-1);
      const result=await runPowerReview(root,host,runtime(state));
      assert.equal(result.status,'unverified',part+'.'+key);
      assert.equal('supply_peer' in result,false);
      assert.equal(state.output,'');
    }
  }
});

test('the registered peer cannot fall back to a general comparison or a different edition',async()=>{
  for(const mode of ['scope','sch','brd','print','receipt','swap','baseline','changed-after']){
    const {host,state,receipt}=peerSample();
    const file=host.currentPair;
    if(mode==='scope')Reflect.deleteProperty(file,'scope');
    if(mode==='sch')Object.assign(file,{schematic_sha256:pair.schematic_sha256});
    if(mode==='brd')Object.assign(file,{board_sha256:pair.board_sha256});
    if(mode==='print')Object.assign(file,{publication_sha256:'3'.repeat(64)});
    if(mode==='receipt')Reflect.deleteProperty(receipt.binding,'scope');
    if(mode==='swap')Object.assign(receipt.observations.traces,{supply_endpoint:false,opposite_endpoint:true});
    if(mode==='baseline')Object.assign(receipt,{observations:sample().record.observations});
    if(mode==='changed-after')host.snapshot=async()=>++state.reads===1?{...file}:pair;
    assert.equal((await runPowerReview(root,host,runtime(state))).status,'unverified');
    if(['scope','sch','brd','print'].includes(mode))assert.equal(state.calls,0);
  }
  const {schematic_sha256:a,board_sha256:b}=peerSample().receipt.binding;
  for(const [sch,brd] of [[a,b],[b,a],[pair.schematic_sha256,a],[b,pair.board_sha256]] as const){
    const {host,record,state}=sample();
    Object.assign(host.currentPair,{schematic_sha256:sch,board_sha256:brd});
    host.snapshot=async()=>({...host.currentPair});
    Object.assign(record.binding,host.currentPair);
    assert.equal((await runPowerReview(root,host,runtime(state))).status,'unverified');
    assert.equal(state.calls,0);
  }
});

function boardExample(mode:'supply_islands'|'pad_touch'){
  const {host,state}=sample();
  const islands={
    scope:'supply_islands',
    schematic_sha256:'cd91f7c73091537c021224ae7881ab877059897201d2a442b594361c2159b148',
    board_sha256:'092791a556fce67c5b92dbf981b82b2ae9cc7737012d89fcd86856bc9c0ee65b',
  } as const;
  const touch={
    scope:'pad_touch',
    schematic_sha256:'9e594315870e1755e1015b7adcb21a3a8eb64f1cac91eed09087e23f54461d7b',
    board_sha256:'62cf7bbb747ec8ddf0e51cee6b38c9bed7e8dd07b0756274c88e371646bab673',
  } as const;
  const binding=mode==='supply_islands'?islands:touch;
  const observations=mode==='pad_touch'?{
    status:'edge_contact_only',rectangular_pads:90,assigned_pads:89,unassigned_pads:1,pairs:4005,
    shared_edges:1,corner_touches:0,area_overlaps:0,near_gaps:0,other_pairs:4004,comparison_um:127,next_gap_um:300,
    edge_length_um:1000,vertical_edge:true,footprint_pads:4,mapped_pins:3,distinct_signals:3,ground_pads:33,
    review_only:true,write_authorized:false,physical_continuity_verified:false,drc_verified:false,engineering_verified:false,
  }:{
    schematic:{
      status:'observed_pair_only',branched_segments:4,branched_pads:6,branched_edges:10,branched_forks:2,
      branched_crossing_edges:2,branched_other_crossings:3,single_segments:9,single_pads:9,single_edges:11,
      single_crossing_edges:2,single_other_crossings:0,supply_symbols:13,mutual_crossings:1,same_device:true,
      isolation_verified:false,engineering_verified:false,review_only:true,write_authorized:false,
    },
    inventory:{status:'matched',connected_devices:19,connected_pins:58,multi_pad_pins:0,connected_pads:58,signals:17},
    board:{
      centres_inside_both:58,supply:{supply_endpoints:6,supply_tracks:13,supply_vias:1,supply_cut_refusals:14},
      shared:{components:5,via_only:3,tracks:3,vias:4,endpoints:4,without_endpoint:5,routed_pairs:3,
        one_pad_trees:1,three_pad_trees:1,terminal_only_refused:true},
      additional:{single_layer_pins:2,split_layer_pins:1,routed_pairs:6,declared_pairs:8,plating_verified:false},
    },
    review_only:true,write_authorized:false,physical_continuity_verified:false,pour_verified:false,
    engineering_verified:false,
  };
  const record={binding:{...binding},observations};
  return {state,record,host:{...host,currentPair:{...binding},
    snapshot:async():Promise<unknown>=>{state.reads++;return {...binding};},
    inspect:async()=>{state.calls++;return record;}}};
}

for(const mode of ['supply_islands','pad_touch'] as const){
  test(mode+' plans only the evidence tasks justified by this specific pair',async()=>{
    const {host,state,record}=boardExample(mode);
    const result=await runPowerReview(root,host,runtime(state));
    assert.ok(result.status==='needs_evidence');
    assert.deepEqual([result.mapping,state.calls,state.reads],['refused',1,3]);
    const tasks=mode==='supply_islands'?['review_via_only_components','compare_missing_ground_endpoints',
      'verify_split_layer_pad','verify_actual_pour','check_unmarked_supply_crossing','compare_same_revision_records']:
      ['confirm_unassigned_pad_intent','compare_footprint_pin_map','verify_manufactured_clearance','compare_same_revision_records'];
    assert.deepEqual(result.review_tasks,tasks);
    assert.equal(result.next,tasks[0]);
    assert.deepEqual(Reflect.get(result,mode),record.observations);
    assert.deepEqual([result.physical_continuity_verified,result.pour_verified,result.engineering_verified,
      result.signoff_verified,result.write_authorized],[false,false,false,false,false]);
    assert.deepEqual(JSON.parse(state.output),result);
    assert.doesNotMatch(state.output,/binding|sha256|[0-9a-f]{64}|PRIVATE|\.brd|\.sch/);
  });

  test(mode+' rejects scope drift and cross-campaign receipt substitution',async()=>{
    for(const fault of ['mixed','extra','no-scope','peer','after','wrong-result','different-snapshot','generic','cancel']){
      const {host,state,record}=boardExample(mode);
      const other=boardExample(mode==='pad_touch'?'supply_islands':'pad_touch');
      if(fault==='mixed')Object.assign(host.currentPair,{board_sha256:other.host.currentPair.board_sha256});
      if(fault==='extra')Object.assign(host.currentPair,{publication_sha256:'f'.repeat(64)});
      if(fault==='no-scope')Reflect.deleteProperty(host.currentPair,'scope');
      if(fault==='peer')Object.assign(record,peerSample().receipt);
      if(fault==='after')host.snapshot=async()=>++state.reads===1?{...host.currentPair}:other.host.currentPair;
      if(fault==='wrong-result')Object.assign(record,{observations:other.record.observations});
      if(fault==='different-snapshot')host.snapshot=async()=>peerSample().host.currentPair;
      if(fault==='generic')Object.assign(record,{observations:sample().record.observations});
      if(fault==='cancel')state.allowed=false;
      const result=await runPowerReview(root,host,runtime(state));
      assert.equal(result.status,'unverified',fault);
      assert.equal(state.output,'');
      if(['mixed','extra','no-scope','cancel','different-snapshot'].includes(fault))assert.equal(state.calls,0);
    }
  });

  test(mode+' requires every scalar and rejects unbound instructions',async()=>{
    function paths(o:object):string[][]{
      return [['unbound'],...Object.entries(o).flatMap(([k,v])=>
        typeof v==='object' && v!==null?paths(v).map(p=>[k,...p]):[[k]])];
    }
    for(const path of paths(boardExample(mode).record.observations)){
      const {host,state,record}=boardExample(mode);
      const item=path.slice(0,-1).reduce<object>((p,k)=>Reflect.get(p,k),record.observations);
      const key=path.at(-1)!;
      const old=Reflect.get(item,key);
      Reflect.set(item,key,typeof old==='boolean'?!old:typeof old==='number'?old+1:'PRIVATE');
      const result=await runPowerReview(root,host,runtime(state));
      assert.equal(result.status,'unverified',path.join('.'));
      assert.equal(state.output,'');
    }
  });
}

test('late scope changes and revocation at disposal withhold the final review',async()=>{
  for(const change of ['final','revoke-on-dispose','second','abort']){
    const {host,state,controller}=sample();
    host.snapshot=async()=>{
      state.reads++;
      if(change==='abort' && state.reads===2)controller.abort();
      if(change==='second' && state.reads===2)state.allowed=false;
      if(change==='final' && state.reads===3)return {...pair,board_sha256:'7'.repeat(64)};
      return {...pair};
    };
    const result=await runPowerReview(root,host,runtime(state,change));
    assert.equal(result.status,'unverified',change);
    assert.equal('review_tasks' in result,false);
    assert.equal(state.calls,1);
    if(change==='second'||change==='abort')assert.equal(state.output,'');
    else assert.equal(JSON.parse(state.output).write_authorized,false);
    assert.equal(state.reads,change==='final'?3:2);
  }
});

function fourArmSample(){
  const {state,controller}=sample();
  const binding={scope:'branch_diagnosis',
    schematic_sha256:'3a659bcf83c7a3dbab167e72f4094b0d8989312ec46dc337731f007b2e31838e',
    board_sha256:'b06c6150d21e6bee11904e26b96b6a4dd697570094a4edeee246a736d4272f11',
  } as const;
  const limits={physical_continuity_verified:false,write_authorized:false,engineering_verified:false,
    review_only:true};
  const other={unrouted:1,separate_stub_edges:1,centres_inside_one_pad:true,board_complete:false,
    physical_continuity_verified:false};
  const observations={
    ground:{...limits,local_pads:4,remote_pads:46,supply_segments:32,single_wire_leaves:18,leaf_devices:17,
      missing_local:5,missing_network:189,missing_with_leaves:77,missing_leaves_if_supply_omitted:72,
      subsets:16,local_complete:2,with_leaves_complete:1,partitions:15,local_partition_solutions:2,
      leaf_partition_solutions:1,matched_lands:22,board_contacts:50,board_tracks:0,board_vias:32,board_polygons:2,
      pour_verified:false},
    duplicate:{...limits,...other,other_segment:true,object_identity_verified:false,
      status:'double_supply_observed',arms:4,local_pads:3,remote_leaf_pads:1,signal_pads:16,single_sites:83,
      center_records:2,records_preserved:true,subsets:16,partitions:15,object_assignments:16,missing_pairs:42,
      three_arm_missing:39,local_subset_solutions:2,local_partition_solutions:2,local_object_solutions:4,
      leaf_subset_solutions:1,leaf_partition_solutions:1,leaf_object_solutions:2,leaf_runner_up:3,
      signal_subset_solutions:1,signal_partition_solutions:1,signal_object_solutions:2,signal_runner_up:15},
    transfer:{...limits,status:'post_reveal_only',connected_devices:111,connected_pads:305,signals:75,
      natural:3,baseline_refused:3,prior_method_refusals:15,supply_missing_pairs:189,duplicate_missing_pairs:42,
      duplicate_center_records:2,unrouted_on_duplicate_net:1,exact_inverses:1,still_refused:2,
      projection_authorized:false,six_terminal:{...limits,status:'candidate',arm_sizes:[1,1,1,3],
        secondary_junctions:2,missing_pairs:12,matched_before:1936,matched_after:1948,subsets_tested:16,
        complete_masks:[15],projection_authorized:false,electrical_verified:false,repair_authorized:false,
        route:{terminals:6,trace_edges:11,edge_cuts:11,other_signals:{...other,foreign_contacts:16},
          unmodeled_polygons:4}}},
  };
  const receipt={binding:{...binding},observations};
  const host={currentPair:{...binding},authorized:()=>state.allowed,signal:controller.signal,
    snapshot:async()=>{state.reads++;return {...binding};},
    inspect:async()=>{state.calls++;return receipt;}};
  return {host,state,controller,receipt};
}

test('matched project inventory still requires three separate reviews before any editing',async()=>{
  const {host,state,receipt}=fourArmSample();
  const result=await runPowerReview(root,host,runtime(state));
  assert.ok(result.status==='needs_evidence' && 'branch_diagnosis' in result);
  assert.deepEqual([state.calls,state.reads,result.mapping],[1,3,'matched']);
  assert.equal(result.next,'verify_duplicate_marker_identity');
  assert.deepEqual(result.review_tasks,['verify_duplicate_marker_identity','review_unrouted_stub',
    'check_remote_supply_anchors','verify_actual_pour','check_six_terminal_projection','compare_same_revision_records']);
  assert.deepEqual(result.blockers.map(v=>[v.trial,v.reason]),
    [[2,'ambiguous_marker'],[1,'no_explicit_ground_tracks'],[3,'memory_only']]);
  assert.deepEqual([result.repair_authorized,result.projection_authorized,result.board_complete,
    result.write_authorized,result.signoff_verified,result.pour_verified,result.engineering_verified,
    result.physical_continuity_verified],Array(8).fill(false));
  assert.deepEqual(result.branch_diagnosis,receipt.observations);
  assert.deepEqual(JSON.parse(state.output),result);
  assert.doesNotMatch(state.output,/binding|sha256|[0-9a-f]{64}|PRIVATE|\.brd|\.sch/);
  receipt.observations.transfer.six_terminal.arm_sizes.pop();
  assert.deepEqual(result.branch_diagnosis.transfer.six_terminal.arm_sizes,[1,1,1,3]);
});

test('branch digests cannot be used without their campaign or with any other input',async()=>{
  for(const fault of ['scope','pair','alias','mixed','flip','other','wrong','pdf','revoked','abort']){
    const {host,state,controller}=fourArmSample();
    const {schematic_sha256:a,board_sha256:b}=host.currentPair;
    const unscoped=['scope','pair','alias','mixed','flip','other'].includes(fault);
    if(unscoped) Reflect.deleteProperty(host.currentPair,'scope');
    if(fault==='pair')Reflect.set(host.currentPair,'schematic_sha256',pair.schematic_sha256);
    if(fault==='alias')Reflect.set(host.currentPair,'board_sha256',pair.board_sha256);
    if(fault==='mixed')Object.assign(host.currentPair,{schematic_sha256:b,board_sha256:pair.board_sha256});
    if(fault==='other')Object.assign(host.currentPair,{schematic_sha256:pair.schematic_sha256,board_sha256:a});
    if(fault==='flip')Object.assign(host.currentPair,{schematic_sha256:b,board_sha256:a});
    if(fault==='wrong')Reflect.set(host.currentPair,'scope','supply_islands');
    if(fault==='pdf')Reflect.set(host.currentPair,'publication_sha256','8'.repeat(64));
    if(fault==='revoked')state.allowed=false;
    if(fault==='abort')controller.abort();
    assert.equal((await runPowerReview(root,host,runtime(state))).status,'unverified',fault);
    assert.deepEqual([state.reads,state.calls,state.output],[0,0,'']);
  }
});

test('four-arm review rejects receipt substitution, cancellation and late binding drift',async()=>{
  for(const fault of ['initial','second','final','receipt','host','extra','late','timeout','generic','metadata']){
    const {host,state,receipt,controller}=fourArmSample();
    const selected={...host.currentPair};
    host.snapshot=async()=>{
      const changed=++state.reads===['','initial','second','final'].indexOf(fault);
      if(fault==='timeout' && state.reads===2)controller.abort(new Error('PRIVATE'));
      return changed?Object.assign({},selected,{board_sha256:'f'.repeat(64)}):{...selected};
    };
    if(fault==='receipt')Reflect.set(receipt.binding,'scope','pad_touch');
    if(fault==='extra')Reflect.set(receipt,'next','edit');
    if(fault==='metadata')Reflect.set(receipt.observations.ground,'private_path','PRIVATE');
    if(fault==='generic')Reflect.set(receipt,'observations',sample().record.observations);
    if(fault==='host')host.inspect=async()=>{
      state.calls++;
      Reflect.set(host.currentPair,'scope','supply_peer');
      return receipt;
    };
    const result=await runPowerReview(root,host,runtime(state,fault==='late'?'revoke-on-dispose':'ok'));
    assert.equal(result.status,'unverified',fault);
    assert.equal('blockers' in result,false);
    assert.equal('branch_diagnosis' in result,false);
    assert.equal(state.calls,fault==='initial'?0:1,fault);
    if(fault!=='final' && fault!=='late')assert.equal(state.output,'',fault);
  }
});

function replaySample(){
  const {state,controller,receipt:prior}=fourArmSample();
  const binding={...prior.binding,scope:'six_terminal_replay'} as const;
  const receipt={binding:{...binding},observations:{
    status:'six_terminal_memory_replay',matched_pairs:[1936,1948,1936,1948],
    subset_missing_pairs:[12,12,12,11,12,9,9,5,12,11,11,9,9,5,5,0],complete_subsets:1,
    arms:4,secondary_junctions:2,wires:325,objects_per_state:2541,changed_endpoints:4,unchanged_objects:2537,
    model_items:934,model_texts:340,block_texts:208,reference_chains:176,unrouted_elsewhere:1,
    review_only:true,dot_geometry_verified:false,stroke_widths_verified:false,printed_appearance_verified:false,
    cad_verified:false,engineering_verified:false,physical_continuity_verified:false,
    repair_authorized:false,projection_authorized:false,write_authorized:false,
  }};
  const host={currentPair:{...binding},authorized:()=>state.allowed,signal:controller.signal,
    snapshot:async()=>{state.reads++;return {...binding};},
    inspect:async()=>{state.calls++;return receipt;}};
  return {host,state,controller,receipt,prior};
}

test('trial three ranks the secondary arm by missing pairs without promoting memory evidence',async()=>{
  const {state,host,receipt}=replaySample();
  const result=await runPowerReview(root,host,runtime(state));
  assert.ok(result.status==='needs_evidence' && 'six_terminal_replay' in result);
  assert.deepEqual([state.calls,state.reads,result.mapping,result.trial],[1,3,'matched',3]);
  assert.deepEqual(result.six_terminal_replay,receipt.observations);
  assert.deepEqual(result.arm_review,[
    {arm:3,terminals:3,missing_if_omitted:9},
    {arm:1,terminals:1,missing_if_omitted:5},
    {arm:2,terminals:1,missing_if_omitted:5},
    {arm:4,terminals:1,missing_if_omitted:5},
  ]);
  assert.equal(result.next,'check_secondary_branch_anchors');
  assert.deepEqual(result.review_tasks,[result.next,'verify_endpoint_identity_and_inverse',
    'compare_same_revision_pin_symbols','verify_stroke_widths','review_unrouted_stub',
    'verify_native_reopen_and_rollback','compare_whole_sheet_prints']);
  assert.deepEqual([result.repair_authorized,result.projection_authorized,result.board_complete,
    result.write_authorized,result.signoff_verified,result.pour_verified,result.engineering_verified,
    result.cad_verified,result.physical_continuity_verified],Array(9).fill(false));
  assert.deepEqual(JSON.parse(state.output),result);
  assert.doesNotMatch(state.output,/branch_diagnosis|sha256|[0-9a-f]{64}|PRIVATE|\.brd|\.sch|binding/);
  receipt.observations.matched_pairs.reverse();
  assert.deepEqual(result.six_terminal_replay.matched_pairs,[1936,1948,1936,1948]);
  result.six_terminal_replay.subset_missing_pairs.pop();
  const fresh=replaySample();
  const again=await runPowerReview(root,fresh.host,runtime(fresh.state));
  assert.ok('six_terminal_replay' in again);
  assert.deepEqual(again.six_terminal_replay,fresh.receipt.observations);
});

test('replay requires its own scope at all three checks, even for identical input files',async()=>{
  for(const fault of ['initial','second','final','late','abort','revoke','host','binding','prior',
    'proposal','controls','ordinal','subset','omit','flip','pdf','missing','foreign']){
    const {host,receipt,prior,controller,state}=replaySample();
    const selected={...host.currentPair};
    host.snapshot=async()=>{
      if(++state.reads===['','initial','second','final'].indexOf(fault)){
        return Object.assign({},selected,prior.binding);
      }
      return {...selected};
    };
    if(fault==='abort')controller.abort();
    if(fault==='revoke')state.allowed=false;
    if(fault==='host')host.inspect=async()=>{
      state.calls++;
      Object.assign(host.currentPair,prior.binding);
      return receipt;
    };
    if(fault==='binding')Object.assign(receipt.binding,prior.binding);
    if(fault==='prior')Reflect.set(receipt,'observations',prior.observations);
    if(fault==='proposal')Reflect.set(receipt,'review_tasks',['PRIVATE']);
    if(fault==='controls')Reflect.set(receipt.observations,'board_complete',true);
    if(fault==='ordinal')receipt.observations.matched_pairs.reverse();
    if(fault==='subset')receipt.observations.subset_missing_pairs.sort((a,b)=>b-a);
    if(fault==='omit')Reflect.deleteProperty(receipt.observations,'write_authorized');
    if(fault==='flip')Object.assign(host.currentPair,{
      schematic_sha256:selected.board_sha256,board_sha256:selected.schematic_sha256,
    });
    if(fault==='pdf')Reflect.set(host.currentPair,'publication_sha256','0'.repeat(64));
    if(fault==='missing')Reflect.deleteProperty(host.currentPair,'scope');
    if(fault==='foreign')Reflect.set(host.currentPair,'board_sha256',pair.board_sha256);
    const result=await runPowerReview(root,host,runtime(state,fault==='late'?'revoke-on-dispose':'ok'));
    assert.equal(result.status,'unverified',fault);
    assert.equal('six_terminal_replay' in result || 'arm_review' in result || 'review_tasks' in result,false);
    const beforeRead=['abort','revoke','flip','pdf','missing','foreign'].includes(fault);
    if(beforeRead)assert.equal(state.reads,0,fault);
    assert.equal(state.calls,beforeRead || fault==='initial'?0:1,fault);
    if(fault!=='final' && fault!=='late')assert.equal(state.output,'',fault);
  }
  const {host,state,receipt}=fourArmSample();
  Reflect.set(receipt,'observations',replaySample().receipt.observations);
  assert.equal((await runPowerReview(root,host,runtime(state))).status,'unverified');
  assert.equal(state.output,'');
});

for(const fixture of [fourArmSample,replaySample]){
  test(`every measurement and negative attestation is bound in ${fixture.name}`,async()=>{
    function paths(obj:object):string[][]{
      return Object.entries(obj).flatMap(([k,v])=>
        v && typeof v==='object'?paths(v).map(p=>[k,...p]):[[k]]);
    }
    for(const path of paths(fixture().receipt.observations)){
      const {host,state,receipt}=fixture();
      const row=path.slice(0,-1).reduce<object>((p,k)=>Reflect.get(p,k),receipt.observations);
      const key=path.at(-1)!;
      const old=Reflect.get(row,key);
      Reflect.set(row,key,typeof old==='boolean'?!old:typeof old==='number'?old+1:'PRIVATE');
      assert.equal((await runPowerReview(root,host,runtime(state))).status,'unverified',path.join('.'));
      assert.equal(state.output,'');
    }
  });
}

test('caller annotations on a denial cannot change later power or repair receipts',async()=>{
  const {state,host}=replaySample();
  state.allowed=false;
  const refused={status:'unverified',next:'check_evidence',review_only:true,engineering_verified:false,
    signoff_verified:false,write_authorized:false};
  const denied=await runPowerReview(root,host,runtime(state));
  assert.deepEqual(denied,refused);
  Object.assign(denied,{status:'needs_evidence',write_authorized:true,review_tasks:['PRIVATE']});
  assert.deepEqual(await runPowerReview(root,host,runtime(state)),refused);
  const repair={...host,caseNumber:35,currentSha256:'a'.repeat(64)};
  assert.deepEqual(await runRepairReview(root,repair,runtime(state)),refused);
  assert.deepEqual([state.reads,state.calls,state.output],[0,0,'']);
  const late=replaySample();
  const withdrawn=await runPowerReview(root,late.host,runtime(late.state,'revoke-on-dispose'));
  assert.deepEqual(withdrawn,refused);
  Object.assign(withdrawn,{write_authorized:true});
  assert.deepEqual(await runPowerReview(root,host,runtime(state)),refused);
});
