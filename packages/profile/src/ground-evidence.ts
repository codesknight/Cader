// Independent expectations for the two revealed trials in the registered
// sheet. Recompute the partitions from arm sizes and remote pad inventories.
// Any new design or stage needs its own comparison and independent binding.
const limits={
  review_only:true,write_authorized:false,physical_continuity_verified:false,
  engineering_verified:false,
} as const;

function expectedCase(first:boolean) {
  const local=first?4:3;
  const leaves=first?18:1;
  const direct=first?4:0;
  const remaining=first?24:12;
  const remote=leaves+direct+remaining;
  const secondary=first?1:0;
  const within=local*(local-1)/2-secondary;
  const missing=within+local*remote;
  const markers=first?1:2;
  const through=first?10:3;
  return {
    damaged_only:{
      ...limits,arms:4,board_verified:false,candidate_only:true,center_records:markers,
      changed_endpoints:4,changed_markers:0,direct_supply_contacts:direct,exposed_tips:63,
      geometric_candidates:1,inverse_byte_match:true,leaf_partition_solutions:1,local_complete:2,
      local_pads:local,local_partition_solutions:2,marker_identity_unique:markers===1,
      missing_leaves_if_supply_omitted:local*leaves,missing_local:within,missing_network:missing,
      missing_with_leaves:within+local*leaves,opposing_horizontal:8,opposing_vertical:1,
      original_bytes_verified:false,partitions:15,remote_pads:remote,repair_authorized:false,
      schematic_pairs_after:1948,secondary_junctions:secondary,single_wire_leaves:leaves,
      subsets:16,unchanged_wires:321,untouched_endpoints:646,with_leaves_complete:1,
    },
    paired_board:{
      ...limits,board_complete:false,board_unrouted:1,candidate_only:true,center_records:markers,
      direct_lands:direct,explicit_centers:first?0:16,explicit_pairs:first?0:42,
      foreign_box_only:1,leaf_lands:leaves,local_lands:local,mask_exceptions:first?1:0,
      matched_lands:local+remote,missing_direct:local*direct,missing_leaf:local*leaves,
      missing_local:within,missing_other:local*remaining,missing_pairs:missing,
      owner_only_permutations:first?48:4,owner_only_role_assignments:first?12:1,
      pair_edges:first?0:52,pairs_using_vias:first?0:21,pairs_via_other_lands:first?0:36,
      pour_verified:false,repeated_owners:first?4:2,secondary_pairs:secondary,
      signal_polygons:first?2:0,signal_unrouted:first?0:1,signal_vias:first?32:3,
      surface_lands:local+remote-through,terminal_free_spurs:first?0:1,through_lands:through,
    },
    subset_review:{
      complete_subsets:1,distinct_gap_counts:first?9:6,distinct_local_pair_sets:5,
      distinct_network_pair_sets:12,indistinguishable_from_empty:5,
      minimum_logical_witnesses:6,missing_leaves_without_supply:local*leaves,
      missing_without_supply:local*remote,subsets_reparsed:16,
    },
    reference_byte_match:true,
  } as const;
}

export function expectedGround() {
  return {
    grade:{...limits,status:'post_reveal_only',native_cycle_verified:false,
      cases:[expectedCase(true),expectedCase(false)]},
    native_controls:{
      readbacks:6,positive:3,negative:3,matched_endpoints:4,wires:325,synthetic_cases:2,
      synthetic_center_records:[1,2],ground_native_cycle_verified:false,
      review_only:true,write_authorized:false,
    },
  } as const;
}

// Only called after the complete ground receipt and the independent third
// trial (including its print controls) have matched. No host data passes through.
export function groundSummary(verified:ReturnType<typeof expectedGround>) {
  return verified.grade.cases.map(({damaged_only:d,paired_board:b,subset_review:s},index)=>({
    trial:index+1,source:'post_reveal_schematic' as const,native_cycle_verified:false,
    reference_byte_match:true,changed_endpoints:d.changed_endpoints,unchanged_wires:d.unchanged_wires,
    center_records:d.center_records,marker_identity_unique:d.marker_identity_unique,
    secondary_junctions:d.secondary_junctions,matched_lands:b.matched_lands,
    single_wire_leaves:b.leaf_lands,direct_supply_contacts:b.direct_lands,
    missing_by_role:{local:b.missing_local,leaf:b.missing_leaf,direct:b.missing_direct,other:b.missing_other},
    missing_without_supply:s.missing_without_supply,logical_pair_sets:s.distinct_network_pair_sets,
    schematic_pairs:[d.schematic_pairs_after-b.missing_pairs,d.schematic_pairs_after],
    explicit_board_paths:b.explicit_pairs,paths_using_vias:b.pairs_using_vias,
    polygons:b.signal_polygons,pour_verified:false,unrouted:b.signal_unrouted,board_complete:false,
  }));
}

// A single observation can report counts but cannot issue this plan while
// the runtime can still revoke access or the registered bundle can change.
export function groundTasks(cases:ReturnType<typeof groundSummary>) {
  const unresolved:string[]=[];
  for (const item of cases) {
    if (item.polygons && !item.pour_verified) unresolved.push('verify_ground_pour');
    if (!item.marker_identity_unique) unresolved.push('resolve_duplicate_ground_marker');
    if (item.unrouted) unresolved.push('review_unrouted_ground_connection');
  }
  if (cases.some(item=>!item.native_cycle_verified)) unresolved.push('verify_ground_native_cycles');
  return [...unresolved,'verify_physical_continuity','verify_wire_cores'];
}
