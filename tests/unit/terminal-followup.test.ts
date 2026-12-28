import assert from 'node:assert/strict';
import { pathToFileURL } from 'node:url';
import { resolve } from 'node:path';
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
