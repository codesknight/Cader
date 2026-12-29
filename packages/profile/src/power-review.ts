import { isDeepStrictEqual } from 'node:util';
import { z } from 'zod';
import type { createLiveRuntime } from '@cader/dsh-adapter';
import { runEvidenceReview, type ReviewHost } from './evidence-review.js';

const digest=z.string().regex(/^[0-9a-f]{64}$/);
const mapEdition={
  schematic_sha256:'a6f298cd626f58052b6dc2be218c263395c606f06c78372b4cd761d1968f31fd',
  board_sha256:'b04cfff1fa93df2800e5bf72850cc3653c512d579b89e029e189a92cdb2d1670',
  publication_sha256:'63a7587d8f759414440caeb28f22c088c7734ea6dbc741e9acdae4f7425ce6b5',
} as const;
// Independent controls for the registered four-sheet board. The looser
// position test deliberately admits the opposite mirror and swaps the target.
const siteControl={
  independent_nets:38,pose_candidates:64,pose_matches:1,best_alternative:8,reference_pads:47,
  endpoint_hits:43,endpoint_nets:40,ground_without_endpoint:4,layer:16,tolerance_pm:6250,max_error_pm:4189,
  map_controls:123,map_control_devices:29,map_orientation_hypotheses:16,map_controls_excluding_target:63,
  map_pad_centers:64,map_marker_hypotheses:2,map_threshold_mpt:120,loose_threshold_mpt:180,wrong_mirror_hits:64,
  target_position_supported:true,loose_threshold_swaps_target:true,review_only:true,
  board_geometry_verified:false,physical_continuity_verified:false,pour_verified:false,write_authorized:false,
} as const;
// The same published sheet can be reviewed with or without the additional
// site controls. The host must bind that choice before dispatch.
const shield={
  schematic_sha256:z.literal('a765c8f4d24beb2cbad12ba4a4b815a0153861e60cdec544e9139294537031f1'),
  board_sha256:z.literal('c27a071f68e2ba8d0b25a218a98d475b20bc76cd47c24e563213413f844d8e2a'),
  publication_sha256:z.literal('14c51fee7d65cccf97a7a70a80dc67ab565b2a3941819b5c4bd72cc75f2176c7'),
};
const aliasEdition={
  schematic_sha256:'2ea2a08fd765075f5003c33a75bd2b41e8843855b2edd43e0a7d7b6492649110',
  board_sha256:'2add0ca28950d72f27b56d1f2a5669498f76f8a3b40e21c4f6ae6af2311fd888',
} as const;
const aliasBinding=z.strictObject({
  scope:z.literal('supply_alias'),
  schematic_sha256:z.literal(aliasEdition.schematic_sha256),
  board_sha256:z.literal(aliasEdition.board_sha256),
});
const printBinding=aliasBinding.extend({
  scope:z.literal('supply_print'),
  publication_sha256:z.literal('bb144f4a39cadbd9b3c026e2b3245b3f0ab14abd78f4e3a0c1bdcfb46ae1af90'),
});
// The print compares vector paths from one author edition. These counts
// provide neither an independent measurement nor a net alias.
const printControl={
  registration_wires:675,explicit_wires:21,default_wires:72,matched_wires:768,wire_tolerance_mpt:85,
  symbol_strokes:3,symbol_wire_ends:1,instance_paths:19,explicit_paths:19,default_paths:14,
  instance_segments:35,explicit_segments:35,default_segments:32,omissions_rejected:19,
  substitutions_rejected:342,same_symbol_controls:17,controls_upright:13,controls_rotated:1,
  controls_crossing_boundary:2,controls_mirrored:1,instance_matches_explicit:true,instance_matches_default:false,
  alias_verified:false,electrical_verified:false,engineering_verified:false,print_legibility_verified:false,
  whole_page_verified:false,baseline_admitted:false,review_only:true,write_authorized:false,repair_authorized:false,
} as const;
const aliasControl={
  status:'counted',baseline:'wrong_supply',supply_references:117,conflicting_references:1,
  same_symbol_controls:17,local_pads:5,remote_pads:6,default_pads:38,connected_devices:157,
  connected_pins:559,multi_pad_pins:9,connected_pads:615,signals:139,terminal_pairs:21072,
  default_missing_pairs:30,default_extra_pairs:190,merged_extra_pairs:418,isolated_missing_pairs:30,
  indistinguishable_variants:4,review_only:true,write_authorized:false,repair_authorized:false,
  engineering_verified:false,electrical_verified:false,alias_verified:false,baseline_admitted:false,
} as const;
const groundControl={
  schematic_wires:204,registration_wires:90,matched_wires:171,unmatched_source_wires:33,
  unmatched_printed_wires:33,unmatched_ground_wires:4,vertical_resistors:7,fixed_resistors:3,
  shifted_sites:4,site_permutations:24,body_assignments:6,name_assignments:1,name_strokes:70,
  value_strokes:24,ground_strokes:72,gray_close_pairs:0,overlap_control_mpt:2460,
  conditional_ground_wires:4,conditional_opposite_wires:4,board_contactrefs:8,
  conditional:true,wrong_name_rejected:true,half_turn_symmetric:true,printed_pin_order_verified:false,
  whole_sheet_verified:false,physical_continuity_verified:false,pour_verified:false,
  write_authorized:false,review_only:true,
} as const;
// Only this registered edition has the two independent single-pad paths
// and the separate board legend controls. No implicit ground edges.
const peerEdition={
  schematic_sha256:'9e594315870e1755e1015b7adcb21a3a8eb64f1cac91eed09087e23f54461d7b',
  board_sha256:'62cf7bbb747ec8ddf0e51cee6b38c9bed7e8dd07b0756274c88e371646bab673',
} as const;
const peerBinding=z.strictObject({
  scope:z.literal('supply_peer'),
  schematic_sha256:z.literal(peerEdition.schematic_sha256),
  board_sha256:z.literal(peerEdition.board_sha256),
});
const peerControl={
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
} as const;
const pair=z.union([
  peerBinding,
  z.strictObject({schematic_sha256:digest,board_sha256:digest})
    .refine(p=>p.schematic_sha256!==p.board_sha256 &&
      p.schematic_sha256!==aliasEdition.schematic_sha256 && p.board_sha256!==aliasEdition.board_sha256 &&
      ![p.schematic_sha256,p.board_sha256].some(key=>
        key===peerEdition.schematic_sha256 || key===peerEdition.board_sha256)),
  z.strictObject(shield),
  z.strictObject({...shield,scope:z.literal('ground_sites')}),
  aliasBinding,printBinding,
  z.strictObject({
    schematic_sha256:z.literal(mapEdition.schematic_sha256),
    board_sha256:z.literal(mapEdition.board_sha256),
    publication_sha256:z.literal(mapEdition.publication_sha256),
  }),
]);
const published=z.strictObject({
  schematic_wires:z.literal(204),registration_wires:z.literal(90),matched_wires:z.literal(171),
  unmatched_source_wires:z.literal(33),unmatched_printed_wires:z.literal(33),unmatched_ground_wires:z.literal(4),
  connector_wires:z.literal(29),pin_stems:z.literal(28),junctions:z.literal(37),positive_controls:z.literal(2),
  board_only_wire_ends:z.literal(0),nearest_wire_millipt:z.literal(7740),mounting_holes:z.literal(3),
  pad_centers:z.literal(28),ground_pads:z.literal(3),octagon_draws:z.literal(56),
  whole_sheet_verified:z.literal(false),physical_continuity_verified:z.literal(false),
  pour_verified:z.literal(false),write_authorized:z.literal(false),review_only:z.literal(true),
});
const contours=z.record(z.string().regex(/^(?:[1-9]|1[0-6])$/),z.boolean());
const control=z.strictObject({
  explicit_schematic_reference:z.literal(true),schematic_wire_at_anchor:z.literal(true),
  schematic_junction_at_anchor:z.boolean(),board_wire_end_at_center:z.boolean(),inside_contour:contours,
});
const observation={
  direction:z.literal('pwr'),explicit_schematic_reference:z.literal(false),
  schematic_wire_at_anchor:z.literal(false),schematic_junction_at_anchor:z.literal(false),
  board_wire_end_at_center:z.literal(false),
};
const positive=z.int().positive().max(100000);
const contact=z.discriminatedUnion('kind',[
  z.strictObject({...observation,kind:z.literal('single_reference'),inside_contour:z.strictObject({}),
    signal_elements:z.strictObject({contactref:z.literal(1)}),controls:z.tuple([]),
    other_explicit_contacts:z.literal(0)}),
  z.strictObject({...observation,kind:z.literal('shared_signal'),inside_contour:contours,
    signal_elements:z.strictObject({contactref:positive,wire:positive.optional(),via:positive.optional(),
      polygon:positive.optional()}),controls:z.array(control).max(1024),other_explicit_contacts:positive}),
]);
const receipt=z.strictObject({
  binding:pair,publication:published.optional(),ground_sites:z.unknown().optional(),observations:z.strictObject({
    status:z.literal('power_discrepancy'),
    mapping:z.strictObject({status:z.literal('refused'),reason:z.literal('pin-to-signal mismatch')}),
    counts:z.strictObject({
      explicit_contacts:positive,board_contacts:positive,matched_contacts:positive,board_only:positive,
      schematic_only:z.literal(0),signal_conflicts:z.literal(0),other_board_only:z.literal(0),
      single_reference:z.int().min(0),shared_signal:z.int().min(0),
    }),
    details:z.array(contact).min(1).max(128),
    review_only:z.literal(true),write_authorized:z.literal(false),
    physical_continuity_verified:z.literal(false),pour_verified:z.literal(false),
  }),
});

function check(condition:unknown):asserts condition {
  if (!condition) throw Error('POWER_REVIEW_UNVERIFIED');
}

// Pinned, post-reveal results for three explicitly multi-sheet pairs. Keep the
// one-sheet refusal separate from the independent pin-to-pad comparison.
const somPages={sheets:3,cross_page_nets:22,supply_refs:87,multi_pad_pins:6,
  label_only_segments:1,empty_signals:0,contour_only_signals:1,board_geometry_verified:false};
const multiSheet=[
  {schematic_sha256:'946b7a787f3a8017ca2cb7ba43b803a4a5ffe052f14c4cea10ea7cf1701da793',
    board_sha256:'b2e6d39788874e6db026eb5ea864275bb397289436d733e150ec342f47066fce',
    explicit:693,extra:0,pages:{...somPages,pinrefs:762,package_checks:220}},
  {schematic_sha256:'cacfdd0d1ea4e2ddafe7fd9c93d88294161deeb9e52840ee377642d608a4843b',
    board_sha256:'d716ddd4d8dcae2039769b7109558343c9298fda59da1c5e2861051fe393c860',
    explicit:699,extra:0,pages:{...somPages,pinrefs:768,package_checks:223}},
  {schematic_sha256:mapEdition.schematic_sha256,board_sha256:mapEdition.board_sha256,
    explicit:450,extra:1,pages:{sheets:4,cross_page_nets:29,pinrefs:540,supply_refs:97,multi_pad_pins:3,
      package_checks:151,label_only_segments:0,empty_signals:1,contour_only_signals:0,board_geometry_verified:false}},
] as const;

function pageControl(binding:z.infer<typeof pair>) {
  const ref=multiSheet.find(r=>r.schematic_sha256===binding.schematic_sha256 ||
    r.board_sha256===binding.board_sha256);
  if (ref) {
    check(binding.schematic_sha256===ref.schematic_sha256 && binding.board_sha256===ref.board_sha256);
    if ('publication_sha256' in binding) check(isDeepStrictEqual(binding,mapEdition));
  }
  return ref;
}

function pageReport(value:unknown,binding:z.infer<typeof pair>,ref:typeof multiSheet[number]) {
  const {explicit,extra,pages}=ref;
  const site='publication_sha256' in binding;
  const details=extra?[{kind:'single_reference',direction:'pwr',signal_elements:{contactref:1},
    explicit_schematic_reference:false,schematic_wire_at_anchor:false,schematic_junction_at_anchor:false,
    schematic_label_at_anchor:false,non_orthogonal_board_rotation:true}]:[];
  check(isDeepStrictEqual(value,{binding,...(site && {pad_site:siteControl}),observations:{
    mapping:{status:'refused',reason:'expected one sheet'},
    status:extra?'power_discrepancy':'explicit_match',
    counts:{explicit_contacts:explicit,board_contacts:explicit+extra,matched_contacts:explicit,board_only:extra,
      schematic_only:0,signal_conflicts:0,single_reference:extra,shared_signal:0,other_board_only:0},
    details,pages,review_only:true,write_authorized:false,pour_verified:false,physical_continuity_verified:false,
  }}));
  const tasks=site?['check_single_contact_signals','compare_pin_one_orientation','check_unmatched_ground_pads']:
    extra?['check_single_contact_signals','verify_board_rotation']:
      ['check_cross_page_labels','review_contour_only_signals'];
  tasks.push('verify_cross_page_supply_names','compare_same_revision_records');
  return {status:'needs_evidence',mapping:'refused',next:tasks[0]!,review_tasks:tasks,
    explicit_contacts:explicit,board_contacts:explicit+extra,single_reference:extra,shared_signal:0,
    other_explicit_contacts:0,pages:{...pages},...(site && {pad_site:{...siteControl}}),
    physical_continuity_verified:false,pour_verified:false} as const;
}

// Keep component, net and file identifiers on the host. Only publish observations
// that can be reconciled against the complete set of differences.
function summarize(value:unknown,expected:z.infer<typeof pair>) {
  const report=receipt.parse(value);
  const {binding,publication,observations:{counts:c,details}}=report;
  const ground='scope' in expected && expected.scope==='ground_sites';
  check(Object.hasOwn(report,'ground_sites')===ground);
  if (ground) check(isDeepStrictEqual(report.ground_sites,groundControl));
  check(isDeepStrictEqual(binding,expected));
  check(c.explicit_contacts===c.matched_contacts && c.board_only===details.length &&
    c.board_contacts===c.matched_contacts+c.board_only);
  let shared=0,others=0;
  for (const item of details) {
    if (item.kind==='single_reference') continue;
    shared++;
    others+=item.other_explicit_contacts;
    check(item.signal_elements.contactref===item.other_explicit_contacts+1 &&
      item.controls.length<=item.other_explicit_contacts);
    const layers=Object.keys(item.inside_contour).sort();
    check(layers.length===(item.signal_elements.polygon??0));
    check(item.controls.every(row=>isDeepStrictEqual(Object.keys(row.inside_contour).sort(),layers)));
  }
  check(others<=c.explicit_contacts && shared===c.shared_signal && details.length-shared===c.single_reference);
  check(('publication_sha256' in expected)===(publication!==undefined));
  if (publication) {
    const net=details.find(row=>row.kind==='shared_signal');
    check(shared===1 && c.single_reference===1 && c.explicit_contacts===182 && net &&
      net.other_explicit_contacts===35 && net.controls.length===publication.positive_controls &&
      isDeepStrictEqual(net.signal_elements,{contactref:36,wire:69,via:37,polygon:2}) &&
      isDeepStrictEqual(net.inside_contour,{'1':false,'16':true}) &&
      net.controls.every(row=>!row.schematic_junction_at_anchor && !row.board_wire_end_at_center &&
        isDeepStrictEqual(row.inside_contour,net.inside_contour)));
  }
  const tasks=[];
  if (shared) tasks.push('verify_shared_power_net');
  if (c.single_reference) tasks.push('check_single_contact_signals');
  if (publication) tasks.push('review_unmatched_publication_wires');
  if (ground) tasks.push('compare_shifted_ground_sites','verify_printed_pin_order');
  tasks.push('compare_same_revision_records');
  return {status:'needs_evidence',mapping:'refused',next:tasks[0]!,review_tasks:tasks,
    explicit_contacts:c.explicit_contacts,board_contacts:c.board_contacts,
    single_reference:c.single_reference,shared_signal:shared,other_explicit_contacts:others,
    ...(publication && {publication}),...(ground && {ground_sites:{...groundControl}}),
    physical_continuity_verified:false,pour_verified:false} as const;
}

export async function runPowerReview(root:string,host:ReviewHost & {
  currentPair:z.infer<typeof pair>;
},factory:typeof createLiveRuntime) {
  const {signal}=host;
  let expected:z.infer<typeof pair>|undefined;
  return runEvidenceReview(root,host,factory,'power',async()=>{
    expected??=pair.parse(host.currentPair);
    pageControl(expected);
    const actual=pair.parse(await host.snapshot(signal));
    check(isDeepStrictEqual(actual,expected) && isDeepStrictEqual(pair.parse(host.currentPair),expected));
    return actual;
  },(value,binding)=>{
    check(isDeepStrictEqual(pair.parse(host.currentPair),binding));
    if ('scope' in binding && binding.scope==='supply_peer') {
      check(isDeepStrictEqual(value,{binding,observations:peerControl}));
      const tasks=['review_unassigned_pad_touch','verify_shared_power_net','compare_remote_pin_endpoints',
        'check_unmarked_supply_crossing','compare_supply_partitions','review_board_legends',
        'compare_same_revision_records'];
      return {status:'needs_evidence',mapping:'refused',next:tasks[0]!,review_tasks:tasks,
        supply_peer:structuredClone(peerControl),physical_continuity_verified:false,pour_verified:false} as const;
    }
    if ('scope' in binding && (binding.scope==='supply_alias' || binding.scope==='supply_print')) {
      const printed=binding.scope==='supply_print';
      check(isDeepStrictEqual(value,{binding,observations:aliasControl,
        ...(printed && {supply_print:printControl})}));
      const tasks=['check_supply_value_override','compare_explicit_pad_assignments','verify_published_supply_text'];
      if (printed) tasks.push('review_excluded_supply_symbols','confirm_supply_intent');
      tasks.push('compare_same_revision_records');
      return {status:'needs_evidence',mapping:'refused',next:tasks[0]!,review_tasks:tasks,
        supply_alias:{...aliasControl},...(printed && {supply_print:{...printControl}}),
        physical_continuity_verified:false,pour_verified:false} as const;
    }
    const ref=pageControl(binding);
    return ref?pageReport(value,binding,ref):summarize(value,binding);
  });
}
