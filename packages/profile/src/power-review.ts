import { isDeepStrictEqual } from 'node:util';
import { z } from 'zod';
import type { createLiveRuntime } from '@cader/dsh-adapter';
import { runEvidenceReview, type ReviewHost } from './evidence-review.js';

const digest=z.string().regex(/^[0-9a-f]{64}$/);
// The publication checks have independent expectations for a single registered
// edition. A different PDF or even one different XML file needs its own controls.
const pair=z.union([
  z.strictObject({schematic_sha256:digest,board_sha256:digest})
    .refine(p=>p.schematic_sha256!==p.board_sha256),
  z.strictObject({
    schematic_sha256:z.literal('a765c8f4d24beb2cbad12ba4a4b815a0153861e60cdec544e9139294537031f1'),
    board_sha256:z.literal('c27a071f68e2ba8d0b25a218a98d475b20bc76cd47c24e563213413f844d8e2a'),
    publication_sha256:z.literal('14c51fee7d65cccf97a7a70a80dc67ab565b2a3941819b5c4bd72cc75f2176c7'),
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
  binding:pair,publication:published.optional(),observations:z.strictObject({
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

// Keep component, net and file identifiers on the host. Only publish observations
// that can be reconciled against the complete set of differences.
function summarize(value:unknown,expected:z.infer<typeof pair>) {
  const {binding,publication,observations:{counts:c,details}}=receipt.parse(value);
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
  tasks.push('compare_same_revision_records');
  return {status:'needs_evidence',mapping:'refused',next:tasks[0]!,review_tasks:tasks,
    explicit_contacts:c.explicit_contacts,board_contacts:c.board_contacts,
    single_reference:c.single_reference,shared_signal:shared,other_explicit_contacts:others,
    ...(publication && {publication}),
    physical_continuity_verified:false,pour_verified:false} as const;
}

export async function runPowerReview(root:string,host:ReviewHost & {
  currentPair:z.infer<typeof pair>;
},factory:typeof createLiveRuntime) {
  const {signal}=host;
  let expected:z.infer<typeof pair>|undefined;
  return runEvidenceReview(root,host,factory,'power',async()=>{
    expected??=pair.parse(host.currentPair);
    const actual=pair.parse(await host.snapshot(signal));
    check(isDeepStrictEqual(actual,expected) && isDeepStrictEqual(pair.parse(host.currentPair),expected));
    return actual;
  },(value,binding)=>{
    check(isDeepStrictEqual(pair.parse(host.currentPair),binding));
    return summarize(value,binding);
  });
}
