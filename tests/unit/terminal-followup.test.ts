import assert from 'node:assert/strict';
import { pathToFileURL } from 'node:url';
import { createHash } from 'node:crypto';
import { mkdir, mkdtemp, rm, writeFile } from 'node:fs/promises';
import { join, resolve } from 'node:path';
import test from 'node:test';

const {checkTerminalFollowup}=await import(pathToFileURL(resolve('packages/profile/dist/terminal-followup.js')).href);

function sample() {
  const flags={write_authorized:false,device_identity_verified:false,electrical_verified:false};
  const marks=['A','B','C'];
  const paths=marks.map(h=>({
    ...flags,scope:'line_endpoint_observations',marker:h,
    paths:[
      {lines:[h+'1'],stop:'end',tip:[1,2],device_clues:[{path:[h+'A'],attribute:h+'B',kind:'base',entity:h+'A',
        occurrences:1,tag:'DEVICE',value:'PRIVATE',distance:0,tolerance:1e-7}]},
      {lines:[h+'2'],stop:'layer_change',device_clues:[]},
    ],
    lateral_pair:{
      ...flags,scope:'repeated_lateral_geometry',peer_count:2,side:'left',diameter_line:h+'7',
      paths:[{line:h+'3',lines:[h+'3',h+'4'],side:'end',radial_error_ratio:0},
        {line:h+'5',lines:[h+'5',h+'6'],side:'start',radial_error_ratio:0}],
      line_context:{scope:'visible_planar_model_lines',vertical_lines:[h+'2',h+'1'],status:'review',
        events:[{part:'vertical',relation:'layer_change',line:h+'2'}],write_authorized:false},
    },
  }));
  const evidence={multi_stem_paths:paths,unresolved:marks.map(marker=>({reason:'multiple_stems',marker})),
    rows:[{contacts:marks.map(h=>({circles:[h],stems:[[h+'1',h+'2']],label:'PRIVATE'}))}]};
  const summary={...flags,review_only:true,markers:3,paths:6,stopped_paths:3,paths_with_device_clues:3,
    incomplete_device_scans:0,lateral_pairs:3,lateral_lines:12,pairs_for_review:3,status:'needs_evidence',
    tasks:['inspect_lead_contacts','compare_symbol_legend','check_device_register','verify_endpoints_and_cores','repeat_diagnosis']};
  return {evidence,summary};
}

function wireSample() {
  const flags={write_authorized:false,device_identity_verified:false,electrical_verified:false};
  const first={...flags,scope:'attribute_wire_pointer',insert:'A1',tag_attribute:'A2',
    locator:'A3',locator_tag:'X4TERM01',terminal_attribute:'A4',line:'B1',side:'start',
    wire_insert:'C1',wire_attribute:'C2',wire_occurrences:2};
  const second={...first,locator:'A5',locator_tag:'X1TERM02',terminal_attribute:'A6',side:'end',line:'B2'};
  const evidence={multi_stem_paths:[],rows:[],unresolved:[{reason:'device_wire_review',count:2}],
    device_wire_links:[first,second]};
  const summary={...flags,status:'needs_evidence',review_only:true,markers:0,paths:0,stopped_paths:0,
    paths_with_device_clues:0,incomplete_device_scans:0,lateral_pairs:0,lateral_lines:0,pairs_for_review:0,
    device_wire_links:2,repeated_wire_labels:2,shared_wire_targets:1,shared_wire_links:2,
    tasks:['check_device_register','trace_shared_wire_references','compare_wire_labels',
      'verify_endpoints_and_cores','repeat_diagnosis']};
  return {evidence,summary};
}

test('two ports may reference one wire label without disclosing its value or closing the review',()=>{
  const {evidence,summary}=wireSample();
  assert.deepEqual(checkTerminalFollowup(evidence,summary),summary);
  for (const change of [{markers:1},{device_wire_links:3},{repeated_wire_labels:1},
    {shared_wire_targets:2},{shared_wire_links:1},{tasks:summary.tasks.slice(1)},
    {electrical_verified:true},{device_identity_verified:true},{write_authorized:true}]) {
    assert.throws(()=>checkTerminalFollowup(evidence,{...summary,...change}));
  }
  for (const link of evidence.device_wire_links) link.wire_occurrences=1;
  const shared={...summary,repeated_wire_labels:0,tasks:summary.tasks.filter(t=>t!=='compare_wire_labels')};
  assert.deepEqual(checkTerminalFollowup(evidence,shared),shared);
});

test('reject missing blockers, inconsistent owners and duplicate port or wire evidence',()=>{
  const {evidence,summary}=wireSample();
  for (const change of [{unresolved:[]},{unresolved:evidence.unresolved.concat(evidence.unresolved)},
    {unresolved:[{reason:'device_wire_review',count:3}]},{device_wire_links:undefined},{device_wire_links:[]}]) {
    assert.throws(()=>checkTerminalFollowup({...evidence,...change},summary));
  }
  for (const change of [{insert:'E1'},{tag_attribute:'A7'},{locator:'0A3'},{locator:'a3'},
    {locator_tag:'X4TERM01'},{locator_tag:'X2TERM02'},{terminal_attribute:'A3'},{line:'b1'},
    {line:'C2'},{wire_insert:'C3'},{wire_attribute:'C4'},{wire_occurrences:3},{wire_occurrences:0},
    {side:'unknown'},{write_authorized:true},{device_identity_verified:true},{electrical_verified:true},
    {value:'PRIVATE'}]) {
    const invalid=structuredClone(evidence);
    Object.assign(invalid.device_wire_links[1]!,change);
    assert.throws(()=>checkTerminalFollowup(invalid,summary));
  }
});

test('multi-lead and device evidence share one checklist and disjoint handle roles',()=>{
  const {evidence,summary}=wireSample();
  const multi=sample();
  const combined={...multi.evidence,unresolved:[...multi.evidence.unresolved,...evidence.unresolved],
    device_wire_links:evidence.device_wire_links.map(v=>({...v,insert:'F1',tag_attribute:'F2',
      wire_insert:'F3',wire_attribute:'F4',line:'E'+v.line,
      locator:'E'+v.locator,terminal_attribute:'E'+v.terminal_attribute}))};
  const expected={...multi.summary,device_wire_links:2,repeated_wire_labels:2,shared_wire_targets:1,
    shared_wire_links:2,tasks:[...multi.summary.tasks.slice(0,2),...summary.tasks]};
  assert.deepEqual(checkTerminalFollowup(combined,expected),expected);
  combined.device_wire_links[0]!.locator='B2';
  assert.throws(()=>checkTerminalFollowup(combined,expected));
});

test('a repeated label need not identify a shared pointer, and unique labels require neither task',()=>{
  const {evidence,summary}=wireSample();
  Object.assign(evidence.device_wire_links[1]!,{wire_insert:'D1',wire_attribute:'D2'});
  const distinct={...summary,shared_wire_targets:0,shared_wire_links:0,
    tasks:summary.tasks.filter(t=>t!=='trace_shared_wire_references')};
  assert.deepEqual(checkTerminalFollowup(evidence,distinct),distinct);
  assert.throws(()=>checkTerminalFollowup(evidence,summary));
  for (const link of evidence.device_wire_links) link.wire_occurrences=1;
  const unique={...distinct,repeated_wire_labels:0,tasks:distinct.tasks.filter(t=>t!=='compare_wire_labels')};
  assert.deepEqual(checkTerminalFollowup(evidence,unique),unique);
});

function groupSample() {
  const flags={write_authorized:false,device_identity_verified:false,electrical_verified:false};
  const first={...flags,scope:'group_xdata_terminal',wire_number_verified:false,
    group:'F1',device_text:'F2',point:'F3',terminal_text:'F4',stroke:'F5',line:'F6',side:'start'};
  const second={...first,group:'f1',device_text:'f2',stroke:'f5',point:'E3',terminal_text:'E4',
    line:'E6',side:'end'};
  const third={...first,group:'CC1',device_text:'D2',stroke:'D5',point:'D3',terminal_text:'D4',line:'D6'};
  const evidence={multi_stem_paths:[],rows:[],unresolved:[{reason:'group_terminal_review',count:3}],
    grouped_terminal_ends:[first,second,third]};
  const next={...flags,status:'needs_evidence',review_only:true,markers:0,paths:0,stopped_paths:0,
    paths_with_device_clues:0,incomplete_device_scans:0,lateral_pairs:0,lateral_lines:0,pairs_for_review:0,
    grouped_terminal_ends:3,terminal_device_groups:2,tasks:['check_device_register','check_group_terminals',
      'verify_endpoints_and_cores','repeat_diagnosis']};
  return {evidence,next};
}

test('group observations count distinct owners and line ends without exposing their labels',()=>{
  const {evidence,next}=groupSample();
  assert.deepEqual(checkTerminalFollowup(evidence,next),next);
  evidence.grouped_terminal_ends[1]!.stroke='E5';
  assert.deepEqual(checkTerminalFollowup(evidence,next),next);
  for(const change of [{terminal_device_groups:3},{grouped_terminal_ends:4},{tasks:next.tasks.slice(1)},
    {tasks:next.tasks.toReversed()},{wire_number_verified:true},{group_terminal_unverified:true}])
    assert.throws(()=>checkTerminalFollowup(evidence,{...next,...change}));
  for(const change of [{unresolved:[]},{unresolved:evidence.unresolved.concat(evidence.unresolved)},
    {unresolved:[{reason:'group_terminal_review',count:2}]},
    {unresolved:[{reason:'group_terminal_review',count:3,identifier:'hidden'}]},
    {grouped_terminal_ends:[]},{grouped_terminal_ends:undefined}])
    assert.throws(()=>checkTerminalFollowup({...evidence,...change},next));
});

test('group subjects, endpoints and labels cannot be reused in other roles or across owners',()=>{
  const {evidence,next}=groupSample();
  for(const change of [{point:'e3'},{terminal_text:'E4'},{line:'E6'},{line:'F5'},{stroke:'D5'},
    {group:'CC1'},{device_text:'d2'},{terminal_text:'F2'},{stroke:'e3'},{device_text:'F4'},
    {point:'f1'},{side:'interior'},{scope:'attribute_wire_pointer'},{line:'0F6'},{group:'0'},
    {wire_number_verified:true},{device_identity_verified:true},{electrical_verified:true},
    {write_authorized:true},{label:'private'},{edit:{}}]){
    const altered=structuredClone(evidence);
    Object.assign(altered.grouped_terminal_ends[0]!,change);
    assert.throws(()=>checkTerminalFollowup(altered,next));
  }
  const rows=[{contacts:[{circles:['0f3'],stems:[[]]}]}];
  assert.throws(()=>checkTerminalFollowup({...evidence,rows},next));
  rows[0]!.contacts[0]!.circles=['09'];
  Object.assign(rows[0]!.contacts[0]!,{stems:[['0e4']]});
  assert.throws(()=>checkTerminalFollowup({...evidence,rows},next));
});

test('group and wire-pointer observations keep their own denominators and checks',()=>{
  const {evidence,next}=groupSample();
  const wired=contactSample();
  const joint={...wired.evidence,...evidence,unresolved:[...wired.evidence.unresolved,...evidence.unresolved]};
  const summary={...wired.next,...next,tasks:[...next.tasks.slice(0,2),...wired.next.tasks.slice(1)]};
  assert.deepEqual(checkTerminalFollowup(joint,summary),summary);
  for(const change of [{point:'A1'},{terminal_text:'A2'},{group:'c1'},{line:'A3'},
    {stroke:'b2'},{point:'b1'},{stroke:'d1'}]){
    const invalid=structuredClone(joint);
    Object.assign(invalid.grouped_terminal_ends[0]!,change);
    assert.throws(()=>checkTerminalFollowup(invalid,summary));
  }
});

test('damaged group evidence requires a single source check and can never be a positive observation',()=>{
  const {evidence,next}=groupSample();
  const failure={reason:'group_terminal_unverified'};
  const empty={multi_stem_paths:[],rows:[],unresolved:[failure]};
  const {grouped_terminal_ends,terminal_device_groups,...common}=next;
  const expected={...common,group_terminal_unverified:true,
    tasks:['check_device_source','verify_endpoints_and_cores','repeat_diagnosis']};
  assert.deepEqual(checkTerminalFollowup(empty,expected),expected);
  assert.throws(()=>checkTerminalFollowup(empty,undefined));
  for (const unresolved of [[failure,failure],[{...failure,count:1}],[failure,...evidence.unresolved]])
    assert.throws(()=>checkTerminalFollowup({...empty,unresolved},expected));
  assert.throws(()=>checkTerminalFollowup({...evidence,unresolved:[failure]},expected));
  const both={...expected,device_evidence_unverified:true};
  const trouble={...empty,unresolved:[failure,{reason:'device_evidence_unverified'}]};
  assert.deepEqual(checkTerminalFollowup(trouble,both),both);
});

function contactSample() {
  const {evidence,summary}=wireSample();
  const base={scope:'same_pointer_line_geometry',other:'D1',wire_insert:'C1',
    device_identity_verified:false,electrical_verified:false,write_authorized:false};
  const contacts=[{...base,line:'b1',far_side:'end',other_side:'interior'},
    {...base,line:'B2',other:'d1',far_side:'start',other_side:'end'}];
  summary.tasks.splice(1,0,'check_wire_contacts');
  const next={...summary,device_wire_contacts:2,wire_interior_contacts:1,wire_endpoint_contacts:1};
  return {evidence:{...evidence,device_wire_contacts:contacts},next};
}

test('planning rechecks the contact evidence even when the task list and counts agree',async()=>{
  const {checkTerminalPlan}=await import(pathToFileURL(resolve('packages/profile/dist/engineering.js')).href);
  const parent=resolve('.cader/tests');
  await mkdir(parent,{recursive:true});
  const dir=await mkdtemp(join(parent,'device-contact-'));
  try {
    const {evidence,next}=contactSample();
    const source='a'.repeat(64),dxf='b'.repeat(64),file='terminal-plan.json';
    const review={sha256:'c'.repeat(64),status:'no_proposal',unresolved:1,candidates:0};
    const summary={source_sha256:source,write_authorized:false,engineering_verified:false,
      status:'needs_evidence'};
    async function inspect(actual:object,followup?:typeof next) {
      const raw=JSON.stringify({...summary,schema:'cader.terminal-plan.v1',dxf_sha256:dxf,
        review_sha256:review.sha256,signoff_verified:false,blockers:{no_proposal:1,
          device_wire_review:1},tasks:followup?.tasks??next.tasks});
      await writeFile(join(dir,file),raw);
      return checkTerminalPlan(dir,{...summary,file,sha256:createHash('sha256').update(raw).digest('hex')},
        source,dxf,review,actual,followup);
    }
    await inspect(evidence,next);
    await assert.rejects(inspect(evidence));
    await assert.rejects(inspect(wireSample().evidence,next));
    await assert.rejects(inspect(evidence,{...next,tasks:next.tasks.toReversed()}));
    await assert.rejects(inspect(evidence,{...next,wire_endpoint_contacts:0,wire_interior_contacts:2}));
    evidence.device_wire_contacts[0]!.far_side='start';
    await assert.rejects(inspect(evidence,next));
  } finally { await rm(dir,{recursive:true,force:true}); }
});

test('wire contact counts describe positions on a shared peer, with no continuity claim',()=>{
  const {evidence,next}=contactSample();
  assert.deepEqual(checkTerminalFollowup(evidence,next),next);
  const [a,b]=evidence.device_wire_contacts;
  a!.other_side='start';
  assert.deepEqual(checkTerminalFollowup(evidence,{...next,wire_endpoint_contacts:2,
    wire_interior_contacts:0}),{...next,wire_endpoint_contacts:2,wire_interior_contacts:0});
  a!.other_side=b!.other_side='interior';
  const two={...next,wire_endpoint_contacts:0,wire_interior_contacts:2};
  assert.deepEqual(checkTerminalFollowup(evidence,two),two);
  evidence.device_wire_contacts.pop();
  const one={...two,wire_interior_contacts:1,device_wire_contacts:1};
  assert.deepEqual(checkTerminalFollowup(evidence,one),one);
});

test('reject forged wire-contact counts, tasks or an unbound contact list',()=>{
  const {evidence,next}=contactSample();
  for (const change of [{device_wire_contacts:3},{wire_interior_contacts:0},{wire_endpoint_contacts:2},
    {wire_endpoint_contacts:undefined},{tasks:next.tasks.toReversed()},{tasks:wireSample().summary.tasks}])
    assert.throws(()=>checkTerminalFollowup(evidence,{...next,...change}));
  assert.throws(()=>checkTerminalFollowup(evidence,wireSample().summary));
  assert.throws(()=>checkTerminalFollowup(wireSample().evidence,next));
  assert.throws(()=>checkTerminalFollowup({...evidence,device_wire_contacts:[]},wireSample().summary));
  assert.throws(()=>checkTerminalFollowup({...evidence,device_wire_links:undefined,unresolved:[]},undefined));
});

test('wire contacts bind the opposite side, distinct peer, label and exclusive endpoints',()=>{
  const {evidence,next}=contactSample();
  for (const change of [{line:'B2',far_side:'start'},{line:'B3'},{line:'0B1'},{far_side:'start'},
    {far_side:'interior'},{other:'B1'},{other:'b2'},{other:'D0',wire_insert:'C2'},
    {wire_insert:'C3'},{other:'C1'},{other:'C2'},{other:'A3'},{other:'A1'},{other:'0d1'},
    {other_side:'end'},{other_side:'middle'},{scope:'contact'},{write_authorized:true},
    {device_identity_verified:true},{electrical_verified:true},{wire_label:'unexpected'}]) {
    const altered=structuredClone(evidence);
    Object.assign(altered.device_wire_contacts[0]!,change);
    assert.throws(()=>checkTerminalFollowup(altered,next));
  }
  const altered=structuredClone(evidence);
  Object.assign(altered.device_wire_links[1]!,{wire_insert:'E1',wire_attribute:'E2'});
  altered.device_wire_contacts[1]!.wire_insert='E1';
  const distinct={...next,shared_wire_targets:0,shared_wire_links:0,
    tasks:next.tasks.filter(t=>t!=='trace_shared_wire_references')};
  assert.throws(()=>checkTerminalFollowup(altered,distinct));
  altered.device_wire_contacts[1]!.other='D2';
  assert.deepEqual(checkTerminalFollowup(altered,distinct),distinct);
});

test('mixed clues preserve model and block roles while allowing the same terminal LINE',()=>{
  const {evidence,summary}=wireSample();
  const multi=sample();
  const joined={...multi.evidence,unresolved:[...multi.evidence.unresolved,...evidence.unresolved],
    device_wire_links:evidence.device_wire_links.map((v,n)=>({...v,insert:'F1',tag_attribute:'F2',
      wire_insert:'F3',wire_attribute:'F4',line:n===0?'A1':'D8',
      locator:'E'+v.locator,terminal_attribute:'E'+v.terminal_attribute}))};
  const expected={...multi.summary,device_wire_links:2,repeated_wire_labels:2,shared_wire_targets:1,
    shared_wire_links:2,tasks:[...multi.summary.tasks.slice(0,2),...summary.tasks]};
  const first=joined.multi_stem_paths[0]!.paths[0]!.device_clues[0]!;
  Object.assign(first,{path:['f1'],attribute:'F2',tag:'TAG1',entity:'D1',kind:'block_line_end'});
  assert.deepEqual(checkTerminalFollowup(joined,expected),expected);
  for (const change of [{path:['a1']},{entity:'F4'},{entity:'00A1'},{entity:'0D8'},
    {entity:'F1'},{attribute:'Ea3'},{attribute:'F4'},{path:['F3']},{tag:'WIRENO'},
    {attribute:'F6'},{path:['D4','0F1']},{path:['D5','D5']},{entity:'A'},{entity:'0b4'}]) {
    const d=structuredClone(joined);
    Object.assign(d.multi_stem_paths[0]!.paths[0]!.device_clues[0]!,change);
    assert.throws(()=>checkTerminalFollowup(d,expected));
  }
  const events:object[]=joined.multi_stem_paths[0]!.lateral_pair.line_context.events;
  events.push({part:'circle',line:'0f1',relation:'crosses_disk',same_layer:true});
  assert.throws(()=>checkTerminalFollowup(joined,expected));
  events.pop();
  Object.assign(first,{kind:'base',entity:'f1'});
  assert.deepEqual(checkTerminalFollowup(joined,expected),expected);
});

test('a nested block clue can recur under different root placements without changing owners',()=>{
  const {evidence,summary}=sample();
  for (const [i,obs] of evidence.multi_stem_paths.entries()) {
    Object.assign(obs.paths[0]!.device_clues[0]!,{
      path:['E'+i,'E7'],attribute:'D1',entity:'D2',kind:'block_line_end',occurrences:3,
    });
  }
  assert.deepEqual(checkTerminalFollowup(evidence,summary),summary);
  const c=evidence.multi_stem_paths[1]!.paths[0]!.device_clues[0]!;
  for (const change of [{path:['E1','E9']},{path:['E7']},{entity:'0b1'},{tag:'REF'},
    {value:'OTHER'},{occurrences:2},{attribute:'D4'}]) {
    const saved=structuredClone(c);
    Object.assign(c,change);
    assert.throws(()=>checkTerminalFollowup(evidence,summary));
    Object.assign(c,saved);
  }
});

test('a failed physical evidence check cannot coexist with retained device clues or wires',()=>{
  const failure={reason:'device_evidence_unverified'};
  for (const {evidence,summary} of [sample(),wireSample()]) {
    assert.throws(()=>checkTerminalFollowup({...evidence,
      unresolved:[...evidence.unresolved,failure]},summary));
  }
  const empty={rows:[],multi_stem_paths:[],unresolved:[failure]};
  const followup={status:'needs_evidence',device_evidence_unverified:true,markers:0,paths:0,
    stopped_paths:0,paths_with_device_clues:0,incomplete_device_scans:0,lateral_pairs:0,lateral_lines:0,
    pairs_for_review:0,tasks:['check_device_source','verify_endpoints_and_cores','repeat_diagnosis'],
    review_only:true,electrical_verified:false,device_identity_verified:false,write_authorized:false};
  assert.deepEqual(checkTerminalFollowup(empty,followup),followup);
  assert.throws(()=>checkTerminalFollowup(empty,undefined));
  assert.throws(()=>checkTerminalFollowup(empty,{...followup,device_evidence_unverified:false}));
  assert.throws(()=>checkTerminalFollowup({...empty,unresolved:[failure,failure]},undefined));
  for (const extra of [{marker:'4'},{count:1},{name:'unexpected'}])
    assert.throws(()=>checkTerminalFollowup({...empty,unresolved:[{...failure,...extra}]},followup));
});

function tapered() {
  const {evidence,summary}=sample();
  Object.assign(evidence.rows[0]!,{kind:'single'});
  const stem_contacts=evidence.multi_stem_paths.map(({marker,paths,lateral_pair})=>{
    const line=marker+'2',other=marker+'8';
    paths[1]!.stop='contact_review';
    const event={part:'vertical',relation:'other_endpoint_inside',line,other,same_layer:true};
    lateral_pair.line_context.events=[event];
    return {marker,line,other,relation:event.relation,same_layer:true,write_authorized:false,
      tapered_overlay:{scope:'coincident_taper_geometry',tip_side:'start',other_side:'end',polyline:marker+'9',
        length_ratio:0.2,width_ratio:0.1,peer_count:2,device_identity_verified:false,electrical_verified:false,
        write_authorized:false}};
  });
  return {evidence:{...evidence,stem_contacts},summary:{...summary,tapered_overlays:3}};
}

test('tapered strokes stay separate from electrical and device assertions',()=>{
  const {evidence,summary}=tapered();
  Object.assign(evidence.stem_contacts[0]!.tapered_overlay,{length_ratio:0.2000004,tip_side:'end'});
  assert.deepEqual(checkTerminalFollowup(evidence,summary),summary);
  assert.throws(()=>checkTerminalFollowup(evidence,{...summary,tapered_overlays:2}));
  for (const change of [{polyline:'0'},{polyline:'0000'},{polyline:'A2'},{polyline:'B8'},{polyline:'b9'},
    {polyline:'C5'},{polyline:'AA'},{polyline:'AB'},{peer_count:1},{peer_count:3},
    {tip_side:'middle'},{width_ratio:0},{width_ratio:0.11},{length_ratio:0.200002},{other_side:'both'},
    {device_identity_verified:true},{electrical_verified:true},{write_authorized:true},{name:'PRIVATE'}]) {
    const copy=structuredClone(evidence);
    Object.assign(copy.stem_contacts[0]!.tapered_overlay,change);
    assert.throws(()=>checkTerminalFollowup(copy,summary));
  }
  for (const change of [{marker:'B'},{same_layer:false},{relation:'interior_crossing'},{line:'A1'}]) {
    const copy=structuredClone(evidence);
    Object.assign(copy.stem_contacts[0]!,change);
    assert.throws(()=>checkTerminalFollowup(copy,summary));
  }
  Object.assign(evidence.rows[0]!,{kind:'double'});
  assert.throws(()=>checkTerminalFollowup(evidence,summary));
});

test('a taper cannot reuse a single stem or a separate line-context handle',()=>{
  const {evidence,summary}=tapered();
  const single={circles:['D'],stems:[['D1']],label:'PRIVATE'};
  evidence.rows[0]!.contacts.push(single);
  assert.deepEqual(checkTerminalFollowup(evidence,summary),summary);
  single.stems=[['a9']];
  assert.throws(()=>checkTerminalFollowup(evidence,summary));
  single.stems=[['D1']];
  const ctx=evidence.multi_stem_paths[1]!.lateral_pair.line_context;
  Object.assign(ctx,{events:[...ctx.events,{part:'circle',relation:'rim_touch',line:'a9',same_layer:true}]});
  assert.throws(()=>checkTerminalFollowup(evidence,summary));
});

test('a scan limit on a separate marker excludes all tapers but preserves the ordinary checklist',()=>{
  const {evidence,summary}=tapered();
  evidence.rows[0]!.contacts.push({circles:['D'],stems:[['D1']],label:'PRIVATE'});
  const limit={marker:'D',line:'D1',relation:'inspection_limit',write_authorized:false};
  const partial={...evidence,stem_contacts:[...evidence.stem_contacts,limit]};
  assert.throws(()=>checkTerminalFollowup(partial,summary));
  for (const hit of evidence.stem_contacts) Reflect.deleteProperty(hit,'tapered_overlay');
  Reflect.deleteProperty(summary,'tapered_overlays');
  assert.deepEqual(checkTerminalFollowup(partial,summary),summary);
});

test('one tapered contact cannot certify two stopped paths with a shared last line',()=>{
  const {evidence,summary}=tapered();
  Object.assign(evidence.multi_stem_paths[0]!.paths[0]!,
    {lines:['A1','a2'],stop:'contact_review',tip:null,device_clues:[]});
  assert.throws(()=>checkTerminalFollowup(evidence,{...summary,stopped_paths:4,paths_with_device_clues:2}));
});

test('withheld terminal tasks match source paths without exporting labels or task text',()=>{
  const {evidence,summary}=sample();
  const safe=checkTerminalFollowup(evidence,summary);
  assert.deepEqual(safe,summary);
  assert.doesNotMatch(JSON.stringify(safe),/PRIVATE|A1|QF1|handle|insert/);
  const single={rows:[],unresolved:[],multi_stem_paths:[]};
  assert.equal(checkTerminalFollowup(single,undefined),undefined);
  assert.throws(()=>checkTerminalFollowup(single,summary));
  assert.throws(()=>checkTerminalFollowup(evidence,undefined));
  for (const changes of [{tasks:['approve_new_copy']},{device_identity_verified:true},{write_authorized:true},
      {lateral_lines:5},{markers:1},{paths:3},{pairs_for_review:0},{incomplete_device_scans:1},{text:'PRIVATE'}])
    assert.throws(()=>checkTerminalFollowup(evidence,{...summary,...changes}));
});

test('reject stale terminal tasks even when all counts match',()=>{
  const {evidence,summary}=sample();
  for(const change of [
    {marker:'F1'},{electrical_verified:true},{device_identity_verified:true},{write_authorized:true},{edits:[]},
  ]) {
    const copy=structuredClone(evidence);
    Object.assign(copy.multi_stem_paths[0]!,change);
    assert.throws(()=>checkTerminalFollowup(copy,summary));
  }
  for(const change of [
    {status:'observed'},{events:[]},{vertical_lines:['A1','A1']},{write_authorized:true},
    {events:[{part:'vertical',line:'A2',relation:'loop'}]},
    {events:[{part:'vertical',line:'A3',relation:'layer_change'}]},
    {events:[{part:'diameter',line:'A9',relation:'interior_crossing',other:'A8',same_layer:true}]},
  ]) {
    const copy=structuredClone(evidence);
    Object.assign(copy.multi_stem_paths[0]!.lateral_pair.line_context,change);
    assert.throws(()=>checkTerminalFollowup(copy,summary));
  }
  const other=structuredClone(evidence);
  other.multi_stem_paths[1]!.lateral_pair.paths[0]!.lines[1]='A4';
  assert.throws(()=>checkTerminalFollowup(other,summary));
  const stale=structuredClone(evidence);
  stale.unresolved[1]!.marker='A';
  assert.throws(()=>checkTerminalFollowup(stale,summary));
  const swapped=structuredClone(evidence);
  swapped.rows[0]!.contacts[0]!.stems[0]![0]='B1';
  assert.throws(()=>checkTerminalFollowup(swapped,summary));
});

test('accept mixed-case DXF handles and detect case-only line collisions',()=>{
  const {evidence,summary}=sample();
  const lower=JSON.parse(JSON.stringify(evidence,(_,v:unknown)=>
    typeof v==='string'&&/^[A-F0-9]+$/.test(v)?v.toLowerCase():v));
  lower.multi_stem_paths[0].marker='A';
  assert.deepEqual(checkTerminalFollowup(lower,summary),summary);
  lower.multi_stem_paths[1].lateral_pair.paths[0].lines[1]='A4';
  assert.throws(()=>checkTerminalFollowup(lower,summary));
});

test('reject nested write claims, stale base references and distant device clues',()=>{
  for(const changes of [{edits:[]},{write_authorized:true},{device_identity_verified:true}]) {
    for(const field of ['path','clue']) {
      const {evidence,summary}=sample();
      const path=evidence.multi_stem_paths[0]!.paths[0]!;
      Object.assign(field==='path'?path:path.device_clues[0]!,changes);
      assert.throws(()=>checkTerminalFollowup(evidence,summary));
    }
  }
  for(const changes of [{entity:'FF'},{distance:0.5},{distance:-1},{tolerance:0}]) {
    const {evidence,summary}=sample();
    Object.assign(evidence.multi_stem_paths[0]!.paths[0]!.device_clues[0]!,changes);
    assert.throws(()=>checkTerminalFollowup(evidence,summary));
  }
  const {evidence,summary}=sample();
  Object.assign(evidence.multi_stem_paths[0]!.paths[0]!.device_clues[0]!,
    {kind:'block_line_end',entity:'F1',distance:1e-7});
  assert.deepEqual(checkTerminalFollowup(evidence,summary),summary);
});

test('circle, diameter and initial lines cannot attest to their own extra contact',()=>{
  for(const line of ['A','B','A1','A2','A3','A5','A7']) {
    const {evidence,summary}=sample();
    const p=evidence.multi_stem_paths[0]!.lateral_pair;
    const events=p.line_context.events;
    Object.assign(p.line_context,{events:[...events,{part:'circle',line,relation:'crosses_disk',same_layer:true}]});
    assert.throws(()=>checkTerminalFollowup(evidence,summary));
  }
  for(const line of ['A','a','B','A1','A2']) {
    const {evidence,summary}=sample();
    evidence.multi_stem_paths[0]!.lateral_pair.diameter_line=line;
    assert.throws(()=>checkTerminalFollowup(evidence,summary));
  }
});

test('pair support requires compatible pairs on the same row',()=>{
  const {evidence,summary}=sample();
  const lone=structuredClone(evidence);
  for(const item of lone.multi_stem_paths.slice(1)) Reflect.deleteProperty(item,'lateral_pair');
  assert.throws(()=>checkTerminalFollowup(lone,{...summary,lateral_pairs:1,lateral_lines:4,pairs_for_review:1}));
  const split=structuredClone(evidence);
  split.rows.push({contacts:split.rows[0]!.contacts.splice(1)});
  assert.throws(()=>checkTerminalFollowup(split,summary));
  const mixed=structuredClone(evidence);
  Reflect.deleteProperty(mixed.multi_stem_paths[0]!.lateral_pair,'diameter_line');
  assert.throws(()=>checkTerminalFollowup(mixed,summary));
  const short=structuredClone(evidence);
  short.multi_stem_paths[0]!.lateral_pair.peer_count=3;
  assert.throws(()=>checkTerminalFollowup(short,summary));
  for(const item of evidence.multi_stem_paths) Reflect.deleteProperty(item,'lateral_pair');
  const unpaired={...summary,lateral_pairs:0,lateral_lines:0,pairs_for_review:0,
    tasks:summary.tasks.filter(k=>k!=='compare_symbol_legend')};
  assert.deepEqual(checkTerminalFollowup(evidence,unpaired),unpaired);
  evidence.multi_stem_paths[0]!.paths[1]!.stop='contact_review';
  assert.throws(()=>checkTerminalFollowup(evidence,unpaired));
});

test('group planning verifies the evidence even if an altered plan is correctly hashed',async()=>{
  const {checkTerminalPlan}=await import(pathToFileURL(resolve('packages/profile/dist/engineering.js')).href);
  const parent=resolve('.cader/tests');
  await mkdir(parent,{recursive:true});
  const dir=await mkdtemp(join(parent,'group-terminal-'));
  const source='a'.repeat(64),dxf='b'.repeat(64),file='terminal-plan.json';
  const review={sha256:'c'.repeat(64),status:'no_proposal',unresolved:1,candidates:0};
  const summary={source_sha256:source,write_authorized:false,engineering_verified:false,status:'needs_evidence'};
  const {evidence,next}=groupSample();
  const blocked={group_terminal_review:1};
  async function inspect(actual:object,blockers:object,followup?:{tasks:string[]}) {
    const raw=JSON.stringify({...summary,schema:'cader.terminal-plan.v1',dxf_sha256:dxf,
      review_sha256:review.sha256,signoff_verified:false,blockers:{no_proposal:1,...blockers},
      tasks:followup?.tasks??next.tasks});
    await writeFile(join(dir,file),raw);
    return checkTerminalPlan(dir,{...summary,file,sha256:createHash('sha256').update(raw).digest('hex')},
      source,dxf,{...review,unresolved:Object.keys(blockers).length},actual,followup);
  }
  try {
    await inspect(evidence,blocked,next);
    const symbols=groupedSymbols();
    const pairReview={group_symbol_review:1},pairFailure={group_symbol_unverified:1};
    await inspect(symbols.evidence,pairReview,symbols.summary);
    await inspect(symbols.failed,pairFailure,symbols.pending);
    await assert.rejects(inspect(symbols.failed,{}));
    await assert.rejects(inspect(symbols.evidence,pairReview));
    await assert.rejects(inspect({...symbols.evidence,unresolved:[]},{}));
    for(const wrong of [{},pairFailure,blocked,{...pairReview,...pairFailure},{group_symbol_review:2}])
      await assert.rejects(inspect(symbols.evidence,wrong,symbols.summary));
    await assert.rejects(inspect(symbols.evidence,pairReview,{tasks:symbols.summary.tasks.slice(1)}));
    symbols.evidence.group_symbol_pairs[0]!.ends[0]!.point='71B';
    await assert.rejects(inspect(symbols.evidence,pairReview,symbols.summary));
    const frames=frameSample();
    const frameBlockers={group_frame_review:1,group_symbol_unverified:1};
    await inspect(frames.evidence,frameBlockers,frames.summary);
    for(const issue of [{},pairFailure,{group_frame_review:1},{...frameBlockers,group_frame_review:2}])
      await assert.rejects(inspect(frames.evidence,issue,frames.summary));
    await assert.rejects(inspect({...frames.evidence,unresolved:[]},{}));
    frames.frames[0]!.symbols[0]!.insert='FFF3';
    await assert.rejects(inspect(frames.evidence,frameBlockers,frames.summary));
    const extended=groupSteps();
    await inspect(extended.evidence,blocked,extended.summary);
    await assert.rejects(inspect(extended.evidence,blocked,next));
    await assert.rejects(inspect(evidence,blocked,extended.summary));
    extended.step.line='f6';
    await assert.rejects(inspect(extended.evidence,blocked,extended.summary));
    await assert.rejects(inspect(evidence,blocked));
    for (const issue of [{},{group_terminal_review:3},{group_terminal_unverified:1},
      {...blocked,group_terminal_unverified:1}])
      await assert.rejects(inspect(evidence,issue,next));
    const failure={group_terminal_unverified:1};
    const bad={rows:[],multi_stem_paths:[],unresolved:[{reason:'group_terminal_unverified'}]};
    const {grouped_terminal_ends,terminal_device_groups,...rest}=next;
    const pending={...rest,group_terminal_unverified:true,
      tasks:['check_device_source','verify_endpoints_and_cores','repeat_diagnosis']};
    await inspect(bad,failure,pending);
    await assert.rejects(inspect(bad,blocked,pending));
    await assert.rejects(inspect(bad,{}));
    const old=wireSample();
    const joint={...evidence,...old.evidence,unresolved:[...old.evidence.unresolved,...evidence.unresolved]};
    const tasks=[...next.tasks.slice(0,2),...old.summary.tasks.slice(1)];
    const combined={...old.summary,...next,tasks};
    await inspect(joint,{...blocked,device_wire_review:1},combined);
    await assert.rejects(inspect(joint,blocked,combined));
    Object.assign(evidence.grouped_terminal_ends[1]!,{adjacent_coordinate:true});
    const marked={...next,adjacent_group_ends:1};
    await inspect(evidence,blocked,marked);
    await assert.rejects(inspect(evidence,blocked,next));
    for (const count of [0,2,3,true,'1']) {
      const wrong={...marked,adjacent_group_ends:count};
      await assert.rejects(inspect(evidence,blocked,wrong));
    }
    Object.assign(evidence.grouped_terminal_ends[1]!,{adjacent_coordinate:false});
    await assert.rejects(inspect(evidence,blocked,next));
  } finally { await rm(dir,{recursive:true,force:true}); }
});

function groupSteps() {
  const {evidence,next}=groupSample();
  const step={scope:'group_line_step',line:'B7',side:'start',turn:'straight',
    electrical_verified:false,wire_number_verified:false,write_authorized:false};
  Object.assign(evidence.grouped_terminal_ends[0]!,{continuation:step});
  const tasks=[...next.tasks.slice(0,2),'check_group_leads',...next.tasks.slice(2)];
  return {evidence,step,summary:{...next,group_line_steps:1,group_line_elbows:0,tasks}};
}

test('a group lead can continue exactly one LINE and never inherits wire identity',()=>{
  const {evidence,step,summary}=groupSteps();
  assert.deepEqual(checkTerminalFollowup(evidence,summary),summary);
  const second={...step,side:'end',turn:'elbow',line:'B8'};
  Object.assign(step,{adjacent_coordinate:true});
  Object.assign(evidence.grouped_terminal_ends[1]!,{continuation:second,adjacent_coordinate:true});
  const expected={...summary,group_line_steps:2,group_line_elbows:1,adjacent_group_steps:1,adjacent_group_ends:1};
  const checked=checkTerminalFollowup(evidence,expected);
  assert.deepEqual(checked,expected);
  assert.doesNotMatch(JSON.stringify(checked),/B7|B8|continuation|point_handle|wire_number/);
  for(const change of [{group_line_steps:1},{group_line_elbows:0},{adjacent_group_steps:0},
    {adjacent_group_ends:0},{adjacent_group_steps:undefined},{group_line_elbows:undefined},
    {tasks:groupSample().next.tasks},{tasks:summary.tasks.toReversed()}]) {
    assert.throws(()=>checkTerminalFollowup(evidence,{...expected,...change}));
  }
  Object.assign(second,{adjacent_coordinate:true});
  assert.throws(()=>checkTerminalFollowup(evidence,{...expected,adjacent_group_steps:2}));
});

test('group continuation rejects fabricated detail, reused geometry and extra hops',()=>{
  for(const change of [{line:'f6'},{line:'F5'},{line:'D6'},{line:'D5'},{line:'E4'},{line:'F1'},
    {line:'0B7'},{turn:'bend'},{side:'interior'},{scope:'attribute_wire_pointer'},
    {label:'PRIVATE'},{wire_number_verified:true},{electrical_verified:true},{write_authorized:true},
    {adjacent_coordinate:false},{continuation:{}},{line:undefined}]) {
    const {evidence,step,summary}=groupSteps();
    Object.assign(step,change);
    assert.throws(()=>checkTerminalFollowup(evidence,summary));
  }
  const {evidence,step,summary}=groupSteps();
  Object.assign(evidence.grouped_terminal_ends[1]!,{continuation:{...step,line:'b7'}});
  assert.throws(()=>checkTerminalFollowup(evidence,{...summary,group_line_steps:2}));
});

test('a wire pointer and a grouped step cannot share a continuation handle',()=>{
  const {evidence,step,summary}=groupSteps();
  const wired=contactSample();
  const joint={...wired.evidence,...evidence,unresolved:[...wired.evidence.unresolved,...evidence.unresolved]};
  const expected={...wired.next,...summary,tasks:[...summary.tasks.slice(0,3),...wired.next.tasks.slice(1)]};
  assert.deepEqual(checkTerminalFollowup(joint,expected),expected);
  for(const k of ['B1','b2','d1','A1','A2','C1','C2']){
    step.line=k;
    assert.throws(()=>checkTerminalFollowup(joint,expected));
  }
});

function farEndSample() {
  const {evidence,step,summary}=groupSteps();
  const far={scope:'model_line_context',side:'end',kind:'no_line',line_count:0,
    wire_number_verified:false,electrical_verified:false,write_authorized:false};
  Object.assign(step,{far_end:far});
  const counts={no_line:0,multiple:0,near:0,group:0,profile_change:0,other:0};
  const tasks=[...summary.tasks.slice(0,3),'check_group_far_ends',...summary.tasks.slice(3)];
  return {evidence,step,far,counts,next:{...summary,tasks,group_far_ends:{...counts,no_line:1}}};
}

test('grouped leads count every far end once and schedule a separate read-only review',()=>{
  const {evidence,far,counts,next}=farEndSample();
  for (const [kind,n] of Object.entries({no_line:0,multiple:2,near:1,group:1,profile_change:1,other:1})) {
    Object.assign(far,{kind,line_count:n});
    const expected={...next,group_far_ends:{...counts,[kind]:1}};
    const checked=checkTerminalFollowup(evidence,expected);
    assert.deepEqual(checked,expected);
    assert.doesNotMatch(JSON.stringify(checked),/B7|line_count|model_line_context|wire_number/);
    Object.assign(far,{line_count:n===0?1:n===2?1:2});
    assert.throws(()=>checkTerminalFollowup(evidence,expected));
  }
});

test('far-end census rejects invented evidence, task changes and partial coverage',()=>{
  for (const change of [{scope:'group_line_step'},{side:'start'},{kind:'joined'},{line_count:'0'},
    {line_count:0.5},{line_count:-1},{line:'B7'},{wire_number_verified:true},
    {electrical_verified:true},{write_authorized:true},{side:undefined}]) {
    const {evidence,far,next}=farEndSample();
    Object.assign(far,change);
    assert.throws(()=>checkTerminalFollowup(evidence,next));
  }
  const {evidence,step,next,counts,far}=farEndSample();
  for(const change of [{tasks:groupSteps().summary.tasks},{tasks:next.tasks.toReversed()},
    {group_far_ends:{no_line:1}},{group_far_ends:{...counts,near:1}},
    {group_far_ends:{...next.group_far_ends,joined:1}},{group_far_ends:undefined}]) {
    assert.throws(()=>checkTerminalFollowup(evidence,{...next,...change}));
  }
  const second={...step,line:'B8',side:'end',far_end:undefined};
  Object.assign(evidence.grouped_terminal_ends[1]!,{continuation:second});
  const both={...next,group_line_steps:2};
  assert.throws(()=>checkTerminalFollowup(evidence,both));
  const expected={...both,group_far_ends:{...counts,no_line:1,multiple:1}};
  assert.throws(()=>checkTerminalFollowup(evidence,expected));
  const row={...far,side:'start',kind:'multiple',line_count:3};
  Object.assign(second,{far_end:row});
  assert.deepEqual(checkTerminalFollowup(evidence,expected),expected);
  row.line_count=100001;
  assert.throws(()=>checkTerminalFollowup(evidence,expected));
});

function roundFillSample() {
  const {evidence,counts,next,far,step}=farEndSample();
  const fill={scope:'solid_hatch_center',hatch:'C9',arms:3,other_layer:true,grouped:false,
    wire_number_verified:false,electrical_verified:false,write_authorized:false};
  Object.assign(far,{kind:'multiple',line_count:2,round_fill:fill});
  const tasks=[...next.tasks.slice(0,4),'compare_group_fill_legend',...next.tasks.slice(4)];
  const summary={...next,tasks,group_far_ends:{...counts,multiple:1},group_round_fills:1};
  return {evidence,far,step,fill,summary};
}

test('round fill adds an independent legend check, without disclosing handles or confirming a junction',()=>{
  const {evidence,far,fill,summary}=roundFillSample();
  for(const n of [3,4]) {
    fill.arms=n;
    far.line_count=n-1;
    const checked=checkTerminalFollowup(evidence,summary);
    assert.deepEqual(checked,summary);
    assert.doesNotMatch(JSON.stringify(checked),/hatch|C9|B7|solid_hatch_center|wire_number/);
    assert.equal(checked?.electrical_verified,false);
  }
  far.line_count=2;
  assert.throws(()=>checkTerminalFollowup(evidence,summary));
  fill.arms=3;
  for(const change of [{group_round_fills:0},{group_round_fills:undefined},{group_round_fills:2},
    {tasks:farEndSample().next.tasks},{tasks:summary.tasks.toReversed()}])
    assert.throws(()=>checkTerminalFollowup(evidence,{...summary,...change}));
});

test('reject invalid fill context and collisions even with case variants',()=>{
  for(const change of [{scope:'group_line_step'},{arms:2},{arms:5},{arms:'3'},{other_layer:false},
    {grouped:true},{hatch:'0c9'},{hatch:'b7'},{hatch:'f1'},{hatch:'F6'},{hatch:'d6'},
    {group:'C3'},{electrical_verified:true},{wire_number_verified:true},{write_authorized:true}]){
    const {evidence,fill,summary}=roundFillSample();
    Object.assign(fill,change);
    assert.throws(()=>checkTerminalFollowup(evidence,summary));
  }
  const {evidence,far,fill,step,summary}=roundFillSample();
  const alt={...fill,hatch:'c9'};
  const other={...step,line:'B8',far_end:{...far,round_fill:alt}};
  Object.assign(evidence.grouped_terminal_ends[1]!,{continuation:other});
  const both={...summary,group_line_steps:2,group_round_fills:2,group_far_ends:{...summary.group_far_ends,multiple:2}};
  assert.throws(()=>checkTerminalFollowup(evidence,both));
  alt.hatch='C8';
  assert.deepEqual(checkTerminalFollowup(evidence,both),both);
  Object.assign(far,{kind:'near',line_count:1});
  assert.throws(()=>checkTerminalFollowup(evidence,{...both,group_far_ends:{...both.group_far_ends,multiple:1,near:1}}));
});

function spanSample() {
  const {evidence,counts,next,far,step}=farEndSample();
  const span={scope:'group_profile_span',middle:'C8',opposite:'C7',transverse_arms:0,
    wire_number_verified:false,electrical_verified:false,write_authorized:false};
  Object.assign(far,{kind:'profile_change',line_count:1,profile_span:span});
  const tasks=[...next.tasks.slice(0,4),'check_group_profile_spans',...next.tasks.slice(4)];
  const summary={...next,tasks,group_far_ends:{...counts,profile_change:1},group_profile_spans:1,group_transverse_spans:0};
  return {evidence,step,span,summary,far};
}

test('profile changes with matching outer lines schedule one inspection and count transverse pairs separately',()=>{
  const {evidence,span,summary,far}=spanSample();
  assert.deepEqual(checkTerminalFollowup(evidence,summary),summary);
  span.transverse_arms=2;
  assert.throws(()=>checkTerminalFollowup(evidence,summary));
  summary.group_transverse_spans=1;
  assert.deepEqual(checkTerminalFollowup(evidence,summary),summary);
  for(const change of [{group_profile_spans:2},{group_transverse_spans:2},{group_profile_spans:undefined},
    {group_transverse_spans:undefined},{tasks:farEndSample().next.tasks},{tasks:summary.tasks.toReversed()}])
    assert.throws(()=>checkTerminalFollowup(evidence,{...summary,...change}));
  far.kind='near';
  assert.throws(()=>checkTerminalFollowup(evidence,{...summary,group_far_ends:{...summary.group_far_ends,profile_change:0,near:1}}));
});

test('span observations reject false permissions, partial crossings and reused handles across roles',()=>{
  for (const change of [{scope:'group_line_step'},{middle:'c7'},{opposite:'c8'},{middle:'b7'},{opposite:'f1'},
    {middle:'F6'},{opposite:'d6'},{middle:'0C8'},{transverse_arms:1},{transverse_arms:3},{signal:true},
    {electrical_verified:true},{wire_number_verified:true},{write_authorized:true}]) {
    const {evidence,span,summary}=spanSample();
    Object.assign(span,change);
    assert.throws(()=>checkTerminalFollowup(evidence,summary));
  }
  const {evidence,span,step,summary,far}=spanSample();
  const other={...span,middle:'C9',opposite:'c8'};
  Object.assign(evidence.grouped_terminal_ends[1]!,{continuation:{...step,line:'B8',far_end:{...far,profile_span:other}}});
  const both={...summary,group_line_steps:2,group_profile_spans:2,group_far_ends:{...summary.group_far_ends,profile_change:2}};
  assert.throws(()=>checkTerminalFollowup(evidence,both));
  other.opposite='CA';
  assert.deepEqual(checkTerminalFollowup(evidence,both),both);
});

function anchorSample() {
  const {evidence,next,far,step}=farEndSample();
  const near={scope:'group_text_anchor',text:'CA',anchor:'insert',line_direction:'up',rotation:0,
    literal_occurrences:1,wire_number_verified:false,electrical_verified:false,write_authorized:false};
  Object.assign(far,{nearby_text:near});
  const tasks=[...next.tasks.slice(0,4),'check_group_text_anchors',...next.tasks.slice(4)];
  const summary={...next,tasks,group_text_ends:1,group_text_anchors:1,group_repeated_text_ends:0,group_shared_text_ends:0};
  return {evidence,step,near,summary,far};
}

test('text near a stopped lead triggers a count-only review without disclosing its identity',()=>{
  const {evidence,near,summary,far}=anchorSample();
  for (const [line_direction,rotation] of [['up',0],['right',90],['down',180],['left',270]]) {
    Object.assign(near,{line_direction,rotation});
    const result=checkTerminalFollowup(evidence,summary);
    assert.deepEqual(result,summary);
    assert.doesNotMatch(JSON.stringify(result),/CA|nearby_text|line_direction|literal_occurrences/);
  }
  for (const change of [{group_text_ends:2},{group_text_anchors:0},{group_shared_text_ends:undefined},
    {group_repeated_text_ends:1},{tasks:farEndSample().next.tasks},{tasks:summary.tasks.toReversed()}])
    assert.throws(()=>checkTerminalFollowup(evidence,{...summary,...change}));
  Object.assign(far,{kind:'near',line_count:1});
  assert.throws(()=>checkTerminalFollowup(evidence,{...summary,group_far_ends:{...summary.group_far_ends,no_line:0,near:1}}));
});

test('repeated literals and shared anchors count overlapping sets of ends with consistent metadata',()=>{
  const {evidence,near,step,summary,far}=anchorSample();
  near.literal_occurrences=2;
  const other={...near,text:'ca',line_direction:'down'};
  Object.assign(evidence.grouped_terminal_ends[1]!,{continuation:{...step,line:'B8',far_end:{...far,nearby_text:other}}});
  const both={...summary,group_line_steps:2,group_text_ends:2,group_repeated_text_ends:2,group_shared_text_ends:2,
    group_far_ends:{...summary.group_far_ends,no_line:2}};
  assert.deepEqual(checkTerminalFollowup(evidence,both),both);
  for (const change of [{literal_occurrences:3},{anchor:'align'},{rotation:180}]) {
    Object.assign(other,change);
    assert.throws(()=>checkTerminalFollowup(evidence,both));
    Object.assign(other,near,{line_direction:'down'});
  }
  other.text='CB';
  assert.throws(()=>checkTerminalFollowup(evidence,both));
  const distinct={...both,group_text_anchors:2,group_shared_text_ends:0};
  assert.deepEqual(checkTerminalFollowup(evidence,distinct),distinct);
});

test('a text anchor cannot reuse another role, invent content or imply a connection',()=>{
  for (const change of [{scope:'group_line_step'},{text:'0CA'},{text:'B7'},{text:'F1'},{text:'D6'},{text:'F6'},
    {value:'label'},{anchor:'unknown'},{rotation:90},{rotation:360},{line_direction:'left'},{line_direction:'none'},
    {literal_occurrences:0},{literal_occurrences:1.5},{literal_occurrences:100001},{wire_number_verified:true},
    {electrical_verified:true},{write_authorized:true}]) {
    const {evidence,near,summary}=anchorSample();
    Object.assign(near,change);
    assert.throws(()=>checkTerminalFollowup(evidence,{...summary,group_repeated_text_ends:Number(near.literal_occurrences>1)}));
  }
});

function leadTextSample() {
  const {evidence,step,far,next}=farEndSample();
  const lead={...anchorSample().near,scope:'group_lead_text',literal_occurrences:9};
  Object.assign(far,{lead_text:lead});
  const tasks=[...next.tasks.slice(0,4),'check_group_text_context',...next.tasks.slice(4)];
  const summary={...next,tasks,group_lead_text_ends:1,group_repeated_lead_text_ends:1};
  return {evidence,step,far,lead,summary};
}

test('text at a first lead has its own review, counts and exclusive identity',()=>{
  const {evidence,step,far,lead,summary}=leadTextSample();
  assert.deepEqual(checkTerminalFollowup(evidence,summary),summary);
  for(const change of [{group_lead_text_ends:0},{group_text_ends:1},{group_repeated_lead_text_ends:undefined},
    {group_repeated_lead_text_ends:0},{group_text_interiors:0},{tasks:farEndSample().next.tasks}])
    assert.throws(()=>checkTerminalFollowup(evidence,{...summary,...change}));
  const other={...lead,text:'CB',literal_occurrences:1};
  Object.assign(evidence.grouped_terminal_ends[1]!,{continuation:{...step,line:'B8',far_end:{...far,lead_text:other}}});
  const both={...summary,group_line_steps:2,group_lead_text_ends:2,group_far_ends:{...summary.group_far_ends,no_line:2}};
  assert.deepEqual(checkTerminalFollowup(evidence,both),both);
  other.text='ca';
  assert.throws(()=>checkTerminalFollowup(evidence,both));
});

test('first-lead text is withheld for elbows, role collisions and competing claims',()=>{
  for(const change of [{scope:'group_text_anchor'},{text:'b7'},{text:'D6'},{text:'0CA'},{write_authorized:true},
    {electrical_verified:true},{wire_number_verified:true},{rotation:90},{value:'PRIVATE'}]) {
    const {lead,evidence,summary}=leadTextSample();
    Object.assign(lead,change);
    assert.throws(()=>checkTerminalFollowup(evidence,summary));
  }
  const {evidence,step,summary,far}=leadTextSample();
  step.turn='elbow';
  assert.throws(()=>checkTerminalFollowup(evidence,{...summary,group_line_elbows:1}));
  step.turn='straight';
  Object.assign(far,{nearby_text:{...anchorSample().near,text:'DC'}});
  const next=anchorSample().summary;
  const tasks=[...next.tasks.slice(0,5),'check_group_text_context',...next.tasks.slice(5)];
  assert.throws(()=>checkTerminalFollowup(evidence,{...summary,...next,tasks}));
});

test('an interior line is a reference to an observed middle segment, never a free handle',()=>{
  const {evidence,step,far,summary}=anchorSample();
  Object.assign(far,{interior_line:'c8'});
  const other=spanSample().far;
  Object.assign(evidence.grouped_terminal_ends[1]!,{continuation:{...step,line:'B8',far_end:other}});
  const tasks=[...summary.tasks.slice(0,4),'check_group_profile_spans','check_group_text_anchors',
    'check_group_text_context',...summary.tasks.slice(5)];
  const both={...summary,tasks,group_line_steps:2,group_text_interiors:1,group_profile_spans:1,
    group_transverse_spans:0,group_far_ends:{...summary.group_far_ends,profile_change:1}};
  assert.deepEqual(checkTerminalFollowup(evidence,both),both);
  for(const change of [{group_text_interiors:undefined},{group_text_interiors:2},{tasks:tasks.toReversed()}])
    assert.throws(()=>checkTerminalFollowup(evidence,{...both,...change}));
  for(const interior_line of ['C7','C9','B8','CA','0C8']) {
    Object.assign(far,{interior_line});
    assert.throws(()=>checkTerminalFollowup(evidence,both));
  }
});

function repeatSample() {
  const {evidence,lead,summary,step}=leadTextSample();
  lead.literal_occurrences=3;
  const sample=anchorSample();
  sample.near.text='CB';
  Object.assign(evidence.grouped_terminal_ends[2]!,{continuation:{...step,line:'B8',far_end:sample.far}});
  const hit={point:'D3',text:'DA',anchor:'align',line_direction:'up',rotation:180};
  const repeat={scope:'group_text_repeat',anchors:['ca'],additional:[hit],unmatched:['FA'],
    wire_number_verified:false,electrical_verified:false,write_authorized:false};
  const input={...evidence,group_text_repeats:[repeat]};
  const tasks=[...summary.tasks.slice(0,4),'check_group_text_anchors','check_group_text_context',
    'compare_group_text_repeats',...summary.tasks.slice(5)];
  const counts={...sample.summary,...summary,tasks,group_line_steps:2,group_text_repeats:1,
    group_additional_lead_texts:1,group_unmatched_texts:1,group_far_ends:{...summary.group_far_ends,no_line:2}};
  return {input,repeat,counts,hit,lead};
}

test('repeat reviews compare distinct groups, count all text and leave unmatched labels unassigned',()=>{
  const {input,repeat,counts,lead}=repeatSample();
  assert.deepEqual(checkTerminalFollowup(input,counts),counts);
  for(const change of [{group_text_repeats:2},{group_additional_lead_texts:2},{group_unmatched_texts:undefined},
    {group_unmatched_texts:0},{tasks:counts.tasks.filter(t=>t!=='compare_group_text_repeats')}])
    assert.throws(()=>checkTerminalFollowup(input,{...counts,...change}));
  lead.literal_occurrences=2;
  repeat.unmatched=[];
  assert.deepEqual(checkTerminalFollowup(input,{...counts,group_unmatched_texts:0}),{...counts,group_unmatched_texts:0});
  const ends=input.grouped_terminal_ends;
  Object.assign(ends[2]!,{device_text:'F2',group:'F1',stroke:'F5'});
  assert.throws(()=>checkTerminalFollowup(input,{...counts,terminal_device_groups:1,group_unmatched_texts:0}));
});

test('repeat review rejects a missing source, role collision, duplicate ownership or hidden label',()=>{
  for (const change of [{anchors:[]},{anchors:['CB']},{anchors:['0CA']},{anchors:['D3']},{unmatched:['B8']},
    {unmatched:['dA']},{unmatched:['cA']},{unmatched:[]},{unmatched:['FA','BA']},{scope:'other'},
    {wire_number_verified:true},{electrical_verified:true},{write_authorized:true},{value:'PRIVATE'}]) {
    const {input,counts,repeat}=repeatSample();
    Object.assign(repeat,change);
    assert.throws(()=>checkTerminalFollowup(input,counts));
  }
  for(const change of [{point:'F3'},{point:'E3'},{point:'E4'},{point:'00D3'},{text:'ca'},{text:'CB'},
    {text:'b8'},{rotation:90},{line_direction:'down'},{anchor:'left'},{value:'PRIVATE'}]) {
    const {input,counts,hit}=repeatSample();
    Object.assign(hit,change);
    assert.throws(()=>checkTerminalFollowup(input,counts));
  }
  const {input,repeat,counts,lead,hit}=repeatSample();
  lead.literal_occurrences=4;
  repeat.additional.push({...hit,text:'DD'});
  assert.throws(()=>checkTerminalFollowup(input,{...counts,group_additional_lead_texts:2}));
  const bare={rows:[],unresolved:[],multi_stem_paths:[],group_text_repeats:[repeat]};
  assert.throws(()=>checkTerminalFollowup(bare,undefined));
});

function pointSample() {
  const {input,counts}=repeatSample();
  const first={point:'70',terminal_text:'71',stroke:'F5',line:'72',side:'start'};
  const second={...first,point:'80',terminal_text:'81',line:'82',side:'end'};
  const conflict={scope:'group_point_conflict',group:'f1',text:'fa',near_point:'70',step_line:'73',
    positions:[first,second],device_identity_verified:false,wire_number_verified:false,
    electrical_verified:false,write_authorized:false};
  const value={...input,group_point_conflicts:[conflict]};
  const tasks=counts.tasks.flatMap(t=>t==='compare_group_text_repeats'?[t,'check_group_point_conflicts']:[t]);
  const next={...counts,tasks,group_point_conflicts:1};
  return {value,conflict,first,second,next};
}

test('a point conflict reuses one unmatched label and two known outlines without resolving it',()=>{
  const {value,conflict,first,next}=pointSample();
  assert.deepEqual(checkTerminalFollowup(value,next),next);
  conflict.positions.reverse();
  assert.deepEqual(checkTerminalFollowup(value,next),next);
  for (const change of [{group_unmatched_texts:0},{group_point_conflicts:undefined},{group_point_conflicts:2},
    {grouped_terminal_ends:5},{tasks:next.tasks.filter(t=>t!=='check_group_point_conflicts')}])
    assert.throws(()=>checkTerminalFollowup(value,{...next,...change}));
  assert.throws(()=>checkTerminalFollowup({...value,group_text_repeats:undefined},next));
  value.group_point_conflicts.push({...conflict,near_point:'90',step_line:'93',
    positions:[{...first,point:'90',terminal_text:'91',line:'92'},{...first,point:'A0',terminal_text:'A1',line:'A2'}]});
  assert.throws(()=>checkTerminalFollowup(value,{...next,group_point_conflicts:2}));
});

test('point conflict rejects identity collisions, foreign groups and disclosure',()=>{
  for(const change of [{text:'CA'},{text:'CB'},{text:'DA'},{text:'B0'},{group:'CC1'},{group:'00F1'},
    {near_point:'F3'},{step_line:'B7'},{step_line:'72'},{positions:[]},{positions:[pointSample().first]},
    {wire_number_verified:true},{electrical_verified:true},{device_identity_verified:true},
    {write_authorized:true},{slot:'PRIVATE'},{scope:'group_text_repeat'}]) {
    const {value,next,conflict}=pointSample();
    Object.assign(conflict,change);
    assert.throws(()=>checkTerminalFollowup(value,next));
  }
  for (const change of [{point:'70'},{point:'f3'},{point:'AABB',value:'PRIVATE'},{line:'72'},{line:'F6'},
    {line:'73'},{line:'CA'},{terminal_text:'F4'},{terminal_text:'DA'},{side:'middle'},{stroke:'ab'},{stroke:'D5'}]){
    const {value,next,second}=pointSample();
    Object.assign(second,change);
    assert.throws(()=>checkTerminalFollowup(value,next));
  }
});

function conflictTraceSample() {
  const {value,conflict,next}=pointSample();
  const trace={scope:'group_conflict_trace',point:'80',step_line:'600',near_line:'601',
    spans:[{middle:'602',opposite:'603'},{bridge:'604',middle:'605',opposite:'606'}],
    stop:'near_perpendicular',electrical_verified:false,wire_number_verified:false,write_authorized:false};
  Object.assign(conflict,{other_trace:trace});
  return {value,trace,counts:{...next,group_conflict_traces:1,group_conflict_spans:2,
    tasks:next.tasks.flatMap(t=>t==='check_group_point_conflicts'?[t,'check_group_trace_gaps']:[t])}};
}

test('the opposite lead stops before a perpendicular line and only publishes aggregate counts',()=>{
  const {value,counts,trace}=conflictTraceSample();
  assert.deepEqual(checkTerminalFollowup(value,counts),counts);
  value.group_point_conflicts[0]!.positions.reverse();
  assert.deepEqual(checkTerminalFollowup(value,counts),counts);
  for (const change of [{group_conflict_traces:2},{group_conflict_spans:undefined},{group_conflict_spans:1},
    {group_conflict_traces:undefined},{tasks:counts.tasks.filter(t=>t!=='check_group_trace_gaps')}])
    assert.throws(()=>checkTerminalFollowup(value,{...counts,...change}));
  trace.spans.pop();
  assert.deepEqual(checkTerminalFollowup(value,{...counts,group_conflict_spans:1}),
    {...counts,group_conflict_spans:1});
  for (let n=1;n<=8;n++) trace.spans.push({bridge:'7'+n+'1',middle:'7'+n+'2',opposite:'7'+n+'3'});
  assert.throws(()=>checkTerminalFollowup(value,{...counts,group_conflict_spans:9}));
  trace.spans.pop();
  assert.doesNotThrow(()=>checkTerminalFollowup(value,{...counts,group_conflict_spans:8}));
});

test('trace identity, order, role isolation and no-write boundary are mandatory',()=>{
  for (const change of [{scope:'group_point_conflict'},{point:'70'},{point:'600'},{point:'F3'},
    {step_line:'73'},{step_line:'72'},{step_line:'80'},{near_line:'FA'},{near_line:'F5'},{near_line:'600'},
    {near_line:'606'},{step_line:'604'},{near_line:'0601'},{stop:'connected'},{wire_number_verified:true},
    {electrical_verified:true},{write_authorized:true},{source:'PRIVATE'},{spans:[]}]) {
    const {trace,value,counts}=conflictTraceSample();
    Object.assign(trace,change);
    assert.throws(()=>checkTerminalFollowup(value,counts));
  }
  for(const change of [{bridge:undefined},{bridge:'600'},{bridge:'F4'},{opposite:'603'},{middle:'605',opposite:'605'},
    {terminal:'PRIVATE'},{middle:'71'},{middle:'606'}]) {
    const {trace,value,counts}=conflictTraceSample();
    Object.assign(trace.spans[1]!,change);
    assert.throws(()=>checkTerminalFollowup(value,counts));
  }
  const {trace,value,counts}=conflictTraceSample();
  trace.spans.reverse();
  assert.throws(()=>checkTerminalFollowup(value,counts));
});

function branchSample(n=1) {
  const {value,counts,trace}=conflictTraceSample();
  const branch={scope:'group_separate_branch',lines:Array.from({length:3*n+1},(_,i)=>'D1'+(i+100)),
    other_arms:['D2A','D2B','D2C'],hatch:'D2D',gap_crossed:false,wire_number_verified:false,
    electrical_verified:false,write_authorized:false};
  Object.assign(trace,{separate_branch:branch});
  const updated={...counts,group_separate_branches:1,group_separate_lines:1+branch.lines.length,
    tasks:counts.tasks.flatMap(t=>t==='check_group_trace_gaps'?[t,'check_group_branch_legend']:[t])};
  return {value,branch,updated};
}

test('a separate branch counts the approach once and omits the other three arms from its length',()=>{
  for (const n of [1,12,16]) {
    const {value,updated}=branchSample(n);
    assert.deepEqual(checkTerminalFollowup(value,updated),updated);
    for(const change of [{group_separate_branches:undefined},{group_separate_lines:undefined},
      {group_separate_lines:3*n+1},{group_separate_lines:3*n+5},{group_separate_branches:2},
      {tasks:updated.tasks.filter(t=>t!=='check_group_branch_legend')}])
      assert.throws(()=>checkTerminalFollowup(value,{...updated,...change}));
  }
  for (const n of [0,17]) {
    const {value,updated}=branchSample(n);
    assert.throws(()=>checkTerminalFollowup(value,updated));
  }
});

test('a branch cannot bridge the gap, disclose data or reuse any prior drawing role',()=>{
  for (const change of [{scope:'group_conflict_trace'},{gap_crossed:true},{wire_number_verified:true},
    {electrical_verified:true},{write_authorized:true},{point:'PRIVATE'},{other_arms:['1','2']},
    {other_arms:['D2A','D2B','D2A']},{other_arms:['D2A','D2B','601']},
    {hatch:'D2A'},{hatch:'600'},{hatch:'604'},{hatch:'70'},{hatch:'F5'},{hatch:'D1100'},
    {lines:['D1100','D1101','D1102','D1103','D1104']},
    ...['D1100','D2D','D2A','601','602','73','72','FA'].map(h=>({lines:['D1100','D1101','D1102',h]}))]) {
    const {value,branch,updated}=branchSample();
    Object.assign(branch,change);
    assert.throws(()=>checkTerminalFollowup(value,{...updated,group_separate_lines:1+branch.lines.length}));
  }
});

function secondarySample(sizes=[5,2,2]) {
  const {value,branch,updated}=branchSample(12);
  const crossings=branch.other_arms.map((arm,i)=>({
    arm,lines:Array.from({length:sizes[i]!},(_,j)=>'EC'+i+(100+j)),
    other_arms:['ED'+i+'A','ED'+i+'B','ED'+i+'C'],
  }));
  const secondary={scope:'group_secondary_crossings',crossings,same_fill_observed:false,
    gap_crossed:false,wire_number_verified:false,electrical_verified:false,write_authorized:false};
  Object.assign(branch,{secondary});
  const counts={...updated,group_secondary_crossings:3,group_secondary_lines:sizes.reduce((a,b)=>a+b,0),
    tasks:updated.tasks.flatMap(t=>t==='check_group_branch_legend'?[t,'check_group_crossing_symbols']:[t])};
  return {value,secondary,counts};
}

test('secondary crossings count new approach lines and require complete three-way evidence',()=>{
  for (const sizes of [[2,2,2],[5,2,2],[23,23,23]]) {
    const {value,counts}=secondarySample(sizes);
    assert.deepEqual(checkTerminalFollowup(value,counts),counts);
    for(const change of [{group_secondary_crossings:undefined},{group_secondary_lines:undefined},
      {group_secondary_crossings:2},{group_secondary_lines:counts.group_secondary_lines+3},
      {tasks:counts.tasks.filter(t=>t!=='check_group_crossing_symbols')}])
      assert.throws(()=>checkTerminalFollowup(value,{...counts,...change}));
  }
  for (const n of [0,1,3,4,24,26]) {
    const {value,counts}=secondarySample([2,n,2]);
    assert.throws(()=>checkTerminalFollowup(value,counts));
  }
});

test('secondary traces preserve arm order, unique ownership and the original review boundary',()=>{
  for(const change of [{scope:'other'},{same_fill_observed:true},{gap_crossed:true},
    {wire_number_verified:true},{electrical_verified:true},{write_authorized:true},{text:'PRIVATE'},
    {crossings:[]},{same_fill_observed:undefined}]) {
    const {value,secondary,counts}=secondarySample();
    Object.assign(secondary,change);
    assert.throws(()=>checkTerminalFollowup(value,counts));
  }
  for(const change of [{arm:'D2A'},{arm:'ED0B'},{other_arms:['EF','ED']},{text:'PRIVATE'},
    ...['601','D2D','D2B','D1100','EC0100','EC2100','ED2A','ED0A','EC1100']
      .flatMap(id=>[{lines:['EC1100',id]},{other_arms:['ED1B',id,'ED1C']}]),
    {lines:['EC1100','ED1B']},{other_arms:['ED1B','ED1B','ED1C']}]) {
    const {value,secondary,counts}=secondarySample();
    Object.assign(secondary.crossings[1]!,change);
    assert.throws(()=>checkTerminalFollowup(value,counts));
  }
  const {value,secondary,counts}=secondarySample();
  secondary.crossings.reverse();
  assert.throws(()=>checkTerminalFollowup(value,counts));
});

function forwardSample(fills=[false,true,true],arms=[3,2,3]) {
  const {value,secondary,counts}=secondarySample();
  const stops=secondary.crossings.map((crossing,i)=>({
    arm:crossing.other_arms[i],lines:['AE'+i+'0','AE'+i+'1'],
    other_arms:Array.from({length:arms[i]!},(_,n)=>'AF'+i+n),
    same_fill_observed:fills[i],...(fills[i] && {hatch:'AB'+i}),
  }));
  const forward={scope:'group_forward_stops',stops,gap_crossed:false,wire_number_verified:false,
    electrical_verified:false,write_authorized:false};
  Object.assign(secondary,{forward});
  const summary={...counts,group_forward_stops:3,group_forward_fills:fills.filter(Boolean).length,
    group_forward_three_arms:arms.filter(n=>n===2).length,
    tasks:counts.tasks.flatMap(t=>t==='check_group_crossing_symbols'?[t,'compare_group_forward_fills']:[t])};
  return {value,summary,forward};
}

test('forward counts distinguish fills from the number of arms, including zero of either',()=>{
  for (const fills of [[false,false,false],[true,true,true],[false,true,true]]) {
    for (const arms of [[3,3,3],[2,2,2],[3,2,3]]) {
      const {value,summary}=forwardSample(fills,arms);
      assert.deepEqual(checkTerminalFollowup(value,summary),summary);
      for (const change of [{group_forward_stops:undefined},{group_forward_three_arms:undefined},
        {group_forward_fills:undefined},{group_forward_stops:2},{group_forward_fills:summary.group_forward_fills+1},
        {group_forward_three_arms:summary.group_forward_three_arms+1},
        {tasks:summary.tasks.filter(t=>t!=='compare_group_forward_fills')}])
        assert.throws(()=>checkTerminalFollowup(value,{...summary,...change}));
    }
  }
});

test('forward evidence requires all three corresponding arms, distinct lines and a hatch exactly for each fill',()=>{
  for (const change of [{scope:'other'},{gap_crossed:true},{wire_number_verified:true},
    {electrical_verified:true},{write_authorized:true},{text:'PRIVATE'},{stops:[]}]) {
    const {value,summary,forward}=forwardSample();
    Object.assign(forward,change);
    assert.throws(()=>checkTerminalFollowup(value,summary));
  }
  for (const change of [{arm:'ED2B'},{arm:'D2B'},{lines:['AE10']},{lines:['AE10','AE11','AE12']},
    {other_arms:['AF10']},{other_arms:['AF10','AF11','AF12','AF13']},{hatch:undefined},{hatch:'AB2'},
    {hatch:'0AB1'},{same_fill_observed:false},{same_fill_observed:undefined},{text:'PRIVATE'},
    ...['D2D','D2A','601','AE01','AF20','EC0100','ED1A','ED1B','AB2','AF10','AE10']
      .flatMap(id=>[{lines:['AE10',id]},{other_arms:['AF10',id]},{hatch:id}])]) {
    const {value,summary,forward}=forwardSample();
    Object.assign(forward.stops[1]!,change);
    assert.throws(()=>checkTerminalFollowup(value,summary));
  }
  const {value,summary,forward}=forwardSample();
  forward.stops.reverse();
  assert.throws(()=>checkTerminalFollowup(value,summary));
  forward.stops.reverse();
  Object.assign(forward.stops[0]!,{hatch:'AB0'});
  assert.throws(()=>checkTerminalFollowup(value,summary));
});

function groupedSymbols() {
  const {grouped_terminal_ends,terminal_device_groups,...base}=groupSample().next;
  const pairs=['71','72'].map(prefix=>({
    scope:'group_symbol_pair',group:prefix+'A',insert:prefix+'B',
    wire_number_verified:false,electrical_verified:false,device_identity_verified:false,write_authorized:false,
    ends:[
      {point:prefix+'1',line:prefix+'2',side:'start',block_line:'FF0',block_side:'end'},
      {point:prefix+'3',line:prefix+'4',side:'start',block_line:'ff0',block_side:'start'},
    ],
  }));
  const evidence={multi_stem_paths:[],rows:[],group_symbol_pairs:pairs,
    unresolved:[{reason:'group_symbol_review',count:2}]};
  const summary={...base,group_symbol_pairs:2,tasks:['check_device_register','check_group_symbol_pairs',
    'verify_endpoints_and_cores','repeat_diagnosis']};
  const failed={rows:[],multi_stem_paths:[],unresolved:[{reason:'group_symbol_unverified'}]};
  const pending={...base,group_symbol_unverified:true,
    tasks:['check_device_source','verify_endpoints_and_cores','repeat_diagnosis']};
  return {evidence,summary,failed,pending};
}

test('symbol observations count pairs without disclosing handles or authorizing a plan',()=>{
  const {evidence,summary,failed,pending}=groupedSymbols();
  assert.deepEqual(checkTerminalFollowup(evidence,summary),summary);
  Object.assign(evidence.group_symbol_pairs[1]!.ends[1]!,{block_line:'FF1',block_side:'end'});
  assert.deepEqual(checkTerminalFollowup(evidence,summary),summary);
  assert.deepEqual(checkTerminalFollowup(failed,pending),pending);
  const [q]=evidence.unresolved,[bad]=failed.unresolved;
  for(const unresolved of [[],[q,q],[q,bad],[bad],[{...q,count:1}],[{...q,count:'2'}],[{...q,label:'hidden'}]])
    assert.throws(()=>checkTerminalFollowup({...evidence,unresolved},summary));
  for(const unresolved of [[bad,bad],[{...bad,count:1}],[q],[bad,q]])
    assert.throws(()=>checkTerminalFollowup({...failed,unresolved},pending));
  for(const change of [{group_symbol_pairs:1},{group_symbol_pairs:undefined},{group_symbol_unverified:true},
    {tasks:summary.tasks.toReversed()},{tasks:summary.tasks.slice(1)},{write_authorized:true}])
    assert.throws(()=>checkTerminalFollowup(evidence,{...summary,...change}));
  assert.throws(()=>checkTerminalFollowup({...evidence,group_symbol_pairs:[]},summary));
  assert.throws(()=>checkTerminalFollowup({...evidence,group_symbol_pairs:undefined},undefined));
  assert.throws(()=>checkTerminalFollowup(failed,undefined));
});

test('symbol instances require two distinct model leads and exclusive endpoint identities',()=>{
  for(const change of [{insert:'72b'},{insert:'71a'},{group:'72a'},{group:'FF0'},{insert:'071B'},
    {scope:'group_xdata_terminal'},{wire_number_verified:true},{write_authorized:true},
    {electrical_verified:true},{device_identity_verified:true},{text:'hidden'},{ends:[]}]) {
    const {evidence,summary}=groupedSymbols();
    Object.assign(evidence.group_symbol_pairs[0]!,change);
    assert.throws(()=>checkTerminalFollowup(evidence,summary));
  }
  for(const change of [{block_side:'start'},{block_line:'721'},{line:'FF0'},{line:'714'},{line:'724'},
    {point:'723'},{point:'712'},{block_line:'0711'},{block_side:'other'},{side:'top'},{label:'hidden'}]) {
    const {evidence,summary}=groupedSymbols();
    Object.assign(evidence.group_symbol_pairs[0]!.ends[0]!,change);
    assert.throws(()=>checkTerminalFollowup(evidence,summary));
  }
  const {evidence,summary}=groupedSymbols();
  const row={contacts:[{circles:['0711'],stems:[['D1']]}]};
  assert.throws(()=>checkTerminalFollowup({...evidence,rows:[row]},summary));
  assert.throws(()=>checkTerminalFollowup({...evidence,rows:[{contacts:[{circles:['D1'],stems:[['0ff0']]}]}]},summary));
  const old=groupSample();
  const joint={...evidence,...old.evidence,unresolved:[...old.evidence.unresolved,...evidence.unresolved]};
  const next={...old.next,...summary,tasks:['check_device_register','check_group_terminals',...summary.tasks.slice(1)]};
  assert.deepEqual(checkTerminalFollowup(joint,next),next);
  for(const id of ['F1','f2','D3','d4','F5','f6']) {
    const changed=structuredClone(joint);
    changed.group_symbol_pairs[0]!.ends[0]!.block_line=id;
    assert.throws(()=>checkTerminalFollowup(changed,next));
  }
});

function frameSample() {
  const {failed,pending}=groupedSymbols();
  function frame(prefix:string) {
    const symbols=['1','2'].map(k=>({
      group:prefix+k+'A',insert:prefix+k+'B',
      ends:[
        {point:prefix+k+'1',line:prefix+k+'2',side:'end',block_line:'FFF1',block_side:'end'},
        {point:prefix+k+'3',line:prefix+k+'4',side:'start',block_line:'FFF2',block_side:'end'},
      ],
    }));
    return {scope:'group_frame_contact',group:prefix+'0',title:prefix+'5',title_state:'blank',
      edges:['1','2','3','4'].map(k=>prefix+k),circle:'FFF3',diagonal:'FFF4',symbols,
      wire_number_verified:false,electrical_verified:false,device_identity_verified:false,write_authorized:false};
  }
  const frames=[frame('81'),frame('82')];
  const question={reason:'group_frame_review',count:frames.length};
  const evidence={...failed,group_frame_contacts:frames,unresolved:[...failed.unresolved,question]};
  const summary={...pending,group_frame_contacts:2,group_frame_symbols:4,
    tasks:['check_device_source','check_device_register','check_group_frame_contacts',...pending.tasks.slice(-2)]};
  return {evidence,summary,frames,question};
}

test('blank frames preserve the source check and do not consume the independent symbol pairs',()=>{
  const {evidence,summary,frames,question}=frameSample();
  assert.deepEqual(checkTerminalFollowup(evidence,summary),summary);
  const old=groupedSymbols();
  const both={...old.evidence,group_frame_contacts:frames,unresolved:[...old.evidence.unresolved,question]};
  const next={...old.summary,group_frame_contacts:2,group_frame_symbols:4,
    tasks:['check_device_register','check_group_symbol_pairs',...summary.tasks.slice(2)]};
  assert.deepEqual(checkTerminalFollowup(both,next),next);
  assert.throws(()=>checkTerminalFollowup(both,{...next,tasks:summary.tasks}));
  for(const edit of [{group_frame_symbols:2},{group_frame_symbols:undefined},{group_frame_contacts:4},
    {group_frame_contacts:undefined},{tasks:summary.tasks.slice(1)},{group_symbol_unverified:undefined},
    {device_identity_verified:true},{write_authorized:true},{title:'PRIVATE'}])
    assert.throws(()=>checkTerminalFollowup(evidence,{...summary,...edit}));
  const [failure]=evidence.unresolved;
  for(const unresolved of [[failure],[failure,question,question],[failure,{...question,count:4}],
    [failure,{...question,count:'2'}],[failure,{...question,identifier:'PRIVATE'}]])
    assert.throws(()=>checkTerminalFollowup({...evidence,unresolved},summary));
  const {group_symbol_unverified,...rest}=summary;
  assert.throws(()=>checkTerminalFollowup({...evidence,unresolved:[question]},{...rest,tasks:rest.tasks.slice(1)}));
  assert.throws(()=>checkTerminalFollowup({...evidence,group_frame_contacts:undefined},summary));
  frames[0]!.diagonal='ff0';
  assert.throws(()=>checkTerminalFollowup(both,next));
});

test('frame placements share the entire definition or none of it, never model handles',()=>{
  const {evidence,summary,frames}=frameSample();
  const second=frames[1]!;
  second.circle='ffe3';
  assert.throws(()=>checkTerminalFollowup(evidence,summary));
  second.diagonal='ffe4';
  for(const s of second.symbols) {
    s.ends[0]!.block_line='FFE1';
    s.ends[1]!.block_line='FFE2';
  }
  assert.deepEqual(checkTerminalFollowup(evidence,summary),summary);
  for(const edit of [{title_state:'known'},{title:'810'},{title:'FFF1'},{title:'811a'},
    {group:'820'},{edges:['811','812','813','811']},{edges:['811','812','813']},
    {diagonal:'fff3'},{circle:'8111'},{circle:'FFE3'},{symbols:[second.symbols[0]]},
    {symbols:Array(65).fill(second.symbols[0])},{wire_number_verified:true},{device_identity_verified:true},
    {write_authorized:true},{electrical_verified:true},{title_text:'PRIVATE'}]) {
    const copy=structuredClone(evidence);
    Object.assign(copy.group_frame_contacts[0]!,edit);
    assert.throws(()=>checkTerminalFollowup(copy,summary));
  }
  for(const edit of [{block_line:'FFF2'},{block_side:'start'},{line:'FFF3'},{line:'8112'},{line:'8124'},
    {point:'812a'},{point:'815'},{point:'08122'},{point:'8123'},{side:'inside'},{label:'PRIVATE'}]) {
    const copy=structuredClone(evidence);
    Object.assign(copy.group_frame_contacts[0]!.symbols[1]!.ends[0]!,edit);
    assert.throws(()=>checkTerminalFollowup(copy,summary));
  }
  for(const s of frames[0]!.symbols)s.ends[0]!.block_line='FFF2';
  assert.throws(()=>checkTerminalFollowup(evidence,summary));
});

function frameJunctions() {
  const {evidence,summary}=groupedSymbols();
  const {frames,question}=frameSample();
  // Only the first frame is covered. One north arm refers to the other
  // endpoint of an independently observed symbol lead.
  const symbols=frames[0]!.symbols.map((s,i)=>{
    const arm=(k:number)=>({line:'C'+(i+1)+k,side:'end'});
    const steps=Array.from({length:3*(i+1)},(_,j)=>({...arm(j),profile:j%3===1?'alternate':'base'}));
    return {...s,outer_junction:{scope:'frame_outer_junction',steps,east:arm(7),west:arm(8),
      north:i===0?{line:'712',side:'end',symbol_point:'711'}:arm(9),
      device_identity_verified:false,wire_number_verified:false,electrical_verified:false,write_authorized:false}};
  });
  const source={...evidence,group_frame_contacts:[{...frames[0]!,symbols},frames[1]!],
    unresolved:[...evidence.unresolved,question]};
  const report={...summary,group_frame_contacts:2,group_frame_symbols:4,
    group_frame_outer_junctions:2,group_frame_outer_steps:9,group_frame_outer_reused:1,
    tasks:[...summary.tasks.slice(0,2),'check_group_frame_contacts','check_frame_outer_junctions',
      ...summary.tasks.slice(2)]};
  return {source,report,symbols};
}

test('a full frame can refer back to the far end of one previously counted lead',()=>{
  const {source,report,symbols}=frameJunctions();
  assert.deepEqual(checkTerminalFollowup(source,report),report);
  assert.doesNotMatch(JSON.stringify(report),/symbol_point|712|junctions.*line"/);
  const summary={...report,group_frame_outer_reused:0};
  assert.throws(()=>checkTerminalFollowup(source,summary));
  symbols[0]!.outer_junction.north={line:'C19',side:'start'};
  assert.deepEqual(checkTerminalFollowup(source,summary),summary);
  for(const edit of [{group_frame_outer_reused:undefined},{group_frame_outer_steps:11},
    {group_frame_outer_junctions:4},{tasks:report.tasks.toReversed()},
    {tasks:report.tasks.filter(t=>t!=='check_frame_outer_junctions')}])
    assert.throws(()=>checkTerminalFollowup(source,{...summary,...edit}));
  // Omitting a whole frame preserves legacy evidence. A partial one is invalid even with matching counts.
  Object.assign(symbols[1]!,{outer_junction:undefined});
  assert.throws(()=>checkTerminalFollowup(source,{...summary,group_frame_outer_steps:3,group_frame_outer_junctions:1}));
});

test('outer arms, step profiles and references cannot change roles or authorize connections',()=>{
  const {symbols}=frameJunctions();
  const j=symbols[0]!.outer_junction;
  for(const change of [
    {scope:'junction'},{north:{...j.north,line:'714'}},{north:{...j.north,symbol_point:'713'}},
    {north:{...j.north,side:'start'}},{north:{...j.north,symbol_point:'0711'}},
    {east:j.north},{east:j.west},{east:{...j.east,symbol_point:'711'}},{west:{...j.west,side:'left'}},
    {steps:j.steps.toSpliced(0,1)},{steps:[]},{steps:j.steps.toSpliced(0,1,{...j.steps[0]!,profile:'alternate'})},
    {steps:j.steps.toSpliced(1,1,{...j.steps[1]!,profile:'base'})},{steps:j.steps.toSpliced(2,1,j.steps[0]!)},
    {steps:Array.from({length:66},(_,i)=>({...j.steps[i%3]!,line:(0xD00+i).toString(16)}))},
    {electrical_verified:true},{device_identity_verified:true},{write_authorized:true},
    {wire_number_verified:true},{text:'PRIVATE'},
    ...['712','FF0','FFF4','FFF3','815','821','8122','c22','C17','C29','08111'].map(line=>({west:{...j.west,line}})),
  ]) {
    const sample=frameJunctions();
    Object.assign(sample.symbols[0]!.outer_junction,change);
    assert.throws(()=>checkTerminalFollowup(sample.source,sample.report));
  }
  const twice=frameJunctions();
  twice.symbols[1]!.outer_junction.north=j.north;
  assert.throws(()=>checkTerminalFollowup(twice.source,{...twice.report,group_frame_outer_reused:2}));
  const {source,report}=frameJunctions();
  const row={contacts:[{circles:['D1'],stems:[['0c22']]}]};
  assert.throws(()=>checkTerminalFollowup({...source,rows:[row]},report));
});

function northLabelSample() {
  const {symbols,source,report}=frameJunctions();
  const label={
    scope:'frame_north_label',group:'D01',insert:'D02',title:'D03',block_line:'ff0',
    upper:{point:'D04',line:'D05',side:'end',block_side:'end'},
    lower:{point:'D06',block_side:'start'},device_identity_verified:false,wire_number_verified:false,
    electrical_verified:false,write_authorized:false,
  };
  const node=symbols[1]!.outer_junction;
  Object.assign(node.north,{label_group:label});
  const tasks=report.tasks.toSpliced(report.tasks.indexOf('check_frame_outer_junctions')+1,0,'check_frame_north_labels');
  return {source,report:{...report,group_frame_north_labels:1,tasks},node,label,symbols};
}

test('north labels share a paired definition and retain the parent lead without disclosing identifiers',()=>{
  const {source,report,label,symbols}=northLabelSample();
  assert.deepEqual(checkTerminalFollowup(source,report),report);
  assert.doesNotMatch(JSON.stringify(report),/D0[1-6]|block_line|title|label_group/);
  for(const change of [{group_frame_north_labels:0},{group_frame_north_labels:undefined},
    {group_frame_north_labels:2},{group_frame_outer_reused:2},
    {tasks:report.tasks.filter(t=>t!=='check_frame_north_labels')},{tasks:report.tasks.toReversed()}])
    assert.throws(()=>checkTerminalFollowup(source,{...report,...change}));
  const other=symbols[0]!.outer_junction;
  Object.assign(other.north,{label_group:{...label,
    group:'E01',insert:'E02',title:'E03',upper:{point:'E04',line:'E05',side:'start',block_side:'end'},
    lower:{point:'E06',block_side:'start'}}});
  const two={...report,group_frame_north_labels:2};
  assert.throws(()=>checkTerminalFollowup(source,two)); // Cannot use both reference forms.
  Reflect.deleteProperty(other.north,'symbol_point');
  other.north.line='C19';
  assert.deepEqual(checkTerminalFollowup(source,{...two,group_frame_outer_reused:0}),
    {...two,group_frame_outer_reused:0});
});

test('north label claims require one ordered two-ended definition and five new model identities',()=>{
  const base=northLabelSample().label;
  for (const change of [
    {group:'810'},{title:'d01'},{insert:'D03'},{group:'D06'},{block_line:'FFF1'},{block_line:'FF1'},
    {block_line:'0FF0'},{block_line:'712'},{text:'PRIVATE'},{scope:'group_symbol_pair'},
    {electrical_verified:true},{device_identity_verified:true},{write_authorized:true},{wire_number_verified:true},
    ...[{line:'712'},{line:'c29'},{line:'c27'},{point:'D06'},{point:'711'},{line:'D04'},
      {side:'up'},{block_side:'start'},{text:'PRIVATE'}].map(edit=>({upper:{...base.upper,...edit}})),
    ...[{point:'0D06'},{point:'D05'},{block_side:'end'},{line:'C29'},{side:'end'}].map(edit=>
      ({lower:{...base.lower,...edit}})),
  ]) {
    const {source,report,label}=northLabelSample();
    Object.assign(label,change);
    assert.throws(()=>checkTerminalFollowup(source,report));
  }
  for(const change of ['wrong-order','no-dual-use','mixed'] as const) {
    const {source,report}=northLabelSample();
    for(const [i,pair] of source.group_symbol_pairs.entries()){
      if(change==='wrong-order')pair.ends.reverse();
      else if(change==='no-dual-use'||i===0)pair.ends[1]!.block_line='FF1';
    }
    assert.throws(()=>checkTerminalFollowup(source,report));
  }
});

function sidePathSample() {
  const {node,label,source,report}=northLabelSample();
  const arm=(line:string)=>({line,side:'start'});
  const leg=(offset:number)=>['base','alternate','base'].map((profile,i)=>
    ({...arm((0xE40+offset+i).toString(16)),profile}));
  const steps=leg(6);
  steps[2]!.line=node.east.line.toLowerCase();
  const legs=[
    {direction:'east',steps:leg(0),north:arm('E50'),west:arm('E51')},
    {direction:'south',steps:leg(3),north:arm('E52'),east:arm('E53')},
    {direction:'west',steps,east:arm('E54'),south:arm('E55')},
  ];
  const path={scope:'frame_side_path',legs,device_identity_verified:false,wire_number_verified:false,
    electrical_verified:false,write_authorized:false};
  Object.assign(label.upper,{side_path:path});
  const tasks=report.tasks.toSpliced(report.tasks.indexOf('check_frame_north_labels')+1,0,'check_frame_side_paths');
  return {source,node,label,path,legacy:report,expected:{...report,tasks,group_frame_side_paths:1,
    group_frame_side_steps:9,group_frame_side_arms:6}};
}

test('a side path counts the return step once and keeps the original frame evidence private',()=>{
  const {source,node,path,label,legacy,expected}=sidePathSample();
  const actual=checkTerminalFollowup(source,expected);
  assert.deepEqual(actual,expected);
  assert.doesNotMatch(JSON.stringify(actual),/side_path"|legs|C27|E5[0-5]|direction|north_group/);
  assert.equal(actual.write_authorized,false);
  const end=path.legs[2]!.steps[2]!;
  node.east.side='start';
  end.side='end';
  assert.deepEqual(checkTerminalFollowup(source,expected),expected);
  for(const edit of [{group_frame_side_steps:8},{group_frame_side_paths:0},{group_frame_side_arms:5},
    {group_frame_side_arms:undefined},{tasks:legacy.tasks},{tasks:expected.tasks.toReversed()}])
    assert.throws(()=>checkTerminalFollowup(source,{...expected,...edit}));
  Reflect.deleteProperty(label.upper,'side_path');
  assert.throws(()=>checkTerminalFollowup(source,expected));
  assert.deepEqual(checkTerminalFollowup(source,legacy),legacy);
});

test('side path requires all three legs with ordered profiles, six other arms and one opposite east return',()=>{
  const sample=sidePathSample();
  const [a,b,c]=sample.path.legs;
  const back=c!.steps[2]!;
  const west=(edit:object)=>[a,b,{...c,...edit}];
  for(const change of [
    {scope:'other'},{location:'private'},{write_authorized:true},{electrical_verified:true},
    {wire_number_verified:true},{device_identity_verified:true},{legs:[a,b]},{legs:[a,b,c,c]},
    {legs:[c,b,a]},{legs:[a,a,c]},{legs:[a,{...b,direction:'east'},c]},
    {legs:west({steps:c!.steps.toReversed()})},{legs:west({east:undefined})},
    {legs:west({south:{...c!.south,side:'left'}})},{legs:west({north:c!.east})},
    {legs:west({steps:[...c!.steps,back]})},{legs:west({steps:c!.steps.slice(1)})},
    {legs:west({steps:c!.steps.toSpliced(1,1,{...c!.steps[1]!,profile:'base'})})},
    ...[{line:'E48'},{line:'C17'},{line:'C28'},{side:'end'},{profile:'alternate'}]
      .map(edit=>({legs:west({steps:c!.steps.toSpliced(2,1,{...back,...edit})})})),
  ]){
    const {source,path,expected}=sidePathSample();
    Object.assign(path,change);
    assert.throws(()=>checkTerminalFollowup(source,expected));
  }
});

test('a side path cannot borrow handles from its label, earlier roles, return line or another arm',()=>{
  for (const line of ['C17','c27','C29','D01','D03','d04','D05','D06','711','ff0','FFF1','E40','e44','E50','E54','0E41']) {
    for (const step of [true,false]) {
      const {path,source,expected}=sidePathSample();
      const row=step?path.legs[2]!.steps[1]!:path.legs[1]!.north!;
      row.line=line;
      assert.throws(()=>checkTerminalFollowup(source,expected),line);
    }
  }
});
