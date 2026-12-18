/** The model and pre-dispatch validator share the compiler's primitive fields.
 * This is an input contract, never source, Native or drawing approval. */
const point = { type: 'array', minItems: 2, maxItems: 2, items: { type: 'number' } };
const endpoint = { oneOf: [point, {
    type: 'object', additionalProperties: false,
    properties: { protected_port: { type: 'integer', minimum: 0 } }, required: ['protected_port'],
    description: 'Exact endpoint reference in this freshly queried group_ref. Harness resolves the geometric clip edge; never a raster last-pixel index. No source or write approval.',
}] };
const bounds = { type: 'array', minItems: 4, maxItems: 4, items: { type: 'number' } };
const width = { type: 'number', minimum: .25, maximum: 20 };
const radius = { type: 'number', exclusiveMinimum: 0, maximum: 256 };
const primitive = (kind: string, properties: Record<string, unknown>, required: string[]) => ({
    type: 'object', additionalProperties: false,
    properties: { kind: { type: 'string', const: kind }, ...properties, width },
    required: ['kind', ...required],
});
export const sourceGeometryPrimitiveSchema = {
    oneOf: [
        primitive('line', { start: endpoint, end: endpoint }, ['start', 'end']),
        primitive('rectangle', { bounds }, ['bounds']),
        primitive('circle', { center: point, radius }, ['center', 'radius']),
        primitive('arc', {
            center: point, radius,
            start_degrees: { type: 'number', minimum: -3600, maximum: 3600 },
            sweep_degrees: { anyOf: [
                { type: 'number', minimum: 1, exclusiveMaximum: 360 },
                { type: 'number', exclusiveMinimum: -360, maximum: -1 },
            ] },
        }, ['center', 'radius', 'start_degrees', 'sweep_degrees']),
        ...[false, true].map(closed => primitive('polyline', {
            points: { type: 'array', minItems: closed ? 3 : 2, maxItems: 128, items: endpoint },
            closed: { type: 'boolean', const: closed },
        }, ['points', 'closed'])),
    ],
};
