import { createHash } from 'node:crypto';
import type { prepareImageView } from './image-view.js';

type Audit = Awaited<ReturnType<typeof prepareImageView>>['audit'];
type Rotation = 0 | 90 | 180 | 270;
type Rect = { left: number; top: number; width: number; height: number };
type Frame = {
  image_ref: string;
  source_sha256: string;
  crop: Rect;
  rotation: Rotation;
  normalized_to_original: number[];
};

/** Only views actually attached to this one Agent invocation can be selected.
 * These are image-pixel transforms, never CAD/entity ownership or acceptance. */
export class DisplayImageViews {
  private readonly frames = new Map<string, Frame>();
  constructor(private readonly agentId: string) {}

  register(imageRef: string, audit: Audit) {
    const { left: x, top: y, width: w, height: h } = audit.crop;
    const rotation = audit.rotation as Rotation;
    if (!imageRef || !/^[a-f0-9]{64}$/.test(audit.source_sha256)
      || ![x, y, w, h, audit.source_width, audit.source_height, audit.view_width, audit.view_height].every(Number.isSafeInteger)
      || x < 0 || y < 0 || Math.min(w, h, audit.view_width, audit.view_height) < 1
      || x + w > audit.source_width || y + h > audit.source_height || ![0, 90, 180, 270].includes(rotation))
      throw Error('DISPLAY_VIEW_INVALID');
    const expected = rotation === 0 ? [w, 0, x, 0, h, y]
      : rotation === 90 ? [0, w, x, -h, 0, y + h]
      : rotation === 180 ? [-w, 0, x + w, 0, -h, y + h]
      : [0, -w, x + w, h, 0, y];
    const m = audit.view_to_source;
    const observed = [m[0]! * audit.view_width, m[1]! * audit.view_height, m[2]!,
      m[3]! * audit.view_width, m[4]! * audit.view_height, m[5]!];
    if (m.length !== 6 || observed.some((v, i) => !Number.isFinite(v) || Math.abs(v - expected[i]!) > 1e-7))
      throw Error('DISPLAY_VIEW_INVALID');
    const frame: Frame = { image_ref: imageRef, source_sha256: audit.source_sha256,
      crop: { ...audit.crop }, rotation, normalized_to_original: expected };
    const ref = 'display-' + createHash('sha256').update(JSON.stringify([this.agentId, frame])).digest('hex');
    this.frames.set(ref, frame);
    return ref;
  }

  resolve(args: { image_ref: string; display_view_ref: string; left: number; top: number;
    width: number; height: number; rotation?: number }) {
    const frame = this.frames.get(args.display_view_ref);
    if (!frame) throw Error('DISPLAY_VIEW_DENIED');
    if (frame.image_ref !== args.image_ref) throw Error('DISPLAY_VIEW_IMAGE_MISMATCH');
    const { left, top, width, height } = args;
    if (![left, top, width, height].every(Number.isFinite) || left < 0 || top < 0
      || width <= 0 || height <= 0 || left + width > 1 || top + height > 1
      || ![0, 90, 180, 270].includes(args.rotation ?? 0)) throw Error('DISPLAY_VIEW_BOUNDS_INVALID');
    const m = frame.normalized_to_original;
    const points = [[left, top], [left + width, top], [left, top + height], [left + width, top + height]]
      .map(([u, v]) => [m[0]! * u! + m[1]! * v! + m[2]!, m[3]! * u! + m[4]! * v! + m[5]!]);
    // Orthogonal transforms only; outward pixel edges preserve all selected ink.
    const x = Math.max(frame.crop.left, Math.floor(Math.min(...points.map(p => p[0]!)) + 1e-7));
    const y = Math.max(frame.crop.top, Math.floor(Math.min(...points.map(p => p[1]!)) + 1e-7));
    const right = Math.min(frame.crop.left + frame.crop.width, Math.ceil(Math.max(...points.map(p => p[0]!)) - 1e-7));
    const bottom = Math.min(frame.crop.top + frame.crop.height, Math.ceil(Math.max(...points.map(p => p[1]!)) - 1e-7));
    if (right <= x || bottom <= y) throw Error('DISPLAY_VIEW_BOUNDS_INVALID');
    return { crop: { left: x, top: y, width: right - x, height: bottom - y },
      rotation: ((frame.rotation + (args.rotation ?? 0)) % 360) as Rotation,
      source_sha256: frame.source_sha256, display_view_ref: args.display_view_ref };
  }
}

/** Legacy original-pixel calls remain valid. Normalized calls require a named
 * attached view; a coordinate mode can never silently change or be guessed. */
export function imageCropParameters(imageRefs: string[]) {
  return {
    type: 'object', additionalProperties: false, required: ['image_ref', 'left', 'top', 'width', 'height'],
    properties: {
      image_ref: { type: 'string', enum: imageRefs },
      left: { type: 'number' }, top: { type: 'number' }, width: { type: 'number' }, height: { type: 'number' },
      rotation: { type: 'integer', enum: [0, 90, 180, 270] },
      coordinate_space: { type: 'string', enum: ['original-pixels', 'display-normalized'] },
      display_view_ref: { type: 'string', pattern: '^display-[a-f0-9]{64}$' },
    },
    oneOf: [
      { properties: { coordinate_space: { type: 'string', const: 'original-pixels' }, display_view_ref: false,
        left: { type: 'integer' }, top: { type: 'integer' }, width: { type: 'integer', minimum: 1 }, height: { type: 'integer', minimum: 1 } } },
      { required: ['coordinate_space', 'display_view_ref'], properties: {
        coordinate_space: { type: 'string', const: 'display-normalized' },
        left: { type: 'number', minimum: 0, maximum: 1 }, top: { type: 'number', minimum: 0, maximum: 1 },
        width: { type: 'number', exclusiveMinimum: 0, maximum: 1 }, height: { type: 'number', exclusiveMinimum: 0, maximum: 1 },
      } },
    ],
  };
}
