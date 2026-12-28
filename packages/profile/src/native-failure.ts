import { createHash } from 'node:crypto';
import { lstat, open, readFile } from 'node:fs/promises';
import { join } from 'node:path';
import { isDeepStrictEqual } from 'node:util';
import { z } from 'zod';

const sha = z.string().regex(/^[0-9a-f]{64}$/);
const handle = z.string().regex(/^[A-F0-9]{1,16}$/);
const count = z.int().nonnegative();
const partial = {
  source_sha256:sha, incomplete_dxf_sha256:sha, review_only:z.literal(true),
  write_authorized:z.literal(false), complete_database:z.literal(false), engineering_verified:z.literal(false),
};
const model = z.strictObject({main_entities:count.positive(),survey_core:count});
const blocks = z.strictObject({
  definitions:count.positive(),unreadable_definitions:count.positive(),unreadable_slots:count.positive(),
  readable_edges:count,invalid_reference_ids:count.positive(),audit_errors:count.positive(),
  repaired:z.literal(0),erased:z.literal(0),reachable_model_roots:count,reachable_paper_roots:count,
  readable_parent_definitions:count,
});
const summary = z.strictObject({
  ...partial,schema:z.literal('cader.native-failure-summary.v1'),
  status:z.enum(['partial_model','partial_model_and_block_audit']),
  ok:z.literal(false),retry:z.literal(false),signoff_verified:z.literal(false),plot_verified:z.literal(false),
  model_index_sha256:sha,block_graph_sha256:sha.nullable(),model,blocks:blocks.nullable(),
});
const index = z.object({
  ...partial,schema:z.literal('cader.model-observations.v1'),scope:z.literal('model_space_main_entities_group_410'),
  survey_sha256:sha,observations_sha256:sha,selection_count:count,traversal_count:count,survey_core_entities:count,
  rows:z.array(z.object({handle,type:z.string().min(1)})),
});
const graph = z.object({
  ...partial,schema:z.literal('cader.block-observations.v1'),evidence:z.record(z.string(),sha),
  focus:z.object({owner:handle,insert:handle,records:z.record(handle,z.boolean())}),
  definitions:z.record(handle,z.unknown()),
  unreadable_by_definition:z.record(handle,count.positive()),
  references:z.array(z.object({handle,owner:handle,target:handle,scope:z.enum(['I','M','P']),kind:z.enum(['INSERT','DIMENSION'])})),
  reverse:z.object({definitions:z.array(handle),layout_instances:z.array(handle)}),
  audit:z.object({invalid_block_references:z.array(handle),errors:count,repaired:z.literal(0),erased:z.literal(0)}),
});

function check(value:unknown):asserts value {
  if (!value) throw Error('INVALID_NATIVE_OBSERVATIONS');
}

function sameSet(values:string[], expected:Set<string>) {
  check(values.length===expected.size && new Set(values).size===values.length && values.every(k=>expected.has(k)));
}

async function checkTruncatedExport(path:string) {
  const file=await open(path,'r');
  try {
    const {size}=await file.stat();
    const header=Buffer.alloc(22), tail=Buffer.alloc(6);
    check(size>=28 && (await file.read(header,0,22,0)).bytesRead===22 &&
      header.equals(Buffer.from('AutoCAD Binary DXF\r\n\x1a\x00')) &&
      (await file.read(tail,0,6,size-6)).bytesRead===6 && !tail.equals(Buffer.from('\0\0EOF\0')));
  } finally {await file.close();}
}

const core=new Set(['TEXT','ATTRIB','ATTDEF','MTEXT','INSERT','LINE','CIRCLE','ARC','LWPOLYLINE','POINT','ELLIPSE','SPLINE']);

// The survey covers all layouts. Only the selection and traversal are restricted to model space.
function modelHandles(i:z.infer<typeof index>, survey:string[], observations:string[]) {
  const all=new Map<string,string>();
  for (const line of survey) {
    const [id,kind]=line.split(':');
    check(id && kind && handle.safeParse(id).success && core.has(kind) && !all.has(id) && line===id+':'+kind);
    all.set(id,kind);
  }
  check(all.size===i.survey_core_entities);
  const model=new Map<string,string>();
  for (const row of i.rows) {
    check(!model.has(row.handle) && (all.get(row.handle)??'OTHER')===row.type);
    model.set(row.handle,row.type);
  }
  const selected=new Set<string>(), walked=new Set<string>();
  for (const line of observations) {
    const fields=line.split(':');
    const [method,id,kind]=fields;
    check(id && kind && model.get(id)===kind &&
      ((method==='S' && fields.length===3) || (method==='E' && fields.length===4)));
    const set=method==='S'?selected:walked;
    check(!set.has(id));
    set.add(id);
  }
  check(selected.size===model.size && walked.size===model.size);
  return model;
}

// Recompute the reachable model/paper instances from readable edges alone.
function blockCounts(g:z.infer<typeof graph>, entities:Map<string,string>) {
  const invalid=new Set(g.audit.invalid_block_references);
  const edges=new Map<string,typeof g.references>();
  const observed=new Set<string>();
  check(invalid.size===g.audit.invalid_block_references.length && invalid.size<=g.audit.errors);
  check(invalid.has(g.focus.insert) && Object.hasOwn(g.unreadable_by_definition,g.focus.owner));
  sameSet(Object.keys(g.definitions),new Set(Object.keys(g.focus.records).filter(key=>!g.focus.records[key])));
  for (const id of invalid) check(!entities.has(id) && !Object.hasOwn(g.focus.records,id));
  for (const ref of g.references) {
    check(!invalid.has(ref.handle) && !observed.has(ref.handle));
    check(g.focus.records[ref.owner]===(ref.scope!=='I') && g.focus.records[ref.target]===false);
    check(ref.scope==='M'?entities.get(ref.handle)===(ref.kind==='DIMENSION'?'OTHER':ref.kind):!entities.has(ref.handle));
    observed.add(ref.handle);
    const parents=edges.get(ref.target)??[];
    parents.push(ref);
    edges.set(ref.target,parents);
  }
  const reached=new Set([g.focus.owner]);
  const roots=new Set<string>();
  let main=0;
  for (const target of reached) {
    check(Object.hasOwn(g.definitions,target));
    for (const ref of edges.get(target)??[]) {
      if (ref.scope==='I') reached.add(ref.owner);
      else {
        roots.add(ref.handle);
        if (ref.scope==='M') main++;
      }
    }
  }
  sameSet(g.reverse.definitions,reached);
  sameSet(g.reverse.layout_instances,roots);
  const missing=Object.entries(g.unreadable_by_definition);
  check(missing.every(([key])=>Object.hasOwn(g.definitions,key)));
  return {
    definitions:Object.keys(g.definitions).length,unreadable_definitions:missing.length,
    unreadable_slots:missing.reduce((n,[,v])=>n+v,0),readable_edges:observed.size,
    invalid_reference_ids:invalid.size,audit_errors:g.audit.errors,repaired:0,erased:0,
    reachable_model_roots:main,reachable_paper_roots:roots.size-main,readable_parent_definitions:reached.size-1,
  };
}

// Only called for the freshly claimed, failed --terminal-review process. No caller-supplied paths in receipts.
export async function inspectNativeFailure(dir:string, source:string,
  localFile:(file:string,max:number)=>Promise<string>,hash:(file:string)=>Promise<string>) {
  const work=join(dir,'dwg-read');
  const probe=join(work,'model-only');
  async function absent(file:string) {
    await lstat(file).then(()=>check(false),(err:NodeJS.ErrnoException)=>check(err.code==='ENOENT'));
  }
  async function bind(path:string,expected:string,max=128<<20) {
    check(await hash(await localFile(path,max))===expected);
  }
  async function json(path:string,expected?:string) {
    const raw=await readFile(await localFile(path,expected?128<<20:16384));
    if (expected) check(createHash('sha256').update(raw).digest('hex')===expected);
    return JSON.parse(raw.toString('utf8')) as unknown;
  }
  async function records(path:string,expected:string) {
    const raw=await readFile(await localFile(path,128<<20));
    check(createHash('sha256').update(raw).digest('hex')===expected);
    const lines=raw.toString('latin1').split(/\r?\n/);
    if (lines.at(-1)==='') lines.pop();
    check(lines.shift()?.toLowerCase()==='source.dwg' && lines.pop()==='END');
    return lines;
  }
  await absent(join(dir,'manifest.json'));
  await absent(join(work,'receipt.json'));
  await absent(join(work,'model-observation-failure.json'));
  check(isDeepStrictEqual(await json(join(dir,'failure.json')),
    {stage:'native-import',error:'DXFStructureError',retry:false}));
  check(isDeepStrictEqual(await json(join(dir,'claim.json')),{source,autocad:true}));
  check(isDeepStrictEqual(await json(join(work,'dispatch.json')),{source,target:'database.dxf',operation:'DXFOUT'}));
  check(isDeepStrictEqual(await json(join(probe,'dispatch.json')),{source,operation:'MODEL_OBSERVATIONS'}));
  const s=summary.parse(await json(join(probe,'summary.json')));
  check(s.source_sha256===source);
  for (const folder of [dir,work,probe]) await bind(join(folder,'source.dwg'),source,256<<20);
  await bind(join(work,'database.dxf'),s.incomplete_dxf_sha256,512<<20);
  await checkTruncatedExport(join(work,'database.dxf'));
  const i=index.parse(await json(join(probe,'index.json'),s.model_index_sha256));
  check(i.source_sha256===source && i.incomplete_dxf_sha256===s.incomplete_dxf_sha256);
  const entities=modelHandles(i,await records(join(work,'native.txt'),i.survey_sha256),
    await records(join(probe,'observations.txt'),i.observations_sha256));
  check(entities.size===i.rows.length && entities.size===i.selection_count && entities.size===i.traversal_count &&
    entities.size===s.model.main_entities && i.survey_core_entities===s.model.survey_core);
  if (s.status==='partial_model_and_block_audit') {
    check(s.block_graph_sha256 && s.blocks);
    await absent(join(probe,'block-observation-failure.json'));
    const g=graph.parse(await json(join(probe,'block-observations.json'),s.block_graph_sha256));
    check(g.source_sha256===source && g.incomplete_dxf_sha256===s.incomplete_dxf_sha256 &&
      g.evidence['index.json']===s.model_index_sha256);
    for (const name of ['focus.txt','blocks.txt','audit.txt','console.log','job.scr'])
      await bind(join(probe,name),sha.parse(g.evidence[name]));
    check(isDeepStrictEqual(blockCounts(g,entities),s.blocks));
  } else check(s.blocks===null && s.block_graph_sha256===null);
  return {status:s.status,model:s.model,blocks:s.blocks,review_only:true as const,write_authorized:false as const,
    engineering_verified:false as const,complete_database:false as const,plot_verified:false as const,signoff_verified:false as const};
}
