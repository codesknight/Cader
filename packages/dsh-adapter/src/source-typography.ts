import { readFile, writeFile } from 'node:fs/promises';
import { resolve, join } from 'node:path';
import { createHash, randomUUID } from 'node:crypto';
import { readReferenceImage } from '@cader/config';
import { runSourceHelper } from './source-helper.js';

export interface SourceCutInkDiagnostic {
  contract: 'source-cut-ink-boundary/1'; coordinate_system: 'original-source-pixels';
  connectivity: 8; max_halo_pixels: 3; cut_component_count: number; cut_foreground_pixels: number; sample_limit: 16;
  boundary_contacts: {side: 'top' | 'right' | 'bottom' | 'left'; count: number; samples: number[][]; truncated: boolean}[];
  source_approved: false; quality_accepted: false;
}
export interface SourceInkProposal {
  id: string; original_bounds: number[]; ink_bounds: number[] | null; rotation: number;
  status: 'clear' | 'uncertain'; reason: string; rectangle_sha256: string; foreground_pixels: number;
  cut_ink_diagnostic?: SourceCutInkDiagnostic;
  completion_hypothesis?: {contract:'source-component-box-hypothesis/1';bounds:number[];ink_bounds:number[];max_expansion_pixels:8;source_approved:false;quality_accepted:false};
}
export interface SourceTypographyReport {
  contract: 'cader-source-typography/1'; source_sha256: string; method: 'isolated-ocr-ink-bounds/1'; items: SourceInkProposal[];
}
function exactKeys(value: unknown, keys: string[]): boolean {
  return Boolean(value && typeof value === 'object' && !Array.isArray(value) &&
    JSON.stringify(Object.keys(value).sort()) === JSON.stringify([...keys].sort()));
}
function validCutDiagnostic(row: SourceInkProposal): boolean {
  const d = row.cut_ink_diagnostic, b = row.original_bounds;
  if (row.status !== 'uncertain' || row.reason !== 'CUT_CONNECTED_INK_OR_EMPTY' || !d ||
    !exactKeys(d, ['contract','coordinate_system','connectivity','max_halo_pixels','cut_component_count','cut_foreground_pixels','sample_limit','boundary_contacts','source_approved','quality_accepted']) ||
    d.contract !== 'source-cut-ink-boundary/1' || d.coordinate_system !== 'original-source-pixels' ||
    d.connectivity !== 8 || d.max_halo_pixels !== 3 || d.sample_limit !== 16 ||
    d.source_approved !== false || d.quality_accepted !== false ||
    b.length !== 4 || !b.every(Number.isSafeInteger) || b[0]! < 0 || b[1]! < 0 || b[2]! <= b[0]! || b[3]! <= b[1]! ||
    !Number.isSafeInteger(d.cut_component_count) || d.cut_component_count < 1 ||
    !Number.isSafeInteger(d.cut_foreground_pixels) || d.cut_foreground_pixels < d.cut_component_count ||
    d.cut_foreground_pixels > Math.min(row.foreground_pixels, (b[2]! - b[0]!) * (b[3]! - b[1]!)) ||
    !Array.isArray(d.boundary_contacts) || d.boundary_contacts.length !== 4) return false;
  const sides = ['top','right','bottom','left'];
  return d.boundary_contacts.some(c => c?.count > 0) && d.boundary_contacts.every((c, i) => {
    if (!exactKeys(c, ['side','count','samples','truncated']) || c.side !== sides[i] ||
      !Number.isSafeInteger(c.count) || c.count < 0 ||
      c.count > Math.min(d.cut_foreground_pixels, i % 2 === 0 ? b[2]! - b[0]! : b[3]! - b[1]!) ||
      !Array.isArray(c.samples) || c.samples.length !== Math.min(c.count, 16) || c.truncated !== (c.count > 16)) return false;
    return new Set(c.samples.map(p => JSON.stringify(p))).size === c.samples.length && c.samples.every(p =>
      Array.isArray(p) && p.length === 2 && p.every(Number.isSafeInteger) &&
      p[0]! >= b[0]! && p[0]! < b[2]! && p[1]! >= b[1]! && p[1]! < b[3]! &&
      (i === 0 ? p[1] === b[1] : i === 1 ? p[0] === b[2]! - 1 : i === 2 ? p[1] === b[3]! - 1 : p[0] === b[0]));
  });
}
export function parseSourceTypography(value: unknown, source: string, requested: {id: string; bounds: number[]; rotation: number}[]): SourceTypographyReport {
  const v = value as SourceTypographyReport;
  if (v?.contract !== 'cader-source-typography/1' || v.source_sha256 !== source || v.method !== 'isolated-ocr-ink-bounds/1' || !Array.isArray(v.items) || v.items.length !== requested.length || new Set(v.items.map(i => i.id)).size !== requested.length) throw Error('SOURCE_TEXT_INK_REPORT_INVALID');
  for (const row of v.items) {
    const item = requested.find(i => i.id === row.id), b = row.ink_bounds;
    if (!item || JSON.stringify(item.bounds) !== JSON.stringify(row.original_bounds) || row.rotation !== item.rotation || !/^[a-f0-9]{64}$/.test(row.rectangle_sha256) || !Number.isSafeInteger(row.foreground_pixels) || row.foreground_pixels < 0 || !['clear', 'uncertain'].includes(row.status)) throw Error('SOURCE_TEXT_INK_BINDING_INVALID');
    if (row.status === 'clear' && (!Array.isArray(b) || b.length !== 4 || !b.every(Number.isSafeInteger) || b[0]! < item.bounds[0]! || b[1]! < item.bounds[1]! || b[2]! > item.bounds[2]! || b[3]! > item.bounds[3]! || b[0]! >= b[2]! || b[1]! >= b[3]! || row.foreground_pixels < 3) || row.status === 'uncertain' && b !== null) throw Error('SOURCE_TEXT_INK_BOUNDS_INVALID');
    if(row.cut_ink_diagnostic!==undefined&&!validCutDiagnostic(row))throw Error('SOURCE_TEXT_CUT_DIAGNOSTIC_INVALID');
    if(row.completion_hypothesis!==undefined){const h=row.completion_hypothesis,c=h?.bounds,k=h?.ink_bounds,o=item.bounds;
      if(row.status!=='uncertain'||!h||h.contract!=='source-component-box-hypothesis/1'||h.max_expansion_pixels!==8||h.source_approved!==false||h.quality_accepted!==false||!Array.isArray(c)||c.length!==4||!c.every(Number.isSafeInteger)||c[0]!<0||c[1]!<0||c[0]!>o[0]!||c[1]!>o[1]!||c[2]!<o[2]!||c[3]!<o[3]!||c.some((n,i)=>Math.abs(n-o[i]!)>8)||JSON.stringify(c)===JSON.stringify(o)||Math.max(c[2]!-c[0]!,c[3]!-c[1]!)>512||!Array.isArray(k)||k.length!==4||!k.every(Number.isSafeInteger)||k[0]!<c[0]!||k[1]!<c[1]!||k[2]!>c[2]!||k[3]!>c[3]!||k[0]!>=k[2]!||k[1]!>=k[3]!)throw Error('SOURCE_TEXT_COMPLETION_HYPOTHESIS_INVALID');
    }
  }
  return structuredClone(v);
}
export async function inspectSourceTypography(options: {root: string; workspace: string; runDirectory: string}, path: string, source: string, items: {id: string; bounds: number[]; rotation: number}[], signal: AbortSignal) {
  if(items.length>128){const results:SourceTypographyReport[]=[];for(let offset=0;offset<items.length;offset+=128)results.push(await inspectSourceTypography(options,path,source,items.slice(offset,offset+128),signal));return parseSourceTypography({contract:'cader-source-typography/1',source_sha256:source,method:'isolated-ocr-ink-bounds/1',items:results.flatMap(r=>r.items)},source,items);}
  const image = await readReferenceImage(options.workspace, path);
  if (createHash('sha256').update(image.data).digest('hex') !== source) throw Error('SOURCE_TEXT_INK_IMAGE_CHANGED');
  const id = randomUUID(), input = join(options.runDirectory, `text-ink-${id}.input.json`), output = join(options.runDirectory, `text-ink-${id}.json`);
  await writeFile(input, JSON.stringify({source_path: path, source_sha256: source, items}), {flag: 'wx'});
  const python = resolve(options.root, 'cader-mcp/.venv', process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python');
  await runSourceHelper({python, args: ['-m', 'cader_mcp.source_typography_completion', input, output], root: options.root, signal, diagnostic: output+'.diagnostic', metadata: {source_sha256: source, item_count: items.length}});
  const after=await readReferenceImage(options.workspace,path);if(createHash('sha256').update(after.data).digest('hex')!==source)throw Error('SOURCE_TEXT_INK_IMAGE_CHANGED');
  return parseSourceTypography(JSON.parse(await readFile(output, 'utf8')), source, items);
}
