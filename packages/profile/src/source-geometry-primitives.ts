import { createHash } from 'node:crypto';
import type { PixelBox, SourceItem } from '@cader/dsh-adapter';
import type { SourcePoint, SourceGeometryPath } from './source-geometry-clip.js';
export const MAX_SOURCE_GEOMETRY_SHAPES = 16;
export type SourceGeometryPrimitive = {
    kind: 'line';
    start: SourcePoint;
    end: SourcePoint;
    width?: number;
} | {
    kind: 'rectangle';
    bounds: PixelBox;
    width?: number;
} | {
    kind: 'circle';
    center: SourcePoint;
    radius: number;
    width?: number;
} | {
    kind: 'arc';
    center: SourcePoint;
    radius: number;
    start_degrees: number;
    sweep_degrees: number;
    width?: number;
} | {
    kind: 'polyline';
    points: SourcePoint[];
    closed: boolean;
    width?: number;
};
const digest = (v: unknown) => createHash('sha256').update(JSON.stringify(v)).digest('hex');
const finitePoint = (p: unknown): p is SourcePoint => Array.isArray(p) && p.length === 2 && p.every(Number.isFinite);
/** Rejection arithmetic only. Never forward arbitrary causes or infer a valid
 * replacement: the model must resubmit through every original gate. */
export function sourceGeometryScopeFeedback(error: unknown, expectedBounds: PixelBox) {
    if (!(error instanceof Error) || error.message !== 'SOURCE_GEOMETRY_TARGET_OUTSIDE_SCOPE') return {};
    const d = error.cause as Record<string, any> | undefined;
    const box = (v: unknown): v is PixelBox => Array.isArray(v) && v.length === 4 && v.every(Number.isFinite);
    if (!d || !Number.isSafeInteger(d.primitive_index) || d.primitive_index < 0 || d.primitive_index >= MAX_SOURCE_GEOMETRY_SHAPES || !['line', 'rectangle', 'circle', 'arc', 'polyline'].includes(d.primitive_kind) || !box(d.source_bounds) || d.source_bounds.some((v, i) => v !== expectedBounds[i]) || !box(d.pen_bounds) || !['centreline', 'pen-envelope'].includes(d.violation)) return {};
    const p = d.first_outside_point;
    if (d.violation === 'centreline' && (!p || !Number.isSafeInteger(p.index) || p.index < 0 || p.index >= 256 || !finitePoint(p.point)) || d.violation === 'pen-envelope' && p !== null) return {};
    return { scope_diagnostic: {
        coordinate_system: 'original-source-pixels', primitive_index: d.primitive_index, primitive_kind: d.primitive_kind,
        violation: d.violation, first_outside_point: p === null ? null : { index: p.index, point: [...p.point] },
        allowed_centreline_bounds: [...expectedBounds], allowed_pen_bounds: [expectedBounds[0] - 14, expectedBounds[1] - 14, expectedBounds[2] + 14, expectedBounds[3] + 14],
        actual_pen_bounds: [...d.pen_bounds], not_source_approval: true,
    } };
}
/** Explicit normalized proposals are relative to the queried original-source
 * group. Width stays in source pixels; circle/arc radius uses the shorter side.
 * Never guess a frame or clamp an unsupported proposal into its scope. */
export function sourceGeometryPixelShapes(bounds: PixelBox, shapes: SourceGeometryPrimitive[], space?: 'source-pixels' | 'group-normalized'): SourceGeometryPrimitive[] {
    if (space === undefined || space === 'source-pixels') return structuredClone(shapes);
    if (space !== 'group-normalized' || bounds.length !== 4 || !bounds.every(Number.isFinite) || bounds[2] <= bounds[0] || bounds[3] <= bounds[1] || !Array.isArray(shapes) || shapes.length > MAX_SOURCE_GEOMETRY_SHAPES) throw Error('SOURCE_GEOMETRY_FRAME_INVALID');
    const width = bounds[2] - bounds[0], height = bounds[3] - bounds[1];
    const point = (p: SourcePoint): SourcePoint => { if (!finitePoint(p) || p.some(n => n < 0 || n > 1)) throw Error('SOURCE_GEOMETRY_NORMALIZED_POINT_INVALID'); return [bounds[0] + p[0] * width, bounds[1] + p[1] * height]; };
    const radius = (r: number) => { if (!Number.isFinite(r) || r <= 0 || r > 1) throw Error('SOURCE_GEOMETRY_NORMALIZED_RADIUS_INVALID'); return r * Math.min(width, height); };
    return shapes.map(shape => {
        switch (shape.kind) {
            case 'line': return { ...shape, start: point(shape.start), end: point(shape.end) };
            case 'rectangle': { if (!Array.isArray(shape.bounds) || shape.bounds.length !== 4 || shape.bounds[2] <= shape.bounds[0] || shape.bounds[3] <= shape.bounds[1]) throw Error('SOURCE_GEOMETRY_NORMALIZED_POINT_INVALID'); const a = point([shape.bounds[0], shape.bounds[1]]), b = point([shape.bounds[2], shape.bounds[3]]); return { ...shape, bounds: [...a, ...b] as PixelBox }; }
            case 'circle': return { ...shape, center: point(shape.center), radius: radius(shape.radius) };
            case 'arc': return { ...shape, center: point(shape.center), radius: radius(shape.radius) };
            case 'polyline': return { ...shape, points: shape.points.map(point) };
            default: throw Error('SOURCE_GEOMETRY_PRIMITIVE_INVALID');
        }
    });
}
export function sourceGeometryBounds(path: SourceGeometryPath): PixelBox { return [Math.min(...path.points.map(p => p[0])), Math.min(...path.points.map(p => p[1])), Math.max(...path.points.map(p => p[0])), Math.max(...path.points.map(p => p[1]))]; }
/** Bound the pen's endpoints/joins as well as its centreline. Backtracking
 * walks are not a replacement representation: use separate primitives. */
export function sourceGeometryPenBounds(path: SourceGeometryPath): PixelBox {
    const xs: number[] = [], ys: number[] = [], half = path.stroke_width / 2, points = path.points;
    const add = (p: SourcePoint, dx: number, dy: number) => { xs.push(p[0] + dx, p[0] - dx); ys.push(p[1] + dy, p[1] - dy); };
    for (let i = 0; i < points.length; i++) {
        const p = points[i]!, before = points[i ? i - 1 : points.length - 1]!, after = points[(i + 1) % points.length]!;
        if (!path.closed && (i === 0 || i === points.length - 1)) {
            const q = i === 0 ? after : before, dx = q[0] - p[0], dy = q[1] - p[1], length = Math.hypot(dx, dy);
            if (length < 1e-8)
                throw Error('SOURCE_GEOMETRY_ZERO_SEGMENT');
            add(p, -dy / length * half, dx / length * half);
            continue;
        }
        const ax = p[0] - before[0], ay = p[1] - before[1], bx = after[0] - p[0], by = after[1] - p[1], a = Math.hypot(ax, ay), b = Math.hypot(bx, by);
        if (a < 1e-8 || b < 1e-8)
            throw Error('SOURCE_GEOMETRY_ZERO_SEGMENT');
        const ux = ax / a, uy = ay / a, vx = bx / b, vy = by / b, denominator = 1 + ux * vx + uy * vy;
        if (denominator < .01)
            throw Error('SOURCE_GEOMETRY_BACKTRACKING');
        add(p, (-uy - vy) * half / denominator, (ux + vx) * half / denominator);
    }
    return [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)];
}
/** Primitive semantics are deliberately geometric, never a circuit/building
 * template. A circle is sampled with <=0.15 source-pixel chord error. */
export function sourcePrimitivePath(shape: SourceGeometryPrimitive): SourceGeometryPath {
    const fields: Record<string, string[]> = { line: ['kind', 'start', 'end', 'width'], rectangle: ['kind', 'bounds', 'width'], circle: ['kind', 'center', 'radius', 'width'], arc: ['kind', 'center', 'radius', 'start_degrees', 'sweep_degrees', 'width'], polyline: ['kind', 'points', 'closed', 'width'] };
    if (!shape || !Object.hasOwn(fields, shape.kind) || Object.keys(shape).some(k => !fields[shape.kind]!.includes(k)))
        throw Error('SOURCE_GEOMETRY_PRIMITIVE_INVALID');
    const width = shape.width ?? 1;
    if (!Number.isFinite(width) || width < .25 || width > 20)
        throw Error('SOURCE_GEOMETRY_WIDTH_INVALID');
    let points: SourcePoint[], closed = false;
    if (shape.kind === 'line') {
        if (!finitePoint(shape.start) || !finitePoint(shape.end))
            throw Error('SOURCE_GEOMETRY_PRIMITIVE_INVALID');
        points = [[...shape.start], [...shape.end]];
    }
    else if (shape.kind === 'rectangle') {
        const b = shape.bounds;
        if (!Array.isArray(b) || b.length !== 4 || !b.every(Number.isFinite) || b[2] <= b[0] || b[3] <= b[1])
            throw Error('SOURCE_GEOMETRY_PRIMITIVE_INVALID');
        points = [[b[0], b[1]], [b[2], b[1]], [b[2], b[3]], [b[0], b[3]]];
        closed = true;
    }
    else if (shape.kind === 'polyline') {
        if (!Array.isArray(shape.points) || shape.points.length < (shape.closed ? 3 : 2) || shape.points.length > 128 || !shape.points.every(finitePoint) || typeof shape.closed !== 'boolean')
            throw Error('SOURCE_GEOMETRY_PRIMITIVE_INVALID');
        points = structuredClone(shape.points);
        closed = shape.closed;
    }
    else {
        if (!finitePoint(shape.center) || !Number.isFinite(shape.radius) || shape.radius <= 0 || shape.radius > 256)
            throw Error('SOURCE_GEOMETRY_PRIMITIVE_INVALID');
        const start = shape.kind === 'circle' ? 0 : shape.start_degrees, sweep = shape.kind === 'circle' ? 360 : shape.sweep_degrees;
        if (!Number.isFinite(start) || !Number.isFinite(sweep) || Math.abs(start) > 3600 || Math.abs(sweep) < 1 || Math.abs(sweep) > 360 || shape.kind === 'arc' && Math.abs(sweep) >= 360)
            throw Error('SOURCE_GEOMETRY_ARC_INVALID');
        const full = Math.max(24, Math.ceil(Math.PI / Math.acos(1 - Math.min(.15 / shape.radius, 1)))), steps = Math.max(2, Math.ceil(full * Math.abs(sweep) / 360));
        closed = shape.kind === 'circle';
        points = Array.from({ length: closed ? steps : steps + 1 }, (_, i) => { const angle = (start + sweep * i / steps) * Math.PI / 180; return [shape.center[0] + shape.radius * Math.cos(angle), shape.center[1] + shape.radius * Math.sin(angle)] as SourcePoint; });
    }
    const result = { points, closed, stroke_width: width };
    sourceGeometryPenBounds(result);
    return result;
}
/** Pure proposal compilation. Caller still must enforce ownership, source
 * proof, full Native brackets, permissions and the serial Patch transaction. */
export function sourceGeometryTargets(source: {
    sha256: string;
    width: number;
    height: number;
}, bounds: PixelBox, shapes: SourceGeometryPrimitive[]): Extract<SourceItem, {
    kind: 'path';
}>[] {
    if (!/^[a-f0-9]{64}$/.test(source.sha256) || bounds.length !== 4 || !bounds.every(Number.isSafeInteger) || bounds[0] < 0 || bounds[1] < 0 || bounds[2] > source.width || bounds[3] > source.height || bounds[2] <= bounds[0] || bounds[3] <= bounds[1] || Math.max(bounds[2] - bounds[0], bounds[3] - bounds[1]) > 480 || !Array.isArray(shapes) || shapes.length > MAX_SOURCE_GEOMETRY_SHAPES)
        throw Error('SOURCE_GEOMETRY_PROPOSAL_SCOPE');
    const effect: PixelBox = [bounds[0] - 14, bounds[1] - 14, bounds[2] + 14, bounds[3] + 14];
    if (effect[0] < 0 || effect[1] < 0 || effect[2] >= source.width || effect[3] >= source.height)
        throw Error('SOURCE_GEOMETRY_IMAGE_MARGIN_REQUIRED');
    const paths = shapes.map(sourcePrimitivePath);
    return paths.map((path, n) => {
        const pen = sourceGeometryPenBounds(path);
        const pointIndex = path.points.findIndex(([x, y]) => x < bounds[0] - 1e-8 || x > bounds[2] + 1e-8 || y < bounds[1] - 1e-8 || y > bounds[3] + 1e-8);
        if (pointIndex >= 0 || pen[0] < effect[0] || pen[1] < effect[1] || pen[2] > effect[2] || pen[3] > effect[3])
            throw Error('SOURCE_GEOMETRY_TARGET_OUTSIDE_SCOPE', { cause: { primitive_index: n, primitive_kind: shapes[n]!.kind, source_bounds: [...bounds], pen_bounds: pen, violation: pointIndex >= 0 ? 'centreline' : 'pen-envelope', first_outside_point: pointIndex >= 0 ? { index: pointIndex, point: [...path.points[pointIndex]!] } : null } });
        const b = sourceGeometryBounds(path), vertices = path.closed ? [...path.points, path.points[0]!] : path.points, length = vertices.slice(1).reduce((sum, p, i) => sum + Math.hypot(p[0] - vertices[i]![0], p[1] - vertices[i]![1]), 0);
        return { id: 'geometry_' + digest({ source: source.sha256, bounds, paths, n }).slice(0, 32), kind: 'path', status: 'proposal', ...path, bounds: b, pixel_length: length };
    });
}
