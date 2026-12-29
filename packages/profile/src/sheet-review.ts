import { isDeepStrictEqual } from 'node:util';
import { z } from 'zod';
import type { createLiveRuntime } from '@cader/dsh-adapter';
import { runEvidenceReview, type ReviewHost } from './evidence-review.js';
import { expectedGround, groundSummary, groundTasks } from './ground-evidence.js';

const digest=z.string().regex(/^[a-f0-9]{64}$/);
const pins=z.strictObject({index_sha256:digest,fixed_dwg_sha256:digest});
const evidence=pins.extend({evidence_sha256:digest});
const groundStamp=evidence.extend({scope:z.literal('shared_ground')})
  .refine(row=>new Set(Object.values(row)).size===4);
const stamp=evidence
  .refine(row=>new Set(Object.values(row)).size===3);

function check(valid:unknown):asserts valid {
  if (!valid) throw Error('SHEET_REVIEW_UNVERIFIED');
}

const limits={review_only:true,write_authorized:false,engineering_verified:false} as const;
const scope={...limits,complete_database:false,physical_continuity_verified:false} as const;
// Registered third trial only. Keep both independently reopened pre-edit
// states and the clean reference in order, including the rollback.
const cycle={
  ...scope,changed_endpoints:4,observed_pairs:[1936,1936,1948,1948,1936,1948],
  printed_appearance_verified:false,registered_exports:6,repeated_timer_fields:[2,2],
  rollback_matched:true,unchanged_objects:2537,unchanged_wires:321,
} as const;
const wires={
  ...limits,added_joins:1,before_strokes:194,changed_endpoints:4,control_endpoints:642,
  control_wires:321,fixed_strokes:193,frame_segments:8,frame_strokes:2,printed_wires:325,
} as const;
const labels={
  characters:1975,derived:132,derived_keys:102,device_lines:1133,frame_lines:8,
  glyph_strokes:3015,horizontal:430,ink_segments:10673,repeated:30,shx_annotations:548,
  texts:548,vertical:118,visible_layers:6,host_font_verified:false,printed_appearance_verified:false,
  engineering_verified:false,write_authorized:false,
} as const;
const marks={
  ...limits,arcs:16,device_circles:10,distinct_net_circles:84,filled_triangles:120,
  net_circles:85,point_paths:4,solid_faces:60,
} as const;

// Match the sample bounds in eagle_sheet_ink._diff and _interior. Full
// pages have no arm counts. Crops must isolate three then all four arms.
function sample(scale:1|2|16|32) {
  const minArms=scale<=2?0:scale===16?3:4;
  return z.strictObject({
    dpi:z.literal(72*scale),full_page:z.literal(scale<=2),
    changed_pixels:z.int().positive().max(32*scale*scale),
    exclusive_pixels_per_arm:z.array(z.int().nonnegative()).length(minArms?4:0),
  }).refine(({changed_pixels,exclusive_pixels_per_arm:counts})=>
    counts.filter(n=>n>0).length>=minArms && counts.reduce((a,b)=>a+b,0)<=changed_pixels);
}

const variable=z.looseObject({ink:z.looseObject({
  wires:z.looseObject({max_error_pt:z.number().min(0).max(0.12)}),
  raster:z.tuple([sample(1),sample(2),sample(16),sample(32)]),
})});

function summarize(value:unknown,binding:z.infer<typeof stamp>,extra:object={}) {
  // Extract only the variable measurements, then compare the entire receipt
  // including all nested keys and denials. Never pass host output through.
  const {ink:{wires:{max_error_pt},raster}}=variable.parse(value);
  check(isDeepStrictEqual(value,{
    ...extra,binding,cycle,ink:{...scope,wires:{...wires,max_error_pt},marks,labels,raster},
    print_reads:4,distinct_runs:8,...limits,signoff_verified:false,
  }));
  return {
    status:'needs_evidence',
    sheet_cycle:{
      trial:3,distinct_runs:8,registered_exports:cycle.registered_exports,print_reads:4,
      changed_endpoints:cycle.changed_endpoints,unchanged_objects:cycle.unchanged_objects,
      observed_pairs:[...cycle.observed_pairs],rollback_matched:cycle.rollback_matched,
      printed_wires:wires.printed_wires,control_wires:wires.control_wires,
      texts:labels.texts,ink_segments:labels.ink_segments,
      changed_pixels:raster.map(row=>row.changed_pixels),
      isolated_arms:raster.slice(2).map(row=>row.exclusive_pixels_per_arm.filter(n=>n>0).length),
    },
    complete_database:false,physical_continuity_verified:false,wire_cores_verified:false,
    printed_appearance_verified:false,full_app_verified:false,
  } as const;
}

type SheetHost=ReviewHost & {currentSheet:z.infer<typeof pins>};
async function runRegistered<Result extends {status:'needs_evidence'}>(
  root:string,host:SheetHost,factory:typeof createLiveRuntime,kind:'sheet'|'ground',
  compare:(value:unknown,binding:z.infer<typeof stamp>)=>Result,
) {
  const {signal}=host;
  let expected:z.infer<typeof pins>|undefined;
  const guarded:ReviewHost={
    signal,
    authorized(){
      if (host.authorized()!==true) return false;
      expected??=pins.parse(host.currentSheet);
      return expected.index_sha256!==expected.fixed_dwg_sha256 && isDeepStrictEqual(host.currentSheet,expected);
    },
    snapshot:signal=>host.snapshot(signal),
    inspect:signal=>host.inspect(signal),
  };
  return runEvidenceReview(root,guarded,factory,kind,async()=>{
    const raw=await guarded.snapshot(signal);
    const actual=(kind==='ground'?groundStamp:stamp).parse(raw);
    check(isDeepStrictEqual(raw,actual) && actual.index_sha256===expected?.index_sha256 &&
      actual.fixed_dwg_sha256===expected.fixed_dwg_sha256);
    return actual;
  },compare);
}

export async function runSheetReview(root:string,host:SheetHost,factory:typeof createLiveRuntime) {
  const result=await runRegistered(root,host,factory,'sheet',(value,binding)=>summarize(value,binding));
  // A provisional tool observation cannot issue a plan. Require successful
  // shutdown and the third independent snapshot first.
  if (result.status==='unverified') return result;
  const tasks=['review_two_shared_ground_branches','verify_physical_continuity','verify_wire_cores'] as const;
  return {...result,next:tasks[0],review_tasks:tasks};
}

export async function runGroundReview(root:string,host:SheetHost,factory:typeof createLiveRuntime) {
  const result=await runRegistered(root,host,factory,'ground',(value,binding)=>{
    const ground=expectedGround();
    const sheet=summarize(value,binding,{ground});
    return {...sheet,ground_cases:groundSummary(ground),ground_repair_authorized:false} as const;
  });
  if (result.status==='unverified') return result;
  const tasks=groundTasks(result.ground_cases);
  return {...result,next:tasks[0]!,review_tasks:tasks};
}
