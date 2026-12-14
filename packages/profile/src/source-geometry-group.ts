import type { PixelBox, ReferenceIndex, SourceItem, SourceGeometryPort } from '@cader/dsh-adapter';
import {MAX_REFERENCE_PATH_POINTS} from '@cader/dsh-adapter';
import type { SourceState, SourceWorklist } from './source-worklist.js';
import { assertSourceWorklist, sourceDigest, sourceItemOwner } from './source-worklist.js';
import { effectiveSourcePath } from './source-path-refinement.js';
import { splitSourceGeometry, sourceExteriorSegments } from './source-geometry-clip.js';
import { sourceGeometryBounds } from './source-geometry-primitives.js';
type Path = Extract<SourceItem, {
    kind: 'path';
}>;
export interface SourceGeometryRepairScope {
    tile: number;
    crop: {
        left: number;
        top: number;
        width: number;
        height: number;
    };
    source_ids: readonly string[];
}
export interface SourceGeometryGroup {
    contract: 'source-geometry-group/1';
    source_sha256: string;
    parent_index_sha256: string;
    bounds: PixelBox;
    effect_bounds: PixelBox;
    owner: number;
    group_ref: string;
    prior: {
        item: Path;
        effective: Path;
        state: SourceState;
    }[];
    outside: {
        parent_id: string;
        target: Path;
    }[];
    protected_ports: SourceGeometryPort[];
    exterior_certificate: {
        before_sha256: string;
        after_sha256: string;
        equivalent: true;
    };
    quality_accepted: false;
}
const overlaps = (a: PixelBox, b: PixelBox) => a[0] < b[2] && a[2] > b[0] && a[1] < b[3] && a[3] > b[1];
/** Read-only complete membership. Administrative ownership may differ for a
 * crossing path; only its part in this perceived ROI may change. The full
 * exterior becomes explicit preserved targets, never silently discarded. */
export function sourceGeometryGroup(index: ReferenceIndex, work: SourceWorklist, bounds: PixelBox, scope: SourceGeometryRepairScope): SourceGeometryGroup {
    assertSourceWorklist(index, work);
    const view = index.tiles[scope.tile]?.view, c = scope.crop;
    if (!view || !Array.isArray(bounds) || bounds.length !== 4 || !bounds.every(Number.isSafeInteger) || bounds[2] <= bounds[0] || bounds[3] <= bounds[1] || Math.max(bounds[2] - bounds[0], bounds[3] - bounds[1]) > 480)
        throw Error('SOURCE_GEOMETRY_GROUP_SCOPE');
    const effect: PixelBox = [bounds[0] - 14, bounds[1] - 14, bounds[2] + 14, bounds[3] + 14];
    if (effect[0] < Math.max(0, view[0]) || effect[1] < Math.max(0, view[1]) || effect[2] >= Math.min(index.source.width, view[2]) || effect[3] >= Math.min(index.source.height, view[3]) || !overlaps(bounds, [c.left, c.top, c.left + c.width, c.top + c.height]))
        throw Error('SOURCE_GEOMETRY_OUTSIDE_PERCEPTION');
    if (work.active_batch || work.pending_source_label || work.pending_source_geometry || Object.values(work.items).some(s => s.status === 'unknown' || s.pending_path_revision))
        throw Error('SOURCE_GEOMETRY_TRANSACTION_BUSY');
    if (index.items.some(i => i.kind === 'text' && overlaps(i.bounds, bounds)))
        throw Error('SOURCE_GEOMETRY_LITERAL_TEXT_PROTECTED');
    const prior: SourceGeometryGroup['prior'] = [], outside: SourceGeometryGroup['outside'] = [];
    const before: ReturnType<typeof sourceExteriorSegments> = [], after: ReturnType<typeof sourceExteriorSegments> = [];
    for (const item of index.items) {
        if (item.kind !== 'path')
            continue;
        const state = work.items[item.id]!, effective = effectiveSourcePath(index, item, state), split = splitSourceGeometry({ ...effective, stroke_width: effective.stroke_width ?? 1 }, bounds);
        if (!split.intersects)
            continue;
        if (!['committed', 'verified'].includes(state.status) || state.entity_ids.length !== 1 || !state.operation_ids.length)
            throw Error('SOURCE_GEOMETRY_OWNED_NATIVE_REQUIRED');
        prior.push({ item: structuredClone(item), effective: structuredClone(effective), state: structuredClone(state) });
        const owner = sourceItemOwner(index, item), point = item.owner_point ?? [(index.tiles[owner]!.owner[0] + index.tiles[owner]!.owner[2]) / 2, (index.tiles[owner]!.owner[1] + index.tiles[owner]!.owner[3]) / 2];
        for (const [n, path] of split.outside.entries()) {
            // This is an exact compiler-preserved historical fragment, not a
            // model-authored primitive. Keep its original joins/closure under
            // the existing reference-index bound; proposal limits stay 256.
            if (path.points.length > MAX_REFERENCE_PATH_POINTS)
                throw Error('SOURCE_GEOMETRY_EXTERIOR_CAPACITY');
            const vertices = path.closed ? [...path.points, path.points[0]!] : path.points;
            const target: Path = { id: 'exterior_' + sourceDigest({ source: index.source.sha256, parent: work.index_sha256, id: item.id, bounds, n, path }).slice(0, 32), kind: 'path', status: 'proposal', ...path, bounds: sourceGeometryBounds(path), owner_point: [point[0]!, point[1]!], pixel_length: vertices.slice(1).reduce((sum, p, i) => sum + Math.hypot(p[0] - vertices[i]![0], p[1] - vertices[i]![1]), 0) };
            outside.push({ parent_id: item.id, target });
            after.push(...sourceExteriorSegments(path, bounds));
        }
        before.push(...sourceExteriorSegments({ ...effective, stroke_width: effective.stroke_width ?? 1 }, bounds));
    }
    if (!prior.length || prior.length > 63 || prior.reduce((n, r) => n + r.effective.points.length, 0) > MAX_REFERENCE_PATH_POINTS || outside.length > 48 || !prior.some(p => scope.source_ids.includes(p.item.id)))
        throw Error('SOURCE_GEOMETRY_GROUP_CAPACITY_OR_UNRELATED');
    // Fragment boundaries use exact intersections, so both representations have
    // the same exterior segment list. No statement about pixel-level rendering.
    const canonical = (segments: typeof before) => segments.map(s => JSON.stringify({ points: [s.a, s.b].sort((a, b) => a[0] - b[0] || a[1] - b[1]), width: s.width })).sort();
    const before_sha256 = sourceDigest(canonical(before)), after_sha256 = sourceDigest(canonical(after));
    if (before_sha256 !== after_sha256)
        throw Error('SOURCE_GEOMETRY_EXTERIOR_CHANGED');
    const ports: SourceGeometryPort[] = [];
    for (const { target } of outside)
        if (!target.closed)
            for (const [x, y] of [target.points[0]!, target.points.at(-1)!]) {
                // An original exterior endpoint can lie on an edge's infinite
                // extension. Keep it in the exterior, but it is not an ROI port.
                for (const [side, edge, coordinate, value] of [['left', bounds[0], y, x], ['right', bounds[2], y, x], ['top', bounds[1], x, y], ['bottom', bounds[3], x, y]] as const)
                    if (coordinate >= bounds[side === 'left' || side === 'right' ? 1 : 0]
                        && coordinate <= bounds[side === 'left' || side === 'right' ? 3 : 2]
                        && Math.abs(edge - value) < 1e-7 && !ports.some(p => p.side === side && Math.abs(p.coordinate - coordinate) < 1e-7))
                        ports.push({ side, coordinate });
            }
    ports.sort((a, b) => a.side.localeCompare(b.side) || a.coordinate - b.coordinate);
    if (ports.length > 128)
        throw Error('SOURCE_GEOMETRY_PORT_CAPACITY');
    const value = { contract: 'source-geometry-group/1' as const, source_sha256: index.source.sha256, parent_index_sha256: work.index_sha256, bounds: [...bounds] as PixelBox, effect_bounds: effect, owner: scope.tile, prior, outside, protected_ports: ports, exterior_certificate: { before_sha256, after_sha256, equivalent: true as const }, quality_accepted: false as const };
    return { ...value, group_ref: sourceDigest(value) };
}
