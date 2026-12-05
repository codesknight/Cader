import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtemp, writeFile } from 'node:fs/promises';
import { resolve, join } from 'node:path';
import { createRequire } from 'node:module';
import { DisplayImageViews, imageCropParameters, prepareImageView, assertToolArguments } from '@cader/dsh-adapter';

const sharp = createRequire(resolve('packages/dsh-adapter/package.json'))('sharp');
async function image() {
  const directory = await mkdtemp(resolve('.cader/tests/display-view-'));
  const pixels = Buffer.alloc(32 * 24 * 3);
  for (let y = 0; y < 24; y++) for (let x = 0; x < 32; x++) {
    const i = (y * 32 + x) * 3;
    pixels[i] = x * 7; pixels[i + 1] = y * 9; pixels[i + 2] = x ^ y;
  }
  const path = join(directory, 'source.png');
  await writeFile(path, await sharp(pixels, { raw: { width: 32, height: 24, channels: 3 } }).png().toBuffer());
  return path;
}
const expected = {
  0: { crop: { left: 7, top: 5, width: 6, height: 4 }, first: [7, 5] },
  90: { crop: { left: 7, top: 9, width: 6, height: 4 }, first: [7, 12] },
  180: { crop: { left: 13, top: 9, width: 6, height: 4 }, first: [18, 12] },
  270: { crop: { left: 13, top: 5, width: 6, height: 4 }, first: [18, 5] },
};
for (const rotation of [0, 90, 180, 270] as const) for (const scale of [1, 3, 8])
test('display-normalized selection preserves offset, orientation and actual pixels: ' + rotation + '/' + scale, async () => {
  const path = await image(), registry = new DisplayImageViews('agent-one');
  const primary = await prepareImageView(process.cwd(), path, { crop: { left: 7, top: 5, width: 12, height: 8 }, rotation, display_scale: scale });
  const ref = registry.register('source', primary.audit);
  const selected = registry.resolve({ image_ref: 'source', display_view_ref: ref, left: 0, top: 0, width: .5, height: .5 });
  assert.deepEqual(selected.crop, expected[rotation].crop);
  assert.equal(selected.rotation, rotation);
  assert.equal(selected.source_sha256, primary.audit.source_sha256);
  const result = await prepareImageView(process.cwd(), path, selected);
  const pixels = await sharp(result.data).removeAlpha().raw().toBuffer();
  const [x, y] = expected[rotation].first;
  assert.deepEqual([...pixels.subarray(0, 3)], [x! * 7, y! * 9, x! ^ y!], 'Known source pixels, not just dimensions or hashes');
  assert.deepEqual(registry.resolve({ image_ref: 'source', display_view_ref: ref, left: 0, top: 0, width: 1, height: 1, rotation: 90 }).crop, primary.audit.crop);
  assert.equal(registry.resolve({ image_ref: 'source', display_view_ref: ref, left: 0, top: 0, width: 1, height: 1, rotation: 90 }).rotation, (rotation + 90) % 360);
});

test('display refs reject another Agent, image, malformed transform or out-of-view selection', async () => {
  const path = await image(), view = await prepareImageView(process.cwd(), path, { crop: { left: 7, top: 5, width: 12, height: 8 } });
  const a = new DisplayImageViews('a'), b = new DisplayImageViews('b'), ref = a.register('source', view.audit);
  const valid = { image_ref: 'source', display_view_ref: ref, left: 0, top: 0, width: 1, height: 1 };
  assert.notEqual(ref, b.register('source', view.audit));
  assert.throws(() => b.resolve(valid), /DISPLAY_VIEW_DENIED/);
  assert.throws(() => a.resolve({ ...valid, image_ref: 'cad' }), /DISPLAY_VIEW_IMAGE_MISMATCH/);
  for (const delta of [{ left: -.01 }, { top: NaN }, { width: Infinity }, { height: 0 }, { left: .6, width: .5 }, { rotation: 45 }])
    assert.throws(() => a.resolve({ ...valid, ...delta }), /DISPLAY_VIEW_BOUNDS_INVALID/);
  assert.throws(() => a.register('source', { ...view.audit, view_to_source: [1, 1, 7, 0, 1, 5] }), /DISPLAY_VIEW_INVALID/);
});

test('fractional view edges round outward without crossing their registered parent', async () => {
  const path = await image(), registry = new DisplayImageViews('a');
  const view = await prepareImageView(process.cwd(), path, { crop: { left: 7, top: 5, width: 12, height: 8 } });
  const ref = registry.register('source', view.audit);
  assert.deepEqual(registry.resolve({ image_ref: 'source', display_view_ref: ref, left: .1, top: .1, width: .2, height: .2 }).crop,
    { left: 8, top: 5, width: 3, height: 3 });
});

test('strict crop schema keeps legacy pixels and explicitly separates displayed coordinates', () => {
  const tool = { name: 'view', parameters: imageCropParameters(['source']) };
  const raw = { image_ref: 'source', left: 7, top: 5, width: 12, height: 8 };
  const displayed = { image_ref: 'source', coordinate_space: 'display-normalized', display_view_ref: 'display-' + 'a'.repeat(64), left: .1, top: .2, width: .3, height: .4 };
  assert.doesNotThrow(() => assertToolArguments(tool, raw));
  assert.doesNotThrow(() => assertToolArguments(tool, { ...raw, coordinate_space: 'original-pixels' }));
  assert.doesNotThrow(() => assertToolArguments(tool, displayed));
  for (const bad of [{ ...raw, left: .1 }, { ...raw, display_view_ref: displayed.display_view_ref },
    { ...displayed, coordinate_space: undefined }, { ...displayed, display_view_ref: undefined },
    { ...displayed, left: 7 }, { ...displayed, image_ref: 'foreign' }, { ...displayed, rotation: 45 }])
    assert.throws(() => assertToolArguments(tool, JSON.parse(JSON.stringify(bad))), /TOOL_ARGUMENTS_INVALID/);
});
