type Crop = { left: number; top: number; width: number; height: number };
export type SourceQuerySpace = 'source-pixels' | 'repair-normalized';

/** Only converts an explicit source-image frame. It grants no membership,
 * owner, Native or write authority; callers still run their existing gates. */
export function sourceQueryBounds(bounds: number[], space: SourceQuerySpace | undefined, frame: Crop): [number, number, number, number] {
    if (bounds.length !== 4 || bounds.some(n => !Number.isFinite(n)) || bounds[2]! <= bounds[0]! || bounds[3]! <= bounds[1]!) throw Error('SOURCE_QUERY_BOUNDS_INVALID');
    if (space === undefined || space === 'source-pixels') return [...bounds] as [number, number, number, number];
    if (space !== 'repair-normalized' || bounds.some(n => n < 0 || n > 1) || !Object.values(frame).every(Number.isSafeInteger) || frame.left < 0 || frame.top < 0 || frame.width <= 0 || frame.height <= 0) throw Error('SOURCE_QUERY_FRAME_INVALID');
    return [Math.floor(frame.left + bounds[0]! * frame.width + 1e-9), Math.floor(frame.top + bounds[1]! * frame.height + 1e-9), Math.ceil(frame.left + bounds[2]! * frame.width - 1e-9), Math.ceil(frame.top + bounds[3]! * frame.height - 1e-9)];
}

export function sourceQueryFrame(frame: Crop, defect: Crop) {
    return { coordinate_space: 'repair-normalized', source_crop: { ...frame }, source_axes: 'PRIMARY source image initially supplied to this repair, top-left/y-down; not CAD or a later lookup view', current_defect_bounds: [defect.left, defect.top, defect.left + defect.width, defect.top + defect.height], current_defect_normalized: [(defect.left - frame.left) / frame.width, (defect.top - frame.top) / frame.height, (defect.left + defect.width - frame.left) / frame.width, (defect.top + defect.height - frame.top) / frame.height], quality_accepted: false };
}

export function sourceNormalizedPorts(bounds: number[], ports: readonly { side: string; coordinate: number }[]) {
    const w = bounds[2]! - bounds[0]!, h = bounds[3]! - bounds[1]!;
    if (!Number.isFinite(w) || !Number.isFinite(h) || w <= 0 || h <= 0) throw Error('SOURCE_QUERY_FRAME_INVALID');
    return ports.map((port, index) => ({ ...port, index, point: [port.side === 'left' ? 0 : port.side === 'right' ? 1 : Number(((port.coordinate - bounds[0]!) / w).toFixed(12)), port.side === 'top' ? 0 : port.side === 'bottom' ? 1 : Number(((port.coordinate - bounds[1]!) / h).toFixed(12))] }));
}
