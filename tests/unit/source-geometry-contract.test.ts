import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtemp } from 'node:fs/promises';
import { resolve } from 'node:path';
import { loadConfig } from '@cader/config';
import { assertToolArguments, ToolArgumentsError, sourceGeometryPrimitiveSchema, createLiveRuntime } from '@cader/dsh-adapter';
import { sourcePrimitivePath } from '@cader/profile';
import type { StreamChunk } from '@cader/dsh-adapter';

const tool = { name: 'source_geometry_primitive_contract', parameters: sourceGeometryPrimitiveSchema };
const valid = [
    { kind: 'line', start: [1, 1], end: [2, 2] },
    { kind: 'rectangle', bounds: [1, 1, 3, 4] },
    { kind: 'circle', center: [3, 3], radius: 2 },
    { kind: 'arc', center: [3, 3], radius: 2, start_degrees: 45, sweep_degrees: -120 },
    { kind: 'polyline', points: [[1, 1], [2, 1]], closed: false, width: .5 },
    { kind: 'polyline', points: [[1, 1], [2, 1], [2, 2]], closed: true },
];
for (const shape of valid) test('published primitive contract agrees with compiler: ' + shape.kind + JSON.stringify(shape), () => {
    const before = structuredClone(shape);
    assert.doesNotThrow(() => assertToolArguments(tool, shape));
    assert.doesNotThrow(() => sourcePrimitivePath(shape as any));
    assert.deepEqual(shape, before, 'no guessed fields or default injection');
});
for (const shape of [
    { kind: 'line', start: [1, 1] },
    { kind: 'rectangle' },
    { kind: 'circle', radius: 2 },
    { kind: 'arc', center: [3, 3], radius: 2, start_degrees: 45 },
    { kind: 'arc', center: [3, 3], radius: 2, start_degrees: 45, sweep_degrees: 360 },
    { kind: 'polyline', points: [[1, 1], [2, 2]] },
    { kind: 'polyline', points: [[1, 1], [2, 2]], closed: true },
    { kind: 'line', start: [1, 1, 0], end: [2, 2] },
    { kind: 'circle', center: [3, 3], radius: 2, points: [[1, 1], [2, 2]] },
    { kind: 'line', start: [1, 1], end: [2, 2], width: .1 },
]) test('incomplete or mixed primitive is refused before compilation: ' + JSON.stringify(shape), () => {
    const before = structuredClone(shape);
    assert.throws(() => assertToolArguments(tool, shape), ToolArgumentsError);
    assert.deepEqual(shape, before);
});

test('actual DSH exposes required closed and returns a missing-field refusal before the source compiler', async () => {
    const prior = process.env.CADER_PRIMITIVE_SCHEMA_FIXTURE;
    process.env.CADER_PRIMITIVE_SCHEMA_FIXTURE = 'offline-fixture';
    const config = await loadConfig(process.cwd());
    config.profiles = config.profiles.map(p => ({ ...p, api_key_env: 'CADER_PRIMITIVE_SCHEMA_FIXTURE' }));
    let models = 0, compiles = 0;
    const runtime = await createLiveRuntime({ ...config, root: process.cwd(), runDirectory: await mkdtemp(resolve('.cader/tests/primitive-contract-')),
        executionTools: [{ name: 'mcp__autocad__draw_polyline', description: 'Offline registration fixture; Native dispatch forbidden',
            parameters: { type: 'object' }, output: { schema: { type: 'string' }, render: () => [] },
            async execute() { throw Error('Unexpected Native dispatch'); } }],
    });
    runtime.ctx.on('llm/stream', async function* (request): AsyncGenerator<StreamChunk> {
        models++;
        if (models === 3) { assert.equal(compiles, 1); yield { type: 'finish', reason: { kind: 'stop' } }; return; }
        const published: any = request.tools?.find(t => t.name === 'cader_apply_source_batch');
        assert.deepEqual(published.parameters.properties.geometry.properties.shapes.items, sourceGeometryPrimitiveSchema);
        if (models === 2) { assert.equal(compiles, 0); assert.match(JSON.stringify(request.messages), /TOOL_ARGUMENTS_INVALID/); }
        const args = JSON.stringify({ ids: ['old'], mode: 'refine-source-geometry', geometry: {
            group_ref: 'a'.repeat(64), bounds: [0, 0, 20, 20],
            shapes: [{ kind: 'polyline', points: [[2, 2], [8, 8]], ...models === 2 ? { closed: false } : {} }],
        } });
        const id = ('primitive-' + models) as any, name = 'cader_apply_source_batch';
        yield { type: 'block-start', index: 0, blockType: 'tool-call' };
        yield { type: 'tool-call-delta', index: 0, id, name, argumentsDelta: args };
        yield { type: 'block-end', index: 0, block: { type: 'tool-call', id, name, arguments: args } };
        yield { type: 'finish', reason: { kind: 'tool-calls' } };
    });
    try {
        await runtime.run('MainAgent', 'Offline primitive contract correction; no CAD tools or results', {
            harnessTask: true, cadAction: true, onlyTools: ['mcp__autocad__draw_polyline', 'cader_apply_cad_patch', 'cader_apply_source_batch'],
            sourceBatch: { canRefineGeometry: true, async compile() { compiles++; throw Error('SOURCE_GEOMETRY_MIGRATION_LIMIT'); } } as any,
        });
        assert.equal(models, 3); assert.equal(compiles, 1);
    } finally {
        await runtime.dispose();
        if (prior === undefined) delete process.env.CADER_PRIMITIVE_SCHEMA_FIXTURE; else process.env.CADER_PRIMITIVE_SCHEMA_FIXTURE = prior;
    }
});
