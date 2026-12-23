import { spawn } from 'node:child_process';
import {assertSourceFrameTargetReport} from './source-geometry-support.js';
import { readFile, mkdir, stat, rename, writeFile } from 'node:fs/promises';
import { resolve, join } from 'node:path';
import { createHash, randomUUID } from 'node:crypto';
import { readReferenceImage } from '@cader/config';
import {runSourceHelper,sourceHelperEnvironment} from './source-helper.js';
import {parseSourceGeometrySupport,type SourceGeometrySupportInput} from './source-geometry-support.js';
export const MAX_REFERENCE_PATH_POINTS = 4096;
export type PixelBox = [
    number,
    number,
    number,
    number
];
export type SourceItem = {
    id: string;
    bounds: PixelBox;
    status: 'proposal';
    group_id?: string;
    owner_point?: [
        number,
        number
    ];
} & ({
    kind: 'path';
    points: [
        number,
        number
    ][];
    closed: boolean;
    pixel_length: number;
    stroke_width?: number;
} | {
    kind: 'text';
    text: string;
    quad: [
        number,
        number
    ][];
    score: number;
    alternatives: {
        text: string;
        score: number;
    }[];
});
export interface SheetHint {
    device_hint?:{kind:string;tag:string;label:PixelBox;score:number};
    bounds: PixelBox;
    ports: {start:[number,number];end:[number,number];branch:boolean;paired:boolean}[];
    rotated: number;
    reused: boolean;
}
export interface ReferenceIndex {
    version: 1;
    source: {
        sha256: string;
        width: number;
        height: number;
    };
    engine: Record<string, unknown> & {sheet_hints?:SheetHint[];
        assembly_hints?:{bounds:PixelBox;kind:'open_contact'|'split_body'}[]};
    tiles: {
        owner: PixelBox;
        view: PixelBox;
    }[];
    items: SourceItem[];
    coverage: Record<string, unknown>;
    semantics: 'not_verified';
    quality_accepted: false;
}
async function localSourceCheck(root: string, workspace: string, runDirectory: string, path: string, input: {
    source: ReferenceIndex['source'];
    [key: string]: unknown;
}, signal: AbortSignal, mode: 'native' | 'paths' | 'gaps' | 'fit-paths' | 'geometry' | 'geometry-observations') {
    const source = await readReferenceImage(workspace, path);
    if (createHash('sha256').update(source.data).digest('hex') !== input.source.sha256)
        throw new Error('REFERENCE_CHANGED_RESELECT_REQUIRED');
    const directory = join(runDirectory, 'source-residuals'), id = randomUUID();
    await mkdir(directory, { recursive: true });
    const native = join(directory, id + '-input.json'), output = join(directory, id + '-result.json'), raw = JSON.stringify(input);
    await writeFile(native, raw, { flag: 'wx' });
    const python = resolve(root, 'cader-mcp/.venv', process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python');
    await runSourceHelper({python,args:['-m',mode==='geometry-observations'||mode==='geometry'?'cader_mcp.source_geometry_fidelity':'cader_mcp.source_residual',path,native,output,...mode==='paths'?['--path-support']:mode==='gaps'?['--propose-gaps']:mode==='fit-paths'?['--fit-paths']:[]],root,signal,diagnostic:join(directory,id+'-failure.json'),metadata:{mode,source_sha256:input.source.sha256,input_sha256:createHash('sha256').update(raw).digest('hex')}});
    const report = JSON.parse(await readFile(output, 'utf8'));
    if (report.source_sha256 !== input.source.sha256 || report.input_sha256 !== createHash('sha256').update(raw).digest('hex') || report.quality_accepted !== false || report.semantics !== 'not_verified')
        throw new Error('SOURCE_RESIDUAL_REPORT_BINDING_INVALID');
    const again = await readReferenceImage(workspace, path);
    if (createHash('sha256').update(again.data).digest('hex') !== input.source.sha256)
        throw new Error('REFERENCE_CHANGED_RESELECT_REQUIRED');
    return { report, path: output };
}
export async function compareSourceNative(root: string, workspace: string, runDirectory: string, path: string, input: {
    frame_completion?:import('./source-geometry-support.js').SourceFrameTargetInput;
    source: ReferenceIndex['source'];
    snapshot_sha256: string;
    document: unknown;
    entities: Record<string, any>[];
    verified_text_entity_ids: number[];
    annotation_bounds?:PixelBox[];
    verified_source_text_bounds?:{entity_id:number;bounds:PixelBox}[];
    gap_scope?:{boxes:PixelBox[];evidence_sha256:string};
}, signal: AbortSignal) {
    const value = await localSourceCheck(root, workspace, runDirectory, path, input, signal, 'native'), report = value.report;
    if (report.snapshot_sha256 !== input.snapshot_sha256 || JSON.stringify(report.document) !== JSON.stringify(input.document) || typeof report.geometry_residual_clear !== 'boolean' || !Array.isArray(report.missing) || !Array.isArray(report.extra))
        throw new Error('SOURCE_RESIDUAL_REPORT_BINDING_INVALID');
    if(input.frame_completion){assertSourceFrameTargetReport(report.frame_completion,input.frame_completion,input.source);if(!report.frame_completion.eligible)throw Error('SOURCE_FRAME_TARGET_STALE');}
    else if(report.frame_completion!==undefined)throw Error('SOURCE_FRAME_TARGET_UNREQUESTED');
    return value;
}
export async function checkSourcePaths(root: string, workspace: string, runDirectory: string, path: string, index: ReferenceIndex, items: SourceItem[], signal: AbortSignal) {
    const value = await localSourceCheck(root, workspace, runDirectory, path, { source: index.source, items }, signal, 'paths'), report = value.report;
    if (report.method !== 'independent-source-raster-support/1' || !Array.isArray(report.checks) || report.checks.length !== items.length || new Set(report.checks.map((c: any) => c.id)).size !== items.length || report.checks.some((c: any) => !items.some(i => i.id === c.id) || typeof c.source_supported !== 'boolean' || !Number.isSafeInteger(c.unexplained_pixels)))
        throw new Error('SOURCE_SUPPORT_REPORT_BINDING_INVALID');
    return value;
}
export function retainsSourceAnchors(item:SourceItem,proposal:{points:number[][];closed:boolean}){
 if(item.kind!=='path'||proposal.closed!==item.closed)return false;
 let cursor=0;
 for(const anchor of item.points){
  while(cursor<proposal.points.length&&!proposal.points[cursor]!.every((n,i)=>Math.abs(n-anchor[i]!)<=1e-6))cursor++;
  if(cursor++>=proposal.points.length)return false;
 }
 return true;
}
/** Source-pixel chord proposals have a different, strictly bounded invariant.
 * Independent source support/review still runs before any Native dispatch. */
export function sourceChordPreservesScope(item:SourceItem,proposal:{points:number[][];closed:boolean;stroke_width:number}){
 if(item.kind!=='path'||item.closed||proposal.closed||item.points.length<2||proposal.points.length!==2||!Number.isFinite(proposal.stroke_width)||proposal.stroke_width<.25||proposal.stroke_width>20)return false;
 const first=item.points[0]!,last=item.points.at(-1)!;
 if(!proposal.points.every((p,i)=>p.length===2&&p.every((v,j)=>Number.isFinite(v)&&Math.abs(v-(i?last:first)[j]!)<=1e-6)))return false;
 const dx=last[0]-first[0],dy=last[1]-first[1],length=Math.hypot(dx,dy);if(length<4)return false;
 let previous=-Infinity,deviation=0;
 for(const [x,y]of item.points){const t=((x-first[0])*dx+(y-first[1])*dy)/length**2,d=Math.hypot(x-first[0]-t*dx,y-first[1]-t*dy);if(!Number.isFinite(t)||!Number.isFinite(d)||t<-.01||t>1.01||t<previous-.01||d>1.25+1e-9)return false;previous=t;deviation=Math.max(deviation,d);}
 return deviation>=.35||Math.abs(proposal.stroke_width-(item.stroke_width??1))>(item.stroke_width??1)*.2;
}
export async function fitSourcePaths(root:string,workspace:string,runDirectory:string,path:string,index:ReferenceIndex,items:SourceItem[],signal:AbortSignal){
    const value=await localSourceCheck(root,workspace,runDirectory,path,{source:index.source,items:items.map(i=>({...i,stroke_width:i.kind==='path'?i.stroke_width??1:undefined}))},signal,'fit-paths'),r=value.report;
    const rows=[...r.proposals??[],...r.unavailable??[]];
    if(r.method!=='source-curve-candidate/1'||!Array.isArray(r.proposals)||!Array.isArray(r.unavailable)||rows.length!==items.length||new Set(rows.map((row:any)=>row.id)).size!==items.length||rows.some((row:any)=>!items.some(i=>i.id===row.id))||r.proposals.some((row:any)=>!Array.isArray(row.path?.points)||row.path.points.length<(row.fit_method==='source-ink-chord/1'?2:3)||row.path.points.length>256||row.path.points.some((p:any)=>!Array.isArray(p)||p.length!==2||p.some((v:unknown)=>typeof v!=='number'||!Number.isFinite(v)))||typeof row.path.closed!=='boolean'||!Number.isFinite(row.path.stroke_width)||row.source_support?.id!==row.id||row.source_support?.source_supported!==true))throw Error('SOURCE_CURVE_REPORT_INVALID');
    if(r.proposals.some((row:any)=>row.fit_method==='source-ink-chord/1'?!sourceChordPreservesScope(items.find(i=>i.id===row.id)!,row.path):!retainsSourceAnchors(items.find(i=>i.id===row.id)!,row.path)||row.fit_method!==undefined&&!['ordered-arc-densification/1','source-connected-stroke/1'].includes(row.fit_method)))throw Error('SOURCE_CURVE_ANCHORS_CHANGED');
    return value as {path:string;report:{method:'source-curve-candidate/1';source_sha256:string;proposals:{id:string;path:{points:[number,number][];closed:boolean;stroke_width:number};fit_method?:'ordered-arc-densification/1'|'source-connected-stroke/1'|'source-ink-chord/1';source_support:unknown}[];unavailable:{id:string;reason:string}[];quality_accepted:false}};
}
export async function proposeSourceGaps(root:string,workspace:string,runDirectory:string,path:string,index:ReferenceIndex,input:Parameters<typeof compareSourceNative>[4],signal:AbortSignal){
 if(input.gap_scope&&(!/^[a-f0-9]{64}$/.test(input.gap_scope.evidence_sha256)||!input.gap_scope.boxes.length||input.gap_scope.boxes.length>64||input.gap_scope.boxes.some(b=>b.length!==4||b.some(n=>!Number.isSafeInteger(n))||b[0]<0||b[1]<0||b[2]>index.source.width||b[3]>index.source.height||b[2]<=b[0]||b[3]<=b[1]||Math.max(b[2]-b[0],b[3]-b[1])>512)))throw Error('SOURCE_GAP_SCOPE_INVALID');
 const value=await localSourceCheck(root,workspace,runDirectory,path,{...input,excluded_source_text_bounds:index.items.filter(i=>i.kind==='text').map(i=>i.bounds)},signal,'gaps'),r=value.report;
 if(r.method!=='independent-source-contrast-gaps/1'||r.snapshot_sha256!==input.snapshot_sha256||JSON.stringify(r.document)!==JSON.stringify(input.document)||!Array.isArray(r.proposals)||r.proposals.length>2048||!Number.isSafeInteger(r.remaining_proposals)||r.remaining_proposals<0)throw Error('SOURCE_GAP_REPORT_INVALID');
 if(r.proposals.length)r.proposals=parseReferenceIndex({...index,items:r.proposals},index.source).items;
 if(input.gap_scope&&(JSON.stringify(r.gap_scope)!==JSON.stringify(input.gap_scope)||r.proposals.some((p:SourceItem)=>p.kind!=='path'||p.points.some(([x,y])=>!input.gap_scope!.boxes.some(([l,t,a,b])=>x>=l&&x<a&&y>=t&&y<b)))))throw Error('SOURCE_GAP_SCOPE_BINDING_INVALID');
 return value as {path:string;report:{source_sha256:string;snapshot_sha256:string;document:unknown;method:string;input_sha256:string;proposals:SourceItem[];remaining_proposals:number;quality_accepted:false;semantics:'not_verified'}};
}
export function parseReferenceIndex(value: unknown, source: {
    sha256: string;
    width: number;
    height: number;
}): ReferenceIndex {
    const v = value as ReferenceIndex;
    if (v?.version !== 1 || v.source?.sha256 !== source.sha256 || v.source?.width !== source.width || v.source?.height !== source.height || v.quality_accepted !== false || v.semantics !== 'not_verified' || v.engine?.coordinate_system !== 'original-pixels-top-left-y-down' || !Array.isArray(v.tiles) || v.tiles.length < 2 || v.tiles.length > 64 || !Array.isArray(v.items) || !v.items.length || v.items.length > 20000)
        throw new Error('SOURCE_INDEX_INVALID');
    let area = 0;
    const box = (b: number[]) => Array.isArray(b) && b.length === 4 && b.every(Number.isFinite) && b[0]! >= 0 && b[1]! >= 0 && b[2]! <= source.width && b[3]! <= source.height && b[0]! < b[2]! && b[1]! < b[3]!;
    if(v.engine.annotation_blocks!==undefined&&(!Array.isArray(v.engine.annotation_blocks)||v.engine.annotation_blocks.some((b:any)=>!box(b?.bounds))))throw new Error('SOURCE_INDEX_ANNOTATION_BOUNDS_INVALID');
    const hints=v.engine.sheet_hints;
    const groups=v.engine.assembly_hints;
    if(groups!==undefined&&(!Array.isArray(groups)||groups.length>512||groups.some(h=>
        !box(h?.bounds)||!h.bounds.every(Number.isSafeInteger)||
        (h.kind!=='open_contact'&&h.kind!=='split_body'))))
        throw new Error('SOURCE_INDEX_ASSEMBLY_HINT_INVALID');
    const pixel=(p:[number,number])=>Array.isArray(p)&&p.length===2&&p.every(Number.isSafeInteger)&&
        p[0]>=0&&p[0]<source.width&&p[1]>=0&&p[1]<source.height;
    if(hints!==undefined&&(!Array.isArray(hints)||hints.length>1024||hints.some(h=>{
        const d=h?.device_hint;
        if(d!==undefined&&(!d||typeof d.tag!=='string'||!/^\d{0,3}(?:QF|KA|KM|XT|X|KT|FU|HL|SB)\d{1,5}(?:[.:-]\d{1,4})?$/.test(d.tag)||
            !['breaker','relay','contactor','terminal','time_relay','fuse','indicator','button'].includes(d.kind)||
            !box(d.label)||!Number.isFinite(d.score)||d.score<0.9||d.score>1))return true;
        if(!box(h?.bounds)||!h.bounds.every(Number.isSafeInteger)||typeof h.reused!=='boolean'||
            ![0,90,180,270].includes(h.rotated)||(!h.reused&&h.rotated!==0)||
            !Array.isArray(h.ports)||!h.ports.length||h.ports.length>8)return true;
        const [l,t,r,b]=h.bounds;
        return h.ports.some(p=>{
            if(!pixel(p?.start)||!pixel(p.end)||typeof p.branch!=='boolean'||typeof p.paired!=='boolean'||
                (p.branch&&p.paired))return true;
            const [x,y]=p.start,[u,w]=p.end;
            return !(x>=l&&x<r&&y>=t&&y<b&&(
                (x===u&&((y===t&&w<y)||(y===b-1&&w>y)))||
                (y===w&&((x===l&&u<x)||(x===r-1&&u>x)))));
        });
    })))throw new Error('SOURCE_INDEX_SHEET_HINT_INVALID');
    for (const [i, t] of v.tiles.entries()) {
        if (!box(t.owner) || !box(t.view) || t.view[0] > t.owner[0] || t.view[1] > t.owner[1] || t.view[2] < t.owner[2] || t.view[3] < t.owner[3] || v.tiles.slice(0, i).some(p => Math.min(p.owner[2], t.owner[2]) > Math.max(p.owner[0], t.owner[0]) && Math.min(p.owner[3], t.owner[3]) > Math.max(p.owner[1], t.owner[1])))
            throw new Error('SOURCE_INDEX_TILE_OWNERSHIP_INVALID');
        area += (t.owner[2] - t.owner[0]) * (t.owner[3] - t.owner[1]);
    }
    if (area !== source.width * source.height)
        throw new Error('SOURCE_INDEX_TILE_COVERAGE_INCOMPLETE');
    const ids = new Set<string>();
    const point = (p: number[]) => Array.isArray(p) && p.length === 2 && p.every((n, i) => Number.isFinite(n) && n >= 0 && n < (i ? source.height : source.width));
    for (const item of v.items) {
        if (!item || !/^\w{1,64}$/.test(item.id) || ids.has(item.id) || item.status !== 'proposal' || !Array.isArray(item.bounds) || item.bounds.length !== 4 || !point(item.bounds.slice(0, 2)) || !point(item.bounds.slice(2)) || item.bounds[0] > item.bounds[2] || item.bounds[1] > item.bounds[3])
            throw new Error('SOURCE_INDEX_ITEM_INVALID');
        ids.add(item.id);
        if (item.group_id !== undefined && !/^\w{1,64}$/.test(item.group_id) || item.owner_point !== undefined && !point(item.owner_point))
            throw new Error('SOURCE_INDEX_GROUP_INVALID');
        if (item.kind === 'path') {
            if (typeof item.closed !== 'boolean' || !Array.isArray(item.points) || item.points.length < (item.closed ? 3 : 2) || item.points.length > MAX_REFERENCE_PATH_POINTS || !item.points.every(point) || !Number.isFinite(item.pixel_length) || item.pixel_length <= 0 || item.stroke_width !== undefined && (!Number.isFinite(item.stroke_width) || item.stroke_width <= 0))
                throw new Error('SOURCE_INDEX_PATH_INVALID');
        }
        else if (item.kind === 'text') {
            if (typeof item.text !== 'string' || !item.text.trim() || item.text.length > 1024 || !Number.isFinite(item.score) || item.score < 0 || item.score > 1 || !Array.isArray(item.quad) || item.quad.length !== 4 || !item.quad.every(point) || !Array.isArray(item.alternatives) || item.alternatives.some(a => typeof a.text !== 'string' || !a.text.trim() || a.text.length > 1024 || !Number.isFinite(a.score) || a.score < 0 || a.score > 1))
                throw new Error('SOURCE_INDEX_TEXT_INVALID');
        }
        else
            throw new Error('SOURCE_INDEX_ITEM_KIND_INVALID');
    }
    return structuredClone(v);
}
/** Fixed local read-only helper, never an Agent shell or remote image upload.
 * Optional dependencies are installed explicitly; startup never installs them. */
export async function indexReferenceSource(root: string, workspace: string, path: string, signal?: AbortSignal, emit: (event: {
    type: string;
    [key: string]: unknown;
}) => void = () => { }) {
    const source = await readReferenceImage(workspace, path), fingerprint = { sha256: createHash('sha256').update(source.data).digest('hex'), width: source.width, height: source.height };
    const python = resolve(root, 'cader-mcp/.venv', process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python');
    if (!await stat(python).catch(() => null))
        return { available: false as const, reason: 'SOURCE_INDEX_ENVIRONMENT_UNAVAILABLE' };
    const directory = resolve(root, '.cader/cache/source-index/v14', fingerprint.sha256), cached = join(directory, 'index.json');
    try {
        const value = parseReferenceIndex(JSON.parse(await readFile(cached, 'utf8')), fingerprint);
        emit({ type: 'source.index_loaded', cached: true, source_sha256: fingerprint.sha256, items: value.items.length });
        return { available: true as const, index: value, path: cached };
    }
    catch { /* Incomplete/untrusted caches never authorize writes. */ }
    await mkdir(directory, { recursive: true });
    const pending = join(directory, 'index-' + randomUUID() + '.json');
    const environment = sourceHelperEnvironment();
    let stderr = '', stdout = '';
    const exit = await new Promise<number>((accept, reject) => {
        const child = spawn(python, ['-m', 'cader_mcp.source_index', path, pending], { cwd: root, env: environment, windowsHide: true, signal, stdio: ['ignore', 'pipe', 'pipe'] });
        child.stdout.on('data', chunk => { stdout += String(chunk); let newline: number; while ((newline = stdout.indexOf('\n')) >= 0) {
            const line = stdout.slice(0, newline);
            stdout = stdout.slice(newline + 1);
            try {
                const item = JSON.parse(line);
                if (item.stage === 'ocr')
                    emit({ type: 'source.index_progress', tile: item.tile, tiles: item.tiles });
            }
            catch { /* library log, not model authority */ }
        } });
        child.stderr.on('data', chunk => { stderr = (stderr + String(chunk)).slice(-8000); });
        child.on('error', reject);
        child.on('close', code => accept(code ?? 1));
    });
    if (exit !== 0) {
        const reason = /No module named|ModuleNotFoundError/.test(stderr) ? 'SOURCE_INDEX_DEPENDENCIES_UNAVAILABLE' : /REQUIRES_LINE_ART/.test(stderr) ? 'SOURCE_INDEX_NOT_LINE_ART' : 'SOURCE_INDEX_FAILED';
        await writeFile(join(directory, 'failure-' + randomUUID() + '.json'), JSON.stringify({ reason, exit }), { flag: 'wx' });
        return { available: false as const, reason };
    }
    const value = parseReferenceIndex(JSON.parse(await readFile(pending, 'utf8')), fingerprint);
    const again = await readReferenceImage(workspace, path);
    if (createHash('sha256').update(again.data).digest('hex') !== fingerprint.sha256)
        throw new Error('REFERENCE_CHANGED_RESELECT_REQUIRED');
    await rename(pending, cached);
    emit({ type: 'source.index_loaded', cached: false, source_sha256: fingerprint.sha256, items: value.items.length });
    return { available: true as const, index: value, path: cached };
}


export async function checkSourceGeometry(root:string,workspace:string,runDirectory:string,path:string,input:SourceGeometrySupportInput,signal:AbortSignal){
 const result=await localSourceCheck(root,workspace,runDirectory,path,{...input},signal,input.observations_only?'geometry-observations':'geometry');if(!input.observations_only&&!result.report.ink_fidelity)throw Error('SOURCE_GEOMETRY_FIDELITY_REQUIRED');return {path:result.path,report:parseSourceGeometrySupport(result.report,input)};
}
