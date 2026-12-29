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
const reserved=new Set<string>([...Object.values(peerEdition),...Object.values(islandEdition)]);
export function reservedBoardDigest(key:string){return reserved.has(key);}

export const boardBinding=z.discriminatedUnion('scope',[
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

export function boardReport(value:unknown,binding:z.infer<typeof boardBinding>){
  // Require the full independent control, including all negative attestations.
  // Never forward raw values, identifiers, coordinates or host-supplied tasks.
  const limits={physical_continuity_verified:false,pour_verified:false} as const;
  function plan<T extends object>(observations:T,tasks:[string,...string[]]){
    if(!isDeepStrictEqual(value,{binding,observations}))throw Error('POWER_REVIEW_UNVERIFIED');
    return {status:'needs_evidence',mapping:'refused',next:tasks[0],review_tasks:tasks} as const;
  }
  switch(binding.scope){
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
