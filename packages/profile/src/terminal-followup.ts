import { isDeepStrictEqual } from 'node:util';
import { z } from 'zod';

// Compare handle identities, including legacy zero-padded hex spellings.
const hexId=z.string().regex(/^[0-9A-F]{1,16}$/i).refine(v=>!/^0+$/.test(v)).toUpperCase();
const id=hexId.transform(v=>v.replace(/^0+/,''));
const flags={electrical_verified:z.literal(false),device_identity_verified:z.literal(false),write_authorized:z.literal(false)};
const chain=z.array(id).min(1).max(16);
const clue=z.strictObject({
  path:z.array(id).min(1).max(8),attribute:id,entity:id,
  kind:z.enum(['base','block_line_end']),occurrences:z.int().positive(),
  tag:z.string().min(1),value:z.string().min(1),
  distance:z.number().nonnegative(),tolerance:z.number().positive().max(1e-6),
}).refine(c=>c.distance<=c.tolerance && (c.kind!=='base' || c.entity===c.path.at(-1)));
const path=z.strictObject({
  lines:chain,stop:z.enum(['end','loop','overlap','limit','layer_change','branch','contact_review']),
  tip:z.tuple([z.number(),z.number()]).nullable().optional(),
  device_scan_incomplete:z.literal(true).optional(),
  device_clues:z.array(clue),
});
const lateral=z.strictObject({
  line:id,lines:chain,side:z.enum(['start','end']),radial_error_ratio:z.number().min(0).max(1e-7),
});
const event=z.union([
  z.strictObject({part:z.literal('circle'),line:id,same_layer:z.boolean(),
    relation:z.enum(['crosses_disk','enters_disk','inside_disk','rim_touch'])}),
  z.strictObject({part:z.enum(['diameter','vertical']),line:id,other:id,same_layer:z.boolean(),
    relation:z.enum(['stem_endpoint_inside','other_endpoint_inside','collinear_overlap','interior_crossing'])}),
  z.strictObject({part:z.literal('vertical'),line:id,
    relation:z.enum(['branch','layer_change','loop','overlap','limit'])}),
]);
const pair=z.strictObject({
  ...flags,scope:z.literal('repeated_lateral_geometry'),peer_count:z.int().min(2),side:z.enum(['left','right']),
  paths:z.tuple([lateral,lateral]),diameter_line:id.optional(),
  line_context:z.strictObject({scope:z.literal('visible_planar_model_lines'),vertical_lines:z.tuple([id,id]),
    status:z.enum(['observed','review']),events:z.array(event).max(64),write_authorized:z.literal(false)}),
});
const observation=z.strictObject({
  ...flags,marker:id,paths:z.array(path).min(2),scope:z.literal('line_endpoint_observations'),
  lateral_pair:pair.optional(),
});
const side=z.enum(['start','end']);
const ratio=z.number().positive().lt(1);
const taper=z.strictObject({
  ...flags,scope:z.literal('coincident_taper_geometry'),polyline:id,tip_side:side,other_side:side,
  peer_count:z.int().min(2),length_ratio:ratio,width_ratio:ratio,
});
const pointerId=hexId.refine(v=>v[0]!=='0');
const deviceWire=z.strictObject({
  ...flags,scope:z.literal('attribute_wire_pointer'),insert:pointerId,tag_attribute:pointerId,
  locator:pointerId,locator_tag:z.enum(['X4TERM01','X1TERM02']),terminal_attribute:pointerId,
  line:pointerId,side,wire_insert:pointerId,wire_attribute:pointerId,wire_occurrences:z.int().min(1).max(100000),
});
const wireContact=z.strictObject({
  ...flags,scope:z.literal('same_pointer_line_geometry'),line:pointerId,far_side:side,
  other:pointerId,other_side:z.enum(['start','end','interior']),wire_insert:pointerId,
});
const roundFill=z.strictObject({
  scope:z.literal('solid_hatch_center'),hatch:pointerId,arms:z.union([z.literal(3),z.literal(4)]),
  other_layer:z.literal(true),grouped:z.literal(false),wire_number_verified:z.literal(false),
  electrical_verified:z.literal(false),write_authorized:z.literal(false),
});
const profileSpan=z.strictObject({
  scope:z.literal('group_profile_span'),middle:pointerId,opposite:pointerId,
  transverse_arms:z.union([z.literal(0),z.literal(2)]),wire_number_verified:z.literal(false),
  electrical_verified:z.literal(false),write_authorized:z.literal(false),
});
const textPosition={
  text:pointerId,anchor:z.enum(['insert','align']),
  line_direction:z.enum(['up','down','left','right']),
  rotation:z.union([z.literal(0),z.literal(90),z.literal(180),z.literal(270)]),
};
const alignedText=(t:{line_direction:string;rotation:number})=>
  (t.line_direction==='up' || t.line_direction==='down')===(t.rotation%180===0);
const conflictPosition=z.strictObject({
  point:pointerId,terminal_text:pointerId,stroke:pointerId,line:pointerId,side,
});
const traceSpan={middle:pointerId,opposite:pointerId};
const crossing=z.strictObject({
  arm:pointerId,
  lines:z.array(pointerId).min(2).max(23).refine(items=>items.length%3===2),
  other_arms:z.tuple([pointerId,pointerId,pointerId]),
});
const forwardPath={
  arm:pointerId,lines:z.tuple([pointerId,pointerId]),
  other_arms:z.array(pointerId).min(2).max(3),
};
const forwardStop=z.discriminatedUnion('same_fill_observed',[
  z.strictObject({...forwardPath,same_fill_observed:z.literal(true),hatch:pointerId}),
  z.strictObject({...forwardPath,same_fill_observed:z.literal(false)}),
]);
const forwardStops=z.strictObject({
  scope:z.literal('group_forward_stops'),stops:z.tuple([forwardStop,forwardStop,forwardStop]),
  gap_crossed:z.literal(false),wire_number_verified:z.literal(false),
  electrical_verified:z.literal(false),write_authorized:z.literal(false),
});
const secondaryCrossings=z.strictObject({
  forward:forwardStops.optional(),
  scope:z.literal('group_secondary_crossings'),crossings:z.tuple([crossing,crossing,crossing]),
  same_fill_observed:z.literal(false),gap_crossed:z.literal(false),wire_number_verified:z.literal(false),
  electrical_verified:z.literal(false),write_authorized:z.literal(false),
});
const separateBranch=z.strictObject({
  secondary:secondaryCrossings.optional(),
  scope:z.literal('group_separate_branch'),hatch:pointerId,
  // The near line is already on the trace. Only new line identities belong here.
  lines:z.array(pointerId).min(4).max(49).refine(items=>items.length%3===1),
  other_arms:z.tuple([pointerId,pointerId,pointerId]),gap_crossed:z.literal(false),
  wire_number_verified:z.literal(false),electrical_verified:z.literal(false),write_authorized:z.literal(false),
});
const conflictTrace=z.strictObject({
  separate_branch:separateBranch.optional(),
  scope:z.literal('group_conflict_trace'),point:pointerId,step_line:pointerId,near_line:pointerId,
  spans:z.tuple([z.strictObject(traceSpan)],z.strictObject({...traceSpan,bridge:pointerId})).refine(s=>s.length<=8),
  stop:z.literal('near_perpendicular'),wire_number_verified:z.literal(false),
  electrical_verified:z.literal(false),write_authorized:z.literal(false),
});
const pointConflict=z.strictObject({
  other_trace:conflictTrace.optional(),
  ...flags,wire_number_verified:z.literal(false),scope:z.literal('group_point_conflict'),
  group:pointerId,text:pointerId,near_point:pointerId,step_line:pointerId,
  positions:z.tuple([conflictPosition,conflictPosition]),
}).refine(c=>c.positions.some(p=>p.point===c.near_point));
const groupRepeat=z.strictObject({
  scope:z.literal('group_text_repeat'),anchors:z.array(pointerId).min(1).max(100000),
  additional:z.array(z.strictObject({...textPosition,point:pointerId}).refine(alignedText)).max(100000),
  unmatched:z.array(pointerId).max(100000),wire_number_verified:z.literal(false),
  electrical_verified:z.literal(false),write_authorized:z.literal(false),
});
const textAnchor=(scope:'group_text_anchor'|'group_lead_text')=>z.strictObject({
  scope:z.literal(scope),...textPosition,
  literal_occurrences:z.int().positive().max(100000),wire_number_verified:z.literal(false),
  electrical_verified:z.literal(false),write_authorized:z.literal(false),
}).refine(alignedText);
const farEnd=z.strictObject({
  nearby_text:textAnchor('group_text_anchor').optional(),
  lead_text:textAnchor('group_lead_text').optional(),
  interior_line:pointerId.optional(),
  profile_span:profileSpan.optional(),
  round_fill:roundFill.optional(),
  scope:z.literal('model_line_context'),side,
  kind:z.enum(['no_line','multiple','near','group','profile_change','other']),
  line_count:z.int().nonnegative().max(100000),wire_number_verified:z.literal(false),
  electrical_verified:z.literal(false),write_authorized:z.literal(false),
}).refine(f=>f.kind==='multiple' ? f.line_count>=2 : f.line_count===(f.kind==='no_line'?0:1))
  .refine(f=>!f.nearby_text || f.kind==='no_line')
  .refine(f=>!f.interior_line || !!f.nearby_text)
  .refine(f=>!f.lead_text || (f.kind==='no_line' && !f.nearby_text))
  .refine(f=>!f.profile_span || f.kind==='profile_change')
  .refine(f=>!f.round_fill || (f.kind==='multiple' && f.round_fill.arms===f.line_count+1));
const groupStep=z.strictObject({
  far_end:farEnd.optional(),
  scope:z.literal('group_line_step'),line:pointerId,side,turn:z.enum(['straight','elbow']),
  adjacent_coordinate:z.literal(true).optional(),wire_number_verified:z.literal(false),
  electrical_verified:z.literal(false),write_authorized:z.literal(false),
}).refine(step=>(!(step.adjacent_coordinate || step.far_end?.lead_text) || step.turn==='straight') &&
  step.far_end?.side!==step.side);
const groupEnd=z.strictObject({
  continuation:groupStep.optional(),
  ...flags,scope:z.literal('group_xdata_terminal'),group:pointerId,point:pointerId,
  terminal_text:pointerId,device_text:pointerId,stroke:pointerId,line:pointerId,side,
  wire_number_verified:z.literal(false),adjacent_coordinate:z.literal(true).optional(),
});
const symbolEnd=z.strictObject({point:pointerId,line:pointerId,side,block_line:pointerId,block_side:side});
const symbolPair=z.strictObject({
  ...flags,scope:z.literal('group_symbol_pair'),group:pointerId,insert:pointerId,
  ends:z.tuple([symbolEnd,symbolEnd]),wire_number_verified:z.literal(false),
});
const frameArm=z.strictObject({line:pointerId,side});
// The ordered endpoint roles matter even when a whole turn is mirrored
// in a hand-edited report. Only the final step may reference a known arm.
const baseStep=frameArm.extend({profile:z.literal('base')});
const sideSteps=z.tuple([baseStep,frameArm.extend({profile:z.literal('alternate')}),baseStep]);
const frameSidePath=z.strictObject({
  ...flags,scope:z.literal('frame_side_path'),wire_number_verified:z.literal(false),
  legs:z.tuple([
    z.strictObject({direction:z.literal('east'),steps:sideSteps,north:frameArm,west:frameArm}),
    z.strictObject({direction:z.literal('south'),steps:sideSteps,north:frameArm,east:frameArm}),
    z.strictObject({direction:z.literal('west'),steps:sideSteps,east:frameArm,south:frameArm}),
  ]),
});
const northLabel=z.strictObject({
  ...flags,scope:z.literal('frame_north_label'),wire_number_verified:z.literal(false),
  group:pointerId,insert:pointerId,title:pointerId,block_line:pointerId,
  upper:z.strictObject({point:pointerId,line:pointerId,side,block_side:z.literal('end'),
    side_path:frameSidePath.optional()}),
  // The lower lead is the parent north arm, observed from its opposite end.
  lower:z.strictObject({point:pointerId,block_side:z.literal('start')}),
});
const outerJunction=z.strictObject({
  ...flags,scope:z.literal('frame_outer_junction'),wire_number_verified:z.literal(false),
  // The first base line belongs to the frame symbol. Each further triplet
  // starts with its second base segment and ends at a new base segment.
  steps:z.array(frameArm.extend({profile:z.enum(['base','alternate'])})).min(3).max(63)
    .refine(steps=>steps.length%3===0 && steps.every((s,i)=>s.profile===(i%3===1?'alternate':'base'))),
  north:frameArm.extend({symbol_point:pointerId.optional(),label_group:northLabel.optional()})
    .refine(arm=>!(arm.symbol_point && arm.label_group)),east:frameArm,west:frameArm,
});
const frameSymbol=z.strictObject({
  group:pointerId,insert:pointerId,ends:z.tuple([symbolEnd,symbolEnd]),
  outer_junction:outerJunction.optional(),
});
const frameContact=z.strictObject({
  ...flags,scope:z.literal('group_frame_contact'),group:pointerId,title:pointerId,title_state:z.literal('blank'),
  edges:z.tuple([pointerId,pointerId,pointerId,pointerId]),circle:pointerId,diagonal:pointerId,
  symbols:z.array(frameSymbol).min(2).max(64),wire_number_verified:z.literal(false),
});
const evidence=z.object({
  group_frame_contacts:z.array(frameContact).min(1).max(64).optional(),
  group_symbol_pairs:z.array(symbolPair).min(1).max(4096).optional(),
  group_point_conflicts:z.array(pointConflict).min(1).max(100000).optional(),
  group_text_repeats:z.array(groupRepeat).min(1).max(100000).optional(),
  grouped_terminal_ends:z.array(groupEnd).min(1).max(100000).optional(),
  device_wire_contacts:z.array(wireContact).min(1).max(100000).optional(),
  device_wire_links:z.array(deviceWire).min(1).max(100000).optional(),
  rows:z.array(z.object({kind:z.string().optional(),contacts:z.array(z.object({circles:z.array(id),stems:z.array(z.array(id))}))})),
  unresolved:z.array(z.looseObject({reason:z.string(),marker:id.optional(),count:z.unknown().optional()})
    .refine(q=>{
      if (q.reason==='device_evidence_unverified' || q.reason==='group_terminal_unverified' ||
          q.reason==='group_symbol_unverified')
        return Object.keys(q).length===1;
      return !['group_terminal_review','group_symbol_review','group_frame_review'].includes(q.reason) ||
        (Object.keys(q).length===2 && Object.hasOwn(q,'count'));
    })),
  multi_stem_paths:z.array(observation),
  stem_contacts:z.array(z.object({marker:id,line:id,other:id.optional(),relation:z.string(),
    same_layer:z.boolean().optional(),tapered_overlay:taper.optional(),write_authorized:z.literal(false)})).default([]),
});

function check(condition:unknown):asserts condition {
  if (!condition) throw Error('INVALID_TERMINAL_FOLLOWUP');
}

function match(a:string[],b:string[]) {
  const seen=new Set(a);
  check(a.length===b.length && seen.size===a.length && new Set(b).size===a.length && b.every(k=>seen.has(k)));
}

// Only count an overlay attached to a unique stopped path. The actual segment
// and width checks run in the DXF reader, which has access to the raw geometry.
function checkedTapers(d:z.infer<typeof evidence>,rows:Map<string,{row:number}>,circles:Set<string>) {
  if (!d.stem_contacts.some(hit=>hit.tapered_overlay)) return 0;
  const involved=new Set(circles);
  // Single-stem contacts are absent from multi_stem_paths but still own LINE handles.
  for (const row of d.rows) for (const c of row.contacts) {
    for (const stems of c.stems) for (const h of stems) involved.add(h);
  }
  const stopped=new Map<string,number>();
  for (const item of d.multi_stem_paths) {
    for (const p of item.paths) {
      for (const line of p.lines) involved.add(line);
      for (const clue of p.device_clues) {
        for (const h of clue.path) involved.add(h);
        involved.add(clue.attribute);
        involved.add(clue.entity);
      }
      if (p.stop==='contact_review') {
        const key=item.marker+':'+p.lines.at(-1);
        stopped.set(key,1+(stopped.get(key)??0));
      }
    }
    for (const p of item.lateral_pair?.paths??[]) for (const line of p.lines) involved.add(line);
    if (item.lateral_pair?.diameter_line) involved.add(item.lateral_pair.diameter_line);
    for (const event of item.lateral_pair?.line_context.events??[]) {
      involved.add(event.line);
      if ('other' in event) involved.add(event.other);
    }
  }
  const hits=new Map<string,number>();
  for (const hit of d.stem_contacts) {
    // The DXF reader withholds the entire optional group after any incomplete scan.
    check(hit.relation!=='inspection_limit');
    involved.add(hit.line);
    if (hit.other) involved.add(hit.other);
    hits.set(hit.marker,1+(hits.get(hit.marker)??0));
  }
  const groups=new Map<string,z.infer<typeof taper>[]>();
  let count=0;
  for (const hit of d.stem_contacts) {
    const t=hit.tapered_overlay;
    if (!t) continue;
    const location=rows.get(hit.marker);
    check(location && d.rows[location.row]?.kind==='single' && hits.get(hit.marker)===1 &&
      hit.same_layer && hit.other && hit.relation==='other_endpoint_inside' &&
      stopped.get(hit.marker+':'+hit.line)===1 && !involved.has(t.polyline));
    involved.add(t.polyline);
    const key=location.row+':'+t.peer_count;
    const group=groups.get(key)??[];
    group.push(t);
    groups.set(key,group);
    count++;
  }
  let budget=2_000_000;
  for (const group of groups.values()) {
    check(group.length%(group[0]!.peer_count+1)===0);
    // The Python grouping key rounds the ratios to six decimal places.
    for (const a of group) {
      let matches=0;
      for (const b of group) {
        check(--budget>=0);
        if (a!==b && Math.abs(a.length_ratio-b.length_ratio)<=1.000001e-6 &&
            Math.abs(a.width_ratio-b.width_ratio)<=1.000001e-6 && ++matches===a.peer_count) break;
      }
      check(matches===a.peer_count);
    }
  }
  return count;
}

export const followupTasks={
  check_device_source:'核对原始 DXF 中的块定义、属性归属、图组成员和引线端点，再重新导出验证',
  inspect_lead_contacts:'核对引线路径的交叉、分支或中断位置',
  compare_symbol_legend:'对照同版符号图例核实成对侧线',
  check_device_register:'对照设备清册和端子详图核实位号',
  check_group_terminals:'核对图组成员、设备编号、端号文字和线段端点，再查独立线号表',
  check_group_leads:'对照原图逐处核对引线与下一线段的衔接、转向和后续分支',
  check_group_far_ends:'对照原图复核第二段远端的线段数量、图组和扩展数据差异，再核实接线依据',
  compare_group_fill_legend:'核对多条线段交会处的异层实心圆填充与同版图例，另查端子和接线记录',
  check_group_profile_spans:'核实中段两端的线型和扩展数据，查明横向线臂的接点标记，再对照原始线号表',
  check_group_text_anchors:'核对引线末端的文字位置，区分同文异处和多端共用，再查同版线号表',
  check_group_text_context:'核对文字旁的其他线段及首段引线上的重复标注，用同版资料查证文字归属',
  compare_group_text_repeats:'对照不同图组的同文标注，分别复核首段和未匹配文字，保留未确认的线号归属',
  check_group_point_conflicts:'核对同一设备和端号下的两个位置字段、点位与引线，查证前保留两个候选',
  check_group_trace_gaps:'逐段核对另一侧的属性变化和末端间隙，查到两端线号记录前不跨接',
  check_group_branch_legend:'在间隙对侧独立核对远端四臂和圆形填充的图例，不跨越间隙或推断电气连接',
  check_group_crossing_symbols:'对照四向交汇和三处次级交汇的图例与接点符号，未见同类填充不代表断路',
  compare_group_forward_fills:'对照同轴延续末端的三臂、四臂和圆形填充，按同版图例核对接点与端子记录',
  check_group_symbol_pairs:'按图例核对每个块实例两侧的标记、块内线端和外部引线，再查设备及端子记录',
  check_group_frame_contacts:'对照图例逐项区分框边、引线和块内线端，查找缺失的设备编号，不按空白标题归并',
  check_frame_outer_junctions:'逐段核对框外引线的属性交替和四向线端，对照接点图例及已见端线，不能据此判定导通',
  check_frame_north_labels:'对照设备台账核实北臂两侧点位、块内线端与同文标注，不能只凭文字相同认定设备归属',
  check_frame_side_paths:'由上引线依次核对东、南、西三边和各角附属臂，末段复用原东臂，按图例和端子记录查证通断',
  check_wire_contacts:'对照原图核查同一线号标注下的线段接触位置和接点符号',
  trace_shared_wire_references:'逐条核对指向同一线号标注的端子和线段',
  compare_wire_labels:'按标注实例区分同名线号，核对各自的端子记录',
  verify_endpoints_and_cores:'以两端端子记录和实测通断表核对线芯',
  repeat_diagnosis:'补齐依据后重新诊断',
};
type Task=keyof typeof followupTasks;

function checkPair(item:z.infer<typeof observation>, used:Set<string>, circles:Set<string>, contacts:string[]) {
  const p=item.lateral_pair!;
  const ctx=p.line_context;
  const first=item.paths.map(x=>x.lines[0]!);
  match(first,ctx.vertical_lines);
  if (p.diameter_line) check(!circles.has(p.diameter_line) && !first.includes(p.diameter_line));
  for (const side of p.paths) {
    check(side.lines.length>=2 && side.line===side.lines[0]);
    for (const h of side.lines) {
      check(!used.has(h) && !first.includes(h) && h!==p.diameter_line && !circles.has(h));
      used.add(h);
    }
  }
  check((ctx.status==='review')===(ctx.events.length>0));
  const last=new Set(item.paths.map(x=>x.lines.at(-1)!));
  const expected=[...contacts];
  for (const path of item.paths) {
    const h=path.lines.at(-1)!;
    if (path.stop!=='contact_review' && path.stop!=='end') expected.push(h+':'+path.stop);
  }
  const actual:string[]=[];
  for (const e of ctx.events) {
    check(!circles.has(e.line));
    if (e.part==='circle') {
      check(!first.includes(e.line) && e.line!==p.diameter_line && p.paths.every(s=>s.line!==e.line));
      continue;
    }
    if ('other' in e) check(e.other!==e.line && !circles.has(e.other));
    if (e.part==='diameter') check(e.line===p.diameter_line);
    else {
      check(last.has(e.line));
      actual.push('other' in e ? [e.line,e.relation,e.other,e.same_layer].join(':') : e.line+':'+e.relation);
    }
  }
  check(isDeepStrictEqual(actual.sort(),expected.sort()));
}

// Rebuild the fixed, read-only checklist from the already source-bound private review.
// The DXF reader checks raw anchors and the XDATA pointer. Here every handle
// must retain one role and owner, even when two ports share a wire number.
type WireCounts={
  device_wire_links?:number;
  repeated_wire_labels?:number;
  shared_wire_targets?:number;
  shared_wire_links?:number;
  device_wire_contacts?:number;
  wire_interior_contacts?:number;
  wire_endpoint_contacts?:number;
  grouped_terminal_ends?:number;
  terminal_device_groups?:number;
  adjacent_group_ends?:number;
  group_line_steps?:number;
  group_line_elbows?:number;
  adjacent_group_steps?:number;
  group_round_fills?:number;
  group_profile_spans?:number;
  group_transverse_spans?:number;
  group_text_ends?:number;
  group_text_anchors?:number;
  group_repeated_text_ends?:number;
  group_shared_text_ends?:number;
  group_text_interiors?:number;
  group_lead_text_ends?:number;
  group_repeated_lead_text_ends?:number;
  group_text_repeats?:number;
  group_additional_lead_texts?:number;
  group_unmatched_texts?:number;
  group_point_conflicts?:number;
  group_conflict_traces?:number;
  group_conflict_spans?:number;
  group_separate_branches?:number;
  group_separate_lines?:number;
  group_secondary_crossings?:number;
  group_secondary_lines?:number;
  group_forward_stops?:number;
  group_forward_fills?:number;
  group_forward_three_arms?:number;
  group_far_ends?:Record<z.infer<typeof farEnd>['kind'],number>;
  group_terminal_unverified?:true;
  group_symbol_pairs?:number;
  group_symbol_unverified?:true;
  group_frame_contacts?:number;
  group_frame_symbols?:number;
  group_frame_outer_junctions?:number;
  group_frame_outer_steps?:number;
  group_frame_outer_reused?:number;
  group_frame_north_labels?:number;
  group_frame_side_paths?:number;
  group_frame_side_steps?:number;
  group_frame_side_arms?:number;
};

function repeatCounts(d:z.infer<typeof evidence>):WireCounts {
  if (d.group_point_conflicts) check(d.group_text_repeats);
  if (!d.group_text_repeats) return {};
  check(d.grouped_terminal_ends);
  const points=new Map(d.grouped_terminal_ends.map(e=>[e.point,e]));
  const seeds=new Map<string,{group:string;occurrences:number}>();
  for (const end of d.grouped_terminal_ends) {
    const lead=end.continuation?.far_end?.lead_text;
    if (lead) seeds.set(lead.text,{group:end.group,occurrences:lead.literal_occurrences});
  }
  const seen=new Set<string>();
  let unmatched=0;
  for (const row of d.group_text_repeats) {
    const groups=new Set<string>();
    const size=row.anchors.length+row.additional.length+row.unmatched.length;
    for (const h of row.anchors) {
      const seed=seeds.get(h);
      check(seed && seed.occurrences===size);
      groups.add(seed.group);
      seeds.delete(h);
    }
    for (const hit of row.additional) {
      const end=points.get(hit.point);
      const step=end?.continuation;
      check(end && !seen.has(end.point) && step?.turn==='straight' && step.far_end?.nearby_text);
      check(step.far_end.nearby_text.line_direction===hit.line_direction);
      groups.add(end.group);
      seen.add(end.point);
    }
    check(groups.size>=2);
    unmatched+=row.unmatched.length;
  }
  let traces=0,spans=0,branches=0,lines=0,crossings=0,secondaryLines=0;
  let stops=0,fills=0,threeArms=0;
  for (const c of d.group_point_conflicts??[]) if (c.other_trace) {
    traces++;
    spans+=c.other_trace.spans.length;
    const branch=c.other_trace.separate_branch;
    if (branch) {
      branches++;
      lines+=1+branch.lines.length;
      for (const point of branch.secondary?.crossings??[]) {
        crossings++;
        secondaryLines+=point.lines.length;
      }
      for (const stop of branch.secondary?.forward?.stops??[]) {
        stops++;
        if (stop.same_fill_observed) fills++;
        if (stop.other_arms.length===2) threeArms++;
      }
    }
  }
  return {...(d.group_point_conflicts && {group_point_conflicts:d.group_point_conflicts.length}),
    ...(traces && {group_conflict_traces:traces,group_conflict_spans:spans}),
    ...(branches && {group_separate_branches:branches,group_separate_lines:lines}),
    ...(crossings && {group_secondary_crossings:crossings,group_secondary_lines:secondaryLines}),
    ...(stops && {group_forward_stops:stops,group_forward_fills:fills,group_forward_three_arms:threeArms}),
    group_text_repeats:d.group_text_repeats.length,
    group_additional_lead_texts:seen.size,group_unmatched_texts:unmatched};
}

function checkGroupEnds(d:z.infer<typeof evidence>):WireCounts {
  const ends=d.grouped_terminal_ends??[];
  const repeats=repeatCounts(d);
  const reports=d.unresolved.filter(q=>q.reason==='group_terminal_review');
  const failures=d.unresolved.filter(q=>q.reason==='group_terminal_unverified');
  if (failures.length) {
    check(failures.length===1 && !reports.length && !ends.length);
    return {group_terminal_unverified:true};
  }
  if (!ends.length) {
    check(!reports.length);
    return {};
  }
  check(reports.length===1 && reports[0]!.count===ends.length);
  const adjacent=ends.filter(e=>e.adjacent_coordinate).length;
  const steps=ends.flatMap(e=>e.continuation?[e.continuation]:[]);
  const adjacentSteps=steps.filter(s=>s.adjacent_coordinate).length;
  // Legacy reports omit the entire census. Partial coverage could hide a branch.
  const hasFarEnds=steps.some(s=>s.far_end!==undefined);
  const texts=steps.flatMap(s=>s.far_end?.nearby_text?[s.far_end.nearby_text]:[]);
  const usage=new Map<string,number>();
  for (const hit of texts) usage.set(hit.text,(usage.get(hit.text)??0)+1);
  const spans=steps.flatMap(s=>s.far_end?.profile_span?[s.far_end.profile_span]:[]);
  const leads=steps.flatMap(s=>s.far_end?.lead_text?[s.far_end.lead_text]:[]);
  // The referenced line must be a separately observed middle segment.
  const middle=new Set(spans.map(span=>span.middle));
  const interiors=new Set<string>();
  for (const step of steps) {
    const far=step.far_end;
    if (!far?.interior_line) continue;
    check(far.nearby_text && usage.get(far.nearby_text.text)===1);
    check(middle.has(far.interior_line) && !interiors.has(far.interior_line));
    interiors.add(far.interior_line);
  }
  const fills=steps.filter(s=>s.far_end?.round_fill).length;
  const counts={no_line:0,multiple:0,near:0,group:0,profile_change:0,other:0};
  if (hasFarEnds) for (const s of steps) {
    check(s.far_end);
    counts[s.far_end.kind]++;
  }
  return {...repeats,grouped_terminal_ends:ends.length,terminal_device_groups:new Set(ends.map(e=>e.group)).size,
    ...(steps.length && {group_line_steps:steps.length,group_line_elbows:steps.filter(s=>s.turn==='elbow').length}),
    ...(adjacentSteps && {adjacent_group_steps:adjacentSteps}),
    ...(hasFarEnds && {group_far_ends:counts}),
    ...(fills && {group_round_fills:fills}),
    ...(interiors.size && {group_text_interiors:interiors.size}),
    ...(leads.length && {group_lead_text_ends:leads.length,
      group_repeated_lead_text_ends:leads.filter(hit=>hit.literal_occurrences>1).length}),
    ...(texts.length && {group_text_ends:texts.length,group_text_anchors:usage.size,
      group_repeated_text_ends:texts.filter(hit=>hit.literal_occurrences>1).length,
      group_shared_text_ends:texts.filter(hit=>usage.get(hit.text)!>1).length}),
    ...(spans.length && {group_profile_spans:spans.length,
      group_transverse_spans:spans.filter(s=>s.transverse_arms===2).length}),
    ...(adjacent && {adjacent_group_ends:adjacent})};
}

function checkedDeviceWires(d:z.infer<typeof evidence>,circles:Set<string>):WireCounts {
  const groups=checkGroupEnds(d);
  const symbols=d.group_symbol_pairs??[];
  const reviews=d.unresolved.filter(q=>q.reason==='group_symbol_review');
  const unverified=d.unresolved.filter(q=>q.reason==='group_symbol_unverified');
  if (symbols.length) {
    check(!unverified.length && reviews.length===1 && reviews[0]!.count===symbols.length);
    groups.group_symbol_pairs=symbols.length;
  } else {
    check(!reviews.length && unverified.length<=1);
    if (unverified.length) groups.group_symbol_unverified=true;
  }
  const frames=d.group_frame_contacts??[];
  const frameReviews=d.unresolved.filter(q=>q.reason==='group_frame_review');
  if (frames.length) {
    check(frameReviews.length===1 && frameReviews[0]!.count===frames.length);
    // Frame contacts are ambiguous. Even if there are no independent pairs,
    // the source check for those marked symbols must remain in the plan.
    check(symbols.length || groups.group_symbol_unverified);
    groups.group_frame_contacts=frames.length;
    groups.group_frame_symbols=frames.reduce((n,frame)=>n+frame.symbols.length,0);
  } else check(!frameReviews.length);
  const links=d.device_wire_links??[];
  const questions=d.unresolved.filter(q=>q.reason==='device_wire_review');
  if (links.length) {
    check(questions.length===1 && questions[0]!.count===links.length && !questions[0]!.marker);
  } else {
    check(!questions.length && !d.device_wire_contacts);
    if (!d.grouped_terminal_ends && !symbols.length && !frames.length &&
        !d.multi_stem_paths.some(obs=>obs.paths.some(p=>p.device_clues.length))) return groups;
  }
  const taken=new Set<string>();
  const roles=new Map<string,string>();
  const own=(handle:string,role:string,shared=false)=>{
    check(!circles.has(handle) && (!roles.has(handle) || (shared && roles.get(handle)===role)));
    roles.set(handle,role);
  };
  const lines=new Set(d.rows.flatMap(r=>r.contacts.flatMap(c=>c.stems.flat())));
  for (const obs of d.multi_stem_paths) {
    for (const p of obs.paths) for (const line of p.lines) lines.add(line);
    for (const p of obs.lateral_pair?.paths??[]) for (const line of p.lines) lines.add(line);
    if (obs.lateral_pair?.diameter_line) lines.add(obs.lateral_pair.diameter_line);
    for (const hit of obs.lateral_pair?.line_context.events??[]) {
      lines.add(hit.line);
      if ('other' in hit) lines.add(hit.other);
    }
  }
  for (const hit of d.stem_contacts) {
    lines.add(hit.line);
    if (hit.other) lines.add(hit.other);
    if (hit.tapered_overlay) own(hit.tapered_overlay.polyline,'overlay');
  }
  const deviceTags=new Map<string,string>();
  const byLine=new Map<string,z.infer<typeof deviceWire>>();
  const targets=new Map<string,number>();
  let repeated=0;
  for (const link of links) {
    const key=link.insert+':'+link.locator_tag;
    check(!taken.has(key));
    taken.add(key);
    deviceTags.set(link.insert,link.tag_attribute);
    own(link.insert,'device:'+link.tag_attribute,true);
    own(link.tag_attribute,'tag:'+link.insert,true);
    own(link.locator,'locator');
    own(link.terminal_attribute,'terminal');
    own(link.line,'line');
    byLine.set(link.line,link);
    own(link.wire_insert,'wire:'+link.wire_attribute+':'+link.wire_occurrences,true);
    own(link.wire_attribute,'label:'+link.wire_insert,true);
    targets.set(link.wire_insert,(targets.get(link.wire_insert)??0)+1);
    if (link.wire_occurrences>1) repeated++;
  }
  // A far endpoint can meet one peer only. Several leads may touch the
  // same peer at distinct positions, all tied to one wire label instance.
  const peers=new Map<string,string>();
  const endpoints=new Set<string>();
  let interior=0;
  for (const hit of d.device_wire_contacts??[]) {
    const link=byLine.get(hit.line);
    check(link && link.side!==hit.far_side && link.wire_insert===hit.wire_insert);
    byLine.delete(hit.line);
    if (!peers.has(hit.other)) {
      own(hit.other,'line');
      peers.set(hit.other,hit.wire_insert);
    }
    check(peers.get(hit.other)===hit.wire_insert);
    if (hit.other_side==='interior') interior++;
    else {
      const endpoint=hit.other+':'+hit.other_side;
      check(!endpoints.has(endpoint));
      endpoints.add(endpoint);
    }
  }
  // A model INSERT may also be the root of a nested placement. A block's
  // LINE can be reused across different placements, never as a model LINE.
  const labels=new Map<string,{attribute:string,tag:string,value:string,count:number}>();
  for (const obs of d.multi_stem_paths) for (const p of obs.paths) for (const c of p.device_clues) {
    check(new Set(c.path).size===c.path.length);
    for (const [index,handle] of c.path.entries()) {
      if (index===0 && (deviceTags.has(handle) || targets.has(handle))) continue;
      own(handle,index===0?'model_insert':'nested_insert',true);
    }
    const owner=c.path.at(-1)!;
    const tag=deviceTags.get(owner);
    if (tag) {
      check(c.path.length===1 && c.attribute===tag && c.tag==='TAG1');
    } else {
      check(!targets.has(owner));
      own(c.attribute,'clue_attribute:'+owner,true);
    }
    const prior=labels.get(owner);
    if (prior) {
      check(prior.attribute===c.attribute && prior.tag===c.tag && prior.value===c.value &&
        prior.count===c.occurrences);
    } else labels.set(owner,{attribute:c.attribute,tag:c.tag,value:c.value,count:c.occurrences});
    if (c.kind==='block_line_end') own(c.entity,'block_line',true);
  }
  // The reader verifies reciprocal reactor membership and the original
  // coordinates. The host can independently check roles and cardinalities.
  const ends=new Set<string>();
  for (const item of d.grouped_terminal_ends??[]) {
    own(item.group,'group:'+item.device_text,true);
    own(item.device_text,'device_text:'+item.group,true);
    own(item.terminal_text,'terminal_text');
    own(item.point,'point');
    own(item.stroke,'outline:'+item.group,true);
    check(!ends.has(item.line));
    ends.add(item.line);
    own(item.line,'line',true);
    if (item.continuation) own(item.continuation.line,'group_step');
    const fill=item.continuation?.far_end?.round_fill;
    if (fill) own(fill.hatch,'group_fill');
    const near=item.continuation?.far_end?.nearby_text;
    if (near) own(near.text,'group_text_anchor:'+near.anchor+':'+near.rotation+':'+near.literal_occurrences,true);
    const lead=item.continuation?.far_end?.lead_text;
    if (lead) own(lead.text,'group_lead_text');
    const span=item.continuation?.far_end?.profile_span;
    if (span) {
      own(span.middle,'group_middle');
      own(span.opposite,'group_opposite');
    }
  }
  for (const row of d.group_text_repeats??[]) {
    for (const hit of row.additional) own(hit.text,'additional_text');
    for (const h of row.unmatched) own(h,'unmatched_text');
  }
  const pairedTexts=new Set<string>();
  for (const conflict of d.group_point_conflicts??[]) {
    check(roles.get(conflict.text)==='unmatched_text' && !pairedTexts.has(conflict.text));
    pairedTexts.add(conflict.text);
    own(conflict.step_line,'conflict_step');
    const trace=conflict.other_trace;
    if (trace) {
      check(trace.point!==conflict.near_point && conflict.positions.some(p=>p.point===trace.point));
      own(trace.step_line,'trace_step');
      own(trace.near_line,'trace_near');
      const branch=trace.separate_branch;
      if (branch) {
        for (const line of branch.lines) own(line,'separate_line');
        for (const arm of branch.other_arms) own(arm,'separate_arm');
        own(branch.hatch,'separate_hatch');
        branch.secondary?.crossings.forEach((point,i)=>{
          check(point.arm===branch.other_arms[i]);
          for (const line of point.lines) own(line,'secondary_line');
          for (const arm of point.other_arms) own(arm,'secondary_arm');
          // Only the starting arm is an existing role. The reader checks its direction.
          const stop=branch.secondary?.forward?.stops[i];
          if (stop) {
            check(point.other_arms.includes(stop.arm));
            for (const line of stop.lines) own(line,'forward_line');
            for (const arm of stop.other_arms) own(arm,'forward_arm');
            if (stop.same_fill_observed) own(stop.hatch,'forward_hatch');
          }
        });
      }
      for (const span of trace.spans) {
        if ('bridge' in span) own(span.bridge,'trace_bridge');
        own(span.middle,'trace_middle');
        own(span.opposite,'trace_opposite');
      }
    }
    for (const pos of conflict.positions) {
      check(roles.get(pos.stroke)==='outline:'+conflict.group);
      own(pos.point,'conflict_point');
      own(pos.terminal_text,'conflict_label');
      own(pos.line,'conflict_line');
    }
  }
  // A definition line may occur in several inserts. Within a given
  // insert, two ends on one such line must use opposite endpoints.
  const symbolLeads=new Map<string,z.infer<typeof symbolEnd>>();
  const axialDefinitions=new Set<string>(),otherDefinitions=new Set<string>();
  for (const pair of symbols) {
    const [upper,lower]=pair.ends;
    if (upper.block_line===lower.block_line && upper.block_side==='end' && lower.block_side==='start') {
      axialDefinitions.add(upper.block_line);
    } else {
      otherDefinitions.add(upper.block_line);
      otherDefinitions.add(lower.block_line);
    }
    own(pair.group,'symbol_group');
    own(pair.insert,'symbol_insert');
    const endpoints=new Set<string>();
    for (const end of pair.ends) {
      own(end.point,'symbol_point');
      own(end.line,'symbol_lead');
      symbolLeads.set(end.point,end);
      own(end.block_line,'symbol_definition_line',true);
      const key=end.block_line+':'+end.block_side;
      check(!endpoints.has(key));
      endpoints.add(key);
    }
  }
  let junctions=0,outerSteps=0,northLabels=0,sidePaths=0;
  const reused=new Set<string>();
  for (const frame of frames) {
    own(frame.group,'frame');
    own(frame.title,'frame_title');
    for (const edge of frame.edges) own(edge,'frame_edge');
    // All placements on this edge use one definition. Sharing across
    // frames is allowed only for the same entire ordered definition.
    const [left,right]=frame.symbols[0]!.ends;
    const key=[frame.circle,frame.diagonal,left.block_line,left.block_side,
      right.block_line,right.block_side].join(':');
    own(frame.circle,'frame_circle:'+key,true);
    own(frame.diagonal,'frame_diagonal:'+key,true);
    own(left.block_line,'frame_left:'+key,true);
    own(right.block_line,'frame_right:'+key,true);
    for (const symbol of frame.symbols) {
      own(symbol.group,'frame_symbol_group');
      own(symbol.insert,'frame_symbol_insert');
      for (const [index,end] of symbol.ends.entries()) {
        const expected=index===0 ? left : right;
        check(end.block_line===expected.block_line && end.block_side===expected.block_side);
        own(end.point,'frame_point');
        own(end.line,'frame_lead');
      }
      const node=symbol.outer_junction;
      // Incomplete observations must never imply coverage of the entire frame.
      check(!!node===!!frame.symbols[0]!.outer_junction);
      if (!node) continue;
      junctions++;
      outerSteps+=node.steps.length;
      for (const step of node.steps) own(step.line,'frame_step');
      for (const arm of [node.east,node.west]) own(arm.line,'frame_arm');
      const north=node.north;
      if (north.symbol_point) {
        const peer=symbolLeads.get(north.symbol_point);
        check(peer && peer.line===north.line && peer.side!==north.side && !reused.has(north.line));
        reused.add(north.line);
      } else own(north.line,'frame_arm');
      const label=north.label_group;
      if (label) {
        // Every observed instance sharing this definition line must use
        // its two ends in the same order. Only the definition may repeat.
        check(axialDefinitions.has(label.block_line) && !otherDefinitions.has(label.block_line));
        own(label.group,'north_group');
        own(label.insert,'north_insert');
        own(label.title,'north_title');
        own(label.upper.point,'north_point');
        own(label.lower.point,'north_point');
        own(label.upper.line,'north_lead');
        northLabels++;
        const path=label.upper.side_path;
        if (path) {
          const [east,south,west]=path.legs;
          const last=west.steps[2];
          check(last.line===node.east.line && last.side!==node.east.side);
          for (const leg of path.legs) {
            for (const step of leg.steps) {
              if (step!==last) own(step.line,'side_step');
            }
          }
          for (const arm of [east.north,east.west,south.north,south.east,west.east,west.south])
            own(arm.line,'side_arm');
          sidePaths++;
        }
      }
    }
  }
  if (junctions) {
    groups.group_frame_outer_junctions=junctions;
    groups.group_frame_outer_steps=outerSteps;
    groups.group_frame_outer_reused=reused.size;
    if (northLabels) groups.group_frame_north_labels=northLabels;
    if (sidePaths) {
      groups.group_frame_side_paths=sidePaths;
      groups.group_frame_side_steps=9*sidePaths;
      groups.group_frame_side_arms=6*sidePaths;
    }
  }
  for (const line of lines) {
    const role=roles.get(line);
    check(!circles.has(line) && (!role || role==='line' || role.startsWith('outline:')));
  }
  if (!links.length) return groups;
  const shared=[...targets.values()].filter(n=>n>1);
  return {...groups,device_wire_links:links.length,repeated_wire_labels:repeated,
    ...(d.device_wire_contacts && {device_wire_contacts:d.device_wire_contacts.length,
      wire_interior_contacts:interior,wire_endpoint_contacts:endpoints.size}),
    shared_wire_targets:shared.length,shared_wire_links:shared.reduce((total,n)=>total+n,0)};
}

// No label, path, handle, task text or command from a drawing enters the public result.
function derive(value:unknown) {
  const d=evidence.parse(value);
  const observed=new Map<string,{starts:string[],row:number}>();
  const circles=new Set<string>();
  for (const [index,row] of d.rows.entries()) {
    for (const contact of row.contacts) {
      check(contact.circles.length===contact.stems.length);
      for (const [n,starts] of contact.stems.entries()) {
        const key=contact.circles[n]!;
        circles.add(key);
        if (starts.length>1) {
          check(!observed.has(key));
          observed.set(key,{starts,row:index});
        }
      }
    }
  }
  const markers=d.multi_stem_paths.map(item=>item.marker);
  match(markers,[...observed.keys()]);
  match(markers,d.unresolved.filter(q=>q.reason==='multiple_stems').map(q=>id.parse(q.marker)));
  const tapered=checkedTapers(d,observed,circles);
  const failures=d.unresolved.filter(q=>q.reason==='device_evidence_unverified');
  if (failures.length) {
    check(failures.length===1 && !failures[0]!.marker && !d.device_wire_links &&
      !d.multi_stem_paths.some(obs=>obs.paths.some(p=>p.device_clues.length)));
  }
  const wires=checkedDeviceWires(d,circles);
  const checkSource=failures.length || wires.group_terminal_unverified || wires.group_symbol_unverified;
  if (!markers.length && !wires.device_wire_links && !wires.grouped_terminal_ends &&
      !wires.group_symbol_pairs && !wires.group_frame_contacts && !checkSource) return undefined;
  const contacts=new Map<string,string[]>();
  for (const hit of d.stem_contacts) {
    check(circles.has(hit.marker) && !circles.has(hit.line));
    if (hit.other) check(!circles.has(hit.other) && hit.line!==hit.other);
    const group=contacts.get(hit.marker)??[];
    group.push([hit.line,hit.relation,hit.other,hit.same_layer].join(':'));
    contacts.set(hit.marker,group);
  }
  const lateralLines=new Set<string>();
  const groups=new Map<string,{size:number,count:number}>();
  let paths=0,stopped=0,hints=0,incomplete=0,pairs=0,conflicts=0;
  for (const item of d.multi_stem_paths) {
    const row=observed.get(item.marker)!;
    match(row.starts,item.paths.map(p=>p.lines[0]!));
    const hits=contacts.get(item.marker)??[];
    for (const p of item.paths) {
      paths++;
      check(new Set(p.lines).size===p.lines.length && p.lines.every(h=>!circles.has(h)));
      if (p.stop==='contact_review') check(hits.some(k=>k.startsWith(p.lines.at(-1)!+':')));
      if (p.stop!=='end') stopped++;
      if (p.device_scan_incomplete) {
        check(p.stop==='end');
        incomplete++;
      }
      if (p.device_clues.length) {
        check(p.stop==='end' && !p.device_scan_incomplete);
        hints++;
      }
    }
    if (item.lateral_pair) {
      checkPair(item,lateralLines,circles,hits);
      // Each reported peer must itself have a pair on this row. Multiple disjoint
      // groups may share the same counts, even when their DXF shapes differ.
      const pair=item.lateral_pair;
      const key=[row.row,pair.peer_count,!!pair.diameter_line,...pair.paths.map(p=>p.lines.length)].join(':');
      const group=groups.get(key)??{size:pair.peer_count+1,count:0};
      group.count++;
      groups.set(key,group);
      pairs++;
      if (item.lateral_pair.line_context.status==='review') conflicts++;
    }
  }
  for (const {size,count} of groups.values()) check(count%size===0);
  const tasks:Task[]=[];
  if (checkSource) tasks.push('check_device_source');
  if (stopped || conflicts) tasks.push('inspect_lead_contacts');
  if (pairs) tasks.push('compare_symbol_legend');
  if (hints || incomplete || wires.device_wire_links || wires.grouped_terminal_ends ||
      wires.group_symbol_pairs || wires.group_frame_contacts)
    tasks.push('check_device_register');
  if (wires.grouped_terminal_ends) tasks.push('check_group_terminals');
  if (wires.group_line_steps) tasks.push('check_group_leads');
  if (wires.group_far_ends) tasks.push('check_group_far_ends');
  if (wires.group_round_fills) tasks.push('compare_group_fill_legend');
  if (wires.group_profile_spans) tasks.push('check_group_profile_spans');
  if (wires.group_text_ends) tasks.push('check_group_text_anchors');
  if (wires.group_text_interiors || wires.group_lead_text_ends) tasks.push('check_group_text_context');
  if (wires.group_text_repeats) tasks.push('compare_group_text_repeats');
  if (wires.group_point_conflicts) tasks.push('check_group_point_conflicts');
  if (wires.group_conflict_traces) tasks.push('check_group_trace_gaps');
  if (wires.group_separate_branches) tasks.push('check_group_branch_legend');
  if (wires.group_secondary_crossings) tasks.push('check_group_crossing_symbols');
  if (wires.group_forward_stops) tasks.push('compare_group_forward_fills');
  if (wires.group_symbol_pairs) tasks.push('check_group_symbol_pairs');
  if (wires.group_frame_contacts) tasks.push('check_group_frame_contacts');
  if (wires.group_frame_outer_junctions) tasks.push('check_frame_outer_junctions');
  if (wires.group_frame_north_labels) tasks.push('check_frame_north_labels');
  if (wires.group_frame_side_paths) tasks.push('check_frame_side_paths');
  if (wires.device_wire_contacts) tasks.push('check_wire_contacts');
  if (wires.shared_wire_targets) tasks.push('trace_shared_wire_references');
  if (wires.repeated_wire_labels) tasks.push('compare_wire_labels');
  tasks.push('verify_endpoints_and_cores','repeat_diagnosis');
  return {status:'needs_evidence' as const,markers:markers.length,paths,stopped_paths:stopped,
    paths_with_device_clues:hints,incomplete_device_scans:incomplete,lateral_pairs:pairs,
    lateral_lines:lateralLines.size,pairs_for_review:conflicts,...(tapered && {tapered_overlays:tapered}),
    ...(failures.length && {device_evidence_unverified:true as const}),...wires,tasks,review_only:true as const,
    electrical_verified:false as const,device_identity_verified:false as const,write_authorized:false as const};
}
export type TerminalFollowup=NonNullable<ReturnType<typeof derive>>;

export function checkTerminalFollowup(evidence:unknown, summary:unknown) {
  const result=derive(evidence);
  check(isDeepStrictEqual(result,summary));
  return result;
}
