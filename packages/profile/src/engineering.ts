import { spawn } from 'node:child_process';
import { createHash, randomUUID } from 'node:crypto';
import { constants, createReadStream } from 'node:fs';
import { copyFile, lstat, mkdir, open, readFile, realpath } from 'node:fs/promises';
import { extname, join, parse, resolve } from 'node:path';
import { isDeepStrictEqual } from 'node:util';
import { workspacePath } from '@cader/config';
import { z } from 'zod';
import { checkReviewBudget } from './agent-text-trial.js';
import { validateBlockIndex, type BlockIndex } from './native-block-index.js';
import { inspectNativeFailure, inspectNativeTruncation } from './native-failure.js';
import { privateDirectory } from './session-store.js';
import { checkTerminalFollowup, type TerminalFollowup } from './terminal-followup.js';

interface ImportOptions {
  input: string;
  authorizeWrite: boolean;
  workspace?: string;
  edits?: string;
  network?: string;
  repairBranch?: number;
  repairTerminal?: number;
  repairMultiple?: number;
  proofWindow?: string;
  proofMonochrome?: boolean;
  saveDwg?: boolean;
  smallText?: boolean;
  smallTextTrial?: boolean;
  terminalReview?: boolean;
  terminalPlan?: boolean;
  terminalApproval?: {source:string; edits:string; identity?:string};
  terminalCheck?: boolean;
  page?: number;
  signal?: AbortSignal;
}

async function hash(path: string) {
  const sum = createHash('sha256');
  for await (const chunk of createReadStream(path)) sum.update(chunk);
  return sum.digest('hex');
}

async function localFile(path: string, max: number) {
  if (/^[/\\]{2}/.test(path) || path.slice(parse(path).root.length).includes(':'))
    throw Error('INVALID_LOCAL_FILE');
  const info = await lstat(path);
  const canonical = await realpath(path);
  if (!info.isFile() || !info.size || info.size > max ||
      (process.platform === 'win32' ? canonical.toLowerCase() !== path.toLowerCase() : canonical !== path))
    throw Error('INVALID_LOCAL_FILE');
  return path;
}

async function snapshot(path: string, target: string) {
  const expected = await hash(path);
  await copyFile(path, target, constants.COPYFILE_EXCL);
  if (await hash(target) !== expected) throw Error('SOURCE_CHANGED');
  return expected;
}

async function invoke(root: string, workspace: string, dir: string, args: string[], signal?: AbortSignal) {
  const python = resolve(root, 'cader-mcp/.venv', process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python');
  const env = Object.fromEntries(Object.entries(process.env).filter(([k]) => !/KEY|TOKEN|SECRET|PASSWORD/i.test(k)));
  const log = await open(join(dir, 'stderr.log'), 'wx', 0o600);
  try {
    return await new Promise<boolean>((done) => {
      const child = spawn(python, ['-I', '-m', 'cader_mcp.engineering', dir, ...args], {
        cwd:workspace, windowsHide:true, stdio:['ignore','ignore',log.fd], env, signal,
      });
      child.once('error', () => done(false));
      child.once('close', code => done(code === 0));
    });
  } finally { await log.close(); }
}

interface TextTrial {
  arbitration: {suggested:number;eligible:number;inserted:number;receipt_sha256:string};
  status: 'candidate' | 'empty' | 'rejected';
  printed: false; delivery: false; added: number;
  file?: string; sha256?: string; verification_sha256?: string;
}

async function checkTextTrial(dir: string, trial: TextTrial, count: number) {
  if (trial.printed !== false || trial.delivery !== false ||
      !Number.isSafeInteger(trial.added) || trial.added < 0 || trial.added > count) throw Error();
  const pixels = await hash(await workspacePath(dir, 'pixels.png'));
  const key='B'+pixels.slice(0,12);
  const trace=await workspacePath(dir, 'small-text-trial/'+key+'.receipt.json');
  const detail=trial.arbitration;
  const raw=await readFile(trace);
  if(!detail || createHash('sha256').update(raw).digest('hex')!==detail.receipt_sha256)throw Error();
  const data=JSON.parse(raw.toString('utf8'));
  const windows=Object.keys(data.arbitration);
  if(data.engine!=='content-v3'||data.source.id!==key||data.source.sha256!==pixels||
      data.added!==trial.added||data.outcomes.length!==count||
      data.observations!==await hash(await workspacePath(dir,'trial-input/'+key+'.json'))||
      windows.some(i=>! /^(0|[1-9]\d*)$/.test(i)||Number(i)>=count||
        typeof data.arbitration[i].eligible!=='boolean'||(data.outcomes[i]==='trial'&&!data.arbitration[i].eligible))||
      detail.suggested!==windows.length||detail.eligible!==windows.filter(i=>data.arbitration[i].eligible).length||
      detail.inserted!==windows.filter(i=>data.outcomes[i]==='trial').length||detail.inserted>trial.added)throw Error();
  if (trial.status !== 'candidate') {
    if ((trial.status !== 'empty' && trial.status !== 'rejected') ||
        (trial.status === 'empty' && trial.added !== 0) ||
        trial.file !== undefined || trial.sha256 !== undefined || trial.verification_sha256 !== undefined) throw Error();
    return;
  }
  const audit = await workspacePath(dir, 'small-text-trial/verification.json');
  if (!trial.added || trial.file !== 'small-text-trial/B' + pixels.slice(0,12) + '.dxf' ||
      await hash(await workspacePath(dir, trial.file)) !== trial.sha256 ||
      await hash(audit) !== trial.verification_sha256) throw Error();
  const checks = JSON.parse(await readFile(audit,'utf8'));
  if (checks.added !== trial.added || checks.safe !== true ||
      !Array.isArray(checks.issues) || checks.issues.length) throw Error();
}

// The CLI manifest contains counts only. Review-only rows stay in the local file.
const smallTextReview = z.strictObject({
  file: z.literal('small-text.json'), sha256: z.string().regex(/^[a-f0-9]{64}$/),
  review_only: z.literal(true), candidates: z.number().int().nonnegative(),
  oblique_candidates: z.number().int().min(0).max(160).optional(),
  tall_candidates: z.number().int().min(0).max(96).optional(),
  code_candidates: z.number().optional(),
  repeat_candidates: z.number().optional(),
  spaced_candidates: z.number().optional(),
  review_attempts: z.number().optional(),
});

export function checkSmallTextReview(value: unknown, trial: boolean) {
  const review = smallTextReview.parse(value);
  for (const key of ['code_candidates','repeat_candidates','spaced_candidates','review_attempts'] as const) {
    if (Object.hasOwn(review,key) && review[key]===undefined) throw Error('MISSING_REVIEW_COUNT');
  }
  const total = review.candidates + (review.oblique_candidates ?? 0) + (review.tall_candidates ?? 0);
  checkReviewBudget(total, trial ? 1440 : 960,
    review.code_candidates, review.repeat_candidates, review.review_attempts, review.spaced_candidates);
  return review;
}

// Expose only bounded metadata. Drawings, labels and diagnostic evidence stay in the private file.
const count = z.int().nonnegative();
const terminalReview = z.strictObject({
  file:z.literal('terminal-review.json'), sha256:z.string().regex(/^[a-f0-9]{64}$/),
  status:z.enum(['no_proposal','ambiguous','blocked','review','unavailable']),
  rows:count, contacts:count, schedule_entries:count, ground_bars:count,
  annotation_paths:count, candidates:count, unresolved:count,
  review_only:z.literal(true), engineering_verified:z.literal(false), write_authorized:z.literal(false),
});

const checksum = z.string().regex(/^[a-f0-9]{64}$/);
const terminalPlan = z.strictObject({
  file:z.literal('terminal-plan.json'), sha256:checksum, source_sha256:checksum,
  status:z.enum(['needs_evidence','ready_for_review']),
  edits_file:z.literal('terminal-edits.json').optional(), edits_sha256:checksum.optional(),
  identity_sha256:checksum.optional(),
  write_authorized:z.literal(false), engineering_verified:z.literal(false),
});

export async function checkTerminalReview(folder:string, value:unknown, source:string, dxf:string) {
  const {file,sha256,...summary} = terminalReview.parse(value);
  const raw = await readFile(await localFile(join(folder,file),64 << 20));
  if (createHash('sha256').update(raw).digest('hex') !== sha256) throw Error();
  const detail = JSON.parse(raw.toString('utf8'));
  if (detail.schema !== 'cader.terminal-review.v1' || detail.source_sha256 !== source ||
      detail.dxf_sha256 !== dxf || detail.status !== summary.status || !isDeepStrictEqual(summary,detail.summary) ||
      (summary.candidates === 0) !== ['no_proposal','unavailable'].includes(summary.status) ||
      detail.signoff_verified !== false || detail.write_authorized !== false ||
      detail.engineering_verified !== false || Object.hasOwn(detail,'edit') || Object.hasOwn(detail,'edits')) throw Error();
  for (const key of ['rows','ground_bars','annotation_paths','candidates','unresolved'] as const) {
    if (!Array.isArray(detail[key]) || detail[key].length !== summary[key]) throw Error();
  }
  function total(items:unknown, field:string) {
    if (!Array.isArray(items)) throw Error();
    return items.reduce((n,row)=>{
      if (!Array.isArray(row[field])) throw Error();
      return n + row[field].length;
    },0);
  }
  if (total(detail.rows,'contacts') !== summary.contacts ||
      total(detail.tables,'rows') !== summary.schedule_entries ||
      detail.candidates.some((item:unknown)=> !item || typeof item !== 'object' ||
        Object.hasOwn(item,'edit') || Object.hasOwn(item,'edits'))) throw Error();
  return detail;
}

const terminalCheck = z.strictObject({
  file:z.literal('terminal-check.json'),sha256:checksum,
  status:z.enum(['leads_restored','damage_reproduced']),identity_sha256:checksum,
  candidates_before:count,candidates_after:count,matched:z.int().min(1).max(8),
  unresolved:z.literal(0),unchanged_entities:count,
  engineering_verified:z.literal(false),write_authorized:z.literal(false),
});

const terminalTarget=z.object({
  line:z.string().regex(/^[a-f0-9]+$/i),side:z.enum(['start','end']),
  marker:z.string().regex(/^[a-f0-9]+$/i),fault:z.enum(['gap','other_marker']),
});

function terminalIdentity(items:unknown) {
  const entries = z.array(terminalTarget).min(1).max(8).parse(items);
  if (new Set(entries.map(t=>t.line.toUpperCase())).size!==entries.length ||
      new Set(entries.map(t=>t.marker.toUpperCase())).size!==entries.length) throw Error();
  const rows=entries.map(t=>[t.line,t.side,t.marker,t.fault]);
  // Handles are unique. Use code-unit ordering to agree with Python on all platforms.
  rows.sort(([a],[b])=>a! < b! ? -1 : a! > b! ? 1 : 0);
  return createHash('sha256').update(JSON.stringify(rows)).digest('hex');
}

interface Sheet {
  directory: string; dxf_sha256: string; model_sha256: string; dwg_sha256: string | null;
  network_passed: boolean | null;
  entities: number; text_entities: number; route: {strategy: string; ocr: boolean; review: boolean;
    warnings?: string[];
    block_index?: BlockIndex;
    small_text_trial?: TextTrial;
    terminal_review?: z.infer<typeof terminalReview>;
    terminal_followup?: TerminalFollowup;
    terminal_plan?: z.infer<typeof terminalPlan>;
    terminal_check?: z.infer<typeof terminalCheck>;
    small_text?: z.infer<typeof smallTextReview>};
}

/** Check inverse plans against their own edited file, including a direct DWG result. */
export async function checkEditPlans(folder: string, dxf: string, dwg: string | null,
    count: number, inputPlan: {edits: unknown[]; restore?: string}) {
  const {verification} = JSON.parse(await readFile(await workspacePath(folder,'model.json'),'utf8'));
  if (!Number.isSafeInteger(count) || count < 1 || count !== inputPlan.edits.length ||
      verification?.edits !== count || verification?.sha256 !== dxf ||
      verification?.verified !== true || !!dwg !== !!verification.dwg_revision) throw Error();
  const files = [[verification.revision, dxf, 'rollback.json', dwg ? undefined : inputPlan.restore],
    ...(dwg ? [[verification.dwg_revision, dwg, 'dwg-save/rollback.json', inputPlan.restore]] : [])];
  for (const [revision, digest, path, restore] of files) {
    if (revision?.inverse_checked !== true || revision.rollback?.file !== 'rollback.json' ||
        revision.rollback_verified !== !!restore || (restore && revision.after !== restore) ||
        !/^[0-9a-f]{64}$/.test(revision.before)) throw Error();
    const file = await localFile(await workspacePath(folder,path),1 << 20);
    const raw = await readFile(file);
    if (createHash('sha256').update(raw).digest('hex') !== revision.rollback.sha256) throw Error();
    const undo = JSON.parse(raw.toString('utf8'));
    if (undo.sha256 !== digest || undo.restore !== revision.before ||
        !Array.isArray(undo.edits) || undo.edits.length !== count) throw Error();
  }
}

const point = z.tuple([z.number(), z.number(), z.number()]);
const endpointEdit = z.strictObject({
  handle: z.string().regex(/^[0-9a-f]+$/i),
  expected: z.tuple([point, point]),
  endpoint: z.union([z.strictObject({start:point}), z.strictObject({end:point})]),
});

/** A planning run is never an edit. Validate all local handoff files before offering approval. */
export async function checkTerminalPlan(folder:string, value:unknown, source:string, dxf:string,
    review:z.infer<typeof terminalReview>, evidence:Awaited<ReturnType<typeof checkTerminalReview>>,
    followup?:TerminalFollowup) {
  const info = terminalPlan.parse(value);
  const raw = await readFile(await localFile(join(folder,info.file),1 << 20));
  if (info.source_sha256 !== source || createHash('sha256').update(raw).digest('hex') !== info.sha256) throw Error();
  const detail = JSON.parse(raw.toString('utf8'));
  if (detail.schema !== 'cader.terminal-plan.v1' || detail.source_sha256 !== source ||
      detail.dxf_sha256 !== dxf || detail.review_sha256 !== review.sha256 ||
      detail.write_authorized !== false || detail.engineering_verified !== false ||
      detail.signoff_verified !== false || detail.status !== info.status ||
      detail.identity_sha256 !== info.identity_sha256 ||
      detail.edits_file !== info.edits_file || detail.edits_sha256 !== info.edits_sha256 ||
      !Array.isArray(detail.tasks) || !detail.tasks.length || Object.hasOwn(detail,'edits')) throw Error();
  const blocked = Object.keys(z.record(z.string(),z.int().positive()).parse(detail.blockers)).length;
  const checkGroups=evidence.grouped_terminal_ends!==undefined || evidence.group_symbol_pairs!==undefined ||
    evidence.group_frame_contacts!==undefined || followup?.group_frame_contacts!==undefined ||
    followup?.group_frame_symbols!==undefined || followup?.group_frame_outer_junctions!==undefined ||
    followup?.group_frame_outer_steps!==undefined || followup?.group_frame_outer_reused!==undefined ||
    followup?.group_frame_north_labels!==undefined || followup?.group_frame_side_paths!==undefined ||
    followup?.group_frame_side_steps!==undefined || followup?.group_frame_side_arms!==undefined ||
    followup?.group_symbol_pairs!==undefined || followup?.group_symbol_unverified!==undefined ||
    followup?.grouped_terminal_ends!==undefined || followup?.terminal_device_groups!==undefined ||
    followup?.group_terminal_unverified!==undefined || followup?.adjacent_group_ends!==undefined ||
    followup?.group_line_steps!==undefined || followup?.group_line_elbows!==undefined ||
    followup?.adjacent_group_steps!==undefined || followup?.group_far_ends!==undefined || followup?.group_round_fills!==undefined ||
    followup?.group_profile_spans!==undefined || followup?.group_transverse_spans!==undefined ||
    followup?.group_text_ends!==undefined || followup?.group_text_anchors!==undefined ||
    followup?.group_repeated_text_ends!==undefined || followup?.group_shared_text_ends!==undefined ||
    followup?.group_text_interiors!==undefined || followup?.group_lead_text_ends!==undefined ||
    followup?.group_repeated_lead_text_ends!==undefined ||
    followup?.group_text_repeats!==undefined || followup?.group_additional_lead_texts!==undefined ||
    followup?.group_unmatched_texts!==undefined || followup?.group_point_conflicts!==undefined ||
    followup?.group_conflict_traces!==undefined || followup?.group_conflict_spans!==undefined ||
    followup?.group_separate_branches!==undefined || followup?.group_separate_lines!==undefined ||
    followup?.group_secondary_crossings!==undefined || followup?.group_secondary_lines!==undefined ||
    followup?.group_forward_stops!==undefined || followup?.group_forward_fills!==undefined ||
    followup?.group_forward_three_arms!==undefined ||
    (evidence.unresolved??[]).some((q:{reason:string})=>
      q.reason==='group_terminal_review' || q.reason==='group_terminal_unverified' ||
      q.reason==='group_symbol_review' || q.reason==='group_symbol_unverified' ||
      q.reason==='group_frame_review');
  if (checkGroups || evidence.device_wire_contacts!==undefined || followup?.device_wire_contacts!==undefined) {
    if (!followup || info.status!=='needs_evidence') throw Error();
    checkTerminalFollowup(evidence,followup);
  }
  if (evidence.multi_stem_paths?.length || evidence.device_wire_links || followup) {
    if (!followup || info.status!=='needs_evidence' || followup.markers!==evidence.multi_stem_paths?.length ||
        followup.device_wire_links!==evidence.device_wire_links?.length ||
        detail.blockers.multi_stem_paths!==(followup.markers || undefined) ||
        detail.blockers.multiple_stems!==(followup.markers || undefined) ||
        !isDeepStrictEqual(detail.tasks,followup.tasks)) throw Error();
  }
  if (detail.blockers.device_wire_review!==(followup?.device_wire_links ? 1 : undefined) ||
      detail.blockers.group_frame_review!==(followup?.group_frame_contacts ? 1 : undefined) ||
      detail.blockers.group_symbol_review!==(followup?.group_symbol_pairs ? 1 : undefined) ||
      detail.blockers.group_symbol_unverified!==(followup?.group_symbol_unverified ? 1 : undefined) ||
      detail.blockers.group_terminal_review!==(followup?.grouped_terminal_ends ? 1 : undefined) ||
      detail.blockers.group_terminal_unverified!==(followup?.group_terminal_unverified ? 1 : undefined)) throw Error();
  const failures=(evidence.unresolved??[]).filter((q:{reason:string})=>
    q.reason==='device_evidence_unverified');
  const unverified=failures.length;
  if (unverified>1 || detail.blockers.device_evidence_unverified!==(unverified || undefined) ||
      !!unverified!==!!followup?.device_evidence_unverified ||
      (unverified && (Object.keys(failures[0]).length!==1 || detail.tasks[0]!=='check_device_source' ||
        info.status!=='needs_evidence' || evidence.device_wire_links ||
        followup?.paths_with_device_clues))) throw Error();
  if (info.status === 'needs_evidence') {
    if (!blocked || info.edits_file || info.edits_sha256 || info.identity_sha256 || detail.simulation) throw Error();
    try { await lstat(join(folder,'terminal-edits.json')); }
    catch (error) { if ((error as NodeJS.ErrnoException).code === 'ENOENT') return; throw error; }
    throw Error();
  }
  if (info.identity_sha256!==terminalIdentity(evidence.candidates) ||
      !info.edits_file || !info.edits_sha256 || blocked || review.status !== 'review' ||
      review.unresolved || review.candidates !== detail.simulation?.scoped_entities ||
      evidence.grid_axes?.length !== 0 || evidence.multi_stem_paths?.length !== 0 ||
      evidence.shared_transverse?.length !== 0 ||
      !isDeepStrictEqual(detail.tasks,['verify_markers_and_cores','approve_new_copy','reopen_and_review',
        'verify_full_sheet','check_rollback_copy'])) throw Error();
  for (const field of ['before','after','unchanged_sha256']) checksum.parse(detail.simulation[field]);
  checksum.parse(detail.unchanged_sha256);
  const data = await readFile(await localFile(join(folder,info.edits_file),1 << 20));
  if (createHash('sha256').update(data).digest('hex') !== info.edits_sha256) throw Error();
  const plan = z.strictObject({sha256:checksum,edits:z.array(endpointEdit).min(1).max(8)})
    .parse(JSON.parse(data.toString('utf8')));
  if (plan.sha256 !== source || plan.edits.length !== review.candidates ||
      new Set(plan.edits.map(e=>e.handle.toUpperCase())).size !== plan.edits.length ||
      plan.edits.some((e,i)=>e.handle !== evidence.candidates[i].line ||
        Object.keys(e.endpoint)[0] !== evidence.candidates[i].side)) throw Error();
}

/** Validate the published copy and the final readback independently of the simulation. */
export async function checkTerminalCopy(folder:string, value:unknown, source:string, output:string,
    dwg:boolean, request:unknown, expected?:string) {
  const plan=z.strictObject({
    sha256:checksum,restore:checksum.optional(),edits:z.array(endpointEdit).min(1).max(8),
  }).parse(request);
  const {file,sha256,...summary}=terminalCheck.parse(value);
  const undo=!!plan.restore;
  const n=plan.edits.length;
  if (plan.sha256!==source || summary.matched!==n ||
      summary.candidates_before!==(undo?0:n) || summary.candidates_after!==(undo?n:0) ||
      summary.status!==(undo?'damage_reproduced':'leads_restored') ||
      (expected!==undefined && summary.identity_sha256!==expected)) throw Error();
  const raw=await readFile(await localFile(join(folder,file),1<<20));
  if (createHash('sha256').update(raw).digest('hex')!==sha256) throw Error();
  const detail=z.strictObject({
    schema:z.literal('cader.terminal-check.v1'),source_sha256:checksum,output_sha256:checksum,
    input_dxf_sha256:checksum,readback_sha256:checksum,unchanged_sha256:checksum,
    rollback_sha256:checksum,targets:z.array(terminalTarget.strict()).min(1).max(8),
    summary:terminalCheck.omit({file:true,sha256:true}),signoff_verified:z.literal(false),
  }).parse(JSON.parse(raw.toString('utf8')));
  if (!isDeepStrictEqual(summary,detail.summary) || terminalIdentity(detail.targets)!==summary.identity_sha256 ||
      detail.source_sha256!==source || detail.output_sha256!==output || detail.targets.length!==n ||
      detail.targets.some((t,i)=>t.line!==plan.edits[i]!.handle || t.side!==Object.keys(plan.edits[i]!.endpoint)[0]))
    throw Error();
  const {verification}=JSON.parse(await readFile(await workspacePath(folder,'model.json'),'utf8'));
  const revision=dwg?verification.dwg_revision:verification.revision;
  if (revision.scoped_entities!==n || revision.unchanged_entities!==summary.unchanged_entities ||
      revision.unchanged_sha256!==detail.unchanged_sha256 || revision.rollback.sha256!==detail.rollback_sha256)
    throw Error();
  if (dwg) {
    for (const [dir,original,view] of [[resolve(folder,'..'),source,detail.input_dxf_sha256],
      [join(folder,'dwg-save'),output,detail.readback_sha256]] as const) {
      const receipt=JSON.parse(await readFile(await workspacePath(dir,'dwg-read/receipt.json'),'utf8'));
      if (receipt.original_unchanged!==true || receipt.source!==original || receipt.dxf!==view ||
          await hash(await workspacePath(dir,'dwg-read/database.dxf'))!==view) throw Error();
    }
  } else if (detail.input_dxf_sha256!==source || detail.readback_sha256!==output) throw Error();
}

/** Check the proposed endpoint against the gap budget, original fault and actual inverse. */
export async function checkEndpointRepair(folder: string, summary: unknown, source: string,
    network: string, limit: number, kind: 'branch'|'terminal'|'multiple') {
  const direct = kind === 'terminal';
  const result = z.strictObject({
    sha256:z.string().regex(/^[0-9a-f]{64}$/), gap:z.number().positive().max(limit),
    missed_pairs:z.number().int().positive(),
  }).parse(summary);
  const file = await localFile(await workspacePath(folder,kind+'-repair.json'),64 << 20);
  const raw = await readFile(file);
  if (createHash('sha256').update(raw).digest('hex') !== result.sha256) throw Error();
  const proof = JSON.parse(raw.toString('utf8'));
  const {before,simulated} = proof;
  const {verification,drawing} = JSON.parse(await readFile(await workspacePath(folder,'model.json'),'utf8'));
  if (proof.sha256 !== source || proof.network_sha256 !== network || proof.max_gap !== limit ||
      proof.gap !== result.gap || proof.missed_pairs !== result.missed_pairs ||
      before?.passed !== false || before.false_pair_count !== 0 || !before.reference_attribute ||
      before.missed_pair_count !== result.missed_pairs ||
      (kind !== 'multiple' && before.issues?.length !== (direct?2:1)) ||
      simulated?.passed !== true ||
      simulated.missed_pair_count !== 0 || simulated.false_pair_count !== 0 ||
      !isDeepStrictEqual(simulated,verification?.network)) throw Error();
  if (kind === 'multiple') return checkMultipleRepair(folder,proof,drawing);
  const edits = z.tuple([endpointEdit]).parse(proof.edits);
  const edit = edits[0];
  const side = 'start' in edit.endpoint ? 'start' : 'end';
  const index = side === 'start' ? 0 : 1;
  const old = edit.expected[index];
  const next = 'start' in edit.endpoint ? edit.endpoint.start : edit.endpoint.end;
  const distance = Math.hypot(next[0]-old[0],next[1]-old[1],next[2]-old[2]);
  const issues = before.issues as {code:string;point?:unknown;port?:string}[];
  const open = issues.find(issue=>issue.code==='open_wire_end');
  if (!isDeepStrictEqual(old,open?.point) ||
      Math.abs(distance-result.gap) > result.gap * 1e-12) throw Error();
  if (direct) {
    const terminal = issues.find(issue=>issue.code==='open_port')?.port;
    const anchor = proof.anchor;
    const samePair = (value:unknown)=>Array.isArray(value) && value.length===2 &&
      value.includes(anchor) && value.includes(terminal);
    if (!terminal || typeof anchor!=='string' || terminal!==proof.terminal || result.missed_pairs!==1 ||
        terminal===anchor || !before.ports?.[anchor] ||
        !isDeepStrictEqual(before.ports?.[terminal],next) ||
        !isDeepStrictEqual(before.ports,simulated.ports) ||
        before.missed_pairs?.length!==1 || !samePair(before.missed_pairs[0]) ||
        !simulated.actual_nets?.some(samePair)) throw Error();
  }
  const undo = JSON.parse(await readFile(await workspacePath(folder,'rollback.json'),'utf8'));
  const expected = [...edit.expected];
  expected[index] = next;
  if (!isDeepStrictEqual(undo.edits,[{handle:edit.handle,expected,endpoint:{[side]:old}}])) throw Error();
  return {edits};
}

/** Follow unchanged LINEs from the physical port, in declared traversal order. */
function checkArmPath(drawing:unknown, trace:string[], port:z.infer<typeof point>,
    fixed:z.infer<typeof point>, tip:z.infer<typeof point>, tolerance:number) {
  const model=z.object({entities:z.array(z.object({
    handle:z.string(),layout:z.string().nullable(),type:z.string(),geometry:z.unknown(),
  }))}).parse(drawing);
  const path=[port];
  for(const handle of trace.slice(0,-1)){
    const matches=model.entities.filter(e=>e.handle===handle);
    const line=matches[0];
    if(matches.length!==1||line?.type!=='LINE'||line.layout!=='Model')throw Error();
    const {start,end}=z.object({start:point,end:point}).parse(line.geometry);
    const at=path.at(-1);
    if(isDeepStrictEqual(at,start))path.push(end);
    else if(isDeepStrictEqual(at,end))path.push(start);
    else throw Error();
  }
  if(!isDeepStrictEqual(path.at(-1),fixed))throw Error();
  path.push(tip);
  for(let i=1;i<path.length;i++){
    const a=path[i-1]!,b=path[i]!,axis=a[0]===b[0]?1:0;
    if(a[2]!==b[2] || (axis===0&&a[1]!==b[1]) || Math.abs(a[axis]-b[axis])<=tolerance ||
       (i>1&&(a[axis]-path[i-2]![axis])*(b[axis]-a[axis])<0))throw Error();
    for(let j=1;j<i-1;j++){
      const c=path[j-1]!,d=path[j]!;
      if([0,1].every(k=>Math.max(Math.min(a[k]!,b[k]!),Math.min(c[k]!,d[k]!))<=
          Math.min(Math.max(a[k]!,b[k]!),Math.max(c[k]!,d[k]!))+tolerance))throw Error();
    }
  }
}

/** Reconcile every edit with its design partition, original gap and inverse. */
async function checkMultipleRepair(folder:string, value:unknown, drawing:unknown) {
  const item = z.object({net:z.number().int().nonnegative(),handle:z.string(),anchor:z.string(),
    gap:z.number().positive()});
  const arm=item.extend({arm_handles:z.array(z.string().regex(/^[0-9a-f]+$/i)).min(2).optional()});
  const resolutions = z.discriminatedUnion('kind',[
    arm.extend({kind:z.literal('terminal'),terminal:z.string()}).strict(),
    item.extend({kind:z.literal('branch'),host:z.string()}).strict(),
    arm.extend({kind:z.literal('joint'),terminal:z.string()}).strict(),
    arm.extend({kind:z.literal('junction'),point,marker:z.string().regex(/^[0-9a-f]+$/i)}).strict(),
  ]);
  const snapshot = z.object({
    ports:z.record(z.string(),point), reference_handles:z.record(z.string(),z.string()),
    equipment:z.unknown().optional(), networks:z.array(z.object({
      wires:z.array(z.string()),ports:z.array(z.string()),
    })),
  });
  const proof = z.object({
    edits:z.array(endpointEdit).min(2).max(8), resolutions:z.array(resolutions),
    before:snapshot.extend({
      tolerance:z.number().positive().optional(),
      issues:z.array(z.discriminatedUnion('code',[
        z.object({code:z.literal('open_port'),port:z.string()}),
        z.object({code:z.literal('open_wire_end'),point}),
        z.object({code:z.literal('unresolved_junction'),point}),
      ])),
      fault_groups:z.array(z.object({code:z.literal('split_net'),net:z.number().int(),
        groups:z.array(z.array(z.string()).nonempty()).min(2).max(9),unknown:z.array(z.never()).max(0)})),
    }),
    simulated:snapshot.extend({issues:z.array(z.never()).max(0),fault_groups:z.array(z.never()).max(0)}),
    network_sha256:z.string(), gap:z.number(),missed_pairs:z.number(),
  }).parse(value);
  const netRaw=await readFile(await workspacePath(resolve(folder,'..'),'network.json'));
  if(createHash('sha256').update(netRaw).digest('hex')!==proof.network_sha256)throw Error();
  const design=z.object({expected_nets:z.array(z.array(z.string())),
    junctions:z.array(z.union([point,z.tuple([z.number(),z.number()])])).nullish()})
    .parse(JSON.parse(netRaw.toString('utf8').replace(/^\uFEFF/u,'')));
  const {edits,before,simulated}=proof;
  if (edits.length!==proof.resolutions.length ||
      new Set(before.fault_groups.map(f=>f.net)).size!==before.fault_groups.length ||
      new Set(edits.map(e=>e.handle)).size!==edits.length ||
      Math.max(...proof.resolutions.map(r=>r.gap))!==proof.gap ||
      !isDeepStrictEqual(before.ports,simulated.ports) ||
      !isDeepStrictEqual(before.reference_handles,simulated.reference_handles) ||
      !isDeepStrictEqual(before.equipment,simulated.equipment)) throw Error();
  const issues = [...before.issues];
  let missing=0;
  for(const fault of before.fault_groups){
    const intended=design.expected_nets[fault.net];
    const fixes=proof.resolutions.filter(r=>r.net===fault.net);
    const tee=fixes.find(r=>r.kind==='junction');
    if(!intended || fixes.length!==fault.groups.length-(tee?0:1) ||
        fault.groups.flat().length!==intended.length ||
        !isDeepStrictEqual(new Set(fault.groups.flat()),new Set(intended)))throw Error();
    let previous=0;
    for(const group of fault.groups){
      missing+=previous*group.length;
      previous+=group.length;
    }
    const arms=fixes.filter(r=>r.kind==='joint'||r.kind==='junction');
    if(arms.length){
      const first=arms[0]!;
      const target=first.kind==='joint'?first.terminal:undefined;
      const at=first.kind==='junction'?first.point:before.ports[first.terminal];
      const names=arms.map(a=>a.anchor);
      if(target!==undefined)names.push(target);
      if(!at || intended.length!==3 || arms.length!==(tee?3:2) || fixes.length!==arms.length ||
         !arms.every(a=>tee ? a.kind==='junction'&&a.marker===tee.marker&&isDeepStrictEqual(a.point,at)
           :a.kind==='joint'&&a.terminal===target) ||
         !isDeepStrictEqual(new Set(names),new Set(intended)) ||
         new Set(intended.map(p=>p.split(':')[0])).size!==3 ||
         !design.junctions?.some(([x,y,z=0])=>isDeepStrictEqual([x,y,z],at)))throw Error();
      if(tee){
        const tolerance=before.tolerance;
        if(!tolerance || Object.values(before.ports).some(p=>Math.hypot(...p.map((v,i)=>v-at[i]!))<=tolerance) ||
           before.networks.some(n=>n.wires.includes(tee.marker)))throw Error();
        const model=z.object({entities:z.array(z.object({
          type:z.string(),handle:z.string(),layout:z.string().nullable(),geometry:z.unknown(),
        }))}).parse(drawing);
        const circles=model.entities.filter(e=>e.type==='CIRCLE'&&e.layout==='Model').map(e=>({
          handle:e.handle,...z.object({center:point,radius:z.number().positive()}).parse(e.geometry),
        })).filter(e=>Math.hypot(...e.center.map((v,i)=>v-at[i]!))<=tolerance);
        const mark=circles[0];
        if(!mark || circles.length!==1 || mark.handle!==tee.marker || !isDeepStrictEqual(mark.center,at) ||
           mark.radius<=tolerance || arms.some(a=>a.gap<=mark.radius))throw Error();
      }
      const directions=new Set<string>();
      for(const arm of arms){
        const edit=edits[proof.resolutions.indexOf(arm)]!;
        const index='start' in edit.endpoint?0:1;
        const tip=edit.expected[index],fixed=edit.expected[1-index]!;
        const axis=fixed[0]===tip[0]?1:0;
        const length=tip[axis]-fixed[axis],delta=at[axis]-tip[axis];
        const src=before.networks.find(n=>n.wires.includes(arm.handle));
        const port=before.ports[arm.anchor];
        if(!src || !port || !isDeepStrictEqual(src.ports,[arm.anchor]) ||
           tip.some((v,j)=>j!==axis&&(v!==fixed[j]||v!==at[j])) ||
           delta*length<=0 || Math.abs(delta)>Math.abs(length)/4)throw Error();
        if(!arm.arm_handles && (src.wires.length!==1 || !isDeepStrictEqual(port,fixed)))throw Error();
        directions.add(axis+' '+Math.sign(delta));
      }
      if(directions.size!==arms.length)throw Error();
      if(!tee){
        const open=issues.findIndex(i=>i.code==='open_port'&&i.port===target);
        if(open<0)throw Error();
        issues.splice(open,1);
      }
      const mark=issues.findIndex(i=>i.code==='unresolved_junction'&&isDeepStrictEqual(i.point,at));
      if(mark<0)throw Error();
      issues.splice(mark,1);
      continue;
    }
    const branches=fixes.filter(r=>r.kind==='branch');
    if(!branches.length)continue;
    const trunk=before.networks.find(n=>n.wires.includes(branches[0]!.host));
    if(!trunk||branches.length!==fixes.length)throw Error();
    const components=new Set([trunk]);
    for(const branch of branches){
      const source=before.networks.find(n=>n.wires.includes(branch.handle));
      if(!source || components.has(source) || !trunk.wires.includes(branch.host))throw Error();
      components.add(source);
    }
    const remaining=[...fault.groups];
    for(const component of components){
      const index=remaining.findIndex(group=>isDeepStrictEqual(group,component.ports));
      if(index<0)throw Error();
      remaining.splice(index,1);
    }
  }
  const inverse=edits.map((edit,i)=>{
    const r=proof.resolutions[i]!;
    const fault=before.fault_groups.find(f=>f.net===r.net);
    const intended=design.expected_nets[r.net];
    const source=before.networks.find(n=>n.wires.includes(edit.handle));
    const repaired=simulated.networks.find(n=>n.wires.includes(edit.handle));
    if (!fault || !intended || !source?.ports.includes(r.anchor) || r.handle!==edit.handle ||
        !isDeepStrictEqual(new Set(repaired?.ports),new Set(intended))) throw Error();
    const side='start' in edit.endpoint?'start':'end';
    const index=side==='start'?0:1;
    const old=edit.expected[index];
    const next='start' in edit.endpoint?edit.endpoint.start:edit.endpoint.end;
    const distance=Math.hypot(next[0]-old[0],next[1]-old[1],next[2]-old[2]);
    if(r.kind!=='branch'){
      const trace=r.arm_handles;
      if(!isDeepStrictEqual(source.ports,[r.anchor]))throw Error();
      if(trace){
        const port=before.ports[r.anchor],fixed=edit.expected[1-index]!;
        if(!port || !before.tolerance || trace.at(-1)!==r.handle || trace.length!==source.wires.length ||
           new Set(trace).size!==trace.length || !isDeepStrictEqual(new Set(trace),new Set(source.wires)) ||
           trace.some(h=>!repaired?.wires.includes(h)||before.networks.some(n=>n!==source&&n.wires.includes(h))) ||
           trace.slice(0,-1).some(h=>edits.some(e=>e.handle===h)))throw Error();
        checkArmPath(drawing,trace,port,fixed,old,before.tolerance);
        const axis=fixed[0]===old[0]?1:0;
        if(next.some((v,k)=>k!==axis&&Math.abs(v-old[k]!)>before.tolerance!) ||
           (next[axis]-old[axis])*(old[axis]-fixed[axis])<=0 ||
           distance>Math.abs(old[axis]-fixed[axis])/4)throw Error();
      }else if(source.wires.length!==1)throw Error();
    }
    const open=issues.findIndex(v=>v.code==='open_wire_end'&&isDeepStrictEqual(v.point,old));
    if(open<0||Math.abs(distance-r.gap)>r.gap*1e-12)throw Error();
    issues.splice(open,1);
    if(r.kind==='junction'){
      if(!isDeepStrictEqual(next,r.point))throw Error();
    }else if(r.kind==='joint'){
      if(!isDeepStrictEqual(next,before.ports[r.terminal]))throw Error();
    }else if(r.kind==='terminal'){
      const target=issues.findIndex(v=>v.code==='open_port'&&v.port===r.terminal);
      if(target<0||intended.length!==2||!intended.includes(r.terminal)||r.terminal===r.anchor||
          !isDeepStrictEqual(next,before.ports[r.terminal]))throw Error();
      issues.splice(target,1);
    }else if(source.wires.includes(r.host)||!repaired?.wires.includes(r.host))throw Error();
    const expected=[...edit.expected];
    expected[index]=next;
    return {handle:edit.handle,expected,endpoint:{[side]:old}};
  });
  const undo=JSON.parse(await readFile(await workspacePath(folder,'rollback.json'),'utf8'));
  if(issues.length||missing!==proof.missed_pairs||!isDeepStrictEqual(undo.edits,inverse))throw Error();
  return {edits};
}

function plotBounds(value: string) {
  const fields = typeof value === 'string' ? value.split(',') : [];
  if (fields.length !== 4 || fields.some(part => !/^-?[0-9]{1,10}(?:\.[0-9]{1,6})?$/.test(part)))
    throw Error('USAGE_ERROR');
  const bounds = fields.map(Number) as [number,number,number,number];
  const [x,y,right,top] = bounds;
  if (bounds.some(v => Math.abs(v) > 1e9) || right <= x || top <= y) throw Error('USAGE_ERROR');
  return bounds;
}

export async function checkNativePlot(dir:string, plot:unknown, source:string, request:string, monochrome=false) {
  const bounds = plotBounds(request);
  const [x,y,right,top] = bounds;
  const record = z.strictObject({
    file: z.literal('dwg-proof/proof.pdf'), sha256: z.string().regex(/^[a-f0-9]{64}$/),
    source_sha256: z.literal(source), review_only: z.literal(true),
    monochrome: z.literal(monochrome),
    window: z.array(z.number()).length(4), paper_mm: z.array(z.number()).length(2),
  }).parse(plot);
  if (!record.window.every((v,i)=>v===bounds[i]) ||
      !isDeepStrictEqual(record.paper_mm,right-x>=top-y ? [420,297] : [297,420])) throw Error();
  const pdf = await localFile(await workspacePath(dir,record.file),128 << 20);
  const file = await open(pdf,'r');
  try {
    const signature = Buffer.alloc(5);
    await file.read(signature,0,5,0);
    if (!signature.equals(Buffer.from('%PDF-')) || await hash(pdf) !== record.sha256) throw Error();
  } finally { await file.close(); }
}

export async function checkNativeFailure(dir:string, source:string) {
  return inspectNativeFailure(dir,source,localFile,hash);
}

export async function checkNativeTruncation(dir:string, source:string) {
  return inspectNativeTruncation(dir,source,localFile,hash);
}

// Never trust a process exit alone. Bind the receipt to this request and the exact artifacts.
export async function runEngineering(root: string, opts: ImportOptions) {
  if (opts.authorizeWrite !== true || opts.signal?.aborted) throw Error('WRITE_DENIED');
  const workspace = await realpath(opts.workspace ?? root);
  const ext = extname(opts.input).toLowerCase();
  const modes = [opts.repairBranch,opts.repairTerminal,opts.repairMultiple].filter(v=>v!==undefined);
  if (modes.length > 1) throw Error('USAGE_ERROR');
  const kind = opts.repairMultiple !== undefined ? 'multiple' :
    opts.repairTerminal !== undefined ? 'terminal' : 'branch';
  const repair = modes[0];
  const reviewing = !!(opts.terminalReview || opts.terminalPlan);
  if (opts.terminalPlan && opts.terminalReview) throw Error('USAGE_ERROR');
  if (opts.terminalCheck && (reviewing || !opts.edits)) throw Error('USAGE_ERROR');
  if ((reviewing || opts.terminalCheck) && (!['.dxf','.dwg'].includes(ext) ||
      (reviewing && opts.edits !== undefined) ||
      opts.network !== undefined || repair !== undefined || opts.page !== undefined ||
      opts.proofWindow !== undefined || opts.proofMonochrome || opts.saveDwg ||
      opts.smallText || opts.smallTextTrial)) throw Error('USAGE_ERROR');
  if (opts.proofMonochrome && opts.proofWindow === undefined) throw Error('USAGE_ERROR');
  if (opts.proofWindow !== undefined) {
    plotBounds(opts.proofWindow);
    if (ext !== '.dwg' || opts.saveDwg || opts.edits !== undefined || repair !== undefined)
      throw Error('USAGE_ERROR');
  }
  if (repair !== undefined && (!Number.isFinite(repair) || repair <= 0 ||
      !opts.network || opts.edits !== undefined)) throw Error('USAGE_ERROR');
  const smallText = !!(opts.smallText || opts.smallTextTrial);
  if (!['.dxf','.dwg','.pdf','.png','.jpg','.jpeg'].includes(ext) ||
      (smallText && !['.png','.jpg','.jpeg'].includes(ext)) ||
      (opts.page !== undefined && (ext !== '.pdf' || !Number.isSafeInteger(opts.page) || opts.page < 1)) ||
      ((opts.edits || opts.network) && !['.dxf','.dwg'].includes(ext))) throw Error('USAGE_ERROR');
  const autocad = ext === '.dwg' || opts.saveDwg;
  if (autocad && process.platform !== 'win32') throw Error('AUTOCAD_REQUIRED');
  const input = await localFile(resolve(workspace, opts.input), 256 << 20);
  const plan = opts.edits ? await localFile(await workspacePath(workspace,opts.edits), 1 << 20) : undefined;
  const net = opts.network ? await localFile(await workspacePath(workspace,opts.network), 4 << 20) : undefined;
  const dir = join(await privateDirectory(workspace,'runs'), 'engineering-' + randomUUID());
  await mkdir(dir,{mode:0o700});
  const source = join(dir,'source' + ext);
  const digest = await snapshot(input,source);
  const planPath = join(dir,'edits.json');
  const planHash = plan && await snapshot(plan,planPath);
  // Compare the actual private snapshots, not the paths displayed before confirmation.
  if (opts.terminalApproval && (!plan || opts.terminalApproval.source !== digest ||
      opts.terminalApproval.edits !== planHash)) throw Error('TERMINAL_PLAN_CHANGED');
  if (opts.terminalApproval && (!opts.terminalCheck ||
      !checksum.safeParse(opts.terminalApproval.identity).success)) throw Error('TERMINAL_PLAN_CHANGED');
  const netPath = join(dir,'network.json');
  const netHash = net && await snapshot(net,netPath);
  const editing = !!plan || repair !== undefined;
  const args = [digest,'--authorize-write', ...(autocad ? ['--autocad'] : []),
    ...(opts.terminalReview ? ['--terminal-review'] : []),
    ...(opts.terminalPlan ? ['--terminal-plan'] : []),
    ...(opts.terminalCheck ? ['--terminal-check'] : []),
    ...(opts.terminalApproval ? ['--terminal-identity',opts.terminalApproval.identity!] : []),
    ...(opts.proofWindow !== undefined ? ['--proof-window='+opts.proofWindow] : []),
    ...(opts.proofMonochrome ? ['--proof-monochrome'] : []),
    ...(repair !== undefined ? ['--repair-'+kind,String(repair)] : []),
    ...(opts.saveDwg ? ['--save-dwg'] : []), ...(plan ? ['--edits','--edits-sha256',planHash!] : []),
    ...(net ? ['--network'] : []), ...(smallText ? ['--small-text'] : []),
    ...(opts.smallTextTrial ? ['--small-text-trial'] : []),
    ...(opts.page ? ['--page',String(opts.page)] : [])];
  try {
    if (!(await invoke(root,workspace,dir,args,opts.signal))) {
      if (opts.terminalReview && ext==='.dwg' && !opts.signal?.aborted) {
        const native_failure=await checkNativeFailure(dir,digest).catch(()=>undefined);
        const native_truncation=await checkNativeTruncation(dir,digest).catch(()=>undefined);
        if ((native_failure || native_truncation) && await hash(input)===digest && !opts.signal?.aborted)
          return {ok:false as const,runDirectory:dir,error:'ENGINEERING_UNVERIFIED',retry:false,
            ...(native_failure && {native_failure}),...(native_truncation && {native_truncation})};
      }
      throw Error();
    }
    const report = JSON.parse(await readFile(join(dir,'manifest.json'),'utf8'));
    if (report.schema !== 'cader.engineering.v1' || report.source?.sha256 !== digest ||
        report.original_unchanged !== true || !Array.isArray(report.sheets) || report.sheets.length < 1 ||
        (opts.repairBranch !== undefined) !== Object.hasOwn(report,'branch_repair') ||
        (opts.repairTerminal !== undefined) !== Object.hasOwn(report,'terminal_repair') ||
        (opts.repairMultiple !== undefined) !== Object.hasOwn(report,'multiple_repair') ||
        (repair !== undefined && ((kind==='multiple' ? report.edits < 2 || report.edits > 8 : report.edits !== 1) ||
          report.sheets.length !== 1 ||
          report.engineering_verified !== false)) ||
        editing !== (report.edits > 0) || await hash(input) !== digest || await hash(source) !== digest ||
        (net && (await hash(net) !== netHash || await hash(netPath) !== netHash)) ||
        (plan && (await hash(plan) !== planHash || await hash(planPath) !== planHash))) throw Error();
    if ((opts.proofWindow !== undefined) !== Object.hasOwn(report,'plot')) throw Error();
    if (opts.proofWindow !== undefined) {
      if (report.engineering_verified !== false || report.edits !== 0 ||
          report.source.format !== 'dwg' || report.sheets.length !== 1 ||
          report.sheets[0]?.directory !== 'sheet-1') throw Error();
      await checkNativePlot(dir, report.plot, digest, opts.proofWindow, opts.proofMonochrome);
    }
    const seen = new Set<string>();
    for (const sheet of report.sheets as Sheet[]) {
      if (!/^sheet-[1-9]\d*$/.test(sheet.directory) || seen.has(sheet.directory) ||
          (opts.page && sheet.directory !== 'sheet-' + opts.page) ||
          sheet.network_passed !== (net ? true : null) ||
          !!sheet.dwg_sha256 !== !!(opts.saveDwg || ext === '.dwg' && editing)) throw Error();
      seen.add(sheet.directory);
      const review=sheet.route.small_text===undefined ? undefined :
        checkSmallTextReview(sheet.route.small_text, !!opts.smallTextTrial);
      if (!!review !== smallText || (review &&
          await hash(await workspacePath(dir,review.file))!==review.sha256)) throw Error();
      const trial=sheet.route.small_text_trial;
      if (!!trial !== !!opts.smallTextTrial) throw Error();
      if (trial && review) await checkTextTrial(dir,trial,review.candidates);
      const folder = join(dir,sheet.directory);
      if (Object.hasOwn(sheet.route,'block_index') || sheet.route.warnings?.includes('unnamed_block_index_only')) {
        if (editing || net || opts.saveDwg || opts.proofWindow !== undefined || sheet.dwg_sha256 !== null ||
            report.edits!==0 || report.engineering_verified!==false || report.sheets.length!==1 ||
            sheet.directory!=='sheet-1' || !['.dwg','.dxf'].includes(ext) || report.source.format!==ext.slice(1) ||
            (ext==='.dxf' && sheet.dxf_sha256!==digest) ||
            (opts.terminalPlan && sheet.route.terminal_plan?.status!=='needs_evidence')) throw Error();
        const raw=await readFile(await localFile(join(folder,'model.json'),128<<20));
        if (createHash('sha256').update(raw).digest('hex')!==sheet.model_sha256) throw Error();
        const info=validateBlockIndex(sheet.route.block_index,JSON.parse(raw.toString('utf8')),sheet.route,
          digest,sheet.dxf_sha256,sheet.entities);
        if (ext==='.dwg') {
          const data=JSON.parse(await readFile(await localFile(join(dir,'dwg-read/receipt.json'),1<<20),'utf8'));
          if (data.original_unchanged!==true || data.source!==digest || data.dxf!==sheet.dxf_sha256 ||
              !isDeepStrictEqual(info,data.database?.block_index)) throw Error();
        }
        sheet.route.block_index=info;
      }
      if ((!reviewing && Object.hasOwn(sheet.route,'terminal_followup')) ||
          !!opts.terminalCheck !== Object.hasOwn(sheet.route,'terminal_check') ||
          reviewing !== Object.hasOwn(sheet.route,'terminal_review') ||
          !!opts.terminalPlan !== Object.hasOwn(sheet.route,'terminal_plan')) throw Error();
      if (reviewing) {
        if (report.engineering_verified !== false || report.edits !== 0 ||
            report.source.format !== ext.slice(1) || report.sheets.length !== 1 ||
            sheet.directory !== 'sheet-1' || sheet.route.strategy !== 'native' || sheet.route.review !== true ||
            sheet.dwg_sha256 !== null) throw Error();
        if (ext === '.dxf') {
          if (sheet.dxf_sha256 !== digest) throw Error();
        } else {
          const readback = JSON.parse(await readFile(await workspacePath(dir,'dwg-read/receipt.json'),'utf8'));
          if (readback.original_unchanged !== true || readback.source !== digest ||
              readback.dxf !== sheet.dxf_sha256) throw Error();
        }
        const evidence=await checkTerminalReview(folder,sheet.route.terminal_review,digest,sheet.dxf_sha256);
        const followup=checkTerminalFollowup(evidence,sheet.route.terminal_followup);
        if (followup) sheet.route.terminal_followup=followup;
        if (opts.terminalPlan) await checkTerminalPlan(folder,sheet.route.terminal_plan,digest,sheet.dxf_sha256,
          sheet.route.terminal_review!,evidence,followup);
      }
      for (const [name,sha] of [['model.json',sheet.model_sha256],['drawing.dxf',sheet.dxf_sha256],
          ['dwg-save/result.dwg',sheet.dwg_sha256]] as const) {
        if (sha !== null && await hash(await workspacePath(folder,name)) !== sha) throw Error();
        if (sha === null && name !== 'dwg-save/result.dwg') throw Error();
      }
      if (editing) {
        const request = repair === undefined
          ? JSON.parse((await readFile(planPath,'utf8')).replace(/^\uFEFF/u,''))
          : await checkEndpointRepair(folder,report[kind+'_repair'],digest,netHash!,repair,kind);
        await checkEditPlans(folder, sheet.dxf_sha256, ext === '.dwg' ? sheet.dwg_sha256 : null,
          report.edits, request);
        if (opts.terminalCheck) {
          if (report.engineering_verified!==false || report.sheets.length!==1 || sheet.directory!=='sheet-1' ||
              report.source.format!==ext.slice(1) || sheet.route.strategy!=='native' || sheet.route.review!==true)
            throw Error();
          await checkTerminalCopy(folder,sheet.route.terminal_check,digest,sheet.dwg_sha256??sheet.dxf_sha256,
            ext==='.dwg',request,opts.terminalApproval?.identity);
        }
      }
    }
    return {...report as {sheets: Sheet[]; edits: number},ok:true as const, runDirectory:dir};
  } catch {
    return {ok:false as const, runDirectory:dir, error:'ENGINEERING_UNVERIFIED', retry:false};
  }
}
