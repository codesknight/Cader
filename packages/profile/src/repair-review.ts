import { isDeepStrictEqual } from 'node:util';
import { z } from 'zod';
import type { createLiveRuntime } from '@cader/dsh-adapter';
import { runEvidenceReview, type ReviewHost } from './evidence-review.js';

const digest=z.string().regex(/^[a-f0-9]{64}$/);
const stamp=z.strictObject({drawing_sha256:digest,evidence_sha256:digest});
const count=z.int().nonnegative();
const board=z.strictObject({
  wires:count.positive(),instances:count.positive(),pins:count.positive(),contours:count.positive(),
  junctions:count.positive(),pairs:count,missed:count,extra:z.literal(0),
});
function states<T extends z.ZodType>(schema:T) {
  return z.strictObject({before:schema,fixed:schema,undo:schema,clean:schema});
}
const proof=z.strictObject({
  geometry:z.literal(true),drift:z.literal(0),checked:count.positive(),text_positions:z.literal(true),
  changed_pixels:z.strictObject({'72':z.literal(0),'144':z.literal(0)}),
});
const published=z.strictObject({
  registered_wires:count.positive(),upright_labels:count.positive(),half_turn_inputs:count.positive(),
  matched_text:count,disputed_text:count.positive(),source_text_preserved:z.literal(true),review_only:z.literal(true),
});
const netFlags=z.strictObject({
  registered_wires:count.positive(),label_pairs:count.positive(),matched_flags:count.positive(),
  vertical_labels:count,mirrored_inputs:count,matched_glyphs:count.positive(),review_only:z.literal(true),
});
const printPaths=z.strictObject({
  printed_wires:count.positive(),changed_endpoints:count.positive(),
  before_strokes:count.positive(),fixed_strokes:count.positive(),
  stroke_grouping_changed:z.boolean(),review_only:z.literal(true),
});
// The two releases share all flag positions. Only the independently checked
// per-release references justify comparing placement with signal membership.
const releaseLinks=z.strictObject({
  same_flag_locations:z.literal(16),paired_terminals:z.literal(19),changed_labels:z.literal(2),
  changed_pad_signals:z.literal(11),old_pairs:z.literal(718),new_pairs:z.literal(693),
  common_pairs:z.literal(626),substitution_lost:z.literal(2),substitution_extra:z.literal(2),
  review_only:z.literal(true),
});
const offsetLinks=z.strictObject({
  offset_labels:z.literal(20),left_labels:z.literal(9),signals:z.literal(9),three_way_signals:z.literal(2),
  registered_wires:z.literal(97),traced_wires:z.literal(24),nearest_ties:z.literal(4),
  coincident_pins:z.literal(6),contact_pads:z.literal(30),label_pairs:z.literal(38),
  remote_pairs:z.literal(27),matched_glyphs:z.literal(104),review_only:z.literal(true),
});
const centeredCaptions=z.strictObject({
  centered_names:z.literal(12),vertical_names:z.literal(6),explicit_names:z.union([z.literal(0),z.literal(12)]),
  matched_glyphs:z.literal(32),review_only:z.literal(true),annotation_gap_pt:z.literal(9),
  stroke_axis_gap_pt:z.literal(14.4),checked_strokes:z.literal(55),other_labels_with_contacts:z.literal(1),
  crossing_segment_pairs:z.literal(3),touching_segment_pairs:z.literal(1),verified_prints:z.literal(4),
});
const foldedArms=z.strictObject({
  single_markers:z.literal(1),elbow_arms:z.literal(2),evaluated_subsets:z.literal(16),best_partial_missing:z.literal(3),
  top_cuts_checked:z.literal(10),tail_overhang_mm:z.literal('0.0392'),tail_used:z.literal(false),
  published_glyphs:z.literal(668),published_shield_glyphs:z.literal(7),plotted_shield_characters:z.literal(47),
  flag_labels:z.literal(22),inline_labels:z.literal(4),review_only:z.literal(true),shield_strokes:z.literal(66),
  crossing_segment_pairs:z.literal(17),touching_segment_pairs:z.literal(1),verified_prints:z.literal(4),
});
const connectorRevision=foldedArms.extend({
  plotted_shield_characters:z.literal(7),shield_strokes:z.literal(14),connector_glyphs:z.literal(25),
  crossing_segment_pairs:z.literal(0),touching_segment_pairs:z.literal(0),pin_clearance_pt:z.literal(1.02),
  frame_clearance_pt:z.literal(1.02),annotations:z.literal(198),nonwire_paths:z.literal(2496),
  pads:z.strictObject({
    pad_glyphs:z.literal(33),compact_labels:z.literal(6),short_pads:z.literal(9),
    max_short_error_mm:z.literal(0.026925),middle_error_mm:z.literal(0.005646),shield_glyphs:z.literal(7),
    board_contacts:z.literal(22),hidden_multi_pads:z.literal(16),registered_wires:z.literal(101),
    max_wire_error_pt:z.literal(0.06106),
  }),
});
const alignedConnectors=connectorRevision.extend({
  resistor_contacts:z.strictObject({
    references:z.literal(2),labels:z.literal(4),affected_labels:z.literal(2),
    name_crossings:z.literal(4),value_crossings:z.literal(5),crossing_segment_pairs:z.literal(9),
    touching_segment_pairs:z.literal(0),review_required:z.literal(true),
  }),
  halfturn_source:z.strictObject({
    attributes:z.literal(12),supply_values:z.literal(8),diode_pairs:z.literal(2),distinct_glyphs:z.literal(42),
    max_anchor_error_mm:z.literal(0.017851),registered_wires:z.literal(101),max_wire_error_pt:z.literal(0.06106),
  }),
  halfturn_print:z.strictObject({
    attributes:z.literal(12),glyphs:z.literal(42),strokes:z.literal(62),letter_gaps:z.literal(30),
    min_letter_gap_pt:z.literal(1.56),max_letter_gap_pt:z.literal(1.68),max_anchor_error_pt:z.literal(0.351),
    diode_clearance_pt:z.tuple([z.literal(3.694),z.literal(3.581)]),
    diode_wire_clearance_pt:z.tuple([z.literal(8.64),z.literal(8.52)]),
    name_value_clearance_pt:z.tuple([z.literal(2.88),z.literal(2.88)]),
    supply_clearance_pt:z.tuple([z.literal(2.64),z.literal(2.64),z.literal(2.64),z.literal(2.64),
      z.literal(2.64),z.literal(2.76),z.literal(2.64),z.literal(2.64)]),
    min_clearance_pt:z.literal(2.64),crossing_segment_pairs:z.literal(0),touching_segment_pairs:z.literal(0),
  }),
});
const supplySpacing=z.strictObject({
  affected_prints:z.literal(4),width_pt:z.literal(8),height_pt:z.literal(12),review_only:z.literal(true),
});
const supplyArms=z.strictObject({
  connected_pads:z.literal(73),pads_by_arm:z.tuple([z.literal(1),z.literal(1),z.literal(2),z.literal(1)]),
  incident_unmarked_crossings:z.literal(1),external_supply_segments:z.literal(2),
  evaluated_subsets:z.literal(16),complete_subsets:z.literal(1),best_partial_missing:z.literal(4),
  review_only:z.literal(true),
});
const camFlags={wires:58,pairs:326,missed:9,labelPairs:9,vertical:0,mirrored:0,glyphs:92,beforeStrokes:44,fixedStrokes:42};
const lanFlags={missed:57,labelPairs:8,vertical:0,mirrored:1,glyphs:52,beforeStrokes:86};
const flagCases=new Map([
  [22,{wires:54,pairs:112,missed:21,labelPairs:13,vertical:3,mirrored:0,glyphs:112,beforeStrokes:46,fixedStrokes:44}],
  [23,{...lanFlags,wires:136,pairs:718,fixedStrokes:84}],
  [24,{...lanFlags,wires:137,pairs:693,fixedStrokes:85}],
  [26,camFlags],[27,camFlags],[28,camFlags],[29,camFlags],
]);
const subsetChecks={
  evaluated_subsets:z.literal(64),complete_subsets:z.literal(1),best_partial_missing:z.literal(5),
  one_endpoint_omitted:z.tuple([z.literal(5),z.literal(5),z.literal(5),z.literal(5),z.literal(8),z.literal(8)]),
  review_only:z.literal(true),
};
const doubleTee=z.strictObject({
  rejected_before_selection:z.literal(1),detached_marks:z.literal(2),endpoints:z.literal(6),
  verified_pads:z.literal(52),signal_pads:z.literal(6),signal_wires:z.literal(13),
  ...subsetChecks,
});
const supplyCross=z.strictObject({
  status:z.literal('bounded_candidate_only'),free_tips:z.literal(4),secondary_forks:z.literal(2),
  local_pads:z.literal(5),remote_pads:z.literal(1),remote_edges:z.literal(2),
  missing_local:z.literal(8),missing_including_remote:z.literal(13),
  subsets:z.literal(16),local_complete:z.literal(2),all_complete:z.literal(1),
  partitions:z.literal(15),local_partition_solutions:z.literal(2),network_partition_solutions:z.literal(1),
  review_only:z.literal(true),write_authorized:z.literal(false),engineering_verified:z.literal(false),
  old_refusal:z.literal(true),exact_inverse:z.literal(true),matched_before:z.literal(18),matched_after:z.literal(31),
  paired_lands:z.literal(true),otherwise_hidden_failures:z.literal(9),
  alternate_encodings:z.literal(16),same_wire_count:z.literal(1),exact_original:z.literal(1),
});
const contactBase={
  circuit_annotations:z.literal(47),circuit_strokes:z.literal(244),circuit_segments:z.literal(693),
};
const contactWarning=z.strictObject({
  ...contactBase,crossing_texts:z.literal(2),crossing_segment_pairs:z.literal(6),touching_segment_pairs:z.literal(0),
  ground_pad_crossings:z.literal(2),connector_name_crossings:z.literal(4),
  review_only:z.literal(true),write_authorized:z.literal(false),
});
const layoutProof=z.strictObject({
  ...contactBase,crossing_texts:z.literal(0),crossing_segment_pairs:z.literal(0),touching_segment_pairs:z.literal(0),
  ground_pad_crossings:z.literal(0),connector_name_crossings:z.literal(0),
  review_only:z.literal(true),write_authorized:z.literal(false),
  ground_pad_gap_mpt:z.literal(1260),connector_name_gap_mpt:z.literal(1320),
});
const switchTee=z.strictObject({
  detached_marks:z.literal(2),endpoints:z.literal(6),verified_pads:z.literal(23),
  local_pads:z.literal(5),remote_pads:z.literal(1),signal_wires:z.literal(12),central_arms:z.literal(4),
  ...subsetChecks,verified_prints:z.literal(4),
  frame_corners:z.literal(4),label_pairs:z.literal(5),mirrored_inputs:z.literal(3),
  label_strokes:z.literal(76),switch_fields:z.literal(2),field_strokes:z.literal(37),
  contacts:z.discriminatedUnion('crossing_texts',[contactWarning,layoutProof]),
});
const receipt=z.strictObject({
  binding:stamp,
  observations:z.strictObject({
    supply_cross:supplyCross.optional(),
    double_tee:doubleTee.optional(),switch_tee:switchTee.optional(),folded_arms:foldedArms.optional(),
    connector_revision:z.union([connectorRevision,alignedConnectors]).optional(),
    release_links:releaseLinks.optional(),offset_links:offsetLinks.optional(),supply_arms:supplyArms.optional(),
    supply_spacing:supplySpacing.optional(),centered_captions:centeredCaptions.optional(),
    publication:published.optional(),net_flags:netFlags.optional(),print_paths:printPaths.optional(),
    case:count.positive(),counts:states(board),covered:z.literal(true),repair_visible:z.literal(true),
    scoped_match:z.literal(true),pairs:z.strictObject({before_undo:proof,clean_fixed:proof}),
    text:states(z.strictObject({characters:count,shx_annotations:count})),
    before_fixed_changed_pixels:z.strictObject({'72':count.positive(),'144':count.positive()}),
    engineering_verified:z.literal(false),signoff_verified:z.literal(false),write_authorized:z.literal(false),
  }),
});

interface Host extends ReviewHost {
  // Trusted host functions only. The model supplies neither a path nor an expected result.
  currentSha256:string;
  caseNumber:number;
}

function requireReview(ok:unknown):asserts ok {
  if (!ok) throw Error('REPAIR_REVIEW_UNVERIFIED');
}

function compare(value:unknown,expected:z.infer<typeof stamp>,caseNumber:number) {
  const {binding,observations:obs}=receipt.parse(value);
  requireReview(isDeepStrictEqual(binding,expected) && obs.case===caseNumber);
  const {before,undo,fixed,clean}=obs.counts;
  requireReview(isDeepStrictEqual(before,undo) && isDeepStrictEqual(fixed,clean));
  const {pairs,missed,...geometry}=before;
  requireReview(missed>0 && isDeepStrictEqual({...geometry,pairs:pairs+missed,missed:0},fixed));
  const entities=obs.pairs.clean_fixed.checked;
  requireReview(obs.pairs.before_undo.checked===entities && entities>=fixed.wires+fixed.instances);
  const text=obs.text.clean;
  requireReview(text.characters+text.shx_annotations>0 && Object.values(obs.text).every(t=>isDeepStrictEqual(t,text)));
  const paper=obs.publication;
  // Each supplementary publication check has its own pinned scope.
  // A complete repair cannot erase an outstanding discrepancy.
  requireReview((caseNumber===21)===(paper!==undefined));
  if (paper) requireReview(
    paper.registered_wires===fixed.wires && paper.registered_wires===59 &&
    paper.upright_labels===14 && paper.half_turn_inputs===7 &&
    paper.matched_text===13 && paper.disputed_text===1 &&
    text.shx_annotations>=paper.upright_labels,
  );
  const labels=obs.net_flags,paths=obs.print_paths;
  const ref=flagCases.get(caseNumber),links=obs.release_links;
  requireReview((caseNumber===23 || caseNumber===24)===(links!==undefined));
  const supply=obs.supply_arms;
  const legacy=caseNumber===26 || caseNumber===27;
  const centered=obs.centered_captions,spacing=obs.supply_spacing;
  requireReview(legacy===(spacing!==undefined));
  requireReview((caseNumber===28 || caseNumber===29)===(centered!==undefined));
  requireReview((legacy || !!centered)===(supply!==undefined));
  if (supply) {
    const earlier=caseNumber===26 || caseNumber===28;
    if (centered) requireReview(centered.explicit_names===(earlier?0:12));
    requireReview(fixed.instances===(earlier?41:44) && fixed.pins===74 && fixed.contours===(earlier?215:227) &&
      fixed.junctions===7 && entities===(earlier?589:607) && text.characters===0 && text.shx_annotations===136);
  }
  const offset=obs.offset_links;
  requireReview((caseNumber===25)===(offset!==undefined));
  const folded=obs.folded_arms;
  requireReview((caseNumber===30)===(folded!==undefined));
  const connectors=obs.connector_revision;
  requireReview((caseNumber===31 || caseNumber===32)===(connectors!==undefined));
  const rotated=connectors && 'halfturn_source' in connectors;
  requireReview((caseNumber===32)===!!rotated);
  const tees=obs.double_tee,sw=obs.switch_tee,cross=obs.supply_cross;
  requireReview((caseNumber===33)===(tees!==undefined));
  requireReview((caseNumber===34 || caseNumber===35)===(sw!==undefined));
  requireReview((caseNumber===35)===(cross!==undefined));
  requireReview((caseNumber===35)===(sw?.contacts.crossing_texts===0));
  if (sw) requireReview(
    !labels && paths && fixed.wires===36 && fixed.instances===23 && fixed.pins===27 &&
    fixed.contours===3652 && fixed.junctions===8 && fixed.pairs===31 && missed===14 &&
    entities===3804 && text.characters===0 && text.shx_annotations===62 &&
    paths.printed_wires===fixed.wires && paths.changed_endpoints===sw.endpoints &&
    paths.before_strokes===25 && paths.fixed_strokes===23 && paths.stroke_grouping_changed,
  );
  else if (tees) requireReview(
    !labels && paths && fixed.wires===96 && fixed.instances===17 && fixed.pins===56 &&
    fixed.contours===133 && fixed.junctions===18 && fixed.pairs===69 && missed===14 &&
    entities===375 && text.characters===0 && text.shx_annotations===94 &&
    paths.printed_wires===fixed.wires && paths.changed_endpoints===tees.endpoints &&
    paths.before_strokes===40 && paths.fixed_strokes===38 && paths.stroke_grouping_changed,
  );
  else if (folded || connectors) requireReview(
    !labels && paths && fixed.wires===101 && fixed.instances===72 && fixed.pins===119 &&
    fixed.contours===423 && fixed.junctions===21 && fixed.pairs===985 && missed===6 &&
    entities===(connectors?997:996) && text.shx_annotations===(connectors?198:197) && text.characters===0 &&
    paths.printed_wires===fixed.wires && paths.changed_endpoints===4 && paths.stroke_grouping_changed &&
    paths.before_strokes===66 && paths.fixed_strokes===64,
  );
  else if (offset) requireReview(
    !labels && paths && offset.registered_wires===fixed.wires && fixed.pairs===755 && missed===14 &&
    fixed.instances===86 && fixed.pins===195 && fixed.contours===453 && fixed.junctions===48 &&
    entities===1097 && text.shx_annotations===323 && text.characters===0 &&
    paths.printed_wires===fixed.wires && paths.changed_endpoints===4 &&
    paths.before_strokes===62 && paths.fixed_strokes===59 && paths.stroke_grouping_changed,
  );
  else if (!ref) requireReview(!labels && !paths);
  else requireReview(
    labels && paths && fixed.wires===ref.wires && fixed.pairs===ref.pairs && missed===ref.missed &&
    labels.registered_wires===fixed.wires && labels.label_pairs===ref.labelPairs &&
    labels.matched_flags===labels.label_pairs*2 && labels.vertical_labels===ref.vertical &&
    labels.mirrored_inputs===ref.mirrored && labels.matched_glyphs===ref.glyphs &&
    text.shx_annotations>=labels.matched_flags && paths.printed_wires===fixed.wires &&
    paths.changed_endpoints===4 && paths.before_strokes===ref.beforeStrokes &&
    paths.fixed_strokes===ref.fixedStrokes && paths.stroke_grouping_changed,
  );
  return {restored_pairs:missed,matched_pairs:fixed.pairs,checked_entities:entities,
    ...(cross && {supply_cross:cross}),
    ...(sw && paths && {switch_tee:sw,print_paths:paths,
      review_tasks:[cross?'check_label_clearance':'review_text_crossings','trace_remote_supply',
        'check_both_tees','verify_six_endpoints','inspect_central_cross',
        ...(cross?['compare_supply_partitions','check_secondary_forks'] as const:[]),
        'review_mirrored_labels','review_plot_strokes'] as const}),
    ...(tees && paths && {double_tee:tees,print_paths:paths,
      review_tasks:['check_both_tees','verify_six_endpoints','check_arm_membership','review_plot_strokes'] as const}),
    ...(labels && paths && {net_flags:labels,print_paths:paths}),
    ...(links && {release_links:links}),
    ...(connectors && paths && {connector_revision:connectors,print_paths:paths,
      review_tasks:[...(rotated?['review_resistor_contacts'] as const:[]),
        'check_bottom_stub','check_folded_arms','compare_mixed_labels',
        'verify_compact_pad_map','verify_connector_values',
        ...(rotated?['review_halfturn_clearance'] as const:[]),'review_plot_strokes'] as const}),
    ...(folded && paths && {folded_arms:folded,print_paths:paths,
      review_tasks:['check_folded_arms','check_bottom_stub','compare_mixed_labels',
        'review_shield_caption','verify_device_values','review_plot_strokes'] as const}),
    ...(supply && centered && {supply_arms:supply,centered_captions:centered,
      review_tasks:['inspect_unmarked_crossing','trace_remote_supply','check_arm_membership',
        'verify_name_alignment','review_resistor_contacts','review_plot_strokes'] as const}),
    ...(supply && spacing && {supply_arms:supply,supply_spacing:spacing,
      review_tasks:['inspect_unmarked_crossing','trace_remote_supply','check_arm_membership','check_supply_label_spacing','review_plot_strokes'] as const}),
    ...(offset && paths && {offset_links:offset,print_paths:paths,
      review_tasks:['compare_equidistant_leads','check_coincident_pins','verify_remote_pads','review_plot_strokes'] as const}),
    ...(paper && {publication:paper}),
    before_fixed_changed_pixels:obs.before_fixed_changed_pixels};
}

export async function runRepairReview(root:string,host:Host,factory:typeof createLiveRuntime) {
  const {signal,caseNumber,currentSha256}=host;
  const checkActive=()=>requireReview(host.currentSha256===currentSha256 && host.caseNumber===caseNumber);
  const snapshot=async()=>{
    digest.parse(currentSha256);
    count.min(9).max(35).parse(caseNumber);
    const expected=stamp.parse(await host.snapshot(signal));
    checkActive();
    requireReview(expected.drawing_sha256===currentSha256);
    return expected;
  };
  const result=await runEvidenceReview(root,host,factory,'repair',snapshot,(value,binding)=>{
    checkActive();
    return {status:'scoped_match' as const,...compare(value,binding,caseNumber)};
  });
  if (result.status==='unverified') return result;
  const next=result.supply_cross?'check_label_clearance':result.switch_tee?'review_text_crossings':result.double_tee?'check_both_tees':result.connector_revision && 'resistor_contacts' in result.connector_revision?
    'review_resistor_contacts':result.connector_revision?'check_bottom_stub':
    result.folded_arms?'review_shield_caption':
    result.centered_captions?'review_resistor_contacts':result.supply_arms?'review_supply_arms':
    result.offset_links?'review_offset_labels':result.publication?'review_published_labels':
    result.release_links?'review_release_and_plot':
    result.print_paths?'review_plot_strokes':'human_review';
  return {...result,next} as const;
}
