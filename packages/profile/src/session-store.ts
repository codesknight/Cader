import { mkdir, readFile, open, rename, lstat, readdir, appendFile } from 'node:fs/promises';
import { randomUUID } from 'node:crypto';
import { resolve, join,dirname } from 'node:path';
import { z } from 'zod';
import { workspacePath } from '@cader/config';

export const Session = z.object({ version: z.literal(1), id: z.string().regex(/^session-[a-f0-9-]{36}$/),
  created: z.string(), updated: z.string(), workspace: z.string(), model: z.string(), domain: z.string(),
  mcp: z.string().nullable(), skill: z.string().nullable(), shell: z.enum(['ask', 'deny']),
  permission: z.enum(['read-only', 'ask', 'workspace-write', 'full-access']).default('ask'),
  qualityRun:z.string().nullable().default(null),
  qualityReview:z.object({version:z.literal(1),task_id:z.string(),manifest_sha256:z.string().regex(/^[a-f0-9]{64}$/),artifact:z.object({path:z.string(),sha256:z.string().regex(/^[a-f0-9]{64}$/)}).strict(),source_sha256:z.string().nullable(),image_sha256:z.string().nullable(),at:z.string(),comment:z.string().max(800),receipt_path:z.string(),scope:z.literal('delivered_DWG_only'),source:z.literal('interactive_user_confirmation')}).strict().nullable().default(null),
  visualPolicy:z.enum(['auto','always']).default('auto'),
  redrawTask:z.object({request:z.string().max(24000),image:z.object({path:z.string(),sha256:z.string().regex(/^[a-f0-9]{64}$/),width:z.int().positive(),height:z.int().positive()}).strict(),outputPath:z.string(),freshDrawing:z.literal(true),qualityRun:z.string().nullable().default(null)}).strict().nullable().default(null),
  vectorRun:z.object({source:z.string().regex(/^[0-9a-f]{64}$/),summary:z.string().max(4000)}).strict().optional(),
  pendingRedrawRequest:z.string().max(24000).nullable().default(null),
  summary: z.string().max(12000), contextFrom: z.int().nonnegative(),
  messages: z.array(z.object({ role: z.enum(['user', 'assistant']), content: z.string().max(100000),
    status: z.string(), at: z.string() }).strict()).max(2000),
  references: z.array(z.object({ path: z.string(), sha256: z.string().regex(/^[a-f0-9]{64}$/),
    kind: z.enum(['image', 'drawing']), bytes: z.int().positive(), width: z.int().optional(), height: z.int().optional() }).strict()).max(20),
}).strict().refine(value => value.contextFrom <= value.messages.length);
export type ChatSession = z.infer<typeof Session>;
export function newSession(workspace: string, model: string): ChatSession {
  const now = new Date().toISOString();
  return { version: 1, id: `session-${randomUUID()}`, created: now, updated: now, workspace, model, domain: 'general',
    mcp: null, skill: null, shell: 'ask', permission: 'ask', qualityRun:null, qualityReview:null, visualPolicy:'auto', redrawTask:null, pendingRedrawRequest:null, summary: '', contextFrom: 0, messages: [], references: [] };
}
export async function privateDirectory(root: string, child: string) {
  await mkdir(resolve(root, '.cader'), { recursive: true });
  const base = await workspacePath(root, '.cader');
  await mkdir(join(base, child), { recursive: true });
  return workspacePath(base, child);
}
export class SessionStore {
  constructor(readonly root: string, readonly clean: (text: string) => string) {}
  async save(session: ChatSession) {
    Session.parse(session); session.updated = new Date().toISOString();
    const directory = await privateDirectory(this.root, 'sessions');
    const path = join(directory, session.id + '.json');
    try { if ((await lstat(path)).isSymbolicLink()) throw new Error('SESSION_LINK_REFUSED'); }
    catch (error) { if ((error as NodeJS.ErrnoException).code !== 'ENOENT') throw error; }
    const text = this.clean(JSON.stringify(session, null, 2) + '\n');
    if (Buffer.byteLength(text) > 2_000_000) throw new Error('SESSION_SIZE_LIMIT');
    await atomicPrivateState(path,text);
  }
  async load(id: string) {
    if (!/^session-[a-f0-9-]{36}$/.test(id)) throw new Error('INVALID_SESSION_ID');
    const path = await workspacePath(await privateDirectory(this.root, 'sessions'), id + '.json');
    if ((await lstat(path)).size > 2_000_000) throw new Error('SESSION_SIZE_LIMIT');
    const session = Session.parse(JSON.parse(await readFile(path, 'utf8')));
    if (session.id !== id) throw new Error('SESSION_ID_MISMATCH');
    return session;
  }
  async event(session: ChatSession, value: Record<string, unknown>) {
    Session.parse(session);
    const path = join(await privateDirectory(this.root, 'sessions'), session.id + '.events.jsonl');
    try { if ((await lstat(path)).isSymbolicLink()) throw new Error('SESSION_LINK_REFUSED'); }
    catch (error) { if ((error as NodeJS.ErrnoException).code !== 'ENOENT') throw error; }
    await appendFile(path, this.clean(JSON.stringify({ at: new Date().toISOString(), ...value })) + '\n', { mode: 0o600 });
  }
  async list() {
    const directory = await privateDirectory(this.root, 'sessions'); const rows = [];
    for (const name of (await readdir(directory)).filter(name => /^session-[a-f0-9-]{36}\.json$/.test(name)).slice(-100)) {
      try { const session = await this.load(name.slice(0, -5)); rows.push({ id: session.id, updated: session.updated,
        turns: session.messages.filter(message => message.role === 'user').length, workspace: session.workspace }); } catch { /* Invalid/private links are not loaded. */ }
    }
    return rows.sort((a, b) => b.updated.localeCompare(a.updated));
  }
}
/** Caller has resolved a private workspace directory. A failed rename leaves
 * the old checkpoint intact and retains the new temporary evidence. */
export async function atomicPrivateState(path:string,text:string){
  const temp=join(dirname(path),`.write-${randomUUID()}.json`);let stage='open';
  try{
    const file=await open(temp,'wx',0o600);
    try{stage='write';await file.writeFile(text);stage='sync';await file.sync();}finally{await file.close();}
    stage='rename';await retryPrivateRename(temp,path);
  }catch(error){const e=error as NodeJS.ErrnoException&{attempts?:number};throw new Error('CHECKPOINT_PERSIST_FAILED',{cause:{stage,code:e.code,errno:e.errno,syscall:e.syscall,attempts:e.attempts,temp_path:temp,path}});}
}

/** Retry only replacement of this already-synced file. Never unlink the old
 * checkpoint, rewrite CAD operations, or treat a durable denial as success. */
export async function retryPrivateRename(from:string,to:string,io:{platform?:string;rename?:typeof rename;delay?:(ms:number)=>Promise<void>}={}){
  const waits=[25,50,100,200,400,800,1000,1000,1000];
  for(let attempt=0;;attempt++){
    try{await (io.rename??rename)(from,to);return;}
    catch(error){const e=error as NodeJS.ErrnoException&{attempts?:number};e.attempts=attempt+1;
      if((io.platform??process.platform)!=='win32'||!['EPERM','EACCES','EBUSY'].includes(e.code??'')||attempt>=waits.length)throw error;
      await (io.delay??(ms=>new Promise(resolve=>setTimeout(resolve,ms))))(waits[attempt]!);
    }
  }
}

/** Strip terminal controls from untrusted content without losing normal newlines. */
export function terminalText(text: string) {
  return text.replace(/\x1b\][^\x07]*(?:\x07|\x1b\\)/g, '').replace(/\x1b\[[0-?]*[ -/]*[@-~]/g, '')
    .replace(/[\x00-\x08\x0b-\x1f\x7f-\x9f]/g, '');
}
export function environmentRedactor() {
  const secrets = Object.entries(process.env).filter(([name, value]) => /KEY|TOKEN|SECRET|PASSWORD/i.test(name) && value && value.length >= 8)
    .map(([, value]) => value!).sort((a, b) => b.length - a.length);
  return { secrets, clean: (text: string) => secrets.reduce((value, secret) => value.replaceAll(secret, '[redacted]'), text) };
}

/** Hold prefixes so a credential split across stream chunks cannot leak. */
export class SafeTextStream {
  private buffer = '';
  constructor(private readonly secrets: string[], private readonly output: (text: string) => void) {}
  push(text: string) {
    this.buffer += text;
    while (this.buffer) {
      if (this.buffer.length === 1 && /[\ud800-\udbff]/.test(this.buffer)) break;
      const full = this.secrets.find(secret => this.buffer.startsWith(secret));
      if (full) { this.output('[redacted]'); this.buffer = this.buffer.slice(full.length); continue; }
      if (this.secrets.some(secret => secret.startsWith(this.buffer))) break;
      // Hold escape/control sequences until the final text sanitizer can discard them.
      if (this.buffer[0] === '\x1b') {
        const match = this.buffer.match(/^\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07]*(?:\x07|\x1b\\))/);
        if (match) { this.buffer = this.buffer.slice(match[0].length); continue; }
        if (this.buffer.length < 4096) break;
      }
      const point = String.fromCodePoint(this.buffer.codePointAt(0)!);
      this.output(terminalText(point)); this.buffer = this.buffer.slice(point.length);
    }
  }
  finish() { if (this.buffer) this.output(this.secrets.some(secret => secret.startsWith(this.buffer)) ? '[redacted]' : terminalText(this.buffer)); this.buffer = ''; }
}
