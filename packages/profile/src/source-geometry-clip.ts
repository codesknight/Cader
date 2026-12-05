import type { PixelBox } from '@cader/dsh-adapter';
export type SourcePoint = [
    number,
    number
];
export type SourceGeometryPath = {
    points: SourcePoint[];
    closed: boolean;
    stroke_width: number;
};
const epsilon = 1e-8;
const same = (a: SourcePoint, b: SourcePoint) => Math.hypot(a[0] - b[0], a[1] - b[1]) <= epsilon;
/** Float-preserving line/box clipping. No raster rounding, CAD call or proof
 * of source meaning. Box edges belong to the mutable local region. */
export function sourceSegmentInterval(a: SourcePoint, b: SourcePoint, box: PixelBox): [
    number,
    number
] | null {
    if ([...a, ...b, ...box].some(v => !Number.isFinite(v)) || box[2] <= box[0] || box[3] <= box[1])
        throw Error('SOURCE_GEOMETRY_CLIP_INVALID');
    let lo = 0, hi = 1;
    const dx = b[0] - a[0], dy = b[1] - a[1];
    for (const [p, q] of [[-dx, a[0] - box[0]], [dx, box[2] - a[0]], [-dy, a[1] - box[1]], [dy, box[3] - a[1]]] as [
        number,
        number
    ][]) {
        if (Math.abs(p) < epsilon) {
            if (q < 0)
                return null;
            continue;
        }
        const r = q / p;
        if (p < 0)
            lo = Math.max(lo, r);
        else
            hi = Math.min(hi, r);
        if (lo > hi)
            return null;
    }
    return [lo, hi];
}
/** A local replacement can retire a crossing Native polyline only if every
 * exterior centreline segment and its width is retained in these fragments.
 * This preserves geometry, not object IDs or visual acceptance. */
export function splitSourceGeometry(path: SourceGeometryPath, box: PixelBox) {
    // Existing indexed paths allow any finite positive width. Proposal limits
    // belong to sourceGeometryTargets, never to this lossless exterior split.
    if (!Array.isArray(path.points) || path.points.length < 2 || path.points.some(p => !Array.isArray(p) || p.length !== 2 || p.some(n => !Number.isFinite(n))) || !Number.isFinite(path.stroke_width) || path.stroke_width <= 0)
        throw Error('SOURCE_GEOMETRY_PATH_INVALID');
    const runs: SourcePoint[][] = [];
    let current: SourcePoint[] = [];
    let intersects = false;
    const flush = () => { if (current.length > 1 && current.some(p => !same(p, current[0]!)))
        runs.push(current); current = []; };
    const append = (a: SourcePoint, b: SourcePoint) => { if (same(a, b))
        return; if (current.length && !same(current.at(-1)!, a))
        flush(); if (!current.length)
        current.push([...a]); current.push([...b]); };
    const vertices = path.closed ? [...path.points, path.points[0]!] : path.points;
    for (let i = 1; i < vertices.length; i++) {
        const a = vertices[i - 1]!, b = vertices[i]!, range = sourceSegmentInterval(a, b, box);
        const at = (t: number): SourcePoint => t === 0 ? [...a] : t === 1 ? [...b] : [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t];
        if (!range || range[1] - range[0] <= epsilon) {
            append(a, b);
            continue;
        }
        intersects = true;
        if (range[0] > epsilon)
            append(a, at(range[0]));
        flush();
        if (range[1] < 1 - epsilon)
            append(at(range[1]), b);
    }
    flush();
    if (!intersects)
        return { intersects: false, outside: [structuredClone(path)] };
    if (path.closed && runs.length > 1 && same(runs.at(-1)!.at(-1)!, runs[0]![0]!)) {
        const last = runs.pop()!;
        runs[0] = [...last, ...runs[0]!.slice(1)];
    }
    const outside = runs.map(points => { const closed = points.length > 3 && same(points[0]!, points.at(-1)!); return { points: closed ? points.slice(0, -1) : points, closed, stroke_width: path.stroke_width }; });
    return { intersects: true, outside };
}
/** An auditable exterior segment representation; order/direction do not
 * change an unbulged constant-width stroke. No snapping of floating geometry. */
export function sourceExteriorSegments(path: SourceGeometryPath, box: PixelBox) {
    const vertices = path.closed ? [...path.points, path.points[0]!] : path.points, result: {
        a: SourcePoint;
        b: SourcePoint;
        width: number;
    }[] = [];
    for (let i = 1; i < vertices.length; i++) {
        const a = vertices[i - 1]!, b = vertices[i]!;
        if (same(a, b))
            continue;
        const range = sourceSegmentInterval(a, b, box), at = (t: number): SourcePoint => t === 0 ? [...a] : t === 1 ? [...b] : [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t];
        if (!range || range[1] - range[0] <= epsilon) {
            result.push({ a: [...a], b: [...b], width: path.stroke_width });
            continue;
        }
        if (range[0] > epsilon)
            result.push({ a: [...a], b: at(range[0]), width: path.stroke_width });
        if (range[1] < 1 - epsilon)
            result.push({ a: at(range[1]), b: [...b], width: path.stroke_width });
    }
    return result;
}
