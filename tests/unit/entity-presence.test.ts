import test from 'node:test';
import assert from 'node:assert/strict';
import { parseEntityPresence, observedArguments, parseExecutionEnvelope } from '@cader/dsh-adapter';

const witness = () => ({ contract: 'autocad-entity-presence/1', method: 'complete-model-space-id-enumeration/1', document_id: 'document-A', scope: 'model_space', requested_object_ids: ['42', '43'], present_object_ids: ['43'], absent_object_ids: ['42'], complete: true, scanned_entity_count: 4000, native_count_before: 4000, native_count_after: 4000, revision: null, revision_mode: 'unsupported' });
test('presence partitions only the exact requested IDs and preserves its unsupported revision', () => {
    const raw = witness(), parsed = parseEntityPresence(raw, [42, 43], 'document-A');
    assert.deepEqual(parsed, raw); parsed.absent_object_ids.push('99'); assert.deepEqual(raw.absent_object_ids, ['42']);
});
const invalid: [string, (v: any) => void][] = [
    ['wrong document', v => { v.document_id = 'document-B'; }],
    ['wrong contract', v => { v.contract = 'unproven/1'; }],
    ['cache is not Native enumeration', v => { v.method = 'cache/1'; }],
    ['paper space is not model space', v => { v.scope = 'paper_space'; }],
    ['incomplete', v => { v.complete = false; }],
    ['missing result', v => { v.absent_object_ids = []; }],
    ['extra result', v => { v.absent_object_ids.push('99'); }],
    ['contradictory partition', v => { v.present_object_ids.push('42'); }],
    ['wrong request', v => { v.requested_object_ids.reverse(); }],
    ['duplicate', v => { v.absent_object_ids = ['42', '42']; }],
    ['count changed', v => { v.native_count_after++; }],
    ['incomplete enumeration', v => { v.scanned_entity_count--; }],
    ['impossible count', v => { v.scanned_entity_count = v.native_count_before = v.native_count_after = 0; }],
    ['invented authoritative revision', v => { v.revision = 4; }],
    ['invented approval', v => { v.quality_accepted = true; }],
];
for (const [name, alter] of invalid) test('presence rejects ' + name, () => {
    const value = witness(); alter(value);
    assert.throws(() => parseEntityPresence(value, [42, 43], 'document-A'), /MCP_ENTITY_PRESENCE_INVALID/);
});
test('presence mapping rejects extra arguments and expected unsafe IDs', () => {
    assert.deepEqual(observedArguments('query_entity_presence', { object_ids: [42] }), { operation: 'query_entity_presence', arguments: { object_ids: [42] } });
    assert.throws(() => observedArguments('query_entity_presence', { object_ids: [42], layer: 'other' }));
    for (const ids of [[], [0], [42, 42], [Number.MAX_SAFE_INTEGER + 1]]) assert.throws(() => parseEntityPresence(witness(), ids, 'document-A'));
});
test('the new evidence operation is a read, never a hidden Native mutator', () => {
    const request = { instance_id: 'instance-A', document_id: 'document-A', request_id: 'presence-read', operation: 'query_entity_presence', arguments: { object_ids: [42] } };
    const receipt: any = { contract: 'autocad-execution/1', backend: 'com', instance_id: request.instance_id, request_instance_id: request.instance_id, request_id: request.request_id, operation: request.operation, request_document_id: request.document_id, result_document_id: request.document_id, status: 'succeeded', stage: 'completed', revision: null, revision_mode: 'unsupported', native_invoked: false, native_acknowledged: false, native_actions: [], observation: 'succeeded', affected_entities: { created: [], modified: [], deleted: [], complete: true }, service_request_fingerprint: 'a'.repeat(64), fingerprint_algorithm: 'sha256-canonical-com-request-v1', retention: { scope: 'python_backend_lifetime', terminal_ttl_seconds: 600, capacity: 2048 }, error: null };
    assert.doesNotThrow(() => parseExecutionEnvelope({ receipt, result: {} }, request));
    receipt.native_actions = [{ name: 'Delete', acknowledged: true }]; receipt.native_invoked = receipt.native_acknowledged = true;
    assert.throws(() => parseExecutionEnvelope({ receipt, result: {} }, request), /MCP_NATIVE_ACK_CONTRADICTION/);
});
