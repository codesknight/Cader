import { randomUUID } from 'node:crypto';
import { mkdir } from 'node:fs/promises';
import { join } from 'node:path';
import { isDeepStrictEqual } from 'node:util';
import { z } from 'zod';
import { loadConfig } from '@cader/config';
import { type createLiveRuntime, type ToolDefinition } from '@cader/dsh-adapter';
import { privateDirectory } from './session-store.js';

export interface ReviewHost {
  authorized:()=>boolean;
  snapshot:(signal?:AbortSignal)=>Promise<unknown>;
  inspect:(signal?:AbortSignal)=>Promise<unknown>;
  signal?:AbortSignal;
}

const reviewFlags={
  review_only:true,engineering_verified:false,signoff_verified:false,write_authorized:false,
} as const;
// A caller may annotate its receipt. Reusing a mutable failure object would
// leak those annotations into later denials, including other review kinds.
function failed(){
  return {status:'unverified',next:'check_evidence',...reviewFlags} as const;
}
const reviews={
  pair:{
    toolName:'cader_review_pair_study',
    description:'Review two separate registered four-arm trials. Check local board paths without combining faults.',
    instruction:'只读复核两道独立的四臂试题。仅调用一次 cader_review_pair_study，参数为空对象。区分端子归网与路径，不合并试题、不写入、不签认。',
    error:'PAIR_STUDY_UNVERIFIED',
  },
  contacts:{
    toolName:'cader_review_contact_study',
    description:'Review two registered post-reveal contact studies. Separate schematic pins, pad keys and board paths.',
    instruction:'只读复核已登记的多焊盘逻辑针与远端异网交叉。仅调用一次 cader_review_contact_study，参数为空对象。不得写入、判定实物通断或签认。',
    error:'CONTACT_STUDY_UNVERIFIED',
  },
  repair:{
    toolName:'cader_recheck_repair',
    description:'Recheck the bound repair, independent reference, reopened DWG, rollback and whole-sheet proofs once. Read-only.',
    instruction:'对当前修复副本进行一次只读复检。仅调用 cader_recheck_repair，参数为空对象。核对复开、独立板图、撤销和整图，不允许写入或签认。',
    error:'REPAIR_REVIEW_UNVERIFIED',
  },
  power:{
    toolName:'cader_review_power_contacts',
    description:'Review the bound schematic and board once for the selected contact or branch comparison. Read-only.',
    instruction:'按已绑定范围只读复核当前原理图与配板的电源触点或分支差异。仅调用 cader_review_power_contacts，参数为空对象。列出待查资料，不判定导通，不写入或签认。',
    error:'POWER_REVIEW_UNVERIFIED',
  },
  ground:{
    toolName:'cader_review_ground_branches',
    description:'Review two shared-supply schematic trials alongside the registered six-terminal native control. Read-only.',
    instruction:'仅调用一次 cader_review_ground_branches，参数为空对象。分开核对两处共享地网及六端树实机对照。只读复核，不得写入、判定实际通断或签认。',
    error:'GROUND_REVIEW_UNVERIFIED',
  },
  sheet:{
    toolName:'cader_review_sheet_cycle',
    description:'Review one bound six-terminal drawing, its rollback and four print proofs. Read-only.',
    instruction:'只读复核已绑定六端树的改前、对照、改后、撤销及其校样。仅调用 cader_review_sheet_cycle，参数为空对象。共享地网、实物通断及线芯仍待核实，不得写入或签认。',
    error:'SHEET_REVIEW_UNVERIFIED',
  },
};
function requireReview(ok:unknown):asserts ok {
  if (!ok) throw Error('REVIEW_UNVERIFIED');
}
function emptyArguments(value:unknown) {
  return isDeepStrictEqual(value,{}) && Reflect.ownKeys(value as object).length===0;
}

/** One tool, one turn, and a stable binding before and after the comparison.
 * Model text and earlier results cannot replace the host's observations. */
export async function runEvidenceReview<Binding, Result extends {status:string}>(
  root:string, host:ReviewHost, factory:typeof createLiveRuntime,
  kind:keyof typeof reviews, snapshot:()=>Promise<Binding>,
  compare:(value:unknown,expected:Binding)=>Result,
) {
  const {signal}=host;
  const {toolName,description,instruction,error}=reviews[kind];
  const allowed=()=>requireReview(!signal?.aborted && host.authorized()===true);
  let runtime:Awaited<ReturnType<typeof createLiveRuntime>>|undefined;
  let result:Result|undefined;
  let completed:{expected:Binding;result:Result}|undefined;
  const registeredSheet=kind==='sheet' || kind==='ground' || kind==='contacts' || kind==='pair';
  let sheetCall:string|undefined;
  let claimed=false,invalid=false,dispatches=0,successes=0;
  try {
    allowed();
    const expected=await snapshot();
    allowed();
    const config=await loadConfig(root);
    const dir=join(await privateDirectory(root,'runs'),kind+'-review-'+randomUUID());
    await mkdir(dir,{mode:0o700});
    const tool:ToolDefinition={
      name:toolName,
      description,
      parameters:{type:'object',properties:{},additionalProperties:false},
      output:{schema:{type:'string'},render:(_args,value)=>[{type:'text',text:String(value)}]},
      isConcurrencySafe:()=>false,
      async execute(args,exec) {
        try {
          allowed();
          requireReview(!claimed && !invalid && !exec.signal?.aborted && z.strictObject({}).safeParse(args).success);
          if (registeredSheet) requireReview(dispatches===1 && sheetCall && exec.callId===sheetCall && emptyArguments(args));
          claimed=true;
          const observed=await host.inspect(exec.signal??signal);
          allowed();
          requireReview(!exec.signal?.aborted);
          const checked=compare(observed,expected);
          // Recheck before the tool makes even the sanitized plan visible.
          requireReview(isDeepStrictEqual(await snapshot(),expected));
          allowed();
          requireReview(!invalid && !exec.signal?.aborted);
          result=checked;
          return JSON.stringify({...result,...reviewFlags});
        } catch {
          invalid=true;
          throw Error(error);
        } finally {
          exec.concludeTurn();
        }
      },
    };
    runtime=await factory({...config,root,runDirectory:dir,workspaceRoot:dir,permissionMode:'read-only',
      executionTools:[tool],toolAvailable:name=>name===toolName && !claimed && !invalid,
      onEvent:e=>{
        // For the sheet protocol tie the two runtime events to the actual
        // execution. One success count alone can be from another call.
        if (registeredSheet && (e.type==='tool.dispatch'||e.type==='tool.result')) {
          if (!emptyArguments(e.arguments)) invalid=true;
          if (e.type==='tool.dispatch') {
            if (dispatches || claimed || typeof e.callId!=='string' || !e.callId) invalid=true;
            else sheetCall=e.callId;
          } else if (!result || e.callId!==sheetCall || e.isError!==false || successes) invalid=true;
        }
        if (e.type==='tool.dispatch') dispatches++;
        if (e.type==='tool.result' && e.tool===toolName && e.isError===false) successes++;
        if ((e.type==='tool.dispatch'||e.type==='tool.result') && (e.tool!==toolName || e.isError===true))
          invalid=true;
      }});
    runtime.enableTaskBudget();
    allowed();
    const main=await runtime.run(config.runtime.main_profile,
      instruction,
      {onlyTools:[toolName],harnessTask:true,maxModelSteps:1,signal,
        resultText:()=>result?'Read-only comparison recorded.':undefined});
    allowed();
    requireReview(main.status==='succeeded' && !main.errorCode && !main.handoff && main.modelSteps===1 &&
      isDeepStrictEqual(main.tools,[toolName]) && !invalid && dispatches===1 && successes===1 && result);
    completed={expected,result};
  } catch {
    completed=undefined;
  }
  try {
    await runtime?.dispose();
    if (!completed) return failed();
    // Revocation or a changed target during shutdown invalidates the final receipt.
    allowed();
    requireReview(isDeepStrictEqual(await snapshot(),completed.expected));
    allowed();
    requireReview(!invalid && dispatches===1 && successes===1);
    return {...completed.result,...reviewFlags} as const;
  } catch {
    return failed();
  }
}
