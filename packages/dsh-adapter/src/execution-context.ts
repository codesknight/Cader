/** Model-facing projection only. Full receipts and Native payloads remain in
 * ExecutionSession and its immutable audit; this is never recovery evidence. */
const record = (value: unknown): Record<string, unknown> => value && typeof value === 'object' && !Array.isArray(value) ? value as Record<string, unknown> : {};
function bounded(value: unknown, depth = 0): unknown {
  if (typeof value === 'string') return value.length > 2048 ? value.slice(0, 2048) + ' [diagnostic truncated]' : value;
  if (value === null || typeof value === 'boolean' || typeof value === 'number') return value;
  if (depth >= 5) return { omitted: 'nested evidence retained in Harness audit' };
  if (Array.isArray(value)) return { count: value.length, preview: value.slice(0, 16).map(v => bounded(v, depth + 1)), complete: value.length <= 16 };
  return Object.fromEntries(Object.entries(record(value)).slice(0, 40).map(([k, v]) => [k, bounded(v, depth + 1)]));
}
function select(value: unknown, keys: string[]) {
  const r = record(value);
  return Object.fromEntries(keys.filter(k => k in r).map(k => [k, bounded(r[k])]));
}
const receiptKeys = ['contract', 'backend', 'instance_id', 'request_instance_id', 'request_id', 'request_document_id', 'operation', 'stage', 'status', 'outcome', 'native_invoked', 'native_acknowledged', 'observation', 'result_document_id', 'service_request_fingerprint', 'replay_safe', 'error'];
function operation(value: unknown) {
  const r = record(value), ids = r.created_entity_ids;
  return { ...select(r, ['operation_id', 'tool', 'target', 'outcome', 'stage', 'dispatched', 'native_dispatched', 'transport_dispatched', 'error', 'duration_ms']),
    ...(Array.isArray(ids) ? { created_entity_ids: ids.slice(0, 32), created_entity_count: ids.length, created_ids_complete: ids.length <= 32 } : {}),
    ...(r.execution_receipt ? { execution_receipt: select(r.execution_receipt, receiptKeys) } : {}) };
}
export function modelExecutionState(value: unknown): unknown {
  if (!value || typeof value !== 'object') return null;
  const r = record(value);
  const ops = Array.isArray(r.operations) ? r.operations : [], files = Array.isArray(r.file_operations) ? r.file_operations : [];
  return { ...select(r, ['frozen', 'local_connection_id', 'write_state', 'freeze', 'transport', 'cad_observation', 'scratch', 'native_target', 'native_binding', 'binding_error', 'evidence_support', 'counts', 'counts_scope', 'operation_mark', 'session_counts', 'file_counts', 'freeze_evidence', 'barrier_resolution', 'recovery']),
    artifact: r.artifact ? select(r.artifact, ['path', 'bytes', 'sha256', 'requested_path', 'file_contract', 'file_verification']) : null,
    operations: ops.slice(-8).map(operation), operation_count: ops.length,
    file_operations: files.slice(-3).map(operation), file_operation_count: files.length,
    freeze_operation: r.freeze_operation ? operation(r.freeze_operation) : null,
    evidence_scope: 'Bounded status summary, not full Native or recovery evidence. Full receipts, file query items and immutable history remain with Harness. Never replay older confirmed or unknown writes; use controlled reads for current geometry.' };
}
/** The same boundary applies to model-callable health/recovery/status tools. */
export function modelExecutionControlResult(value: unknown): unknown {
  const r = record(value);
  if ('operations' in r || 'write_state' in r) return { ...modelExecutionState(r) as object, ...select(r, ['recovered', 'replayed', 'reason', 'note']) };
  return { ...select(r, ['connected', 'discovered', 'exposed', 'scratch', 'frozen', 'recovered', 'replayed', 'reason', 'hint', 'backend', 'backend_metadata_note']),
    ...(r.health ? { health: modelExecutionState(r.health) } : {}),
    ...(r.receipt ? { receipt: select(r.receipt, receiptKeys) } : {}),
    ...(r.evidence ? { evidence: select(r.evidence, receiptKeys) } : {}) };
}
