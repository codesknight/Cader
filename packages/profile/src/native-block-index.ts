import { isDeepStrictEqual } from 'node:util';
import { z } from 'zod';

const kind=z.enum(['LINE','CIRCLE','ARC','TEXT','INSERT','DIMENSION','HATCH','LWPOLYLINE']);
const id=z.string().regex(/^[0-9a-f]{1,16}$/i).refine(v=>!/^[0]+$/.test(v)).transform(v=>v.toUpperCase());
const schema=z.strictObject({
  scope:z.literal('unnamed_definition'),members:z.int().min(1).max(10000),
  types:z.partialRecord(kind,z.int().positive()),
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
  const m=z.object({
    schema:z.literal('cader.engineering.v1'),source:z.object({sha256:z.literal(source)}),
    backing:z.object({file:z.literal('drawing.dxf'),sha256:z.literal(dxf)}),
    verification:z.object({edits:z.literal(0),sha256:z.literal(dxf)}),
    route:z.object({strategy:z.literal('native'),review:z.literal(true),block_index:schema,warnings:z.array(z.string())}),
    drawing:z.object({
      blocks:z.array(z.object({handle:id,name:z.string(),count:z.int().nonnegative(),xref:z.boolean()})),
      entities:z.array(z.object({handle:id,owner:z.string().nullable(),type:z.string(),layout:z.unknown(),
        parent:z.unknown().optional(),editable:z.tuple([])})),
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
  let n=0;
  for (const row of m.drawing.entities) {
    check(!seen.has(row.handle));
    seen.add(row.handle);
    if (row.owner?.toUpperCase()!==block.handle) continue;
    check(row.layout===null && !Object.hasOwn(row,'parent'));
    const key=kind.parse(row.type);
    types[key]=(types[key]??0)+1;
    n++;
  }
  check(n===summary.members && isDeepStrictEqual(types,summary.types));
  return summary;
}
