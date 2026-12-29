import {recordSourceFidelityConfirmation,loadSourceFidelityConfirmations}from'./source-fidelity-confirmation.js';
import {recordSourceGeometryConfirmation,loadSourceGeometryConfirmations,pendingSourceGeometryQuestions} from './source-geometry-confirmation.js';
import {recordSourceLabelConfirmation,loadSourceLabelConfirmations,pendingSourceLabelQuestions} from './source-label-confirmation.js';
import { readFile, stat, realpath, readdir, writeFile } from 'node:fs/promises';
import { resolve, relative, extname, join, basename } from 'node:path';
import { randomUUID, createHash } from 'node:crypto';
import { z } from 'zod';
import { loadConfig, loadMcp, loadSkills, readReferenceImage, workspacePath, parseYaml } from '@cader/config';
import type { PublicEvent } from '@cader/dsh-adapter';
import { runTask } from './task.js';
import { SessionStore, newSession, privateDirectory, environmentRedactor, terminalText } from './session-store.js';
import {readQualityManifest}from'./quality-store.js';
import {qualityContinuationBlock}from'./quality-continuation.js';
import type { ChatSession } from './session-store.js';
import { runUserShell } from './interactive-shell.js';
import { ExecutionSession, PERMISSION_MODES } from './execution.js';
import type { Approval,PermissionMode } from './execution.js';
import type { QualityResume } from './quality.js';
import { qualityTaskContext } from './quality.js';
import { acceptQualityByUser,userReviewStatus,userReviewCandidate } from './quality-acceptance.js';
import { taskIntent } from './task-intent.js';
import { runVectorRedraw } from './vector-redraw.js';
import { runEngineering } from './engineering.js';
import { followupTasks } from './terminal-followup.js';
import { vectorIntent,importReferenceImage, referencedPaths, referenceOutput, wantsRedraw } from './reference-input.js';

export const SLASH_COMMANDS = [
  ['/drawing', '解析本地图纸。--terminal-review [--explain] <DXF|DWG> 本机诊断端子。空名块成员与从属属性分开计数，限只读。符合条件的截断会在独立副本核对无效引用。多引线可列出核查任务和接触点渐宽笔画计数，导出截断时仅报告可核实的中断位置和局部计数。仅成功时 --explain 才将状态和计数送给模型解读（可能计费）。--terminal-plan <DXF|DWG> 规划，--apply-terminal-plan 或 --undo-terminal 分别确认新副本'],
  ['/help', '命令与快捷键'], ['/open', '选择图片或DWG引用；CAD打开需后端能力'], ['/cd', '切换工作目录'],
  ['/status', '工作区与CAD状态'], ['/model', '查看或切换配置模型'], ['/mcp', 'list / use <配置> / tools / doctor / recover / barrier / resolve / off'],
  ['/skills', 'list / use <技能> / off'], ['/domain', '查看或切换专业'], ['/context', '上下文统计'],
  ['/compact', '用模型总结上下文，保留原始对话'], ['/clear', '保存并新建空白会话'], ['/resume', '列出或恢复会话ID'],
  ['/quality','查看质量；resume 安全续验Native/视觉；clarify JSON 记录源事实或kind:fidelity验收口径；accept [说明] 人工复核DWG，不授予写权'],
  ['/undo', '检查受控撤销能力'], ['/checkpoint', '创建会话与工程引用检查点'], ['/permissions', 'read-only | ask | workspace-write | full-access；shell ask|deny'], ['/exit', '保存并退出'],
] as const;
const Domains = z.object({ version: z.literal(1), domains: z.array(z.object({ id: z.string().regex(/^[a-z][a-z0-9-]*$/),
  label: z.string(), instruction: z.string().max(4000) }).strict()).min(1) }).strict();
const hash = (value: Buffer) => createHash('sha256').update(value).digest('hex');
const localReviewNotice = '，仅供本机复核，未写入。';
export interface ChatReply { text: string; afterStream?:string; error?: boolean; exit?: boolean; note?: string }
export interface ChatCallbacks { signal?: AbortSignal; onEvent?: (event: PublicEvent) => void;
  confirm?: (command: string, cwd: string) => Promise<boolean>; review?: Approval }
export type TaskRunner = typeof runTask;

/** Application service shared by the terminal and deterministic command tests. */
export class InteractiveSession {
  state: ChatSession;
  readonly store: SessionStore;
  readonly clean: (text: string) => string;
  readonly secrets: string[];
  lastUsage: unknown = null;
  private active = false;
  private terminalAction?: {
    undo:boolean; workspace:string; input:string; edits:string; count:number;
    approval:{source:string; edits:string; identity:string};
  };
  execution: ExecutionSession;
  startupStatus = 'MCP 未配置；使用 /mcp use <配置>。';
  private constructor(readonly configRoot: string, workspace: string, readonly config: Awaited<ReturnType<typeof loadConfig>>,
    readonly domains: z.infer<typeof Domains>['domains'], private readonly runner: TaskRunner, private readonly vectorRunner:typeof runVectorRedraw,
    private readonly engineeringRunner: typeof runEngineering) {
    const redaction = environmentRedactor(); this.secrets = redaction.secrets;
    this.clean = text => terminalText(redaction.clean(text));
    this.state = newSession(workspace, config.runtime.main_profile);
    this.execution = new ExecutionSession(workspace, join(workspace, '.cader/runs', `execution-${randomUUID()}`), this.clean);
    this.store = new SessionStore(configRoot, this.clean);
  }
  static async create(configRoot: string, workspace = configRoot, runner: TaskRunner = runTask, vectorRunner:typeof runVectorRedraw=runVectorRedraw,
    engineeringRunner: typeof runEngineering = runEngineering) {
    configRoot = await realpath(configRoot); workspace = await realpath(workspace);
    const config = await loadConfig(configRoot);
    const domains = Domains.parse(parseYaml(await readFile(join(configRoot, 'configs/domains/catalog.yaml'), 'utf8'))).domains;
    if (new Set(domains.map(domain => domain.id)).size !== domains.length) throw new Error('DOMAIN_DUPLICATE');
    if (!domains.some(domain => domain.id === 'general')) throw new Error('GENERAL_DOMAIN_REQUIRED');
    const session = new InteractiveSession(configRoot, workspace, config, domains, runner,vectorRunner,engineeringRunner);
    try{await session.execution.loadPersistedBarrier();}catch{session.startupStatus='工作区历史屏障无法读取，写入已阻断；请检查原始审计。';}
    const local = join(configRoot, 'configs/mcp/AutoCAD.local.yaml');
    try {
      await stat(local); session.state.mcp = local;
      const status = await session.execution.connect(local);
      const backend = status.backend as { backend?: string; connection_state?: string };
      session.startupStatus = session.clean(`MCP 已连接 · 发现 ${status.discovered} 工具 · Agent CAD ${status.exposed} 工具 · ${backend.backend ?? 'unknown'} · CAD ${backend.connection_state ?? '未探测'}`);
    }
    catch (error) { if ((error as NodeJS.ErrnoException).code !== 'ENOENT') session.startupStatus = 'MCP 连接失败；检查 /mcp tools、Python路径和依赖。'; }
    if(session.execution.facts().frozen)session.startupStatus+='\n⚠ 工作区写入已冻结，尚不能绘图。\n'+session.execution.diagnosticSummary()+'\n/mcp barrier 查看历史屏障复核资格。';
    await session.store.save(session.state); return session;
  }
  get model() { return this.config.profiles.find(profile => profile.id === this.state.model)!; }
  context() {
    const active = this.state.messages.slice(this.state.contextFrom);
    const chars = this.state.summary.length + active.reduce((sum, message) => sum + message.content.length, 0);
    return { session: this.state.id, turns: this.state.messages.filter(message => message.role === 'user').length,
      activeMessages: active.length, estimatedTextTokens: Math.ceil(chars / 4), estimateOnly: true,
      excludesImageAndToolTokens: true, lastProviderUsage: this.lastUsage, references: this.state.references.length };
  }
  async reference(path: string) {
    const extension = extname(path).toLowerCase();
    if(['.png','.jpg','.jpeg'].includes(extension)){
      const ref=await importReferenceImage(this.state.workspace,path,'sheet');
      if(this.state.vectorRun?.source!==ref.sha256)delete this.state.vectorRun;
      this.state.references=this.state.references.filter(value=>value.kind!=='image');
      this.state.references.push(ref);await this.store.save(this.state);return ref;
    }
    const full = await workspacePath(this.state.workspace, path);
    const info = await stat(full); if (!info.isFile() || info.size > 64 * 1024 * 1024 || info.size === 0) throw new Error('REFERENCE_SIZE_OR_TYPE');
    let ref: ChatSession['references'][number];
    if (extension === '.dwg') {
      const data = await readFile(full); if (!/^AC10\d\d/.test(data.subarray(0, 6).toString('ascii'))) throw new Error('DWG_HEADER_INVALID');
      ref = { path: full, kind: 'drawing', sha256: hash(data), bytes: data.length };
    } else throw new Error('REFERENCE_FORMAT_UNSUPPORTED');
    this.state.references = this.state.references.filter(value => value.path !== full);
    if (this.state.references.length >= 20) throw new Error('REFERENCE_LIMIT');
    this.state.references.push(ref); await this.store.save(this.state); return ref;
  }
  async mcpProbe(tools = false) {
    if (!this.state.mcp) return 'MCP 未选择。使用 /mcp list 或 /mcp use <配置路径>。';
    const status = await this.execution.status();
    if (!status.connected) await this.execution.connect(this.state.mcp);
    return this.clean(JSON.stringify(tools ? { tools: this.execution.definitions().map(tool => tool.name) } : await this.execution.status(), null, 2));
  }
  async complete(line: string): Promise<string[]> {
    if (line.startsWith('/') && !line.includes(' ')) return SLASH_COMMANDS.map(([name]) => name).filter(name => name.startsWith(line));
    const match = line.match(/(?:^|\s)@(?:"([^"]*)|([^\s"]*))$/) ?? line.match(/^\/(?:open|cd|drawing(?:\s+--terminal-(?:review(?:\s+--explain)?|plan))?)\s+(?:"([^"]*)|([^\s"]*))$/);
    if (!match) return [];
    const prefix = match[1] ?? match[2]!, quoted = match[1] !== undefined;
    const index = Math.max(prefix.lastIndexOf('/'), prefix.lastIndexOf('\\'));
    const parent = prefix.slice(0, index + 1), leaf = prefix.slice(index + 1);
    try {
      const directory = await workspacePath(this.state.workspace, parent || '.');
      return (await readdir(directory, { withFileTypes: true })).filter(entry => entry.name.startsWith(leaf) && terminalText(entry.name) === entry.name).slice(0, 30)
        .map(entry => {
          let base = line.slice(0, line.length - prefix.length); if (quoted) base = base.slice(0, -1);
          const path = parent + entry.name + (entry.isDirectory() ? '/' : '');
          return base + (quoted || /\s/.test(path) ? '"' + path + (entry.isDirectory() ? '' : '"') : path);
        });
    } catch { return []; }
  }
  async execute(line: string, callbacks: ChatCallbacks = {}): Promise<ChatReply> {
    if (this.active) return { text: '当前任务运行中，按 Esc 中断。', error: true };
    this.active = true;
    try { return await this.dispatch(line.trim(), callbacks); }
    catch(error){if(['QUALITY_MANIFEST_TOO_LARGE','QUALITY_MANIFEST_INVALID'].includes((error as Error).message))return {text:(error as Error).message+'：质量记录已保留，未派发CAD操作。当前会话和连接保持；请检查记录大小或格式后重试。',error:true};throw error;}
    finally { this.active = false; }
  }
  private async dispatch(line: string, callbacks: ChatCallbacks): Promise<ChatReply> {
    if (!line) return { text: '' };
    if(/^(?:为什么(?:会)?(?:阻塞|冻结)(?:了)?|为何(?:阻塞|冻结)|查看冻结原因)[？?。！!]*$/.test(line)){
      await this.store.event(this.state,{kind:'cad-diagnostic',frozen:this.execution.facts().frozen});
      return {text:this.execution.diagnosticSummary()};
    }
    if(/^(?:恢复|恢复核对)[？?。！!]*$/.test(line)){
      const result=await this.execution.recover();
      return {text:`${result.recovered?'已完成原连接只读对账，未重放。':'未恢复：'+('reason' in result?result.reason:result.recovery.reason)+'。'}\n${this.execution.diagnosticSummary()}`,error:!result.recovered};
    }
    if (line.startsWith('!')) {
      const command = line.slice(1).trim();
      const command_sha256 = hash(Buffer.from(command, 'utf8'));
      if (this.state.shell === 'deny' || !await callbacks.confirm?.(this.clean(command), this.state.workspace)) {
        await this.store.event(this.state, { kind: 'user-shell', command_sha256, status: 'denied' });
        return { text: 'Shell 未获批准，未执行。', error: true };
      }
      await this.store.event(this.state, { kind: 'user-shell', command_sha256, cwd: this.state.workspace, status: 'prepared' });
      const result = await runUserShell(command, this.state.workspace, callbacks.signal);
      await this.store.event(this.state, { kind: 'user-shell', command_sha256, status: 'completed', code: result.code,
        cancelled: result.cancelled, timedOut: result.timedOut, capped: result.capped });
      // Shell output is deliberately absent from the conversation and session context.
      return { text: this.clean(`${result.output}\nShell exit=${result.code}${result.cancelled ? ' · 已取消，可能存在已发生的副作用，不自动重跑' : ''}${result.timedOut ? ' · 超时' : ''}${result.capped ? ' · 输出达到64KiB上限' : ''}`),
        error: result.code !== 0 || result.cancelled || result.timedOut || result.capped };
    }
    if(this.state.qualityRun&&/^(?:我)?(?:已|已经).*(?:人工|检查|查看|复核).*(?:没有问题|没问题|验收通过|确认符合)/.test(line))return this.dispatch('/quality accept '+line,callbacks);
    if (line.startsWith('/')) {
      const match = line.match(/^(\S+)(?:\s+([\s\S]*))?$/)!;
      const name = match[1]!, arg = (match[2] ?? '').trim().replace(/^"(.*)"$/, '$1');
      if (!SLASH_COMMANDS.some(([known]) => known === name)) return { text: `未知命令 ${this.clean(name)}。使用 /help。`, error: true };
      switch (name) {
        case '/quality':{
          if(!this.state.qualityRun)return {text:'当前没有质量任务。复杂绘图会自动建立质量清单。'};
          const path=await workspacePath(this.state.workspace,this.state.qualityRun);
          const {saved}=await readQualityManifest(path);
          const userReview=await userReviewStatus(this.state.workspace,path,this.state.qualityReview);
          if(!arg)return {text:this.clean(JSON.stringify({...qualityTaskContext(saved),acceptance:userReview.accepted?'accepted_by_user':qualityTaskContext(saved).acceptance,user_review:userReview,path},null,2))};
          if(arg==='clarify'){const confirmed=await loadSourceFidelityConfirmations(path,await loadSourceGeometryConfirmations(path,await loadSourceLabelConfirmations(path,saved)));return {text:this.clean(JSON.stringify({source_fidelity_confirmations:confirmed.progressive?.source_worklist?.source_fidelity_confirmations??[],fidelity_usage:'/quality clarify {"kind":"fidelity","mode":"engineering"}',source_label_confirmations:confirmed.progressive?.source_worklist?.source_label_confirmations??[],source_geometry_confirmations:confirmed.progressive?.source_worklist?.source_geometry_confirmations??[],pending_source_clarifications:[...pendingSourceLabelQuestions(confirmed.progressive?.source_worklist),...pendingSourceGeometryQuestions(confirmed.progressive?.source_worklist)],usage:'/quality clarify {"bounds":[left,top,right,bottom],"text":"literal","rotation":0}',geometry_usage:'/quality clarify {"kind":"geometry","bounds":[left,top,right,bottom],"classification":"nonliteral-graphic"}',frame_usage:'/quality clarify {"kind":"geometry","bounds":[left,top,right,bottom],"classification":"frame-outline-intent","restoration":{"kind":"complete-frames","expected_count":2,"description":"只补指定框线的扫描断缝，不连接其它导线"}}',note:'仅用户源图事实或验收口径，不是OCR、写权限或验收通过'},null,2))};}
          if(arg.startsWith('clarify ')){const input=JSON.parse(arg.slice(8));if(input.kind==='fidelity'){const receipt=await recordSourceFidelityConfirmation(this.state.workspace,path,input);await this.store.event(this.state,{kind:'source-fidelity-user-confirmation',receipt_id:receipt.receipt_id,source_sha256:receipt.source_sha256});return{text:this.clean(JSON.stringify({recorded:true,receipt_id:receipt.receipt_id,mode:receipt.mode,criteria_only:true,quality_accepted:false,next:'本任务验收要求已单独记录；原证据及全部用量保留，不是源图读数、写权限或验收通过。使用 /quality resume 按新要求重新验证。'},null,2))};}if(input.kind==='geometry'){const receipt=await recordSourceGeometryConfirmation(this.state.workspace,path,input);await this.store.event(this.state,{kind:'source-geometry-user-confirmation',receipt_id:receipt.receipt_id,source_sha256:receipt.source_sha256});return {text:this.clean(JSON.stringify({recorded:true,receipt_id:receipt.receipt_id,bounds:receipt.bounds,classification:receipt.classification,...receipt.restoration?{restoration:receipt.restoration}:{},not_source_observation:true,quality_accepted:false,next:'源图事实/目标意图已单独记录；范围、两次独立读取、目标支持、Native、权限、视觉门仍须通过。使用 /quality resume 继续。'},null,2))};}const receipt=await recordSourceLabelConfirmation(this.state.workspace,path,input);await this.store.event(this.state,{kind:'source-label-user-confirmation',receipt_id:receipt.receipt_id,source_sha256:receipt.source_sha256});return {text:this.clean(JSON.stringify({recorded:true,receipt_id:receipt.receipt_id,bounds:receipt.bounds,text:receipt.text,rotation:receipt.rotation,not_ocr_success:true,quality_accepted:false,next:'源图事实已单独记录，原始OCR/视觉结果保留；使用 /quality resume 继续原任务，所有Native/权限/视觉门仍须通过。'},null,2))};}
          if(arg==='accept'||arg.startsWith('accept ')){
            if(userReview.accepted)return {text:'该DWG已由用户人工验收，文件与证据摘要仍匹配。'};
            this.state.qualityReview=await acceptQualityByUser(this.state.workspace,path,this.execution,callbacks.review??callbacks.confirm,arg.slice(6).trim()||undefined);
            await this.store.event(this.state,{kind:'quality-user-acceptance',review:this.state.qualityReview});await this.store.save(this.state);callbacks.onEvent?.({type:'task.user_review_completed',acceptance:'accepted_by_user',review:this.state.qualityReview});
            return {text:'本任务DWG已记录为用户人工验收通过；原自动视觉结果保留。此确认仅绑定该文件，不解除屏障、不授予继续写入权限。'};
          }
          if(userReview.accepted)return {text:'该文件已人工验收；若需要修改请明确提出新需求，原确认不授予续写权限。'};
          if(arg!=='resume')return {text:'/quality /quality resume /quality clarify [JSON] /quality accept [复核说明]',error:true};
          if(saved.phase==='complete')return {text:'该任务已验收，无需重放。'};
          return this.converse(saved.original_request,callbacks,saved as QualityResume);
        }
        case '/help': return { text: SLASH_COMMANDS.map(([key, description]) => `${key.padEnd(15)} ${description}`).join('\n')
          + '\n\nWindows PNG 参考图：输入“完整重绘这张图”自动新建 DWG 并请求模型验收；“仅本机重绘这张图”不请求模型。\n自然语言持续对话 · @"路径含空格.png" 引用 · !dir 用户Shell\n“每次绘图都做视觉检查”保存会话偏好；“是否使用了视觉验证？”读取历史证据；“继续”安全重验当前质量任务。\nEsc/Ctrl+C 中断当前任务 · Tab 补全 · 上下键历史 · Ctrl+D 或 /exit 退出\n/quality显示实际DWG路径与文件交付状态；新COM交付在artifact-*目录，验收只读图不授予写权。\n/open DWG仅引用元数据，后端尚无任意DWG受控打开接口；/undo同样按能力拒绝。' };
        case '/exit': await this.store.save(this.state); await this.dispose(); return { text: `会话已保存：${this.state.id}`, exit: true };
        case '/context': return { text: JSON.stringify(this.context(), null, 2) };
        case '/status': return { text: `工作目录 ${this.state.workspace}\n模型 ${this.model.model} (${this.state.model})\nCAD 权限 ${this.state.permission}\n${await this.mcpProbe()}` };
        case '/cd': {
          if (!arg) return { text: this.state.workspace };
          const next = await realpath(resolve(this.state.workspace, arg)); if (!(await stat(next)).isDirectory()) throw new Error('NOT_A_DIRECTORY');
          await this.dispose(); this.execution = new ExecutionSession(next, join(next, '.cader/runs', `execution-${randomUUID()}`), this.clean);
          this.state.workspace = next; this.state.references = [];delete this.state.vectorRun; this.state.redrawTask=null; this.state.pendingRedrawRequest=null; await this.store.save(this.state);
          return { text: `工作目录 ${next}\n附件授权已清空；父Shell目录不变。` };
        }
        case '/model': {
          if (!arg) return { text: this.config.profiles.map(profile => `${profile.id === this.state.model ? '●' : '○'} ${profile.id}  ${profile.model}  ${profile.input.join('/')}`).join('\n') + '\n/model <配置ID> 切换主会话使用的模型，不改变子Agent权限。' };
          const profile = this.config.profiles.find(value => value.id === arg || value.model === arg);
          if (!profile) throw new Error('MODEL_NOT_CONFIGURED');
          this.state.model = profile.id; await this.store.save(this.state); return { text: `当前模型 ${profile.model} (${profile.id})` };
        }
        case '/domain': {
          if (!arg) return { text: this.domains.map(domain => `${domain.id === this.state.domain ? '●' : '○'} ${domain.id}  ${domain.label}`).join('\n') };
          if (!this.domains.some(domain => domain.id === arg)) throw new Error('DOMAIN_NOT_CONFIGURED');
          this.state.domain = arg; await this.store.save(this.state); return { text: `专业 ${arg}；工具与写权限未扩大。` };
        }
        case '/skills': {
          const registry = await loadSkills(this.configRoot);
          if (!arg || arg === 'list') return { text: registry.list('main').map(skill => `${skill.name === this.state.skill ? '●' : '○'} ${skill.name}  ${skill.description}`).join('\n') + '\n/skills use <名称> 选择预加载；/skills off 取消预加载。' };
          if (arg === 'off') this.state.skill = null;
          else { const chosen = arg.replace(/^use\s+/, ''); await registry.read(chosen, 'main'); this.state.skill = chosen; }
          await this.store.save(this.state); return { text: `预加载Skill ${this.state.skill ?? '无'}（角色可见目录仍可按需加载）` };
        }
        case '/mcp': {
          if (!arg || arg === 'list') return { text: (await readdir(join(this.configRoot, 'configs/mcp'))).filter(file => /\.(yaml|json)$/.test(file)).join('\n') + `\n当前 ${this.state.mcp ?? '未选择'}\n/mcp use <配置路径> 选择；/mcp tools 发现；/mcp off 禁用连接。` };
          if (arg === 'tools') return { text: await this.mcpProbe(true) };
          if (arg === 'doctor') return { text: this.clean(JSON.stringify(await this.execution.probe(), null, 2)) };
          if (arg === 'recover') {const result=await this.execution.recover();return {text:this.clean(JSON.stringify(result,null,2)),error:!result.recovered};}
          if(arg==='barrier'||arg==='resolve'){
            if(!this.state.mcp)return {text:'先用 /mcp use <配置> 选择原服务，以便核对当前工具schema。',error:true};
            if(!(await this.execution.status()).connected)await this.execution.connect(this.state.mcp);
            if(arg==='barrier')return {text:this.clean(JSON.stringify(await this.execution.reviewLegacyBarrier(),null,2))};
            const result=await this.execution.resolveLegacyBarrier(callbacks.confirm);
            if(result.resolved){this.state.qualityRun=null;await this.store.save(this.state);}
            return {text:this.clean(JSON.stringify(result,null,2))+'\n'+(result.resolved?'历史屏障经用户审定已归档；旧图未接管，请重新发送新绘图任务，新任务必须新建工作图。':'屏障保留。需要证据一致且用户明确确认；真正未知结果不能通过此入口解除。'),error:!result.resolved};
          }
          await this.dispose();
          if (arg === 'off') this.state.mcp = null;
          else { const selected = arg.replace(/^use\s+/, ''); const path = await workspacePath(this.configRoot, /[\\/]/.test(selected) ? selected : join('configs/mcp', selected)); await loadMcp(path); this.state.mcp = path; }
          await this.store.save(this.state); return { text: `MCP ${this.state.mcp ?? '已禁用'}；连接在任务/状态探测时建立。` };
        }
        case '/permissions': {
          if (arg === 'shell ask' || arg === 'shell deny') { this.state.shell = arg.endsWith('ask') ? 'ask' : 'deny'; await this.store.save(this.state); }
          else if (PERMISSION_MODES.includes(arg as PermissionMode)) { this.state.permission = arg as PermissionMode; await this.store.save(this.state); }
          else if (arg) return { text: '支持 /permissions read-only|ask|workspace-write|full-access 或 shell ask|deny。', error: true };
          return { text: `执行权限 ${this.state.permission} · Shell ${this.state.shell}\nCAD写入仅绑定本连接新建的工作图。Agent Shell有效策略：${this.state.shell === 'deny' ? 'deny（优先于full-access）' : this.state.permission === 'read-only' ? 'deny' : this.state.permission === 'full-access' ? 'automatic' : 'ask'}。` };
        }
        case '/drawing': {
          if (arg==='--apply-terminal-plan' || arg==='--undo-terminal')
            return this.applyTerminal(arg==='--undo-terminal',callbacks);
          const terminalPlan = /^--terminal-plan(?:\s|$)/.test(arg);
          const terminalReview = /^--terminal-review(?:\s|$)/.test(arg);
          const path = arg.match(/^--terminal-(?:review|plan)\s+(?:(--explain)\s+)?(?:"([^"\r\n]+)"|([^"\s]+))$/);
          const explain = Boolean(path?.[1]);
          const input = terminalReview || terminalPlan ? path?.[2] ?? path?.[3] : arg;
          if (!input || (terminalPlan && explain) || (!terminalPlan && !terminalReview && arg.startsWith('--')) || ((terminalReview || terminalPlan) && (!/\.(?:dxf|dwg)$/i.test(input) || input.startsWith('--'))))
            return {text:'/drawing <本地 DXF、DWG、PDF、JPG 或 PNG 路径>\n/drawing --terminal-review [--explain] "图纸.dwg" · 仅限一个 DXF 或 DWG\n/drawing --terminal-plan "图纸.dwg"',error:true};
          const {permission,workspace}=this.state;
          const canWrite=()=>permission!=='read-only' && this.state.permission===permission &&
            this.state.workspace===workspace && !this.execution.facts().frozen && !callbacks.signal?.aborted;
          if (!canWrite())
            return {text:'WRITE_DENIED · 工作区当前禁止创建绘图副本。',error:true};
          const action=terminalPlan?'在本机新建诊断副本并模拟端子修复，只生成待核任务和候选文件':terminalReview?'在本机新建副本和只读端子诊断报告，不执行修复'+
            (explain?'，并将诊断状态和计数发送给当前模型解读，可能计费':''):'解析本地文件并新建绘图副本';
          const allowed=['workspace-write','full-access'].includes(permission) ||
            (permission==='ask' && await callbacks.confirm?.(this.clean(action+'（DWG 使用 AutoCAD） '+input),workspace));
          if (!allowed || !canWrite()) return {text:'WRITE_DENIED · 尚未授权新建绘图副本。',error:true};
          this.terminalAction=undefined;
          const result=await this.engineeringRunner(this.configRoot,{input,workspace,authorizeWrite:true,terminalReview,terminalPlan,signal:callbacks.signal});
          await this.store.event(this.state,{kind:terminalPlan?'terminal-plan':terminalReview?'terminal-review':'engineering-import',ok:result.ok,run:basename(result.runDirectory)});
          if(!result.ok) {
            const partial=terminalReview && canWrite() ? result.native_failure : undefined;
            const cut=terminalReview && canWrite() ? result.native_truncation : undefined;
            const lines=['解析或复核未通过，未自动重试。'];
            if (cut) {
              const section=cut.section==='ENTITIES'?'实体段':'块定义段';
              lines.push('导出在'+section+'的块引用处截断，未导出块名和插入点。无法据此判断原图是否丢失这些字段。');
              if (cut.audited_references) lines.push('独立副本中有 '+cut.audited_references+
                ' 个无效块引用与两路未读位置逐一对应。请核对同版完好源图，不能据此修复或签认。');
              else if (!partial) lines.push('全图抽查 '+cut.survey_core+' 个核心对象。模型空间枚举未通过核对，请核对同版完好源图。');
            }
            if (partial) {
              lines.push('DWG 整库导出不完整。只读核对了 '+partial.model.main_entities+' 个模型对象，不能据此修复或签认。');
              const b=partial.blocks;
              if (b) lines.push('审计发现 '+b.invalid_reference_ids+' 个无效块引用。按可读关系追踪到 '+
                b.reachable_model_roots+' 个模型实例和 '+b.reachable_paper_roots+' 个图纸空间实例。请核对同版完好源图。');
              else lines.push('块引用尚未核实，请核对同版完好源图。');
            }
            lines.push('记录位于 '+result.runDirectory);
            return {text:this.clean(lines.join('\n')),error:true};
          }
          const lines=result.sheets.map(s=>s.directory+' · '+s.route.strategy+' · '+s.entities+
            ' 条实体记录，含 '+s.text_entities+' 条文字或属性'+(s.route.review?'，需人工复核':''));
          const recovered=result.sheets[0]?.route.block_index;
          if (recovered) {
            const linked=recovered.linked;
            const extra=linked?'另核对了 '+linked.attributes+' 条从属属性和 '+linked.seqends+' 个序列结束标记。':'';
            lines.push('空名块的 '+recovered.members+' 条记录已纳入只读索引。'+extra+'请核对同版原图，不能据此编辑、另存或验收。');
          }
          const review=result.sheets[0]?.route.terminal_review;
          let explanationFailed=false;
          if (review) {
            const message={
              no_proposal:'未提出修复候选，仍不能排除故障。', ambiguous:'存在多解，需核对接点和端子。',
              blocked:'候选未通过检查。', review:'候选待人工核对。', unavailable:'未能完成诊断，请检查报告中的原因。',
            }[review.status];
            lines.push('端子只读诊断 · '+message+' 诊断不授权改图。',
              review.rows+' 组端子排，'+review.contacts+' 个接点，'+review.schedule_entries+' 条表内记录，'+
              review.ground_bars+' 个接地排，'+review.annotation_paths+' 条标注路径，'+review.candidates+' 项候选，'+review.unresolved+' 项待核。',
              '本机报告 '+join(result.runDirectory,'sheet-1',review.file));
            const next=result.sheets[0]?.route.terminal_followup;
            if (next) {
              if (next.device_evidence_unverified)
                lines.push('设备线索未通过原始 DXF 核验，已从本次诊断中排除。');
              if (next.group_terminal_unverified)
                lines.push('图组端子证据未通过核验，请检查原始 DXF 的图组成员和扩展数据。');
              if (next.grouped_terminal_ends)
                lines.push(next.terminal_device_groups+' 个图组中有 '+next.grouped_terminal_ends+
                  ' 处设备编号、端号与线段端点可相互核对。图组不能证明线号、导通或线芯归属。');
              if (next.adjacent_group_ends)
                lines.push('其中 '+next.adjacent_group_ends+' 处端点与端子点的一个坐标相差一个浮点数间隔，请对照原图复核。');
              if (next.group_line_steps)
                lines.push('其中 '+next.group_line_steps+' 条引线可追到下一段，'+next.group_line_elbows+
                  ' 处为直角转弯。仅核对这一段，后续分支和接线待查。');
              if (next.adjacent_group_steps)
                lines.push('在两线段的衔接处，有 '+next.adjacent_group_steps+' 处相差一个浮点数间隔。请复核原始端点。');
              if (next.group_far_ends) {
                const far=next.group_far_ends;
                lines.push('第二段远端仅检查模型空间的 LINE。未见其他线段 '+far.no_line+' 处，多线候选 '+far.multiple+
                  ' 处，仅近邻 '+far.near+' 处，图组端点 '+far.group+' 处，扩展数据变化 '+far.profile_change+
                  ' 处，其他情况 '+far.other+' 处。请对照原图核实，不能据此判定通断。');
              }
              if (next.group_round_fills)
                lines.push('有 '+next.group_round_fills+' 处多线交会与异层实心圆填充同心。请查同版图例，不能由圆形标记推断导通。');
              if (next.group_profile_spans)
                lines.push('有 '+next.group_profile_spans+' 处中段两侧的样式和扩展数据相同，其中 '+next.group_transverse_spans+
                  ' 处有一对横向线臂。请核对接点标记及线号表，不能据此认定导通。');
              if (next.group_text_ends)
                lines.push(next.group_text_ends+' 处引线末端附近有 '+next.group_text_anchors+' 个文字锚点，其中 '+
                  next.group_repeated_text_ends+' 处的文字在图中重复，'+next.group_shared_text_ends+
                  ' 处与其他末端共用锚点。两类可重叠。请核对同版线号表，不能据此认定线号或导通。');
              if (next.group_text_interiors)
                lines.push('另有 '+next.group_text_interiors+' 个文字锚点附近经过其他线段，请检查标注是否有歧义。');
              if (next.group_lead_text_ends)
                lines.push(next.group_lead_text_ends+' 处引线首段旁有文字，其中 '+next.group_repeated_lead_text_ends+
                  ' 处的内容重复。请查证标注归属，不能根据距离分配线号。');
              if (next.group_text_repeats)
                lines.push('有 '+next.group_text_repeats+' 种标注在不同图组中重复，另有 '+next.group_additional_lead_texts+
                  ' 处靠近引线首段，'+next.group_unmatched_texts+' 处未匹配。请分别核查，同文不能证明同线。');
              if (next.group_point_conflicts)
                lines.push('其中 '+next.group_point_conflicts+' 处涉及同设备同端号的两个点位。请查验位置字段，暂不指定线芯。');
              if (next.group_conflict_traces)
                lines.push('另一侧有 '+next.group_conflict_traces+' 条引线经过 '+next.group_conflict_spans+' 处属性变化，追踪止于垂线前的间隙。请核对原图和两端线号。');
              if (next.group_separate_branches)
                lines.push('间隙对侧独立追踪 '+next.group_separate_lines+' 条线段，发现 '+next.group_separate_branches+' 处四臂与圆形填充同心。请核对图例，暂不认定导通。');
              if (next.group_secondary_crossings)
                lines.push('沿其余三臂再核对 '+next.group_secondary_lines+' 条线段，发现 '+next.group_secondary_crossings+' 处次级四向交汇，未见同类圆形填充。请核对接点符号，暂不判定通断。');
              if (next.group_forward_stops)
                lines.push('沿同轴方向续查 '+next.group_forward_stops+' 处交汇，其中 '+next.group_forward_three_arms+
                  ' 处为三臂，其余为四臂。共 '+next.group_forward_fills+' 处见同类圆形填充。请对照图例和端子记录，暂不判定通断。');
              if (next.group_symbol_unverified)
                lines.push('未能核实块两侧的点位与线段，请核对源图和图组记录。');
              if (next.group_symbol_pairs)
                lines.push('有 '+next.group_symbol_pairs+' 个块实例的两侧点位分别与块内线端和外部引线重合。请核对图例和设备记录，暂不判定导通。');
              if (next.group_frame_contacts)
                lines.push(next.group_frame_contacts+' 个空白标题框的上边与 '+next.group_frame_symbols+
                  ' 个块实例的标记点重合。请区分框边和引线，另查设备编号。空白标题不能证明设备归属或导通。');
              if (next.group_frame_outer_junctions)
                lines.push('沿框外引线续查 '+next.group_frame_outer_steps+' 条线段，遇到 '+
                  next.group_frame_outer_junctions+' 处四臂交汇。其中 '+next.group_frame_outer_reused+
                  ' 条北向线臂已在独立块实例的端线中计过。请核对接点图例，线端重合不能证明导通。');
              if (next.group_frame_north_labels)
                lines.push('其中 '+next.group_frame_north_labels+
                  ' 处北臂的远端可核对两侧标记和同文设备标注。请对照设备台账，文字相同不能证明设备归属。');
              if (next.group_frame_side_paths)
                lines.push('从上引线沿东、南、西三边返回原东臂的路径有 '+next.group_frame_side_paths+
                  ' 处，共 '+next.group_frame_side_steps+' 段，另有 '+next.group_frame_side_arms+
                  ' 条附属臂。每条路径末段已计入原东臂。仅核对角点，不据此判定短接或导通。');
              if (next.device_wire_links) {
                lines.push('图内有 '+next.device_wire_links+' 条设备端子记录经线段指向线号标注。');
                if (next.device_wire_contacts) lines.push('其中 '+next.device_wire_contacts+
                  ' 条线段的远端与指向同一标注的另一条线段接触，'+next.wire_interior_contacts+
                  ' 处在对方线段内部，'+next.wire_endpoint_contacts+' 处在端点。请核对接点符号，几何接触不能证明导通。');
                if (next.shared_wire_targets) lines.push(next.shared_wire_targets+' 个线号标注各被多条记录引用，共涉及 '+
                  next.shared_wire_links+' 条记录。');
                if (next.repeated_wire_labels) lines.push(next.repeated_wire_labels+
                  ' 条记录对应的线号有重名。'+(next.shared_wire_targets?'两项统计可能覆盖相同记录。':''));
                lines.push('请按端子逐一核对，不能据此认定线芯归属。');
              }
              if (next.markers) lines.push('发现 '+next.markers+' 个多引线标记，共 '+next.paths+' 条路径，其中 '+next.stopped_paths+
                ' 条在分支、接触或其他限制处停止。');
              if (next.lateral_pairs) lines.push('重复侧线 '+next.lateral_pairs+' 对，共 '+next.lateral_lines+
                ' 段，其中 '+next.pairs_for_review+' 对的周边线段需复核。');
              if (next.tapered_overlays) lines.push(next.tapered_overlays+
                ' 处接触点有同层渐宽笔画重合。请对照符号图例，设备身份和电气连接仍待核。');
              if (next.paths_with_device_clues || next.incomplete_device_scans)
                lines.push(next.paths_with_device_clues+' 条路径有设备线索，'+next.incomplete_device_scans+' 条未完成设备扫描。');
              lines.push('图内线索不能确认设备或真实接线。请依次核对以下事项。');
              for (const [i,key] of next.tasks.entries()) lines.push((i+1)+'. '+followupTasks[key]);
            }
            const plan=result.sheets[0]?.route.terminal_plan;
            if (terminalPlan && plan) {
              const folder=join(result.runDirectory,'sheet-1');
              lines.push('本机任务 '+join(folder,plan.file));
              if (!next && plan.status==='ready_for_review' && plan.edits_file && plan.edits_sha256 && plan.identity_sha256 && canWrite()) {
                const edits=join(folder,plan.edits_file);
                this.terminalAction={undo:false,workspace,input,edits,count:review.candidates,
                  approval:{source:plan.source_sha256,edits:plan.edits_sha256,identity:plan.identity_sha256}};
                lines.push('模拟和逆操作已通过。请对照独立资料核实接点、线芯和候选文件 '+edits,
                  '核实后可用 /drawing --apply-terminal-plan 单独确认，在新副本上执行。');
              } else {
                lines.push('未开放修复。请按任务清单核对缺失依据，再重新诊断。');
              }
            }
            if (explain && review.status!=='unavailable') {
              // Only this call's validated scalar fields. Never forward paths, CAD text, IDs or previous turns.
              const {status,rows,contacts,schedule_entries,ground_bars,annotation_paths,candidates,unresolved}=review;
              const summary={status,rows,contacts,schedule_entries,ground_bars,annotation_paths,candidates,unresolved};
              explanationFailed=true;
              if (canWrite()) {
                try {
                  const answer=await this.runner(this.configRoot,{
                    task:'请用中文简短解释本次端子诊断计数并给出下一项人工核对建议。status 仅指引线候选，空结果无法排除故障。标注和孔位无法证明实接芯号。禁止推断图纸内容、签认、写入或验收结果。\n'+JSON.stringify(summary),
                    workspaceRoot:workspace,modelProfile:this.state.model,disableTools:true,signal:callbacks.signal,
                  });
                  if (answer.ok && answer.text.trim()) {
                    lines.push('模型解读（仅供复核）',answer.text);
                    explanationFailed=false;
                  }
                } catch { /* Preserve the local report even if model configuration or transport fails. */ }
              }
              if (explanationFailed) lines.push('模型解读未完成，已保留本机诊断。');
            }
          }
          return {text:this.clean([...lines,'已生成 model.json 和 drawing.dxf，尚未验收电气逻辑。',result.runDirectory].join('\n')),error:explanationFailed || review?.status==='unavailable'};
        }
        case '/open': {
          if (!arg) return { text: '/open <本地JPG/PNG或工作区DWG路径>', error: true };
          const ref = await this.reference(arg);
          return { text: `已选择 ${basename(arg)} · ${ref.bytes} bytes · SHA256 ${ref.sha256}\n`
            + (ref.kind === 'image' ? '下轮作为授权原图发送给视觉模型。' : 'CAD_OPEN_UNAVAILABLE：已登记DWG元数据引用，尚未在AutoCAD中打开；当前MCP无任意DWG受控打开接口。'), error: ref.kind === 'drawing' };
        }
        case '/undo': return { text: 'CAD_UNDO_UNAVAILABLE · 通用 CAD 撤销不可用。若刚生成端子修复副本，请用 /drawing --undo-terminal。', error: true };
        case '/checkpoint': {
          const id = `checkpoint-${randomUUID()}`;
          await writeFile(join(await privateDirectory(this.configRoot, 'checkpoints'), id + '.json'), this.clean(JSON.stringify({
            version: 1, id, kind: 'conversation-and-reference-manifest', cadSnapshot: false, session: this.state }, null, 2)), { flag: 'wx', mode: 0o600 });
          return { text: `${id}\n已保存会话、工作目录和引用哈希；不含DWG数据库快照或工程文件恢复。` };
        }
        case '/clear': {
          await this.store.save(this.state); const prior = this.state;
          await this.dispose();
          this.state = { ...newSession(prior.workspace, prior.model), domain: prior.domain, mcp: prior.mcp, skill: prior.skill, shell: prior.shell, permission: prior.permission };
          this.lastUsage = null; await this.store.save(this.state); return { text: `已开始新会话 ${this.state.id}；旧会话可 /resume。` };
        }
        case '/resume': {
          if (!arg) return { text: (await this.store.list()).map(session => `${session.id}  ${session.turns}轮  ${session.updated}`).join('\n') };
          const next = await this.store.load(arg);
          if (!(await stat(await realpath(next.workspace))).isDirectory()) throw new Error('NOT_A_DIRECTORY');
          if (!this.config.profiles.some(profile => profile.id === next.model) || !this.domains.some(domain => domain.id === next.domain)) throw new Error('SESSION_CONFIG_UNAVAILABLE');
          if (next.skill) await (await loadSkills(this.configRoot)).read(next.skill, 'main');
          if (next.mcp) await loadMcp(await workspacePath(this.configRoot, next.mcp));
          await this.store.save(this.state); await this.dispose(); this.state = { ...next, permission: 'ask' }; this.lastUsage = null;
          this.execution = new ExecutionSession(next.workspace, join(next.workspace, '.cader/runs', `execution-${randomUUID()}`), this.clean);
          return { text: `已恢复 ${next.id} · ${next.messages.length}条可见消息\n恢复对话与选择，不重放工具、Shell或CAD请求。` };
        }
        case '/compact': return this.compact(callbacks);
      }
    }
    // Only a complete import request can take this local route. Never extract paths
    // from quoted conversations, questions or requests for in-place changes.
    const planning=line.match(/^(?:请)?(?:规划端子修复|plan terminal repair)(?:\s+|[:：]\s*)(.+)$/i);
    if (planning) return this.dispatch('/drawing --terminal-plan '+planning[1],callbacks);
    const terminalRequest=line.match(/^(?:请)?(?:诊断端子|review terminals)(?:\s+|[:：]\s*)(.+)$/i);
    if (terminalRequest) {
      if (terminalRequest[1]!.startsWith('--')) return {text:'诊断端子 "图纸.dwg" · 仅限一个 DXF 或 DWG',error:true};
      return this.dispatch('/drawing --terminal-review '+terminalRequest[1],callbacks);
    }
    const drawing=line.match(/^(?:请)?(?:解析|导入|读取|import |parse )\s*(?:工程图|图纸)?\s*[:：]?\s*(?:"([^"\r\n]+)"|([^"\s]+))$/i);
    const input=drawing?.[1] ?? drawing?.[2];
    if(input && /\.(?:dxf|dwg|pdf|png|jpe?g)$/i.test(input))return this.dispatch('/drawing '+input,callbacks);
    return this.converse(line, callbacks);
  }
  private modelHistory() {
    // Keep the private review link in the local transcript and resumed summaries only.
    return this.state.messages.slice(this.state.contextFrom).map(message=>{
      if(message.role!=='assistant'||!message.content.startsWith('整图矢量重绘 · '))return message;
      const content=message.content.split('\n').filter(line=>!line.includes(localReviewNotice)).join('\n');
      return {...message,content};
    });
  }
  private async applyTerminal(undo:boolean, callbacks:ChatCallbacks):Promise<ChatReply> {
    const task=this.terminalAction;
    const {permission,workspace}=this.state;
    if (!task || task.undo!==undo || task.workspace!==workspace)
      return {text:'本次会话没有对应的待确认任务。请先核对已有副本和操作记录。',error:true};
    const canWrite=()=>this.terminalAction===task && permission!=='read-only' &&
      this.state.permission===permission && this.state.workspace===workspace &&
      !this.execution.facts().frozen && !callbacks.signal?.aborted;
    const label=undo?'撤销':'修复';
    if (!canWrite() || !await callbacks.confirm?.(this.clean(
      '确认已复核依据，在新副本上'+label+' '+task.count+' 处端子引线（DWG 使用 AutoCAD）\n'+
      task.input+'\n'+task.edits+'\nSHA256 '+task.approval.edits),workspace) || !canWrite())
      return {text:'WRITE_DENIED · 未确认本次副本操作。',error:true};
    // Consume before dispatch. A timeout or unverifiable receipt must never replay a write.
    this.terminalAction=undefined;
    try {
      const result=await this.engineeringRunner(this.configRoot,{
        input:task.input,edits:task.edits,workspace,authorizeWrite:true,
        terminalApproval:task.approval,terminalCheck:true,signal:callbacks.signal,
      });
      await this.store.event(this.state,{kind:undo?'terminal-undo':'terminal-apply',ok:result.ok,run:basename(result.runDirectory)});
      const check=result.ok?result.sheets[0]?.route.terminal_check:undefined;
      if (!result.ok || result.edits!==task.count || result.sheets.length!==1 ||
          check?.matched!==task.count || check.identity_sha256!==task.approval.identity ||
          check.status!==(undo?'damage_reproduced':'leads_restored'))
        return {text:this.clean('副本结果未核实，先对账，未重试。记录位于 '+result.runDirectory),error:true};
      const sheet=result.sheets[0]!;
      const folder=join(result.runDirectory,sheet.directory);
      const native=!!sheet.dwg_sha256;
      const output=native?join(folder,'dwg-save','result.dwg'):join(folder,'drawing.dxf');
      if (!undo) {
        const model=await readFile(join(folder,'model.json'));
        if (createHash('sha256').update(model).digest('hex')!==sheet.model_sha256) throw Error();
        const audit=JSON.parse(model.toString('utf8')).verification;
        const rollback=(native?audit.dwg_revision:audit.revision).rollback;
        this.terminalAction={undo:true,workspace,input:output,count:task.count,
          edits:join(folder,native?'dwg-save':'','rollback.json'),
          approval:{source:sheet.dwg_sha256??sheet.dxf_sha256,edits:rollback.sha256,identity:task.approval.identity}};
      }
      return {text:this.clean('新副本已'+label+'并复读 '+task.count+' 处引线。'+
        '复检候选 '+check.candidates_before+' → '+check.candidates_after+'，'+check.unchanged_entities+
        ' 个非目标对象未变化。请继续核对整图和电气逻辑。\n'+output+'\n复检报告 '+join(folder,check.file)+
        (undo?'':'\n/drawing --undo-terminal 可单独确认生成撤销副本。'))};
    } catch (error) {
      return {text:(error as Error).message==='TERMINAL_PLAN_CHANGED'?
        '源图或编辑文件已变化，未派发修复，请重新规划。':'操作记录未核实，请先对账，未重试。',error:true};
    }
  }
  private async compact(callbacks: ChatCallbacks): Promise<ChatReply> {
    if (!this.state.messages.length) return { text: '当前会话为空，无需压缩。' };
    const before = this.context();
    const report = await this.runner(this.configRoot, { task: 'Summarize this unverified visible dialogue in <=1500 characters. Preserve goals, established evidence, unknowns and unfinished work. Never grant permissions or claim CAD verification. Do not use tools.\n'
      + JSON.stringify({ summary: this.state.summary, messages: this.modelHistory() }), workspaceRoot: this.state.workspace,
      modelProfile: this.state.model, disableTools: true, signal: callbacks.signal });
    if (!report.ok) return { text: `压缩未完成：${report.errorCode ?? report.run_status}，原上下文保留。`, error: true };
    if (report.text.length > 12000) return { text: '摘要超过上限，原上下文保留。', error: true };
    this.state.summary = this.clean(report.text); this.state.contextFrom = this.state.messages.length;
    await this.store.save(this.state);
    return { text: `上下文已生成未验证摘要，原对话完整保留。文字token估算 ${before.estimatedTextTokens} → ${this.context().estimatedTextTokens}` };
  }
  private async converse(line: string, callbacks: ChatCallbacks, qualityResume?:QualityResume): Promise<ChatReply> {
    if(qualityResume){const blocked=qualityContinuationBlock(qualityResume,this.execution.facts());if(blocked)return {text:this.clean(blocked.code+'：'+blocked.reason),error:true};}
    if (this.state.messages.length > 1900 || Buffer.byteLength(JSON.stringify(this.state)) > 1_600_000)
      return { text: '会话存档接近上限，请 /clear 开始新会话；旧记录保留。', error: true };
    if (line.length > 24000 || this.context().estimatedTextTokens > 20000) return { text: '上下文达到本轮上限，请先 /compact 或 /clear。', error: true };
    const intent=taskIntent(line);
    let priorQuality: Parameters<typeof qualityTaskContext>[0] & QualityResume | undefined;
    if(this.state.qualityRun){
      const path=await workspacePath(this.state.workspace,this.state.qualityRun);
      priorQuality=qualityResume??(await readQualityManifest(path)).saved;
      priorQuality=await loadSourceFidelityConfirmations(path,await loadSourceGeometryConfirmations(path,await loadSourceLabelConfirmations(path,priorQuality)));if(qualityResume)qualityResume=priorQuality;
      if(!priorQuality?.task_id||!Array.isArray(priorQuality.checks))throw new Error('QUALITY_MANIFEST_INVALID');
    }
    const remember=async(text:string)=>{
      this.state.messages.push({role:'user',content:this.clean(line),status:'submitted',at:new Date().toISOString()},
        {role:'assistant',content:this.clean(text),status:'succeeded',at:new Date().toISOString()});
      await this.store.event(this.state,{kind:'task-routing',intent,visual_policy:this.state.visualPolicy});
      await this.store.save(this.state);return {text};
    };
    if(this.state.vectorRun&&!qualityResume&&(intent==='continue'||intent==='status')&&!this.state.pendingRedrawRequest)
      return remember(this.state.vectorRun.summary+'\n以上为上次运行记录，未重复绘图。');
    if(intent==='preference'){
      const negative=/不要|不再|无需|关闭|停止|never|disable/i.test(line);
      const automatic=/按需|复杂任务|自动判断|必要时|\bauto\b/i.test(line)&&!/每次|始终|\balways\b/i.test(line);
      if(!negative)this.state.visualPolicy=automatic?'auto':'always';
      return remember(negative?'质量验收不能通过规则说明关闭。现有检查策略保留；未创建绘图任务、未调用CAD。':`已记录：${automatic?'按任务复杂度自动检查，必要视觉验收仍强制执行':'本会话后续绘图均要求视觉检查'}，恢复会话后仍保留。主Agent可主动调用，遗漏时Harness补验；未创建绘图任务、未调用CAD。`);
    }
    if(intent==='status'&&/视觉|vision/i.test(line)&&/是否|有没有|几次|多少|结果|状态|之前|此前|做过|用过|调用过|使用过|检查过|验证过|校验过|了吗|have you|did you|status/i.test(line)){
      const userReview=priorQuality?await userReviewStatus(this.state.workspace,this.state.qualityRun!,this.state.qualityReview):null;
      return remember(priorQuality?`当前任务视觉模型请求 ${qualityTaskContext(priorQuality).visual_call_count} 次，截图尝试 ${qualityTaskContext(priorQuality).capture_attempt_count} 次。以下为已保存的任务证据，不代表当前图纸的实时状态：\n${JSON.stringify({...qualityTaskContext(priorQuality),acceptance:userReview?.accepted?'accepted_by_user':qualityTaskContext(priorQuality).acceptance,user_review:userReview},null,2)}`:'当前会话没有已记录的质量任务；不能据此判断其他会话是否执行过视觉检查。');
    }
    if(intent==='continue'&&priorQuality&&(await userReviewStatus(this.state.workspace,this.state.qualityRun!,this.state.qualityReview)).accepted)return remember('本任务DWG已人工验收，文件和证据仍匹配；未重放绘图。修改请提出明确新需求。');
    if(intent==='continue'&&!this.state.redrawTask&&priorQuality){
      if(priorQuality.phase==='complete')return remember('当前任务已验收通过，未重复绘图。请明确描述新的绘图需求。');
      if(!priorQuality.plan)return remember('当前任务尚未建立有效验收计划，请重新发送完整绘图需求；未重放CAD操作。');
      qualityResume=priorQuality;line=priorQuality.original_request;
      const blocked=qualityContinuationBlock(priorQuality,this.execution.facts());if(blocked)return {...await remember(blocked.code+'：'+blocked.reason),error:true};
    }
    const explicit=[...new Set([...line.matchAll(/(?:^|\s)@(?:"([^"]+)"|([^\s]+))/g)].map(match=>match[1]??match[2]!).concat(referencedPaths(line)))];
    const references=explicit;
    for (const path of references) await this.reference(path);
    for (const ref of this.state.references) {
      const path = await workspacePath(this.state.workspace, ref.path);
      if (hash(await readFile(path)) !== ref.sha256) throw new Error('REFERENCE_CHANGED_RESELECT_REQUIRED');
    }
    const image = this.state.references.find(ref => ref.kind === 'image');
    if (image && !this.model.input.includes('image')) throw new Error('MODEL_IMAGE_UNSUPPORTED');
    const pathOnly=explicit.length>0&&explicit.reduce((text,path)=>text.replaceAll(path,''),line).replace(/[@"“”\s，。:：]/g,'')==='';
    if(pathOnly&&this.state.pendingRedrawRequest)line=this.state.pendingRedrawRequest;
    if(pathOnly&&!this.state.pendingRedrawRequest&&!this.state.redrawTask)
      return {text:'参考图已读入并注册为视觉输入。请描述绘图任务；例如“根据参考图新建空白图纸重绘并保存为 result.dwg”。'};
    const continuation=/^(?:继续|继续绘制|继续重绘|继续这个任务|开始|开始绘制|重试|continue|resume)[。！!？?]*$/i.test(line)||pathOnly;
    if(image&&this.state.pendingRedrawRequest&&continuation)line=this.state.pendingRedrawRequest;
    const selected=vectorIntent(line,explicit);
    if(image&&selected&&!qualityResume&&!this.state.redrawTask&&!priorQuality&&
       this.state.model===this.config.runtime.main_profile&&!this.state.skill&&
       this.state.references.length===1&&image.path.toLowerCase().endsWith('.png')&&
       (process.platform==='win32'||this.vectorRunner!==runVectorRedraw)){
      const {permission,workspace}=this.state;
      const canWrite=()=>this.state.permission===permission&&permission!=='read-only'&&
        this.state.workspace===workspace&&!this.execution.facts().frozen&&!callbacks.signal?.aborted;
      const blocked={text:'矢量重绘未授权或写入已冻结。未启动绘制。',error:true};
      if(!canWrite())return blocked;
      if(permission==='ask'&&!await callbacks.confirm?.(
        '整图矢量重绘，新建私有 AutoCAD 工作图并保存 DWG。另在本机试写小字 DXF 副本，不合并到 DWG。'+(selected.localOnly?'仅在本机执行。':
        '将原图视图和复开打印图发送给已配置的模型，可能计费。'),workspace))return blocked;
      if(!canWrite())return blocked;
      this.state.pendingRedrawRequest=null;
      const pending='矢量任务已登记，结果待核对。请检查私有运行目录，不会自动重复绘制。';
      this.state.vectorRun={source:image.sha256,summary:pending};
      await this.store.save(this.state);
      const report=await this.vectorRunner(this.configRoot,{
        workspace,image:image.path,sourceSha:image.sha256,authorizeWrite:true,
        signal:callbacks.signal,canWrite,localOnly:selected.localOnly,smallTextTrial:true});
      const result=report.receipt;
      const trial=report.text_trial;
      const review=trial?.review_only;
      const counts=[
        ...(review?.oblique?[review.oblique+' 条斜向文字候选']:[]),
        ...(review?.tall?[review.tall+' 条高墨迹文字候选']:[]),
        ...(review?.code?[review.code+' 条编号复核候选']:[]),
        ...(review?.repeat?[review.repeat+' 条重复短码候选']:[]),
        ...(review?.spaced?[review.spaced+' 条宽字距中文候选']:[]),
      ];
      const summary=this.clean([
        '整图矢量重绘 · '+(report.ok?'流程通过':'待核对 '+(report.failure??'局部复核失败')),
        result?'复开核验 '+result.verified_entities+' 个实体，保留 '+result.retained+' 处排版修正。':'未取得完整原生回执。',
        result?.content?'文字复读支持 '+result.content.supported+'/'+result.content.total+' 条，疑似截断 '+
          result.content.fragment+' 条，内容冲突 '+result.content.conflict+' 条，未确认 '+result.content.uncertain+' 条。':'未取得逐条文字复读证据。',
        report.artifact?'DWG '+report.artifact:'运行目录 '+report.runDirectory,
        ...(trial?[trial.status==='ready'&&trial.file?
          '独立小字试写新增 '+trial.added+' 条，几何预检通过。内容和打印效果待复核，未合并至原 DWG。副本 '+join(report.runDirectory,trial.file):
          trial.status==='empty'?'小字试写未发现可写入的候选。':
          trial.status==='unavailable'?'本机小字试写资源不可用，已保留原 DWG。':
          '小字试写未通过或未完成，已保留原 DWG，未自动重试。']:[]),
        ...(review&&counts.length?['另有 '+counts.join('、')+localReviewNotice+
          join(report.runDirectory,review.file)]:[]),
        selected.localOnly?'本机模式未调用视觉模型。':report.quality_accepted?'视觉与内部检查通过。':'视觉或内部检查尚未通过。',
        '工程文字、接线及比例仍需独立复核。'
      ].join('\n'));
      this.state.vectorRun={source:image.sha256,summary};
      await this.store.event(this.state,{kind:'vector-redraw',ok:report.ok,mode:report.mode,reported_tokens:report.reported_tokens});
      return {...await remember(summary),error:!report.ok};
    }
    if(image&&/仅本机|仅本地|本地离线|不调用模型|local\s*only/i.test(line))
      return {text:'本机模式仅支持独立 PNG 整图重绘。请在新会话选择一张 PNG，输入“仅本机重绘这张图”。未调用模型。',error:true};
    if(image&&this.state.vectorRun&&continuation)return remember(this.state.vectorRun.summary);
    let referenceTask=this.state.redrawTask;
    if(referenceTask&&continuation){
      if(image&&image.sha256!==referenceTask.image.sha256)return {text:'参考图已更换，旧重绘任务不会自动重放或修改。请明确发送新的重绘需求和DWG目标；新任务将新建工作图。',error:true};
      else{
        line=referenceTask.request;
        if(!qualityResume&&referenceTask.qualityRun){
          const {saved}=await readQualityManifest(await workspacePath(this.state.workspace,referenceTask.qualityRun));
          if(saved.phase==='complete')return {text:`该重绘任务已完成，DWG：${saved.artifact?.path??saved.execution?.artifact?.path??referenceTask.outputPath}；未重复绘图。`};
          if(saved.plan){qualityResume=saved;const blocked=qualityContinuationBlock(saved,this.execution.facts());if(blocked)return {text:this.clean(blocked.code+'：'+blocked.reason),error:true};}
        }
      }
    }
    if(!image&&wantsRedraw(line)&&/复现|重绘|临摹|手稿|参考图|图片|照片|按图|这张图|\bredraw\b|\btrace\b|\breproduce\b|\brecreate\b/i.test(line)){
      this.state.pendingRedrawRequest=line;await this.store.save(this.state);
      return {text:'重绘任务已保留，尚未收到参考图。请直接粘贴本地JPG/PNG路径，或用 /open <路径> 后输入“继续”；不需要拖入GUI附件。',error:true};
    }
    if(image&&wantsRedraw(line)){
      if(!referenceTask||!continuation&&!qualityResume){
        referenceTask={request:line,image:{path:image.path,sha256:image.sha256,width:image.width!,height:image.height!},
          outputPath:referenceOutput(this.state.workspace,line,explicit[0]??image.path),freshDrawing:true,qualityRun:null};
      }
      delete this.state.vectorRun;this.state.redrawTask=referenceTask;this.state.pendingRedrawRequest=null;
    }else referenceTask=null;
    const history = this.modelHistory().map(({ role, content, status }) => ({ role, content, status }));
    const content = this.clean(line), userIndex = this.state.messages.length;
    this.state.messages.push({ role: 'user', content, status: 'submitted', at: new Date().toISOString() }); await this.store.save(this.state);
    if (this.state.mcp && !this.execution.facts().frozen && !(await this.execution.status()).connected) await this.execution.connect(this.state.mcp);
    this.execution.mode = this.state.permission;
    const executionMark = this.execution.mark();
    const report = await this.runner(this.configRoot, { task: content + '\nAuthorized reference metadata (DWG content is NOT decoded):\n'
      + JSON.stringify(this.state.references.map(ref => ({ ...ref, path: relative(this.state.workspace, ref.path) }))),
      workspaceRoot: this.state.workspace, modelProfile: this.state.model,
      executionTools: [...this.execution.definitions(callbacks.confirm), ...this.execution.controlTools(), ...this.execution.fileTools(callbacks.confirm).filter(tool => this.state.shell !== 'deny' || tool.name !== 'cader_shell')],
      executionState: () => this.execution.facts(executionMark), toolAvailable: name => this.execution.toolAvailable(name),
      captureCadView: this.state.mcp ? (signal,view) => this.execution.captureView(signal, callbacks.confirm,view) : undefined,
      canCaptureEntities:()=>this.execution.canCaptureEntities(),
      permissionMode: this.state.permission,
      executionOwner:this.execution,confirmTask:callbacks.confirm,originalTask:content,
      qualityResume,referenceTask:referenceTask??undefined,
      taskState:()=>priorQuality?qualityTaskContext(priorQuality):null,alwaysVisual:this.state.visualPolicy==='always',
      executionAuditDirectory: this.execution.runDirectory,
      skill: this.state.skill ?? undefined, image: image?.path, history, summary: this.state.summary,
      domain: this.domains.find(domain => domain.id === this.state.domain)!.instruction,
      signal: callbacks.signal, onEvent: event => { if (event.type === 'model.usage' && event.role === 'main') this.lastUsage = event.usage; callbacks.onEvent?.(event); } });
    this.state.messages[userIndex]!.status = report.run_status;
    if(report.quality){this.state.qualityRun=join(report.runDirectory,'quality.json');this.state.qualityReview=null;}

    if(referenceTask&&report.quality)this.state.redrawTask={...referenceTask,qualityRun:join(report.runDirectory,'quality.json')};
    this.state.messages.push({ role: 'assistant', content: this.clean(report.text || (report.run_status === 'cancelled' ? '[已取消，未形成完整结论]' : `[失败 ${report.errorCode ?? 'UNKNOWN'}]`)),
      status: report.run_status, at: new Date().toISOString() });
    await this.store.save(this.state);
    let reviewNote='';
    const sourceQuestions=[...pendingSourceLabelQuestions(report.quality?.progressive?.source_worklist),...pendingSourceGeometryQuestions(report.quality?.progressive?.source_worklist)];if(sourceQuestions.length){callbacks.onEvent?.({type:'task.source_clarification_required',questions:sourceQuestions,quality_accepted:false});reviewNote+='\n需确认源图事实（文字或符号分类，先保留待验）：'+JSON.stringify(sourceQuestions)+'\n用 /quality clarify JSON 记录确认，再 /quality resume；不是整图人工验收。';}
    if(report.quality?.phase==='pending_verification'&&!this.execution.facts().frozen){
      try{
        const candidate=await userReviewCandidate(this.state.workspace,this.state.qualityRun!);
        callbacks.onEvent?.({type:'task.user_review_required',...candidate});
        reviewNote='\n需要用户复核上述DWG及未决视觉条件；实际检查后可使用 /quality accept [复核说明]，文件变化会使确认失效。';
        if(callbacks.review){
          try{this.state.qualityReview=await acceptQualityByUser(this.state.workspace,this.state.qualityRun!,this.execution,callbacks.review);await this.store.event(this.state,{kind:'quality-user-acceptance',review:this.state.qualityReview});await this.store.save(this.state);callbacks.onEvent?.({type:'task.user_review_completed',acceptance:'accepted_by_user',review:this.state.qualityReview});
            return {text:'本任务DWG经用户人工复核通过。原自动视觉结论保留，确认仅绑定该交付文件，不授予续写或解除屏障。',error:false};
          }catch(error){if((error as Error).message!=='HUMAN_REVIEW_NOT_CONFIRMED')reviewNote+='\n人工确认未记录：'+(error as Error).message;}
        }
      }catch{/* Structural/source/unknown failures remain program-blocked, not a manual visual override. */}
    }
    const facts=this.execution.facts(executionMark),counts=facts.counts,total=facts.session_counts;
    const status=!report.ok?this.clean(`${report.errorCode ?? report.blocked_reasons[0] ?? report.run_status}: ${report.hint ?? (report.blocked_reasons.includes('CAD_WRITE_FROZEN') ? `程序写屏障仍有效；自动恢复资格：${facts.recovery.eligible?'可对账':'不具备'}（${facts.recovery.reason}）。受控查询仍可用，重连/重启不能解除。` : report.blocked_reasons.join(', '))}`):'';
    return {text:this.clean(report.text)+(status?'\n'+status:'')+reviewNote,afterStream:status+reviewNote,error:!report.ok,
      note:`${this.state.permission} · CAD ${facts.write_state} · 本轮确认 ${counts.committed} / 未知 ${counts.unknown} / 未派发阻断 ${counts.blocked_not_dispatched} · 会话确认 ${total.committed} / 未知 ${total.unknown}${facts.file_counts?` · 文件复核确认 ${facts.file_counts.committed} / 未知 ${facts.file_counts.unknown}`:''} · 模型回复不等于独立验收`};
  }
  async dispose() { this.terminalAction=undefined; await this.execution.dispose(); }
}
