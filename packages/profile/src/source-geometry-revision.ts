import { mkdir, readFile, writeFile } from 'node:fs/promises';
import {sourceGeometryPathHistory} from './source-path-history.js';
import { join } from 'node:path';
import { parseReferenceIndex } from '@cader/dsh-adapter';
import type { ReferenceIndex, SourceItem, PixelBox, SourceGeometryInputPrimitive } from '@cader/dsh-adapter';
import { sourceDigest, assertSourceWorklist, sourceItemOperation, verifySourceCheckpoint, cadRequestDigest } from './source-worklist.js';
import type { SourceWorklist, SourceState } from './source-worklist.js';
import type { CadOperationRecord } from './execution.js';
import { sourceGeometryTargets } from './source-geometry-primitives.js';
import { sourceGeometryResolvedPixelShapes } from './source-geometry-port-references.js';
import type { SourceGeometryGroup } from './source-geometry-group.js';
import { assertSourceGeometryEvidence } from './source-geometry-evidence.js';
import type { SourceGeometryEvidence } from './source-geometry-evidence.js';
type Leaf = {
    tool: string;
    arguments: Record<string, unknown>;
};
export interface SourceGeometryProposal {
    group_ref: string;
    bounds: PixelBox;
    shapes: SourceGeometryInputPrimitive[];
    coordinate_space?: 'source-pixels' | 'group-normalized';
}
export interface SourceGeometryRevision {
    contract: 'cader-source-geometry-revision/1';
    source_sha256: string;
    parent_index_path: string;
    parent_index_sha256: string;
    proposal: SourceGeometryProposal;
    group: SourceGeometryGroup;
    evidence: SourceGeometryEvidence;
    targets: {
        item: Extract<SourceItem, {
            kind: 'path';
        }>;
        state: SourceState;
        entity_id?: number;
    }[];
    deleted_entity_ids: number[];
    operations: {
        operation_id: string;
        tool: string;
        request_arguments_sha256: string;
    }[];
    complete: boolean;
    unknown?: boolean;
    integrity_failure?: string;
    quality_accepted: false;
    repair_round?: number;
    local_review?: unknown;
}
const overlaps = (a: PixelBox, b: PixelBox) => a[0] < b[2] && a[2] > b[0] && a[1] < b[3] && a[3] > b[1];
/** Query and compiler use exactly the same geometry-migration admission.
 * Historical single-path revisions are provenance, not this separate quota. */
export function sourceGeometryMigrationBudget(work: SourceWorklist, group: SourceGeometryGroup) {
    const lineage = new Set(group.prior.flatMap(p => [p.item.id, ...p.state.geometry_lineage ?? []]));
    const used = (work.source_geometry_revisions ?? []).filter(r => overlaps(r.group.bounds, group.bounds) || r.group.prior.some(p => lineage.has(p.item.id) || p.state.geometry_lineage?.some(id => lineage.has(id)))).length;
    return { used, limit: 3, remaining: Math.max(0, 3 - used), old_path_revisions_consume_this_budget: false, quality_accepted: false };
}
/** A new representation has separate bounded migration history. Old path
 * revisions remain attached as provenance and are never reset or replayed. */
export function sourceGeometryCandidate(index: ReferenceIndex, work: SourceWorklist, group: SourceGeometryGroup, proposal: SourceGeometryProposal) {
    const { group_ref, ...body } = group;
    if (sourceDigest(body) !== group_ref)
        throw Error('SOURCE_GEOMETRY_GROUP_CHANGED');
    if (proposal.group_ref !== group.group_ref || sourceDigest(proposal.bounds) !== sourceDigest(group.bounds) || group.parent_index_sha256 !== work.index_sha256 || group.source_sha256 !== index.source.sha256)
        throw Error('SOURCE_GEOMETRY_GROUP_CHANGED');
    const lineage = new Set(group.prior.flatMap(p => [p.item.id, ...p.state.geometry_lineage ?? []]));
    if (sourceGeometryMigrationBudget(work, group).remaining === 0)
        throw Error('SOURCE_GEOMETRY_MIGRATION_LIMIT');
    const inside = sourceGeometryTargets(index.source, proposal.bounds, sourceGeometryResolvedPixelShapes(group, proposal.shapes, proposal.coordinate_space));
    // Raster proximity cannot prove CAD connectivity. Every preserved exterior
    // endpoint must have an exact replacement vertex at the same boundary.
    const missing_protected_port_indices:number[]=[];
    for (const [portIndex,port] of group.protected_ports.entries()) {
        const vertical = port.side === 'left' || port.side === 'right';
        const edge = group.bounds[port.side === 'left' ? 0 : port.side === 'right' ? 2 : port.side === 'top' ? 1 : 3];
        if (!inside.some(item => item.points.some(p => Math.abs(p[vertical ? 0 : 1] - edge) < 1e-7 && Math.abs(p[vertical ? 1 : 0] - port.coordinate) < 1e-7)))
            missing_protected_port_indices.push(portIndex);
    }
    if(missing_protected_port_indices.length)throw Error('SOURCE_GEOMETRY_EXTERIOR_CONNECTION_REQUIRED',{cause:{missing_protected_port_indices}});
    for (const item of inside) {
        const t = index.tiles[group.owner]!.owner;
        item.owner_point = [(t[0] + t[2]) / 2, (t[1] + t[3]) / 2];
    }
    const targets = [...inside, ...group.outside.map(p => structuredClone(p.target))];
    if (new Set(targets.map(t => t.id)).size !== targets.length || targets.some(t => work.items[t.id]))
        throw Error('SOURCE_GEOMETRY_TARGET_COLLISION');
    return { inside, targets, lineage: [...lineage] };
}
/** Exact acknowledged-prefix projection, never a quality verdict. */
export function sourceGeometryProjection(index: ReferenceIndex, work: SourceWorklist) {
    const r = work.pending_source_geometry;
    if (!r || r.unknown || r.integrity_failure || r.source_sha256 !== index.source.sha256 || r.parent_index_sha256 !== work.index_sha256 || r.parent_index_path !== work.index_path)
        throw Error('SOURCE_GEOMETRY_PENDING_BINDING');
    const candidate = sourceGeometryCandidate(index, work, r.group, r.proposal);
    assertSourceGeometryEvidence(index, r.group, candidate.inside, r.evidence,work.source_geometry_confirmations);
    if (sourceDigest(candidate.targets) !== sourceDigest(r.targets.map(t => t.item)) || r.group.prior.some(p => sourceDigest(index.items.find(i => i.id === p.item.id)) !== sourceDigest(p.item) || sourceDigest(work.items[p.item.id]) !== sourceDigest(p.state)))
        throw Error('SOURCE_GEOMETRY_PENDING_CHANGED');
    const oldIds = r.group.prior.map(p => p.state.entity_ids[0]!);
    const created = r.targets.filter(t => t.entity_id !== undefined);
    if (new Set(r.deleted_entity_ids).size !== r.deleted_entity_ids.length || r.deleted_entity_ids.some(id => !oldIds.includes(id)) || new Set(created.map(t => t.entity_id)).size !== created.length || created.some(t => !Number.isSafeInteger(t.entity_id) || t.entity_id! <= 0 || Object.values(work.items).some(s => s.entity_ids.includes(t.entity_id!))))
        throw Error('SOURCE_GEOMETRY_PREFIX_INVALID');
    const retired = new Set(r.group.prior.filter(p => r.deleted_entity_ids.includes(p.state.entity_ids[0]!)).map(p => p.item.id));
    const next = { ...index, items: [...index.items.filter(i => !retired.has(i.id)), ...created.map(t => t.item)] }, states = { ...work.items };
    for (const id of retired)
        delete states[id];
    for (const t of created)
        states[t.item.id] = { ...t.state, status: 'committed', entity_ids: [t.entity_id!] };
    const { pending_source_geometry: _pending, ...plain } = work;
    return { index: next, work: { ...plain, index_sha256: sourceDigest(next), items: states } as SourceWorklist };
}
export function prepareSourceGeometryRevision(index: ReferenceIndex, work: SourceWorklist, group: SourceGeometryGroup, proposal: SourceGeometryProposal, evidence: SourceGeometryEvidence, entities: Record<string, any>[], root: string, mark: number, capacity: number) {
    assertSourceWorklist(index, work);
    if (work.active_batch || work.pending_source_label || !root || Object.values(work.items).some(s => s.status === 'unknown' || s.pending_path_revision))
        throw Error('SOURCE_GEOMETRY_TRANSACTION_BUSY');
    let r = work.pending_source_geometry;
    if (r) {
        if (r.complete || r.unknown || sourceDigest(r.proposal) !== sourceDigest(proposal))
            throw Error('SOURCE_GEOMETRY_PENDING_CHANGED');
        const p = sourceGeometryProjection(index, work);
        if (!verifySourceCheckpoint(p.index, p.work, entities).ok)
            throw Error('SOURCE_GEOMETRY_PREFIX_NATIVE_MISMATCH');
    }
    else {
        const c = sourceGeometryCandidate(index, work, group, proposal);
        assertSourceGeometryEvidence(index, group, c.inside, evidence,work.source_geometry_confirmations);
        if (!verifySourceCheckpoint(index, work, entities).ok)
            throw Error('SOURCE_GEOMETRY_NATIVE_PRECONDITION');
        const {history,duplicate_count} = sourceGeometryPathHistory(group.prior.map(p=>p.state));
        r = { contract: 'cader-source-geometry-revision/1', source_sha256: index.source.sha256, parent_index_path: work.index_path, parent_index_sha256: work.index_sha256, proposal: structuredClone(proposal), group: structuredClone(group), evidence: structuredClone(evidence), targets: c.targets.map(item => ({ item, state: { status: 'accepted', entity_ids: [], operation_ids: [], geometry_lineage: c.lineage, path_revision_history: structuredClone(history), ...(duplicate_count?{path_revision_history_duplicate_count:duplicate_count}:{}), source_evidence: { kind: 'bounded-source-geometry-migration', evidence_sha256: sourceDigest(evidence), quality_accepted: false } } })), deleted_entity_ids: [], operations: [], complete: false, quality_accepted: false };
    }
    const leaves: Leaf[] = [...r.targets.filter(t => !t.entity_id).map(t => sourceItemOperation(index, t.item, t.state)), ...r.group.prior.filter(p => !r!.deleted_entity_ids.includes(p.state.entity_ids[0]!)).map(p => ({ tool: 'mcp__autocad__delete_entity', arguments: { object_id: p.state.entity_ids[0]! } }))];
    if (!leaves.length || leaves.length > capacity)
        throw Error('SOURCE_GEOMETRY_PATCH_CAPACITY');
    work.pending_source_geometry = r;
    work.active_batch = { root_call_id: root, ids: group.prior.map(p => p.item.id), operation_mark: mark, arguments_sha256: leaves.map(o => cadRequestDigest(o.tool, o.arguments)), mode: 'refine-source-geometry', geometry_operations: leaves };
    return { operations: leaves };
}
export function reconcileSourceGeometryRevision(work: SourceWorklist, operations: CadOperationRecord[]) {
    const b = work.active_batch, r = work.pending_source_geometry;
    if (b?.mode !== 'refine-source-geometry' || !b.geometry_operations || !r)
        throw Error('SOURCE_GEOMETRY_PENDING_MISSING');
    if (r.integrity_failure)
        throw Error(r.integrity_failure);
    const fail = (code: string): never => { r.integrity_failure = code; r.unknown = true; throw Error(code); };
    let confirmed = true;
    for (const [i, leaf] of b.geometry_operations.entries()) {
        const rows = operations.filter(o => o.tool_call_id === `${b.root_call_id}:patch:${i}`);
        if (rows.length > 1)
            fail('SOURCE_GEOMETRY_DUPLICATE_LEAF');
        const op = rows[0];
        if (!op)
            break;
        if (op.request_arguments_sha256 !== b.arguments_sha256[i] || op.tool.split('__').at(-1) !== leaf.tool.split('__').at(-1))
            fail('SOURCE_GEOMETRY_ARGUMENT_BINDING');
        if (r.operations.some(p => p.operation_id === op.operation_id))
            continue;
        if (['unknown', 'committed_observation_failed'].includes(op.outcome)) {
            r.unknown = true;
            return;
        }
        if (op.outcome !== 'committed') {
            confirmed = false;
            break;
        }
        // Core recovery alone may replace an observation-failed in-memory outcome.
        // This module cannot infer or upgrade a dispatch-unknown operation.
        if (r.unknown && op.stage !== 'reconciled')
            fail('SOURCE_GEOMETRY_CORE_RECOVERY_REQUIRED');
        const a = op.execution_receipt?.affected_entities;
        if (op.execution_receipt?.native_acknowledged !== true || op.execution_receipt.status !== 'succeeded' || !a || !a.complete)
            fail('SOURCE_GEOMETRY_ACK_REQUIRED');
        if (leaf.tool.endsWith('__draw_polyline')) {
            const target = r.targets.find(t => !t.entity_id);
            if (!target || op.created_entity_ids?.length !== 1 || !Number.isSafeInteger(op.created_entity_ids[0]) || op.created_entity_ids[0]! <= 0 || sourceDigest(a!.created.map(Number)) !== sourceDigest(op.created_entity_ids) || a!.deleted.length || a!.modified.length || Object.values(work.items).some(s => s.entity_ids.includes(op.created_entity_ids![0]!)) || r.targets.some(t => t.entity_id === op.created_entity_ids![0]))
                fail('SOURCE_GEOMETRY_CREATE_RECEIPT');
            target!.entity_id = op.created_entity_ids![0]!;
        }
        else {
            const id = leaf.arguments.object_id as number;
            if (op.created_entity_ids?.length || r.targets.some(t => !t.entity_id) || !r.group.prior.some(p => p.state.entity_ids[0] === id) || r.deleted_entity_ids.includes(id) || sourceDigest(a!.deleted.map(Number)) !== sourceDigest([id]) || a!.created.length || a!.modified.length)
                fail('SOURCE_GEOMETRY_DELETE_RECEIPT');
            r.deleted_entity_ids.push(id);
        }
        r.operations.push({ operation_id: op.operation_id, tool: leaf.tool, request_arguments_sha256: op.request_arguments_sha256! });
        r.unknown = false;
    }
    r.complete = confirmed && r.targets.every(t => Boolean(t.entity_id)) && r.deleted_entity_ids.length === r.group.prior.length;
}
export async function finalizeSourceGeometryRevision(index: ReferenceIndex, work: SourceWorklist, entities: Record<string, any>[], directory: string) {
    const r = work.pending_source_geometry;
    if (!r?.complete || r.unknown)
        throw Error('SOURCE_GEOMETRY_COMPLETE_ACK_REQUIRED');
    const p = sourceGeometryProjection(index, work);
    if (!verifySourceCheckpoint(p.index, p.work, entities).ok)
        throw Error('SOURCE_GEOMETRY_FINAL_NATIVE_MISMATCH');
    const retired = new Set(r.group.prior.map(p => p.item.id));
    const next = parseReferenceIndex({ ...p.index, engine: { ...index.engine, source_geometry_parent: { path: work.index_path, sha256: work.index_sha256 }, source_geometry_revision_sha256: sourceDigest(r) } }, index.source), sha = sourceDigest(next), folder = join(directory, 'source-geometry-index-migrations'), path = join(folder, sha + '.json');
    await mkdir(folder, { recursive: true });
    try {
        await writeFile(path, JSON.stringify(next), { flag: 'wx' });
    }
    catch (e) {
        if ((e as NodeJS.ErrnoException).code !== 'EEXIST' || sourceDigest(JSON.parse(await readFile(path, 'utf8'))) !== sha)
            throw e;
    }
    const migration = { ...structuredClone(r), index_path: path, index_sha256: sha, native_snapshot_sha256: sourceDigest(entities) };
    for (const id of retired)
        delete work.items[id];
    for (const t of r.targets)
        work.items[t.item.id] = { ...structuredClone(t.state), status: 'committed', entity_ids: [t.entity_id!], operation_ids: r.operations.map(o => o.operation_id) };
    (work.source_geometry_revisions ??= []).push(migration);
    work.index_path = path;
    work.index_sha256 = sha;
    delete work.pending_source_geometry;
    work.active_batch = null;
    work.pending_review_ids = [...new Set([...(work.pending_review_ids ?? []).filter(id => !retired.has(id)), ...r.targets.map(t => t.item.id)])];
    Object.assign(index, next);
    return migration;
}
