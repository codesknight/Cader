import { join } from 'node:path';
import { isDeepStrictEqual } from 'node:util';
import { z } from 'zod';
import type { NativeReceipts } from './native-failure.js';

const sha=z.string().regex(/^[0-9a-f]{64}$/);
const failed={
  ok:z.literal(false),retry:z.literal(false),review_only:z.literal(true),
  write_authorized:z.literal(false),complete_database:z.literal(false),engineering_verified:z.literal(false),
};
const noProof={signoff_verified:z.literal(false),plot_verified:z.literal(false)};
const verification=z.strictObject({
  ...failed,...noProof,schema:z.literal('cader.native-unreadable-references.v1'),
  source_sha256:sha,truncation_sha256:sha,initial_identity_sha256:sha,independent_identity_sha256:sha,
  dispatch_sha256:sha,targets_sha256:sha,matches_sha256:sha,
  scope:z.literal('audited_invalid_references_in_independent_scan'),
  matched_identifiers:z.int().min(2).max(64),same_audit_ids:z.literal(true),
  same_slot_pairs:z.literal(true),tail_position_verified:z.literal(true),
});
const evidence=z.strictObject({
  'job.scr':sha,'observations.txt':sha,'slots.txt':sha,'console.log':sha,
  'identity-target.txt':sha,'identity.txt':sha,'identity-audit.txt':sha,'entity-slots.json':sha,
});
const identity=z.strictObject({
  ...failed,...noProof,schema:z.literal('cader.native-entity-identity.v1'),scope:z.literal('same_process_entget_nil_only'),
  source_sha256:sha,truncation_sha256:sha,evidence,
  identity:z.strictObject({
    selection_nil:z.int(),traversal_nil:z.int(),paired:z.int(),one_to_one:z.literal(true),
    handle_resolved:z.literal(true),tail_in_both:z.literal(true),tail_first_in_traversal:z.literal(true),
    prefix_agrees:z.literal(true),tail_position_verified:z.literal(true),
  }),
  audit:z.strictObject({status:z.literal('confirmed'),errors:z.int().positive(),repaired:z.literal(0),
    erased:z.literal(0),invalid_reference_ids:z.int(),tail_confirmed:z.literal(true)}),
});

function check(ok:unknown):asserts ok {
  if (!ok) throw Error('INVALID_REFERENCE_EVIDENCE');
}

function audit(log:string,targets:string[],errors:number) {
  const parts=log.split('_.AUDIT');
  const audit=parts[1];
  check(parts.length===2 && audit && audit.includes('_No') && !audit.includes('_Yes') && audit.includes('_.QUIT'));
  const counts=[...audit.matchAll(/共发现\s*(\d+)\s*个错误，已修复\s*(\d+)\s*个/g)];
  const erased=[...audit.matchAll(/已删除\s*(\d+)\s*个对象/g)];
  check(counts.length===1 && counts[0]?.[1]===String(errors) && counts[0][2]==='0' &&
    erased.length===1 && erased[0]?.[1]==='0');
  const ids=[...audit.matchAll(/AcDbBlockReference\(([0-9A-Fa-f]+)\)\s*BTR Id invalid/g)].map(m=>m[1]!.toUpperCase());
  check(errors>=ids.length && isDeepStrictEqual(ids.sort(),targets));
}

// Reconcile the ordinal stream with the actual model observations. E also
// visits subentities and other layouts, which do not consume an observation.
function observations(raw:string[],slots:string[],targets:string[],survey:Map<string,string>,counts:unknown) {
  const missing:string[]=[];
  let slot=0,observation=0;
  function phase(key:'S'|'E') {
    const start=slots[slot++];
    const entities=new Map<string,string>();
    let visited=0,unreadable=0;
    const excluded:Record<string,number>={};
    while (slot<slots.length && visited<=500000) {
      const row=slots[slot++]!;
      if (row===key+':END:'+visited) {
        check(start===(key==='S'?'S:BEGIN:'+visited:'E:BEGIN') && unreadable===targets.length);
        return {entities,summary:{visited,readable:entities.size,unreadable,failures:{ENTGET_NIL:unreadable},excluded}};
      }
      const prefix=key+':'+visited+':';
      visited++;
      check(row.startsWith(prefix));
      const status=row.slice(prefix.length);
      if (status==='OK') {
        const fields=raw[observation++]?.split(':');
        check(fields && fields.length===(key==='S'?3:4) && fields[0]===key);
        const [,id,kind]=fields;
        check(id && kind && /^[1-9A-F][0-9A-F]{0,15}$/.test(id) && !entities.has(id) &&
          !targets.includes(id) && (survey.get(id)??'OTHER')===kind);
        entities.set(id,kind);
      } else if (status==='ENTGET_NIL') {
        check(raw[observation++]==='U:'+row);
        missing.push(row);
        unreadable++;
      } else {
        check(key==='E' && (status==='SUBENTITY' || status==='OTHER_LAYOUT'));
        excluded[status]=(excluded[status]??0)+1;
      }
    }
    throw Error('INVALID_REFERENCE_EVIDENCE');
  }
  const s=phase('S'),e=phase('E');
  check(slot===slots.length && observation===raw.length && s.entities.size && isDeepStrictEqual(s.entities,e.entities));
  check(isDeepStrictEqual(counts,{selection:s.summary,traversal:e.summary}));
  return missing;
}

// Only compare paired ordinals between processes. Numeric ENAME equality
// classes stay local to their own scan.
function pairing(missing:string[],lines:string[],n:number) {
  check(lines[0]==='BOUND' && lines.length===1+2*n);
  const selected=new Map<string,string>(), paired=new Map<string,string>();
  let tail:string|undefined;
  for (const [i,line] of lines.slice(1).entries()) {
    const match=/^([SE]):(0|[1-9]\d{0,5}):(0|[1-9]\d?):([01])$/.exec(line);
    check(match);
    const [,phase,ordinal,token,hit]=match;
    check(ordinal && token && missing[i]===phase+':'+ordinal+':ENTGET_NIL');
    if (i<n) {
      check(phase==='S' && token===String(i));
      selected.set(token,ordinal);
      if (hit==='1') {
        check(!tail);
        tail=token;
      }
    } else {
      check(phase==='E' && selected.has(token) && !paired.has(token) &&
        (token===tail)===(hit==='1') && (i===n)===(token===tail));
      paired.set(token,selected.get(token)+':'+ordinal);
    }
  }
  check(tail && paired.has(tail));
  return {tail,interrupted:paired.get(tail),ordinals:new Set(paired.values())};
}

export async function auditedReferences(io:NativeReceipts,source:string,truncation:unknown,insert:string,
    survey:Map<string,string>) {
  const {work,probe,absent,json,bind,records,bytes}=io;
  const second=join(work,'identity-check');
  const v=verification.parse(await json(join(second,'verification.json')));
  const n=v.matched_identifiers;
  const cut=v.truncation_sha256;
  check(v.source_sha256===source && isDeepStrictEqual(await json(join(work,'truncation.json'),cut),truncation));
  await absent(join(work,'identity-check-failure.json'));
  check(isDeepStrictEqual(await json(join(work,'model-observation-failure.json')),{source,error:'ValueError',retry:false}));
  check(isDeepStrictEqual(await json(join(probe,'dispatch.json')),{source,operation:'MODEL_OBSERVATIONS'}));
  check(isDeepStrictEqual(await json(join(second,'dispatch.json'),v.dispatch_sha256),{
    operation:'VERIFY_UNREADABLE_REFERENCES',source,truncation_sha256:cut,
    initial_identity_sha256:v.initial_identity_sha256,targets_sha256:v.targets_sha256,retry:false,
  }));
  const targets=(await bytes(join(second,'targets.txt'),v.targets_sha256,2048)).toString('latin1').split('\n');
  check(targets.pop()==='' && targets.length===n && new Set(targets).size===n && targets.includes(insert) &&
    targets.every(t=>/^[1-9A-F][0-9A-F]{0,15}$/.test(t) && !survey.has(t)));

  async function scan(folder:string,digest:string) {
    for (const path of ['index.json','summary.json','entity-identity-failure.json']) await absent(join(folder,path));
    await bind(join(folder,'source.dwg'),source,256<<20);
    const report=identity.parse(await json(join(folder,'entity-identity.json'),digest));
    const {identity:i,evidence:e}=report;
    check(report.source_sha256===source && report.truncation_sha256===cut && report.audit.invalid_reference_ids===n &&
      i.paired===n && i.selection_nil===n && i.traversal_nil===n);
    const slots=z.object({...failed,schema:z.literal('cader.native-entity-slots.v1'),ordinal_base:z.literal(0),
      source_sha256:z.literal(source),truncation_sha256:z.literal(cut),status:z.literal('unreadable'),
      evidence:z.record(z.string(),sha),counts:z.unknown(),
    }).parse(await json(join(folder,'entity-slots.json'),e['entity-slots.json']));
    for (const name of ['job.scr','slots.txt','observations.txt','console.log'] as const) check(e[name]===slots.evidence[name]);
    await bind(join(folder,'job.scr'),e['job.scr']);
    const target=await bytes(join(folder,'identity-target.txt'),e['identity-target.txt'],32);
    check(target.toString('latin1').replace(/\r?\n$/,'')===insert);
    const modes=await bytes(join(folder,'identity-audit.txt'),e['identity-audit.txt'],4096);
    check(isDeepStrictEqual(modes.toString('latin1').toLowerCase().split(/\r?\n/),['source.dwg:0:4','source.dwg:0:4','end','']));
    audit((await bytes(join(folder,'console.log'),e['console.log'])).toString('utf16le'),targets,report.audit.errors);
    const read=(name:'observations.txt'|'slots.txt'|'identity.txt')=>records(join(folder,name),e[name]);
    const missing=observations(await read('observations.txt'),await read('slots.txt'),targets,survey,slots.counts);
    return {...pairing(missing,await read('identity.txt'),n),
      slots:e['slots.txt'],observations:e['observations.txt'],errors:report.audit.errors};
  }
  const {tail:initialTail,...first}=await scan(probe,v.initial_identity_sha256);
  const {tail,...next}=await scan(second,v.independent_identity_sha256);
  check(initialTail && isDeepStrictEqual(first,next));
  const matches=await records(join(second,'matches.txt'),v.matches_sha256);
  check(matches.length===n);
  const seen=new Set<string>();
  for (const [i,row] of matches.entries()) {
    const token=row.split(':')[1];
    check(token && row===i+':'+token && /^(0|[1-9]\d?)$/.test(token) && Number(token)<n &&
      !seen.has(token) && (targets[i]===insert)===(token===tail));
    seen.add(token);
  }
  return n;
}
