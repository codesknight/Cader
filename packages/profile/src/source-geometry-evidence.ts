import { IMAGE_VIEW_PREPARATION, SOURCE_GEOMETRY_ROLE_REVISION, parseSourceGeometrySupport,scopedGeometryClassifications } from '@cader/dsh-adapter';
import type {SourceGeometryClassification, ReferenceIndex, SourceItem, SourceGeometryRoleEvidence, SourceGeometrySupportInput, SourceGeometrySupportReport } from '@cader/dsh-adapter';
import type { SourceGeometryGroup } from './source-geometry-group.js';
import { sourceDigest } from './source-worklist.js';
export interface SourceGeometryEvidence {
    group_ref: string;
    targets_sha256: string;
    support: {
        path: string;
        report: SourceGeometrySupportReport;
    };
    roles: SourceGeometryRoleEvidence;
}
export function sourceGeometrySupportInput(index: ReferenceIndex, group: SourceGeometryGroup, targets: SourceItem[]): SourceGeometrySupportInput {
    return { source: index.source, bounds: group.bounds, items: targets, outside: group.outside.map(r => r.target), ports: group.protected_ports, context_sha256: group.group_ref };
}
export function assertSourceGeometryEvidence(index: ReferenceIndex, group: SourceGeometryGroup, targets: SourceItem[], e: SourceGeometryEvidence,confirmations:readonly SourceGeometryClassification[]=[]) {
    if (!e || e.group_ref !== group.group_ref || e.targets_sha256 !== sourceDigest(targets))
        throw Error('SOURCE_GEOMETRY_EVIDENCE_BINDING');
    const input = sourceGeometrySupportInput(index, group, targets), support = parseSourceGeometrySupport(e.support?.report, input);
    if (support.input_sha256 !== sourceDigest(input) || !support.geometry_supported)
        throw Error('SOURCE_GEOMETRY_SOURCE_SUPPORT_REQUIRED');
    const roles = e.roles, b = group.bounds;
    if(sourceDigest(roles?.user_source_facts??[])!==sourceDigest(scopedGeometryClassifications(confirmations,index.source.sha256,b)))throw Error('SOURCE_GEOMETRY_CONFIRMATION_BINDING');
    if (!roles || roles.contract !== 'cader-source-geometry-role/1' || roles.report_schema_revision !== SOURCE_GEOMETRY_ROLE_REVISION || roles.image_preparation_revision !== IMAGE_VIEW_PREPARATION || roles.source_sha256 !== index.source.sha256 || sourceDigest(roles.bounds) !== sourceDigest(b) || roles.quality_accepted !== false || roles.attempts?.length !== 2 || new Set(roles.attempts.map(a => a.id)).size !== 2)
        throw Error('SOURCE_GEOMETRY_INDEPENDENT_ROLES_REQUIRED');
    for (const [i, a] of roles.attempts.entries()) {
        const r = a.reading, pad = i === 0 ? 3 : 1, left = Math.max(0, b[0] - pad), top = Math.max(0, b[1] - pad), crop = { left, top, width: Math.min(index.source.width, b[2] + pad) - left, height: Math.min(index.source.height, b[3] + pad) - top };
        if (!a.id || r.status !== 'clear' || r.source_region_observable !== true || r.contains_literal_text !== false || r.source_blank !== support.source_blank || !Array.isArray(r.uncertainties) || r.uncertainties.length || !r.evidence || !(/^[a-f0-9]{64}$/.test(a.view_sha256) && /^[a-f0-9]{64}$/.test(a.context_sha256)) || sourceDigest(a.view.crop) !== sourceDigest(crop) || a.view.display_scale !== Math.min(8, Math.max(1, Math.ceil(768 / Math.max(crop.width, crop.height)))))
            throw Error('SOURCE_GEOMETRY_INDEPENDENT_ROLES_REQUIRED');
    }
}
