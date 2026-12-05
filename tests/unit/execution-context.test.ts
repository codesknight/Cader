import assert from 'node:assert/strict';
import test from 'node:test';
import { modelExecutionState, modelExecutionControlResult } from '@cader/dsh-adapter';

test('large file receipts stay in evidence and never enter model status context', () => {
  const payload = Array.from({ length: 3620 }, (_, i) => ({ object_id: i + 1, coordinates: Array(80).fill(42), text: 'private-native-payload' }));
  const receipt = { contract: 'autocad-execution/1', request_id: 'readback', stage: 'completed', native_invoked: true, file_result: { items: payload } };
  const op = { operation_id: 'saved-readback', tool: 'query_verification_entities', outcome: 'committed', execution_receipt: receipt };
  const facts = { frozen: true, local_connection_id: 'same-owner', native_target: { instance_id: 'mcp', document_id: 'working' },
    freeze: { operation_id: 'unknown-write', outcome: 'unknown' }, recovery: { eligible: false, reason: 'DISPATCH_OUTCOME_UNCONFIRMED' },
    artifact: { path: 'saved.dwg', sha256: 'hash', file_verification: { status: 'verified', entity_count: 3620 } },
    session_counts: { committed: 607, unknown: 1 }, operations: [...Array(606).fill({ outcome: 'committed' }), op], file_operations: [...Array(39).fill({ outcome: 'committed' }), op], extra_payload: payload };
  const original = JSON.stringify(facts);
  const state = modelExecutionState(facts) as any, encoded = JSON.stringify(state);
  assert.ok(encoded.length < 20_000);
  assert.ok(!encoded.includes('private-native-payload'));
  assert.equal(state.frozen, true);
  assert.equal(state.freeze.outcome, 'unknown');
  assert.equal(state.recovery.eligible, false);
  assert.deepEqual(state.native_target, facts.native_target);
  assert.equal(state.artifact.file_verification.status, 'verified');
  assert.equal(state.operations.length, 8); assert.equal(state.file_operations.length, 3);
  assert.equal(state.operation_count, 607); assert.equal(state.file_operation_count, 40);
  assert.equal(JSON.stringify(facts), original, 'projection must not mutate retained evidence');
  for (const value of [facts, { health: facts, connected: true }, { receipt, recovered: false }]) {
    const result = JSON.stringify(modelExecutionControlResult(value));
    assert.ok(result.length < 20_000); assert.ok(!result.includes('private-native-payload'));
  }
});

test('status previews explicitly mark incomplete created ID lists and bound hostile diagnostics', () => {
  const state = modelExecutionState({ operations: [{ created_entity_ids: Array.from({ length: 100 }, (_, i) => i + 1), error: 'x'.repeat(100_000) }], recovery: { eligible: false } }) as any;
  assert.equal(state.operations[0].created_entity_count, 100);
  assert.equal(state.operations[0].created_ids_complete, false);
  assert.equal(state.operations[0].created_entity_ids.length, 32);
  assert.match(state.operations[0].error, /diagnostic truncated/);
  assert.equal(modelExecutionState(undefined), null);
});
