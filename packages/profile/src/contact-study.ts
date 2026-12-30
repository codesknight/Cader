import { isDeepStrictEqual } from 'node:util';
import { z } from 'zod';
import type { createLiveRuntime } from '@cader/dsh-adapter';
import { runEvidenceReview, type ReviewHost } from './evidence-review.js';

const hash=z.string().regex(/^[a-f0-9]{64}$/);
const pins=z.strictObject({multi_sha256:hash,remote_sha256:hash});
type Selection=z.infer<typeof pins>;
type ContactHost=ReviewHost & {currentStudy:Selection};
type Binding=Selection & {scope:'branch_contacts'};

function requireStudy(value:unknown):asserts value {
  if (!value) throw Error('CONTACT_STUDY_UNVERIFIED');
}

// Deliberately restricted to two registered post-reveal profiles. Project
// only these aggregates and compare all fields, including every denial.
function compare(raw:unknown,binding:Binding) {
  const multi={
    logical_pairs:314,logical_missing:42,terminal_pairs:985,terminal_missing:66,
    target_pins:16,target_terminals:24,three_key_pins:4,radial_hole_tracks:9,other_hole_tracks:1,
    target_pairs:276,explicit_pairs:71,within_pin_pairs:12,explicit_within_pin_pairs:4,
    source_difference_checked:true,board_continuity_verified:false,
  } as const;
  const remote={
    matched_before:40,matched_after:52,crossings:6,explicit_pairs:37,target_pairs:15,
    target_explicit_pairs:0,reference_byte_match:true,inverse_byte_match:true,
    pour_verified:false,marker_identity_unique:false,
  } as const;
  const limits={
    post_reveal_only:true,review_only:true,signoff_verified:false,write_authorized:false,
    engineering_verified:false,repair_authorized:false,physical_continuity_verified:false,
    native_cycle_verified:false,
  } as const;
  requireStudy(isDeepStrictEqual(raw,{binding,multi,remote,...limits}));
  return {status:'needs_evidence',multi,remote,...limits,wire_cores_verified:false} as const;
}

export async function runContactStudy(root:string,host:ContactHost,factory:typeof createLiveRuntime) {
  const {signal}=host;
  let selected:Selection|undefined;
  const guarded:ReviewHost={
    signal,
    authorized(){
      if (host.authorized()!==true) return false;
      selected??=pins.parse(host.currentStudy);
      return selected.multi_sha256!==selected.remote_sha256 && isDeepStrictEqual(host.currentStudy,selected);
    },
    snapshot:signal=>host.snapshot(signal),
    inspect:signal=>host.inspect(signal),
  };
  const result=await runEvidenceReview(root,guarded,factory,'contacts',async()=>{
    const expected:Binding={...selected!,scope:'branch_contacts'};
    requireStudy(isDeepStrictEqual(await guarded.snapshot(signal),expected));
    return expected;
  },compare);
  if (result.status==='unverified') return result;
  // No tasks are visible to the tool before shutdown and the final snapshot.
  const tasks=[
    'verify_pin_to_land_mapping','check_drill_and_layer_connections',
    'review_remote_crossings_and_duplicate_marks','verify_target_pour',
    'verify_physical_continuity','verify_wire_cores',
  ] as const;
  return {
    ...result,next:tasks[0],review_tasks:tasks,
    unwitnessed_board_pairs:{
      multi:result.multi.target_pairs-result.multi.explicit_pairs,
      remote:result.remote.target_pairs-result.remote.target_explicit_pairs,
    },
  };
}
