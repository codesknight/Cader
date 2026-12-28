import { isDeepStrictEqual } from 'node:util';
import { z } from 'zod';

const kind=z.enum(['LINE','CIRCLE','ARC','TEXT','INSERT','DIMENSION','HATCH','LWPOLYLINE','POINT']);
const id=z.string().regex(/^[0-9a-f]{1,16}$/i).refine(v=>!/^[0]+$/.test(v)).transform(v=>v.toUpperCase());
const point=z.tuple([z.number(),z.number(),z.number()]);
const linked=z.strictObject({
  inserts:z.int().positive(),attributes:z.int().positive(),seqends:z.int().positive(),
  seqend_owner:z.literal('insert_in_source_block_record_on_load'),
});
const schema=z.strictObject({
  scope:z.literal('unnamed_definition'),members:z.int().min(1).max(10000),
  types:z.partialRecord(kind,z.int().positive()),
  linked:linked.optional(),
  review_only:z.literal(true),write_authorized:z.literal(false),complete_database:z.literal(false),
});
export type BlockIndex=z.infer<typeof schema>;

function check(ok:unknown):asserts ok {
  if (!ok) throw Error('INVALID_BLOCK_INDEX');
}

// Validate the local model's membership. The summary is safe to show in the
// terminal. Only the private model retains original entity and owner handles.
export function validateBlockIndex(value:unknown, model:unknown, route:unknown,
    source:string, dxf:string, count:number) {
  const summary=schema.parse(value);
  if (summary.linked) {
    const {inserts,attributes,seqends}=summary.linked;
    check(inserts===seqends && inserts<=(summary.types.INSERT??0) && attributes>=inserts &&
      summary.members+attributes+seqends<=10000);
  }
  const m=z.object({
    schema:z.literal('cader.engineering.v1'),source:z.object({sha256:z.literal(source)}),
    backing:z.object({file:z.literal('drawing.dxf'),sha256:z.literal(dxf)}),
    verification:z.object({edits:z.literal(0),sha256:z.literal(dxf)}),
    route:z.object({strategy:z.literal('native'),review:z.literal(true),block_index:schema,warnings:z.array(z.string())}),
    drawing:z.object({
      blocks:z.array(z.object({handle:id,name:z.string(),count:z.int().nonnegative(),xref:z.boolean()})),
      entities:z.array(z.object({handle:id,owner:z.string().nullable(),type:z.string(),layout:z.unknown(),
        parent:id.optional(),geometry:z.unknown().optional(),anchor:z.unknown().optional(),editable:z.tuple([])})),
    }),
  }).parse(model);
  check(isDeepStrictEqual(m.route.block_index,summary) && isDeepStrictEqual((model as {route:unknown}).route,route));
  check(m.route.warnings.includes('unnamed_block_index_only'));
  const blocks=m.drawing.blocks.filter(b=>!b.name.trim());
  const block=blocks[0];
  check(blocks.length===1 && block && block.name==='' && !block.xref && block.count===summary.members);
  const seen=new Set(m.drawing.blocks.map(b=>b.handle));
  check(seen.size===m.drawing.blocks.length && count===m.drawing.entities.length);
  const types:Partial<Record<z.infer<typeof kind>,number>>={};
  const direct=new Set<string>();
  const children=new Set<string>();
  let inserts=0;
  const rows=m.drawing.entities;
  for (const [i,row] of rows.entries()) {
    check(!seen.has(row.handle));
    seen.add(row.handle);
    if (row.owner?.toUpperCase()!==block.handle) continue;
    check(row.layout===null && !Object.hasOwn(row,'parent'));
    direct.add(row.handle);
    const key=kind.parse(row.type);
    types[key]=(types[key]??0)+1;
    if (key==='POINT') {
      const {location}=z.object({location:point}).parse(row.geometry);
      check(isDeepStrictEqual(location,point.parse(row.anchor)));
    }
    if (key==='INSERT') {
      const {attributes}=z.object({attributes:z.array(id).max(10000)}).parse(row.geometry);
      if (attributes.length) inserts++;
      for (const [offset,handle] of attributes.entries()) {
        const child=rows[i+offset+1];
        check(child && child.handle===handle && !children.has(handle) && child.type==='ATTRIB' &&
          child.layout===null && child.parent===row.handle && child.owner?.toUpperCase()===row.handle);
        children.add(handle);
      }
    }
  }
  // A child might precede its owner in a tampered model. Reject unlisted
  // children even if the claimed counts and all listed rows still agree.
  for (const row of rows) {
    if (direct.has(row.parent??'') || direct.has(row.owner?.toUpperCase()??'')) check(children.has(row.handle));
  }
  check(inserts===(summary.linked?.inserts??0) && children.size===(summary.linked?.attributes??0));
  check(direct.size===summary.members && isDeepStrictEqual(types,summary.types));
  return summary;
}
