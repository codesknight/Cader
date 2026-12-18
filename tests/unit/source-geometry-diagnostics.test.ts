import test from 'node:test';
import assert from 'node:assert/strict';
import {parseSourceGeometrySupport} from '@cader/dsh-adapter';
import {sourceGeometrySupportInput} from '@cader/profile';
import {geometryFixture} from './source-geometry-fixture.js';

const diagnostics = () => ({
  contract: 'source-geometry-coverage-diagnostics/1',
  coordinate_system: 'original-source-pixels', tolerance_pixels: 1, sample_limit: 16,
  missing: {count: 0, allowed: 1, samples: [] as number[][], truncated: false},
  unexplained: {count: 0, allowed: 1, samples: [] as number[][], truncated: false},
  not_source_approval: true,
});

test('coverage feedback is optional and cannot promote unsupported geometry', () => {
  const f = geometryFixture(), input = sourceGeometrySupportInput(f.index, f.group, f.candidate.inside);
  assert.equal(parseSourceGeometrySupport(f.support, input).geometry_supported, true);
  const d = diagnostics();
  Object.assign(d.missing, {count: 2, samples: [[60, 60], [61, 60]]});
  const r = {...f.support, missing_pixels: 2, geometry_supported: false, coverage_diagnostics: d};
  assert.equal(parseSourceGeometrySupport(r, input).geometry_supported, false);
  assert.equal(parseSourceGeometrySupport(r, input).quality_accepted, false);
  assert.throws(() => parseSourceGeometrySupport({...r, geometry_supported: true}, input), /FALSE_SUPPORT/);
});

test('zero failures have exact empty bounded coverage feedback', () => {
  const f = geometryFixture(), input = sourceGeometrySupportInput(f.index, f.group, f.candidate.inside);
  const r = parseSourceGeometrySupport({...f.support, coverage_diagnostics: diagnostics()}, input);
  assert.equal(r.geometry_supported, true);
  assert.equal(r.quality_accepted, false);
});

for (const fault of ['null', 'contract', 'frame', 'tolerance', 'sample-limit', 'authority',
  'outside', 'fractional', 'duplicate', 'unordered', 'count', 'allowed', 'truncated', 'capacity'] as const) {
  test('coverage feedback rejects unbound evidence: ' + fault, () => {
    const f = geometryFixture(), input = sourceGeometrySupportInput(f.index, f.group, f.candidate.inside);
    const d: any = diagnostics();
    Object.assign(d.missing, {count: 2, samples: [[60, 60], [61, 60]]});
    const r = {...f.support, missing_pixels: 2, geometry_supported: false, coverage_diagnostics: d};
    switch (fault) {
      case 'null': r.coverage_diagnostics = null; break;
      case 'contract': d.contract = 'unbound'; break;
      case 'frame': d.coordinate_system = 'cad-world'; break;
      case 'tolerance': d.tolerance_pixels = 2; break;
      case 'sample-limit': d.sample_limit = 17; break;
      case 'authority': d.not_source_approval = false; break;
      case 'outside': d.missing.samples[1] = [90, 60]; break;
      case 'fractional': d.missing.samples[1] = [61.5, 60]; break;
      case 'duplicate': d.missing.samples[1] = [60, 60]; break;
      case 'unordered': d.missing.samples.reverse(); break;
      case 'count': d.missing.count = 3; break;
      case 'allowed': d.missing.allowed = 2; break;
      case 'truncated': d.missing.truncated = true; break;
      case 'capacity':
        r.missing_pixels = d.missing.count = 17;
        d.missing.samples = Array.from({length: 17}, (_, i) => [60 + i, 60]);
        d.missing.truncated = true;
        break;
    }
    assert.throws(() => parseSourceGeometrySupport(r, input), /SOURCE_GEOMETRY_COVERAGE_DIAGNOSTICS_INVALID/);
  });
}
