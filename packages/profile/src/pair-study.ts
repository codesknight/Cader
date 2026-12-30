import { isDeepStrictEqual } from 'node:util';
import { z } from 'zod';
import type { createLiveRuntime } from '@cader/dsh-adapter';
import { runEvidenceReview, type ReviewHost } from './evidence-review.js';

const hash=z.string().regex(/^[a-f0-9]{64}$/);
const pins=z.strictObject({first_sha256:hash,second_sha256:hash});
type Selection=z.infer<typeof pins>;
type PairHost=ReviewHost & {currentStudy:Selection};
type Binding=Selection & {scope:'branch_pair'};

function requireStudy(value:unknown):asserts value {
  if (!value) throw Error('PAIR_STUDY_UNVERIFIED');
}

// These are independent post-reveal checks on two separate single-fault
// inputs. The board is shared. Neither the missing nor the matched pairs add.
function compare(raw:unknown,binding:Binding) {
  const common={
    center_records:1,changed_endpoints:4,changed_markers:0,unchanged_wires:172,
    matched_before:827,matched_after:833,missing_pairs:6,local_terminals:4,
    reference_byte_match:true,inverse_byte_match:true,partitions:15,partition_solutions:1,
    subsets:16,complete_subsets:1,endpoint_pairs:6,classes:12,minimum_classes:6,
    minimum_full:2,minimum_single_query_loss:4,single_edge_loss_tolerated:false,
  } as const;
  const facts={
    first:{...common,track_edges:14},second:{...common,track_edges:8},
    study:{
      separate_samples:2,blocked_refusals:2,original_refused:true,combined_damage_refused:true,
      shared_devices:1,shared_edit_wires:0,shared_terminals:0,simultaneous_repair_verified:false,
      devices:49,connected_devices:48,mapped_pins:114,mapped_terminals:116,multi_terminal_pins:2,
      board_map_matched:true,declared_pairs:833,signals:18,airwires:1,polygons:2,
      unsupported_vias:15,strict_routes_rejected:true,
    },
    post_reveal_only:true,review_only:true,signoff_verified:false,write_authorized:false,
    engineering_verified:false,repair_authorized:false,physical_continuity_verified:false,
    whole_board_routes_verified:false,electrical_isolation_verified:false,pour_verified:false,
    native_cycle_verified:false,wire_cores_verified:false,
  } as const;
  requireStudy(isDeepStrictEqual(raw,{binding,...facts}));
  return {status:'needs_evidence',...facts} as const;
}

export async function runPairStudy(root:string,host:PairHost,factory:typeof createLiveRuntime) {
  const {signal}=host;
  let selected:Selection|undefined;
  const guarded:ReviewHost={
    signal,
    authorized(){
      if (host.authorized()!==true) return false;
      selected??=pins.parse(host.currentStudy);
      return selected.first_sha256!==selected.second_sha256 && isDeepStrictEqual(host.currentStudy,selected);
    },
    snapshot:signal=>host.snapshot(signal),
    inspect:signal=>host.inspect(signal),
  };
  const result=await runEvidenceReview(root,guarded,factory,'pair',async()=>{
    const expected:Binding={...selected!,scope:'branch_pair'};
    requireStudy(isDeepStrictEqual(await guarded.snapshot(signal),expected));
    return expected;
  },compare);
  if (result.status==='unverified') return result;
  // Only after the last authorized snapshot and a successful shutdown.
  const tasks=[
    'check_octagonal_vias','check_unrouted_connection','verify_copper_pours',
    'review_first_branch_paths','review_second_branch_paths',
    'verify_independent_path_evidence','verify_electrical_isolation',
    'verify_physical_continuity','verify_wire_cores',
  ] as const;
  return {...result,next:tasks[0],review_tasks:tasks};
}
