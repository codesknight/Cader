// Observations belong to a single pair and a single review scope. The peer
// review and the rectangle measurement intentionally use the same originals.
import { isDeepStrictEqual } from 'node:util';
import { z } from 'zod';

// Only this registered edition has the two independent single-pad paths
// and the separate board legend controls. No implicit ground edges.
const peerEdition={
  schematic_sha256:'9e594315870e1755e1015b7adcb21a3a8eb64f1cac91eed09087e23f54461d7b',
  board_sha256:'62cf7bbb747ec8ddf0e51cee6b38c9bed7e8dd07b0756274c88e371646bab673',
} as const;
const peerFiles={
  schematic_sha256:z.literal(peerEdition.schematic_sha256),
  board_sha256:z.literal(peerEdition.board_sha256),
};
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

const islandEdition={
  schematic_sha256:'cd91f7c73091537c021224ae7881ab877059897201d2a442b594361c2159b148',
  board_sha256:'092791a556fce67c5b92dbf981b82b2ae9cc7737012d89fcd86856bc9c0ee65b',
} as const;
const branchEdition={
  schematic_sha256:'3a659bcf83c7a3dbab167e72f4094b0d8989312ec46dc337731f007b2e31838e',
  board_sha256:'b06c6150d21e6bee11904e26b96b6a4dd697570094a4edeee246a736d4272f11',
} as const;
const reserved=new Set<string>([peerEdition,islandEdition,branchEdition].flatMap(pair=>Object.values(pair)));
export function reservedBoardDigest(key:string){return reserved.has(key);}

const branchFiles={
  schematic_sha256:z.literal(branchEdition.schematic_sha256),
  board_sha256:z.literal(branchEdition.board_sha256),
};
export const boardBinding=z.discriminatedUnion('scope',[
  z.strictObject({...branchFiles,scope:z.literal('branch_diagnosis')}),
  z.strictObject({...branchFiles,scope:z.literal('six_terminal_replay')}),
  z.strictObject({...peerFiles,scope:z.literal('supply_peer')}),
  z.strictObject({...peerFiles,scope:z.literal('pad_touch')}),
  z.strictObject({
    scope:z.literal('supply_islands'),
    schematic_sha256:z.literal(islandEdition.schematic_sha256),
    board_sha256:z.literal(islandEdition.board_sha256),
  }),
]);

const islands={
  schematic:{
    status:'observed_pair_only',branched_segments:4,branched_pads:6,branched_edges:10,branched_forks:2,
    branched_crossing_edges:2,branched_other_crossings:3,single_segments:9,single_pads:9,single_edges:11,
    single_crossing_edges:2,single_other_crossings:0,supply_symbols:13,mutual_crossings:1,same_device:true,
    isolation_verified:false,engineering_verified:false,review_only:true,write_authorized:false,
  },
  inventory:{status:'matched',connected_devices:19,connected_pins:58,multi_pad_pins:0,connected_pads:58,signals:17},
  board:{
    centres_inside_both:58,
    supply:{supply_endpoints:6,supply_tracks:13,supply_vias:1,supply_cut_refusals:14},
    shared:{components:5,via_only:3,tracks:3,vias:4,endpoints:4,without_endpoint:5,routed_pairs:3,
      one_pad_trees:1,three_pad_trees:1,terminal_only_refused:true},
    additional:{single_layer_pins:2,split_layer_pins:1,routed_pairs:6,declared_pairs:8,plating_verified:false},
  },
  review_only:true,write_authorized:false,physical_continuity_verified:false,pour_verified:false,
  engineering_verified:false,
} as const;
const touch={
  status:'edge_contact_only',rectangular_pads:90,assigned_pads:89,unassigned_pads:1,pairs:4005,
  shared_edges:1,corner_touches:0,area_overlaps:0,near_gaps:0,other_pairs:4004,
  comparison_um:127,next_gap_um:300,edge_length_um:1000,vertical_edge:true,
  footprint_pads:4,mapped_pins:3,distinct_signals:3,ground_pads:33,review_only:true,
  write_authorized:false,physical_continuity_verified:false,drc_verified:false,engineering_verified:false,
} as const;

// The three independent interventions share one pair, never a combined fault.
// Separate partial electrical evidence from an actual byte-exact inverse.
const observationOnly={
  review_only:true,write_authorized:false,engineering_verified:false,physical_continuity_verified:false,
} as const;
const branchControls={
  transfer:{
    ...observationOnly,status:'post_reveal_only',connected_devices:111,connected_pads:305,signals:75,
    natural:3,baseline_refused:3,prior_method_refusals:15,supply_missing_pairs:189,duplicate_missing_pairs:42,
    duplicate_center_records:2,unrouted_on_duplicate_net:1,exact_inverses:1,still_refused:2,
    projection_authorized:false,
    six_terminal:{
      ...observationOnly,status:'candidate',arm_sizes:[1,1,1,3],secondary_junctions:2,
      missing_pairs:12,matched_before:1936,matched_after:1948,subsets_tested:16,complete_masks:[15],
      route:{
        terminals:6,trace_edges:11,edge_cuts:11,unmodeled_polygons:4,
        other_signals:{
          unrouted:1,foreign_contacts:16,separate_stub_edges:1,centres_inside_one_pad:true,
          board_complete:false,physical_continuity_verified:false,
        },
      },
      projection_authorized:false,electrical_verified:false,repair_authorized:false,
    },
  },
  ground:{
    ...observationOnly,local_pads:4,remote_pads:46,supply_segments:32,single_wire_leaves:18,leaf_devices:17,
    missing_local:5,missing_network:189,missing_with_leaves:77,missing_leaves_if_supply_omitted:72,
    subsets:16,local_complete:2,with_leaves_complete:1,partitions:15,local_partition_solutions:2,
    leaf_partition_solutions:1,matched_lands:22,board_contacts:50,board_tracks:0,board_vias:32,
    board_polygons:2,pour_verified:false,
  },
  duplicate:{
    ...observationOnly,status:'double_supply_observed',arms:4,local_pads:3,remote_leaf_pads:1,signal_pads:16,
    single_sites:83,center_records:2,records_preserved:true,subsets:16,partitions:15,object_assignments:16,
    missing_pairs:42,three_arm_missing:39,local_subset_solutions:2,local_partition_solutions:2,
    local_object_solutions:4,leaf_subset_solutions:1,leaf_partition_solutions:1,leaf_object_solutions:2,
    leaf_runner_up:3,signal_subset_solutions:1,signal_partition_solutions:1,signal_object_solutions:2,
    signal_runner_up:15,unrouted:1,other_segment:true,separate_stub_edges:1,centres_inside_one_pad:true,
    board_complete:false,object_identity_verified:false,
  },
} as const;

// Trial 3 only. In source wire order the third arm feeds both secondary
// junctions. Across a cut, each terminal on one side loses a pair with
// every terminal on the other. Pairs within an arm always stay connected.
function replayControl(){
  const tree=branchControls.transfer.six_terminal;
  const sizes=[1,1,3,1];
  const full=(1<<sizes.length)-1;
  const gaps=Array.from({length:full+1},(_,mask)=>{
    let missing=0;
    for(const [i,a] of sizes.entries()){
      for(const [j,b] of sizes.entries()){
        if(i<j && !((mask & (1<<i)) && (mask & (1<<j))))missing+=a*b;
      }
    }
    return missing;
  });
  const observations={
    ...observationOnly,status:'six_terminal_memory_replay',
    matched_pairs:[tree.matched_before,tree.matched_after,tree.matched_before,tree.matched_after],
    subset_missing_pairs:gaps,complete_subsets:gaps.filter(n=>n===0).length,
    arms:sizes.length,secondary_junctions:tree.secondary_junctions,wires:325,
    objects_per_state:2541,changed_endpoints:sizes.length,unchanged_objects:2541-sizes.length,
    model_items:934,model_texts:340,block_texts:208,reference_chains:176,
    unrouted_elsewhere:tree.route.other_signals.unrouted,
    dot_geometry_verified:false,stroke_widths_verified:false,printed_appearance_verified:false,
    cad_verified:false,repair_authorized:false,projection_authorized:false,
  } as const;
  // Rank checks by the loss if this is the only arm still disconnected.
  // The one-based ordinal is local to this trial, never a CAD identifier.
  const arm_review=sizes.map((terminals,i)=>({
    arm:i+1,terminals,missing_if_omitted:gaps[full^(1<<i)]!,
  })).sort((a,b)=>b.missing_if_omitted-a.missing_if_omitted || a.arm-b.arm);
  return {observations,arm_review};
}

export function boardReport(value:unknown,binding:z.infer<typeof boardBinding>){
  // Require the full independent control, including all negative attestations.
  // Never forward raw values, identifiers, coordinates or host-supplied tasks.
  const limits={physical_continuity_verified:false,pour_verified:false} as const;
  function plan<T extends object>(observations:T,tasks:[string,...string[]]){
    if(!isDeepStrictEqual(value,{binding,observations}))throw Error('POWER_REVIEW_UNVERIFIED');
    return {status:'needs_evidence',mapping:'refused',next:tasks[0],review_tasks:tasks} as const;
  }
  switch(binding.scope){
    case 'six_terminal_replay': {
      const {observations,arm_review}=replayControl();
      if(!isDeepStrictEqual(value,{binding,observations}))throw Error('POWER_REVIEW_UNVERIFIED');
      const tasks=['check_secondary_branch_anchors','verify_endpoint_identity_and_inverse',
        'compare_same_revision_pin_symbols','verify_stroke_widths','review_unrouted_stub',
        'verify_native_reopen_and_rollback','compare_whole_sheet_prints'] as const;
      return {
        status:'needs_evidence',mapping:'matched',next:tasks[0],review_tasks:tasks,
        trial:3,arm_review,six_terminal_replay:observations,...limits,board_complete:false,
        cad_verified:false,repair_authorized:false,projection_authorized:false,
      } as const;
    }
    case 'branch_diagnosis': {
      // Object identity takes priority over topology. No local count can
      // establish which of the two identical XML records an editor targets.
      if(!isDeepStrictEqual(value,{binding,observations:branchControls}))throw Error('POWER_REVIEW_UNVERIFIED');
      const blockers=[
        {trial:2,reason:'ambiguous_marker',tasks:['verify_duplicate_marker_identity','review_unrouted_stub']},
        {trial:1,reason:'no_explicit_ground_tracks',tasks:['check_remote_supply_anchors','verify_actual_pour']},
        {trial:3,reason:'memory_only',tasks:['check_six_terminal_projection','compare_same_revision_records']},
      ] as const;
      return {
        status:'needs_evidence',mapping:'matched',next:blockers[0].tasks[0],
        review_tasks:blockers.flatMap(row=>[...row.tasks]),blockers,
        branch_diagnosis:structuredClone(branchControls),...limits,board_complete:false,
        repair_authorized:false,projection_authorized:false,
      } as const;
    }
    case 'supply_islands':
      return {...plan(islands,['review_via_only_components','compare_missing_ground_endpoints',
        'verify_split_layer_pad','verify_actual_pour','check_unmarked_supply_crossing',
        'compare_same_revision_records']),supply_islands:structuredClone(islands),...limits};
    case 'pad_touch':
      return {...plan(touch,['confirm_unassigned_pad_intent','compare_footprint_pin_map',
        'verify_manufactured_clearance','compare_same_revision_records']),pad_touch:{...touch},...limits};
    case 'supply_peer':
      return {...plan(peerControl,['review_unassigned_pad_touch','verify_shared_power_net',
        'compare_remote_pin_endpoints','check_unmarked_supply_crossing','compare_supply_partitions',
        'review_board_legends','compare_same_revision_records']),supply_peer:structuredClone(peerControl),...limits};
  }
}
