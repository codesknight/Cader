import { randomUUID } from 'node:crypto';
import { mkdir } from 'node:fs/promises';
import { join } from 'node:path';
import { isDeepStrictEqual } from 'node:util';
import { z } from 'zod';
import { loadConfig } from '@cader/config';
import { type createLiveRuntime, type ToolDefinition } from '@cader/dsh-adapter';
import { privateDirectory } from './session-store.js';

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
const limits={engineering_verified:false,signoff_verified:false,write_authorized:false} as const;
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
const receipt=z.strictObject({
  binding:stamp,
  observations:z.strictObject({
    publication:published.optional(),net_flags:netFlags.optional(),print_paths:printPaths.optional(),
    case:count.positive(),counts:states(board),covered:z.literal(true),repair_visible:z.literal(true),
    scoped_match:z.literal(true),pairs:z.strictObject({before_undo:proof,clean_fixed:proof}),
    text:states(z.strictObject({characters:count,shx_annotations:count})),
    before_fixed_changed_pixels:z.strictObject({'72':count.positive(),'144':count.positive()}),
    engineering_verified:z.literal(false),signoff_verified:z.literal(false),write_authorized:z.literal(false),
  }),
});

interface Host {
  // Trusted host functions only. The model supplies neither a path nor an expected result.
  currentSha256:string;
  caseNumber:number;
  authorized:()=>boolean;
  snapshot:(signal?:AbortSignal)=>Promise<unknown>;
  inspect:(signal?:AbortSignal)=>Promise<unknown>;
  signal?:AbortSignal;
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
  requireReview((caseNumber===22)===(paths!==undefined));
  requireReview((caseNumber===22)===(labels!==undefined));
  if (labels) requireReview(
    labels.registered_wires===fixed.wires && fixed.wires===54 && fixed.pairs===112 && missed===21 &&
    labels.label_pairs===13 && labels.matched_flags===labels.label_pairs*2 &&
    labels.vertical_labels===3 && labels.mirrored_inputs===0 && labels.matched_glyphs===112 &&
    text.shx_annotations>=labels.matched_flags && paths && paths.printed_wires===fixed.wires &&
    paths.changed_endpoints===4 && paths.before_strokes===46 && paths.fixed_strokes===44 && paths.stroke_grouping_changed,
  );
  return {restored_pairs:missed,matched_pairs:fixed.pairs,checked_entities:entities,
    ...(labels && paths && {net_flags:labels,print_paths:paths}),
    ...(paper && {publication:paper}),
    before_fixed_changed_pixels:obs.before_fixed_changed_pixels};
}

const toolName='cader_recheck_repair';

/** One read-only main-agent turn. Only a fresh, bound host comparison can
 * report a match. Model text, generic success and prior verdicts have no authority. */
export async function runRepairReview(root:string,host:Host,factory:typeof createLiveRuntime) {
  const {signal,caseNumber,currentSha256}=host;
  const allowed=()=>requireReview(!signal?.aborted && host.authorized()===true);
  const flags={review_only:true,...limits} as const;
  const failed={status:'unverified',next:'check_evidence',...flags} as const;
  let runtime:Awaited<ReturnType<typeof createLiveRuntime>>|undefined;
  let result:ReturnType<typeof compare>|undefined;
  let claimed=false,invalid=false,dispatches=0,successes=0;
  try {
    allowed();
    digest.parse(currentSha256);
    count.positive().parse(caseNumber);
    const expected=stamp.parse(await host.snapshot(signal));
    requireReview(expected.drawing_sha256===currentSha256);
    allowed();
    const config=await loadConfig(root);
    const dir=join(await privateDirectory(root,'runs'),'repair-review-'+randomUUID());
    await mkdir(dir,{mode:0o700});
    const tool:ToolDefinition={
      name:toolName,
      description:'Recheck the bound repair, independent reference, reopened DWG, rollback and whole-sheet proofs once. Read-only.',
      parameters:{type:'object',properties:{},additionalProperties:false},
      output:{schema:{type:'string'},render:(_args,value)=>[{type:'text',text:String(value)}]},
      isConcurrencySafe:()=>false,
      async execute(args,exec) {
        try {
          allowed();
          requireReview(!claimed && !exec.signal?.aborted && z.strictObject({}).safeParse(args).success);
          claimed=true;
          const observed=await host.inspect(exec.signal??signal);
          allowed();
          requireReview(!exec.signal?.aborted);
          result=compare(observed,expected,caseNumber);
          return JSON.stringify({status:'scoped_match',...result,...flags});
        } catch {
          invalid=true;
          throw Error('REPAIR_REVIEW_UNVERIFIED');
        } finally {
          exec.concludeTurn();
        }
      },
    };
    runtime=await factory({...config,root,runDirectory:dir,workspaceRoot:dir,permissionMode:'read-only',
      executionTools:[tool],toolAvailable:name=>name===toolName && !claimed && !invalid,
      onEvent:e=>{
        if (e.type==='tool.dispatch') dispatches++;
        if (e.type==='tool.result' && e.tool===toolName && e.isError===false) successes++;
        if ((e.type==='tool.dispatch'||e.type==='tool.result') && (e.tool!==toolName || e.isError===true))
          invalid=true;
      }});
    runtime.enableTaskBudget();
    allowed();
    const main=await runtime.run(config.runtime.main_profile,
      '对当前修复副本进行一次只读复检。仅调用 cader_recheck_repair，参数为空对象。核对复开、独立板图、撤销和整图，不允许写入或签认。',
      {onlyTools:[toolName],harnessTask:true,maxModelSteps:1,signal,
        resultText:()=>result?'Read-only comparison recorded.':undefined});
    allowed();
    requireReview(main.status==='succeeded' && !main.errorCode && !main.handoff && main.modelSteps===1 &&
      isDeepStrictEqual(main.tools,[toolName]) && !invalid && dispatches===1 && successes===1 && result);
    requireReview(isDeepStrictEqual(stamp.parse(await host.snapshot(signal)),expected));
    allowed();
    const next=result.publication?'review_published_labels':result.print_paths?'review_plot_strokes':'human_review';
    return {status:'scoped_match',next,...result,...flags} as const;
  } catch {
    return failed;
  } finally {
    await runtime?.dispose();
  }
}
