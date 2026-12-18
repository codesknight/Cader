import { assertToolArguments } from './tool-validation.js';
import { EvidenceProtocolError } from './execution-evidence.js';

export interface EntityPresence {
    contract: 'autocad-entity-presence/1';
    method: 'complete-model-space-id-enumeration/1';
    document_id: string;
    scope: 'model_space';
    requested_object_ids: string[];
    present_object_ids: string[];
    absent_object_ids: string[];
    complete: true;
    scanned_entity_count: number;
    native_count_before: number;
    native_count_after: number;
    revision: null;
    revision_mode: 'unsupported';
}
const ids = { type: 'array', maxItems: 64, uniqueItems: true, items: { type: 'string', pattern: '^[1-9][0-9]*$' } };
const count = { type: 'integer', minimum: 0, maximum: Number.MAX_SAFE_INTEGER };
const properties = {
    contract: { const: 'autocad-entity-presence/1' }, method: { const: 'complete-model-space-id-enumeration/1' },
    document_id: { type: 'string', minLength: 1 }, scope: { const: 'model_space' },
    requested_object_ids: { ...ids, minItems: 1 }, present_object_ids: ids, absent_object_ids: ids,
    complete: { const: true }, scanned_entity_count: count, native_count_before: count, native_count_after: count,
    revision: { type: 'null' }, revision_mode: { const: 'unsupported' },
};
/** This ID-only witness cannot replace geometry, batch, visual or file checks. */
export function parseEntityPresence(value: unknown, requested: readonly number[], document: string): EntityPresence {
    try {
        assertToolArguments({ name: 'COM_entity_presence', parameters: { type: 'object', additionalProperties: false, properties, required: Object.keys(properties) } }, value);
        const v = value as EntityPresence, expected = requested.map(String);
        if (!document || requested.length < 1 || requested.length > 64 || new Set(requested).size !== requested.length || requested.some(id => !Number.isSafeInteger(id) || id <= 0) || v.document_id !== document || JSON.stringify(v.requested_object_ids) !== JSON.stringify(expected)) throw Error('binding');
        const partition = [...v.present_object_ids, ...v.absent_object_ids];
        if (partition.length !== expected.length || new Set(partition).size !== partition.length || partition.some(id => !expected.includes(id)) || v.scanned_entity_count !== v.native_count_before || v.scanned_entity_count !== v.native_count_after || v.scanned_entity_count < v.present_object_ids.length) throw Error('partition/count');
        return structuredClone(v);
    } catch { throw new EvidenceProtocolError('MCP_ENTITY_PRESENCE_INVALID'); }
}
