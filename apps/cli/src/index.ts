#!/usr/bin/env node
import { runHarnessSmoke, runLiveSmoke, runExecutionEvidenceSmoke, runExecutionSmoke, runReliabilitySmoke, runVisualSmoke, runFaultSmoke, runQualitySmoke, runTask, failureFromError, runControlledCad,
  reconcileControlledCad, contractSchemas, validateAssessment, assessmentSchemas, CAD_DRAFT_REVISION, runSheetOcr, InteractiveSession, runVectorRedraw } from '@cader/profile';
import { recordSmoke } from './record.js';
import { loadConfig, loadSkills, redactSecrets, workspacePath } from '@cader/config';
import { mkdir, mkdtemp, readFile } from 'node:fs/promises';
import { spawnSync } from 'node:child_process';
import { resolve } from 'node:path';
import { runTerminal } from './terminal.js';
import { runEngineering } from '@cader/profile';

const command = process.argv[2];
const usage = 'Cader CLI (permission: ask by default)\ndrawing --input <DXF|DWG|PDF|PNG|JPG> --permissions workspace-write|full-access [--edits <plan.json> [--terminal-check]] [--network <nets.json> [--repair-branch MAX_GAP | --repair-terminal MAX_GAP | --repair-multiple MAX_GAP]] [--page N] [--proof-window X1,Y1,X2,Y2 [--proof-monochrome]] [--save-dwg] [--small-text] [--small-text-trial]\nlive-smoke --engineering <file> --authorize-write [--edits <plan.json> [--terminal-check]] [--network <nets.json> [--repair-branch MAX_GAP | --repair-terminal MAX_GAP | --repair-multiple MAX_GAP]] [--page N] [--proof-window X1,Y1,X2,Y2 [--proof-monochrome]] [--save-dwg] [--small-text] [--small-text-trial]\ndrawing --input <DXF|DWG> --permissions workspace-write|full-access (--terminal-review | --terminal-plan)\nlive-smoke --engineering <DXF|DWG> --authorize-write (--terminal-review | --terminal-plan)\n--terminal-check requires --edits alone. Recheck the complete repair or rollback against the reopened copy. See sheet-1/terminal-check.json.\n--terminal-plan writes a private checklist and, after a successful dry run, terminal-edits.json. Review before separate --edits approval. No repair or engineering sign-off.\n--terminal-review runs a separate local, read-only terminal check. Creates a private copy and, on success, sheet-1/terminal-review.json. An unnamed block_index separates direct members from linked attributes and blocks edits, DWG saves and proofs. Lead and device reviews and plans may include a read-only terminal_followup checklist. Optional device_wire_links and repeated_wire_labels count terminal references to wire labels and those with duplicate text. shared_wire_targets counts labels with multiple references, shared_wire_links counts the affected links. These may overlap with repeated text. They do not verify cable cores. Optional grouped_terminal_ends and terminal_device_groups count line ends and drawing groups with matching terminal evidence. adjacent_group_ends counts cases where one coordinate differs by one floating-point step. group_line_steps counts leads traced one more segment and group_line_elbows counts right-angle turns among them. adjacent_group_steps counts one-step coordinate differences at straight joints only. Optional group_far_ends counts six types of model-space LINE observations at the second segment. Follow check_group_far_ends on the original drawing. group_round_fills counts multi-line ends centered on a solid circular hatch on another layer. Follow compare_group_fill_legend before interpreting any symbol. group_profile_spans counts segments between matching profiles and group_transverse_spans counts those with opposed transverse arms. Follow check_group_profile_spans to review symbols and wire records. group_text_ends counts ends near group_text_anchors distinct TEXT objects. group_repeated_text_ends and group_shared_text_ends count ends near repeated content and shared anchors respectively, with possible overlap. Follow check_group_text_anchors before consulting the wire schedule. group_text_interiors counts nearby anchors also close to another segment. group_lead_text_ends and group_repeated_lead_text_ends count first leads near text and the subset near repeated literals. Follow check_group_text_context to review competing lines and label ownership. group_text_repeats counts repeated literals across groups. group_additional_lead_texts counts additional first-lead matches with a different end label. group_unmatched_texts counts unresolved occurrences. Follow compare_group_text_repeats before assigning wire numbers. group_point_conflicts counts unresolved labels near two positions sharing a device and terminal number. Follow check_group_point_conflicts to verify both positions. group_conflict_traces counts opposite leads stopping short of a perpendicular line. group_conflict_spans counts changes along them. Follow check_group_trace_gaps before inferring a connection. group_separate_branches counts four-arm endpoints with round fills across a gap. group_separate_lines counts the independent approach segments. Follow check_group_branch_legend without bridging the gap. group_secondary_crossings counts further four-way intersections without the same circular fill. group_secondary_lines counts only the intervening new segments. Follow check_group_crossing_symbols before drawing conclusions about continuity. Missing lines cannot prove an open circuit. group_forward_stops counts the next intersections along all three axes. group_forward_fills and group_forward_three_arms count matching fills and three-way intersections. Follow compare_group_forward_fills to check the legend. group_symbol_pairs counts block instances with both marked ends on matching internal and external lines. Use check_group_symbol_pairs to verify the legend and device records. If group_symbol_unverified is set, recheck the source. Both cases block edits. group_frame_contacts and group_frame_symbols count blank-title frames and block instances at their top edges separately. For group_frame_outer_junctions, check_frame_outer_junctions reviews four-arm contacts outside the frame. group_frame_outer_steps excludes the initial leads and group_frame_outer_reused counts previously observed north arms. No continuity is inferred. For group_frame_north_labels, follow check_frame_north_labels to compare both marked ends with the equipment register. Matching labels do not establish identity. For group_frame_side_paths, follow check_frame_side_paths to review the east, south and west legs. group_frame_side_steps includes the final step on the original east arm. group_frame_side_arms counts other arms at the three corners. These observations cannot establish a short or continuity. Follow check_group_frame_contacts to distinguish the frame from the leads and check the missing identifiers before any edits. After a failed DWG read, optional identity-check/presence.json records group 2 filter evidence only. Check the original membership and extended data if group_terminal_unverified is set. Group membership does not establish wire numbers or continuity. Optional device_wire_contacts counts far ends touching a second line that points to the same label. wire_interior_contacts and wire_endpoint_contacts split these by the position on that line. Check the junction symbols before inferring continuity. device_evidence_unverified means device clues failed the original DXF check and were withheld. Review the source before any edits. Optional tapered_overlays counts repeated tapered strokes at stopped contacts without identifying equipment. Full DWG readback checks surveyed core entities against direct members across all layouts. An inconsistent survey blocks acceptance. A block probe needs a verified prefix and unchanged diagnostic receipts. A complete audit transcript must agree with the diagnostics and totals. A truncated DWG may yield native_truncation or native_failure evidence, still exit 1. Ambiguous physical owners or incomplete child chains in the export prefix suppress native_truncation. Keep the failed run for review and do not replay it. A verified no-fix audit can trigger one isolated identity check and add native_truncation.audited_references. Property probes are local observations only. No repair, sign-off or additional drawing options. DWG requires Windows AutoCAD.\n--edits preserves DWG 2000 (AC1015) for endpoint-only plans. Check a separate proof after reopening.\n--proof-window plots an existing DWG model-space window to a local A3 PDF for review. No edits, repairs or --save-dwg. Use --proof-monochrome only with a proof window and monochrome.ctb. Example --proof-window 0,0,420,297.\nChoose one repair mode with a named single-layer network and no --edits. --repair-multiple 7 requires 2..8 independent extensions. Branches require an intact backbone, two isolated leads at one marked pin, or three isolated leads at one explicit junction with a matching circle. Check network-diagnostic.json for split nets and conflicting contacts. A chain records ordered wires and via points between different nets. A fork lists three endpoint paths from a common point to three distinct net contacts. No automatic disconnection. Optional equipment references compare symbols across project families.\n--small-text-trial checks word completeness, arbitrates conflicting OCR for PNG or JPEG and reports suggestions separately from trial DXF insertions. No plot or delivery. Inclined labels, tall ink, code splits, repeated codes and spaced Chinese labels are review only. The shared review_attempts budget includes discarded windows.\nexec "<task>" [--permissions read-only|ask|workspace-write|full-access] [--intent assess|redraw] [--mcp <local.yaml>] [--skill <name>] [--image <local.png|jpg>] [--crop x,y,w,h] [--rotate 0|90|180|270]\nredraw --image <sheet.png> --permissions workspace-write|full-access [--local-only] (Windows AutoCAD 2026, sends source and native plot to model unless local-only)\nexec --intent redraw requires an image, connected MCP and write permission; quality and DWG file verification are reported separately.\nfonts status | fonts scan | fonts search <text> | fonts lookup <name> <text> [--sha256 <digest>] | fonts build <directory> <fallback.shx> | fonts prepare <drawing.dxf> (private local bundle or new DXF copy)\nskills list | skills show <name> [--resource <id>] | doctor | models | harness-smoke\nlive-smoke --blind-dxf <private-manifest.json> --authorize-write (Windows AutoCAD 2026, convert isolated copies for local blind testing)\nlive-smoke --dwg-fonts <drawing.dwg> [--authorize-write] (Windows AutoCAD 2026, audit or repair a new private copy)\nlive-smoke --cad-training <pilot|a|b|c> --authorize-write (Windows, new synthetic AutoCAD text sheet)\nlive-smoke --sheet-ocr <private-plan.json> --authorize-model [--line [--baidu]] (paid OCR on bound windows, Baidu up to 12 local crops per plan)\nlive-smoke --review-sheet <private export directory> --image <authorized.png> --authorize-model [--window x,y,w,h] (existing native result only)\nlive-smoke --chat-redraw <authorized.png> --authorize-write [--local-only]\nChat attempts an isolated local text trial after DWG verification. Check text-trial-receipt.json. Review candidate.dxf separately for spelling and print quality. No automatic merge. For eligible inclined notes, text-trial/review-only.json contains local spacing suggestions and disagreement flags with no extra OCR. Optional geometry flags identify a possible missing double chevron or a vertical line read as a label. Paired dash_dot flags point to final colons that may belong to a vertical dash-dot line. Check both lines and surrounding pixels. A han_glyph flag compares one disputed Chinese character across two lines using calibrated local fonts. Review both source regions. An optional identifier_review pair gives only original positions for a letter or digit dispute. Check each device code separately. No value is proposed. A leader_review flag marks a possible slanted line at the start of a short label. Compare both reference regions. A protected digit stays intact. An optional triplet flag points to one disputed Chinese character and two other locations on the same sheet. Compare all three on the source image. No text changes automatically.\nlive-smoke --sheet-series <private export directory> --inputs <private PNG manifest directory> --authorize-write [--wait-for-exports]\nA staged .freeze.json pins a verified layout and print window for a private trial. Check the reopened proof separately. (Windows, 1..50 local drawings)\nlive-smoke --vector-redraw <sheet.png> --authorize-write [--local-only | --authorize-ocr] (Windows, one new DWG and native plot review, authorized OCR allows two paid crops and one visual tie-break)\nlive-smoke --verify-agent-save <quality-session-id> (Windows, independent readback of a saved copy)\nlive-smoke --sheet-redraw <private.cad.json> --authorize-write [--plot-size WxH] (Windows AutoCAD 2026 Core Console)\nlive-smoke --mcp <local.yaml> [--execution-evidence | --execution | --reliability | --faults | --visual | --quality [--task <request> | --image <file> --authorize-write] [--round-cad-budget <1..64>] | --image <file> --expected-image <json>]\ncad-contract\ncad-test --backend http --mcp <local.yaml> --plan <plan.json> --output .cader/artifacts/<name>.dwg [--authorize-write]\ncad-reconcile --run <managed-run-directory> --mcp <local.yaml>\nassessment-check --assessment <json> --expect <independent.json>';
function flags(keys: string[], booleans: string[] = []) {
  const result = new Map<string, string>();
  const args = process.argv.slice(3);
  for (let index = 0; index < args.length; index++) {
    const key = args[index]!;
    if (result.has(key)) throw new Error('USAGE_ERROR');
    if (booleans.includes(key)) result.set(key, 'true');
    else if (keys.includes(key) && args[index + 1]?.trim() && !args[index + 1]!.startsWith('--')) result.set(key, args[++index]!);
    else throw new Error('USAGE_ERROR');
  }
  if (keys.some(key => !result.has(key))) throw new Error('USAGE_ERROR');
  return result;
}
function loadEnvironment(){
  try { process.loadEnvFile('.env'); }
  catch (error) { if ((error as NodeJS.ErrnoException).code !== 'ENOENT') throw new Error('INVALID_ENV_FILE'); }
}
try {
  if(command==='drawing'||(command==='live-smoke' && process.argv[3]==='--engineering')){
    const live=command==='live-smoke';
    const input=live?'--engineering':'--input';
    const keys=live?[input]:[input,'--permissions'];
    for(const key of ['--edits','--page','--network','--repair-branch','--repair-terminal','--repair-multiple','--proof-window']){
      if(process.argv.includes(key))keys.push(key);
    }
    const toggles=['--save-dwg','--small-text','--small-text-trial','--proof-monochrome','--terminal-review','--terminal-plan','--terminal-check'];
    const options=flags(keys,live?['--authorize-write',...toggles]:toggles);
    const authorizeWrite=live?options.has('--authorize-write'):
      ['workspace-write','full-access'].includes(options.get('--permissions')!);
    if(!authorizeWrite || (options.has('--page')&&!/^[1-9]\d*$/.test(options.get('--page')!)))throw Error('USAGE_ERROR');
    const modes=['--repair-terminal','--repair-branch','--repair-multiple'].filter(k=>options.has(k));
    if(modes.length>1)throw Error('USAGE_ERROR');
    const gap=options.get(modes[0]??'');
    if(gap!==undefined&&!/^(?:\d+(?:\.\d+)?|\.\d+)(?:e[+-]?\d+)?$/i.test(gap))throw Error('USAGE_ERROR');
    const result=await runEngineering(process.cwd(),{input:options.get(input)!,authorizeWrite,
      repairBranch:modes[0]==='--repair-branch'?Number(gap):undefined,
      repairTerminal:modes[0]==='--repair-terminal'?Number(gap):undefined,
      repairMultiple:modes[0]==='--repair-multiple'?Number(gap):undefined,
      proofWindow:options.get('--proof-window'),
      proofMonochrome:options.has('--proof-monochrome'),terminalReview:options.has('--terminal-review'),terminalPlan:options.has('--terminal-plan'),
      terminalCheck:options.has('--terminal-check'),
      edits:options.get('--edits'),network:options.get('--network'),smallText:options.has('--small-text'),
      smallTextTrial:options.has('--small-text-trial'),
      page:options.has('--page')?Number(options.get('--page')):undefined,
      saveDwg:options.has('--save-dwg')});
    console.log(JSON.stringify(result,null,2));
    process.exitCode=result.ok?0:1;
  } else if(command==='redraw'||(command==='live-smoke' && process.argv[3]==='--vector-redraw')){
    const live=command==='live-smoke';
    const options=live?flags(['--vector-redraw'],['--authorize-write','--local-only','--authorize-ocr'])
      :flags(['--image','--permissions'],['--local-only']);
    const authorizeWrite=live?options.has('--authorize-write'):
      ['workspace-write','full-access'].includes(options.get('--permissions')!);
    if(!authorizeWrite||process.platform!=='win32')throw Error('USAGE_ERROR');
    if(!options.has('--local-only'))loadEnvironment();
    const result=await runVectorRedraw(process.cwd(),{image:options.get(live?'--vector-redraw':'--image')!,
      authorizeWrite,localOnly:options.has('--local-only'),authorizeOcr:options.has('--authorize-ocr')});
    console.log(JSON.stringify(result,(key,value)=>key==='detail'?undefined:value,2));
    process.exitCode=result.ok?0:1;
  } else if(command==='live-smoke'&&process.argv[3]==='--blind-dxf'){
    const options=flags(['--blind-dxf'],['--authorize-write']);
    if(process.platform!=='win32'||!options.has('--authorize-write'))throw Error('USAGE_ERROR');
    const child=spawnSync(resolve('cader-mcp/.venv/Scripts/python.exe'),
      ['-I','-m','cader_mcp.corpus_blind',options.get('--blind-dxf')!,'--authorize-write'],
      {windowsHide:true,stdio:['ignore','inherit','pipe']});
    if(child.status!==0){
      console.error('BLIND_DXF_UNVERIFIED_CHECK_PRIVATE_RUN');
      process.exitCode=1;
    }
  } else if(command==='live-smoke'&&process.argv[3]==='--dwg-fonts'){
    const options=flags(['--dwg-fonts'],['--authorize-write']);
    if(process.platform!=='win32')throw Error('USAGE_ERROR');
    const child=spawnSync(resolve('cader-mcp/.venv/Scripts/python.exe'),
      ['-I','-m','cader_mcp.dwg_fonts',options.get('--dwg-fonts')!,
       ...(options.has('--authorize-write')?['--authorize-write']:[])],
      {windowsHide:true,stdio:['ignore','inherit','pipe']});
    if(child.status!==0){
      if(child.status!==3)console.error('DWG_FONTS_UNVERIFIED_CHECK_PRIVATE_RUN');
      process.exitCode=1;
    }
  } else if(command==='live-smoke'&&process.argv[3]==='--sheet-ocr'){
    const options=flags(['--sheet-ocr'],['--authorize-model','--line','--baidu']);
    if(!options.has('--authorize-model'))throw Error('USAGE_ERROR');
    loadEnvironment();
    const result=await runSheetOcr(process.cwd(),options.get('--sheet-ocr')!,true,options.has('--line'),undefined,options.has('--baidu')?'baidu':'deepseek');
    console.log(JSON.stringify(result));
    process.exitCode=result.failed?1:0;
  } else if(command==='live-smoke'&&process.argv[3]==='--review-sheet'){
    const keys=['--review-sheet','--image'];
    if(process.argv.includes('--window'))keys.push('--window');
    const options=flags(keys,['--authorize-model']);
    const crop=options.get('--window');
    if(crop&&!/^\d+,\d+,\d+,\d+$/.test(crop))throw Error('USAGE_ERROR');
    const reviewWindow=crop?.split(',').map(Number) as [number,number,number,number]|undefined;
    if(!options.has('--authorize-model'))throw Error('USAGE_ERROR');
    loadEnvironment();
    const report=await runVectorRedraw(process.cwd(),{image:options.get('--image')!,
      existing:options.get('--review-sheet')!,authorizeWrite:false,...(reviewWindow?{reviewWindow}:{})});
    console.log(JSON.stringify(report,(k,v)=>k==='detail'?undefined:v,2));
    process.exitCode=report.ok?0:1;
  } else if(command==='live-smoke'&&process.argv[3]==='--chat-redraw'){
    const options=flags(['--chat-redraw'],['--authorize-write','--local-only']);
    if(!options.has('--authorize-write')||process.platform!=='win32')throw Error('USAGE_ERROR');
    if(!options.has('--local-only'))loadEnvironment();
    const parent=resolve('.cader/runs');
    await mkdir(parent,{recursive:true});
    const workspace=await mkdtemp(resolve(await workspacePath(process.cwd(),parent),'chat-sheet-'));
    const chat=await InteractiveSession.create(process.cwd(),workspace);
    try{
      await chat.reference(resolve(options.get('--chat-redraw')!));
      const reply=await chat.execute((options.has('--local-only')?'仅本机':'')+'完整重绘这张图',
         {confirm:async text=>text.startsWith('整图矢量重绘')});
      console.log(reply.text);
      process.exitCode=reply.error||!chat.state.vectorRun?1:0;
    }finally{await chat.dispose();}
  } else if(command==='live-smoke'&&process.argv[3]==='--cad-training'){
    const options=flags(['--cad-training'],['--authorize-write']);
    const batch=options.get('--cad-training')!;
    if(!options.has('--authorize-write')||process.platform!=='win32'||!['pilot','a','b','c'].includes(batch))throw Error('USAGE_ERROR');
    const env=Object.fromEntries(Object.entries(process.env).filter(([name])=>!/(KEY|TOKEN|SECRET|PASSWORD)/i.test(name)));
    const child=spawnSync(resolve('cader-mcp/.venv/Scripts/python.exe'),
      ['-I','-u','-m','cader_mcp.cad_training',batch,'--authorize-write'],
      {windowsHide:true,env,stdio:['ignore','inherit','pipe']});
    if(child.status!==0){
      console.error('CAD_TRAINING_UNVERIFIED_CHECK_PRIVATE_RUN');
      process.exitCode=1;
    }
  } else if (command === 'live-smoke' && process.argv[3] === '--sheet-series') {
    const options=flags(['--sheet-series','--inputs'],['--authorize-write','--wait-for-exports']);
    if(!options.has('--authorize-write')||process.platform!=='win32')throw Error('USAGE_ERROR');
    const child=spawnSync(resolve('cader-mcp/.venv/Scripts/python.exe'),
      ['-I','-u','-m','cader_mcp.sheet_series',options.get('--inputs')!,options.get('--sheet-series')!,
        '--authorize-write',...(options.has('--wait-for-exports')?['--wait-for-exports']:[])],
      {windowsHide:true,stdio:['ignore','inherit','pipe']});
    if(child.status!==0)throw Error('SHEET_SERIES_CHECK_PRIVATE_RECEIPTS');
  } else if (command === 'live-smoke' && process.argv[3] === '--verify-agent-save') {
    const session = flags(['--verify-agent-save']).get('--verify-agent-save')!;
    if (process.platform !== 'win32' || !/^quality-[0-9a-f-]{36}$/.test(session)) throw new Error('USAGE_ERROR');
    const child = spawnSync(resolve('cader-mcp/.venv/Scripts/python.exe'),
      ['-I', '-m', 'cader_mcp.sheet_audit', session],
      {windowsHide:true, stdio:['ignore','inherit','pipe']});
    if (child.status !== 0) throw new Error('AGENT_SAVE_COPY_UNVERIFIED');
  } else if (command === 'live-smoke' && process.argv[3] === '--sheet-redraw') {
    const plot = process.argv.includes('--plot-size');
    const options = flags(plot ? ['--sheet-redraw','--plot-size'] : ['--sheet-redraw'], ['--authorize-write']);
    if (plot && !/^\d{2,5}x\d{2,5}$/.test(options.get('--plot-size')!)) throw new Error('USAGE_ERROR');
    if (!options.has('--authorize-write') || process.platform !== 'win32') throw new Error('USAGE_ERROR');
    const child = spawnSync(resolve('cader-mcp/.venv/Scripts/python.exe'),
      ['-I', '-m', 'cader_mcp.sheet_live', '--sheet-redraw', options.get('--sheet-redraw')!, '--authorize-write',
       ...(plot?['--plot-size',options.get('--plot-size')!]:[])],
      {windowsHide:true, stdio:['ignore','inherit','pipe']});
    if (child.status !== 0) throw new Error('SHEET_CAD_RESULT_UNVERIFIED_CHECK_PRIVATE_RUN');
  } else if (!command || command === 'chat') {
    let workspace: string | undefined;
    let stdio = false;
    const args = process.argv.slice(3);
    for (let index = 0; index < args.length; index++) {
      if (args[index] === '--stdio' && !stdio) stdio = true;
      else if (args[index] === '--workspace' && !workspace && args[index + 1]) workspace = args[++index];
      else throw new Error('USAGE_ERROR');
    }
    if (!command && !(process.stdin.isTTY && process.stdout.isTTY)) console.log(usage + '\n\nUse cader in a terminal for interactive mode; chat --stdio accepts scripted slash commands.');
    else await runTerminal({ workspace, stdio });
  } else {
  // Parse before loading credentials or starting any runtime.
  let taskInput: { task: string; mcpPath?: string; skill?: string; image?: string; intent?: 'assess' | 'redraw';
    permissionMode?: 'read-only' | 'ask' | 'workspace-write' | 'full-access';
    imageView?: { rotation?: 0 | 90 | 180 | 270; crop?: { left: number; top: number; width: number; height: number } } } | undefined;
  let smokeInput: { mcpPath: string; image?: string; expectedImage?: string; task?:string;roundCadBudget?:number } | undefined;
  let evidenceSmoke = false;
  let executionSmoke = false;
  let reliabilitySmoke = false;
  let visualSmoke = false;
  let faultSmoke = false;
  let qualitySmoke = false;
  let authorizeRedraw = false;
  if (command === 'live-smoke') {
    const flags = new Map<string, string>();
    const args = process.argv.slice(3);
    for (let index = 0; index < args.length; index += 2) {
      const flag = args[index]!, value = args[index + 1];
      if (flag === '--execution-evidence' && !evidenceSmoke) { evidenceSmoke = true; index--; continue; }
      if (flag === '--execution' && !executionSmoke) { executionSmoke = true; index--; continue; }
      if (flag === '--reliability' && !reliabilitySmoke) { reliabilitySmoke = true; index--; continue; }
      if (flag === '--visual' && !visualSmoke) { visualSmoke = true; index--; continue; }
      if (flag === '--faults' && !faultSmoke) { faultSmoke = true; index--; continue; }
      if (flag === '--authorize-write' && !authorizeRedraw) { authorizeRedraw = true; index--; continue; }
      if (flag === '--quality' && !qualitySmoke) { qualitySmoke = true; index--; continue; }
      if (!['--mcp', '--image', '--expected-image','--task','--round-cad-budget'].includes(flag) || flags.has(flag)
        || !value?.trim() || value.startsWith('--')) throw new Error('USAGE_ERROR');
      flags.set(flag, value);
    }
    if (!flags.has('--mcp') || (flags.has('--expected-image') && !flags.has('--image')) || ((evidenceSmoke || executionSmoke || reliabilitySmoke || visualSmoke || faultSmoke) && flags.has('--image')) || [evidenceSmoke,executionSmoke,reliabilitySmoke,visualSmoke,faultSmoke,qualitySmoke].filter(Boolean).length > 1) throw new Error('USAGE_ERROR');
    const redraw = qualitySmoke && flags.has('--image');
    if (authorizeRedraw !== redraw || (redraw && (flags.has('--expected-image') || flags.has('--task')))) throw new Error('USAGE_ERROR');
    if(flags.has('--task')&&!qualitySmoke)throw new Error('USAGE_ERROR');
    const roundCadBudget=flags.has('--round-cad-budget')?Number(flags.get('--round-cad-budget')):undefined;
    if(roundCadBudget!==undefined&&(!qualitySmoke||!Number.isInteger(roundCadBudget)||roundCadBudget<1||roundCadBudget>64))throw new Error('USAGE_ERROR');
    smokeInput = { mcpPath: flags.get('--mcp')!, image: flags.get('--image'), expectedImage: flags.get('--expected-image'),task:flags.get('--task'),roundCadBudget };
  }
  if (command === 'exec' && !process.argv.slice(3).includes('--help')) {
    const args = process.argv.slice(3);
    let task: string | undefined;
    const flags = new Map<string, string>();
    for (let index = 0; index < args.length; index++) {
      const arg = args[index]!;
      if (['--mcp', '--skill', '--image', '--intent', '--crop', '--rotate', '--permissions'].includes(arg)) {
        if (flags.has(arg) || !args[index + 1]?.trim() || args[index + 1]!.startsWith('--')) throw new Error('USAGE_ERROR');
        flags.set(arg, args[++index]!);
      } else if (arg.startsWith('--') || task !== undefined) throw new Error('USAGE_ERROR');
      else task = arg;
    }
    if (!task?.trim()) throw new Error('USAGE_ERROR');
    const intent = flags.get('--intent') ?? 'assess';
    const permission = flags.get('--permissions') ?? 'ask';
    if (!['read-only', 'ask', 'workspace-write', 'full-access'].includes(permission)) throw new Error('USAGE_ERROR');
    if (!['assess', 'redraw'].includes(intent)) throw new Error('USAGE_ERROR');
    const rotation = Number(flags.get('--rotate') ?? 0);
    if (![0, 90, 180, 270].includes(rotation) || ((flags.has('--crop') || flags.has('--rotate')) && !flags.has('--image'))) throw new Error('USAGE_ERROR');
    let crop;
    if (flags.has('--crop')) {
      const values = flags.get('--crop')!.split(',').map(Number);
      if (values.length !== 4 || values.some(value => !Number.isSafeInteger(value)) || values[0]! < 0 || values[1]! < 0 || values[2]! <= 0 || values[3]! <= 0) throw new Error('USAGE_ERROR');
      crop = { left: values[0]!, top: values[1]!, width: values[2]!, height: values[3]! };
    }
    taskInput = { task, mcpPath: flags.get('--mcp'), skill: flags.get('--skill'), image: flags.get('--image'),
      permissionMode: permission as NonNullable<typeof taskInput>['permissionMode'],
      intent: intent as 'assess' | 'redraw', imageView: { rotation: rotation as 0 | 90 | 180 | 270, crop } };
  }
  if (command === '--version' || command === '-v') {
    console.log('Cader 0.4.0-dev.17');
  } else if (command === '--help' || command === 'help' || (command === 'exec' && process.argv.includes('--help'))) {
    console.log(usage);
    console.log('\nNo command: interactive Cader terminal. chat [--workspace <dir>] [--stdio]\n--version  Show version without configuration or network.');
  } else {
    if (command === 'models' || command === 'live-smoke' || command === 'exec' || command === 'cad-test' || command === 'cad-reconcile') {
      loadEnvironment();
    }
    if (command === 'cad-contract') {
      if (process.argv.length !== 3) throw new Error('USAGE_ERROR');
      console.log(JSON.stringify({ contract_version: 'cader-cad/1', status: 'Cader-side proposal; MCP implementation required',
        draft_revision: CAD_DRAFT_REVISION,
        schemas: { ...contractSchemas(), ...assessmentSchemas() } }, null, 2));
    } else if (command === 'cad-test') {
      const parsed = flags(['--backend', '--mcp', '--plan', '--output'], ['--authorize-write']);
      const result = await runControlledCad(process.cwd(), { backend: parsed.get('--backend')!, mcpPath: parsed.get('--mcp')!,
        planPath: parsed.get('--plan')!, output: parsed.get('--output')!, authorized: parsed.has('--authorize-write') });
      console.log(JSON.stringify(result, null, 2));
      process.exitCode = result.task_status === 'blocked' ? 3 : result.ok ? 0 : 1;
    } else if (command === 'cad-reconcile') {
      const parsed = flags(['--run', '--mcp']);
      console.log(JSON.stringify(await reconcileControlledCad(process.cwd(), parsed.get('--run')!, parsed.get('--mcp')!), null, 2));
      process.exitCode = 3;
    } else if (command === 'assessment-check') {
      const parsed = flags(['--assessment', '--expect']);
      const load = async (key: string) => JSON.parse(await readFile(await workspacePath(process.cwd(), parsed.get(key)!), 'utf8'));
      const result = validateAssessment(await load('--assessment'), await load('--expect'));
      console.log(JSON.stringify({ ...result, assessment: undefined, verification: 'independent-facts-and-graph-only', artifact: null }, null, 2));
      process.exitCode = result.ok ? 0 : 3;
    } else if (command === 'fonts') {
      const args=process.argv.slice(3);
      const allowed=['status','lookup','build','prepare','scan','search'];
      if(!allowed.includes(args[0]??''))throw new Error('USAGE_ERROR');
      const python=resolve('cader-mcp/.venv',process.platform==='win32'?'Scripts/python.exe':'bin/python');
      const result=spawnSync(python,['-I','-m','cader_mcp.font_pack',...args],{
        windowsHide:true,stdio:'inherit',shell:false
      });
      if(result.error)throw new Error('FONT_RUNTIME_UNAVAILABLE');
      process.exitCode=result.status??1;
    } else if (command === 'skills') {
      const args = process.argv.slice(3);
      if (args[0] === 'list' && args.length === 1) {
        console.log(JSON.stringify({ ok: true, skills: (await loadSkills(process.cwd())).list('main') }, null, 2));
      } else if (args[0] === 'show' && args[1] && (args.length === 2
        || (args.length === 4 && args[2] === '--resource' && args[3]?.trim()))) {
        const text = await (await loadSkills(process.cwd())).read(args[1], 'main', args[3]);
        console.log(JSON.stringify({ ok: true, name: args[1], resource: args[3] ?? null, text }, null, 2));
      } else throw new Error('USAGE_ERROR');
    } else if (command === 'exec') {
      const result = await runTask(process.cwd(), taskInput!);
      console.log(JSON.stringify(result, null, 2));
      process.exitCode = result.task_status === 'blocked' ? 3 : result.ok ? 0 : 1;
    } else if (command === 'doctor') {
      const [major, minor] = process.versions.node.split('.').map(Number);
      const ok = (major ?? 0) > 24 || (major === 24 && (minor ?? 0) >= 9);
      console.log(JSON.stringify({ ok, node: process.versions.node, runtime: 'DeepSeek Harness',
        dshVersion: '0.2.2-rc.4', minimumNode: '24.9.0' }, null, 2));
      process.exitCode = ok ? 0 : 1;
    } else if (command === 'harness-smoke') {
      const result = await runHarnessSmoke();
      const runDirectory = await recordSmoke(result);
      console.log(JSON.stringify({ ...result, runDirectory }, null, 2));
      process.exitCode = result.ok ? 0 : 1;
    } else if (command === 'models') {
      const config = await loadConfig(process.cwd());
      console.log(redactSecrets(JSON.stringify({ ok: true, runtime: config.runtime, profiles: config.profiles.map(profile =>
        ({ ...profile, credentialConfigured: Boolean(process.env[profile.api_key_env]?.trim()) })) }, null, 2), config.profiles));
    } else if (command === 'live-smoke') {
      const result = evidenceSmoke ? await runExecutionEvidenceSmoke(process.cwd(), smokeInput!.mcpPath) : qualitySmoke ? await runQualitySmoke(process.cwd(), smokeInput!.mcpPath,smokeInput!.task,smokeInput!.roundCadBudget,smokeInput!.image) : faultSmoke ? await runFaultSmoke(process.cwd(), smokeInput!.mcpPath) : visualSmoke ? await runVisualSmoke(process.cwd(), smokeInput!.mcpPath) : reliabilitySmoke ? await runReliabilitySmoke(process.cwd(), smokeInput!.mcpPath) : executionSmoke ? await runExecutionSmoke(process.cwd(), smokeInput!.mcpPath) : await runLiveSmoke(process.cwd(), smokeInput!);
      console.log(JSON.stringify(result, null, 2));
      process.exitCode = result.ok ? 0 : 1;
    } else {
      console.error(usage);
      process.exitCode = 2;
    }
  }
  }
} catch (error) {
  const failure = failureFromError(error);
  console.error(JSON.stringify({ ok: false, ...failure }));
  process.exitCode = failure.source === 'usage' ? 2 : command === 'cad-reconcile' && failure.source === 'verification' ? 3 : 1;
}
