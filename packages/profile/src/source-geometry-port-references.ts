import type { SourceGeometryInputPrimitive, SourceGeometryPortReference } from '@cader/dsh-adapter';
import type { SourceGeometryGroup } from './source-geometry-group.js';
import type { SourcePoint } from './source-geometry-clip.js';
import { sourceGeometryPixelShapes, MAX_SOURCE_GEOMETRY_SHAPES } from './source-geometry-primitives.js';
import type { SourceGeometryPrimitive } from './source-geometry-primitives.js';

type PortGroup = Pick<SourceGeometryGroup, 'bounds' | 'protected_ports'>;

/** Exact Native exterior vertices. Raster right/bottom pixels are one less
 * than these geometric clip edges; they cannot replace connection vertices. */
export function sourceGeometryPortReferences(group: PortGroup) {
    const b = group.bounds;
    if (b.length !== 4 || !b.every(Number.isFinite) || b[2] <= b[0] || b[3] <= b[1]) throw Error('SOURCE_GEOMETRY_FRAME_INVALID');
    return group.protected_ports.map((port, index) => {
        const vertical = port.side === 'left' || port.side === 'right';
        if (!['left', 'right', 'top', 'bottom'].includes(port.side) || !Number.isFinite(port.coordinate)
            || port.coordinate < b[vertical ? 1 : 0] || port.coordinate > b[vertical ? 3 : 2]) throw Error('SOURCE_GEOMETRY_PORT_REFERENCE_INVALID');
        const point: SourcePoint = vertical
            ? [b[port.side === 'left' ? 0 : 2], port.coordinate]
            : [port.coordinate, b[port.side === 'top' ? 1 : 3]];
        return { reference: { protected_port: index }, source_point: point, side: port.side, coordinate: port.coordinate };
    });
}

/** Describe only the exact missing vertices found by the compiler. This is
 * repair feedback, never a snapped proposal, permission or source verdict. */
export function sourceGeometryConnectionFeedback(error:unknown,group:PortGroup){
    if(!(error instanceof Error)||error.message!=='SOURCE_GEOMETRY_EXTERIOR_CONNECTION_REQUIRED')return {};
    const ids=(error.cause as {missing_protected_port_indices?:unknown}|undefined)?.missing_protected_port_indices;
    if(!Array.isArray(ids)||!ids.length||new Set(ids).size!==ids.length||ids.some(n=>!Number.isSafeInteger(n)||n<0||n>=group.protected_ports.length))return {};
    const ports=sourceGeometryPortReferences(group);
    return {connection_diagnostic:{required_port_count:ports.length,missing_protected_ports:ids.map(n=>ports[n]!),coordinate_system:'original-source-pixels; exact geometric clip vertices',all_required:true,proposal_not_modified:true,not_source_approval:true}};
}

/** Resolve only explicitly selected endpoints AFTER numeric frame conversion.
 * References are bound by the caller's unchanged group/source/index digest
 * gate. Numeric points are never snapped or clamped to a nearby port. */
export function sourceGeometryResolvedPixelShapes(group: PortGroup, shapes: SourceGeometryInputPrimitive[], space?: 'source-pixels' | 'group-normalized'): SourceGeometryPrimitive[] {
    if (!Array.isArray(shapes) || shapes.length > MAX_SOURCE_GEOMETRY_SHAPES) throw Error('SOURCE_GEOMETRY_PRIMITIVE_INVALID');
    const ports = sourceGeometryPortReferences(group);
    const slots: { shape: number; field: 'start' | 'end' | 'points'; vertex?: number; port: number }[] = [];
    const point = (p: SourcePoint | SourceGeometryPortReference, slot: Omit<(typeof slots)[number], 'port'>): SourcePoint => {
        if (Array.isArray(p)) return p;
        if (!p || typeof p !== 'object' || Object.keys(p).length !== 1 || !Object.hasOwn(p, 'protected_port')
            || !Number.isSafeInteger(p.protected_port) || p.protected_port < 0 || p.protected_port >= ports.length) throw Error('SOURCE_GEOMETRY_PORT_REFERENCE_INVALID');
        slots.push({ ...slot, port: p.protected_port });
        return [0, 0]; // Temporary numeric placeholder; never compiled or dispatched.
    };
    const numeric: SourceGeometryPrimitive[] = shapes.map((shape, i) => {
        if (!shape || typeof shape !== 'object') throw Error('SOURCE_GEOMETRY_PRIMITIVE_INVALID');
        if (shape.kind === 'line') return { ...shape, start: point(shape.start, { shape: i, field: 'start' }), end: point(shape.end, { shape: i, field: 'end' }) };
        if (shape.kind === 'polyline') {
            if (!Array.isArray(shape.points)) throw Error('SOURCE_GEOMETRY_PRIMITIVE_INVALID');
            return { ...shape, points: shape.points.map((p, vertex) => point(p, { shape: i, field: 'points', vertex })) };
        }
        return shape;
    });
    const result = sourceGeometryPixelShapes(group.bounds, numeric, space);
    for (const slot of slots) {
        const shape = result[slot.shape]!, value = [...ports[slot.port]!.source_point] as SourcePoint;
        if (shape.kind === 'line' && (slot.field === 'start' || slot.field === 'end')) shape[slot.field] = value;
        else if (shape.kind === 'polyline' && slot.field === 'points' && slot.vertex !== undefined) shape.points[slot.vertex] = value;
        else throw Error('SOURCE_GEOMETRY_PORT_REFERENCE_INVALID');
    }
    return result;
}
