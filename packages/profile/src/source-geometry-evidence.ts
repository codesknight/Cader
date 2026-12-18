import { IMAGE_VIEW_PREPARATION, SOURCE_GEOMETRY_ROLE_REVISION, parseSourceGeometrySupport,scopedGeometryClassifications } from '@cader/dsh-adapter';
import type {SourceGeometryClassification, ReferenceIndex, SourceItem, SourceGeometryRoleEvidence, SourceGeometrySupportInput, SourceGeometrySupportReport } from '@cader/dsh-adapter';
import type { SourceGeometryGroup } from './source-geometry-group.js';
import { sourceDigest } from './source-worklist.js';
import {sourceFrameTarget,sourceRectangle,sourceFrameVisualRequirements} from './source-frame-target.js';
import {assertSourceGeometryConfirmation} from './source-geometry-confirmation.js';
import type {SourceWorklist} from './source-worklist.js';
import {effectiveSourcePath} from './source-path-refinement.js';
import type {SourceFrameTargetInput} from '@cader/dsh-adapter';
import type {SourceGeometryConfirmation} from './source-geometry-confirmation.js';
export interface SourceGeometryEvidence {
    group_ref: string;
    targets_sha256: string;
    support: {
        path: string;
        report: SourceGeometrySupportReport;
    };
    roles: SourceGeometryRoleEvidence;
}
export function sourceGeometrySupportInput(index: ReferenceIndex, group: SourceGeometryGroup, targets: SourceItem[],confirmations:readonly SourceGeometryConfirmation[]=[]): SourceGeometrySupportInput {
    const frame=sourceFrameTarget(index,group.bounds,targets,confirmations);
    return { source: index.source, bounds: group.bounds, items: targets, outside: group.outside.map(r => r.target), ports: group.protected_ports, context_sha256: group.group_ref,...frame?{frame_completion:frame}:{} };
}
export function assertSourceGeometryEvidence(index: ReferenceIndex, group: SourceGeometryGroup, targets: SourceItem[], e: SourceGeometryEvidence,confirmations:readonly SourceGeometryClassification[]=[]) {
    if (!e || e.group_ref !== group.group_ref || e.targets_sha256 !== sourceDigest(targets))
        throw Error('SOURCE_GEOMETRY_EVIDENCE_BINDING');
    const input = sourceGeometrySupportInput(index, group, targets,confirmations as readonly SourceGeometryConfirmation[]), support = parseSourceGeometrySupport(e.support?.report, input);
    if (support.input_sha256 !== sourceDigest(input) || !support.geometry_supported)
        throw Error('SOURCE_GEOMETRY_SOURCE_SUPPORT_REQUIRED');
    const roles = e.roles, b = group.bounds;
    if(sourceDigest(roles?.user_source_facts??[])!==sourceDigest(scopedGeometryClassifications(confirmations,index.source.sha256,b)))throw Error('SOURCE_GEOMETRY_CONFIRMATION_BINDING');
    if (!roles || roles.contract !== 'cader-source-geometry-role/1' || roles.report_schema_revision !== SOURCE_GEOMETRY_ROLE_REVISION || roles.image_preparation_revision !== IMAGE_VIEW_PREPARATION || roles.source_sha256 !== index.source.sha256 || sourceDigest(roles.bounds) !== sourceDigest(b) || roles.quality_accepted !== false || roles.attempts?.length !== 2 || new Set(roles.attempts.map(a => a.id)).size !== 2)
        throw Error('SOURCE_GEOMETRY_INDEPENDENT_ROLES_REQUIRED');
    for (const [i, a] of roles.attempts.entries()) {
        const r = a.reading, pad = i === 0 ? 3 : 1, left = Math.max(0, b[0] - pad), top = Math.max(0, b[1] - pad), crop = { left, top, width: Math.min(index.source.width, b[2] + pad) - left, height: Math.min(index.source.height, b[3] + pad) - top };
        if(a.blank_recheck){
            const h=a.blank_recheck,w=h.witness,initial=h.initial_reading,box=w?.contrast_bounds,area=(b[2]-b[0])*(b[3]-b[1]);
            if(h.max_rechecks!==1||!h.initial_id||h.initial_id===a.id||initial?.status!=='clear'||initial.source_region_observable!==true||initial.contains_literal_text!==false||initial.source_blank!==true||!Array.isArray(initial.uncertainties)||initial.uncertainties.length||!initial.evidence||w?.contract!=='source-role-ink-witness/1'||w.source_sha256!==index.source.sha256||sourceDigest(w.bounds)!==sourceDigest(b)||w.contrast_threshold!==64||w.quality_accepted!==false||w.region_pixels!==area||!Number.isSafeInteger(w.contrast_pixels)||w.contrast_pixels<1||w.contrast_pixels>area||!Array.isArray(box)||box.length!==4||!box.every(Number.isSafeInteger)||box[0]<b[0]||box[1]<b[1]||box[2]>b[2]||box[3]>b[3]||box[2]<=box[0]||box[3]<=box[1]||w.contrast_pixels>(box[2]-box[0])*(box[3]-box[1]))throw Error('SOURCE_GEOMETRY_ROLE_RECHECK_INVALID');
        }
        if (!a.id || r.status !== 'clear' || r.source_region_observable !== true || r.contains_literal_text !== false || r.source_blank !== support.source_blank || !Array.isArray(r.uncertainties) || r.uncertainties.length || !r.evidence || !(/^[a-f0-9]{64}$/.test(a.view_sha256) && /^[a-f0-9]{64}$/.test(a.context_sha256)) || sourceDigest(a.view.crop) !== sourceDigest(crop) || a.view.display_scale !== Math.min(8, Math.max(1, Math.ceil(768 / Math.max(crop.width, crop.height)))))
            throw Error('SOURCE_GEOMETRY_INDEPENDENT_ROLES_REQUIRED');
    }
}

/** Current acknowledged targets only. Archived revisions or retired IDs cannot
 * mask residuals or satisfy a new user's frame count. */
export function activeSourceFrameTarget(index:ReferenceIndex,work:SourceWorklist):SourceFrameTargetInput|undefined{
 const all=work.source_geometry_confirmations??[];if(!all.some(f=>f.classification==='frame-outline-intent'))return undefined;for(const f of all)assertSourceGeometryConfirmation(f);
 const frames:SourceFrameTargetInput['frames']=[],used=new Map<string,SourceFrameTargetInput['confirmations'][number]>(),seen=new Set<string>();
 for(const rev of work.source_geometry_revisions??[]){const report=(rev.evidence?.support.report as SourceGeometrySupportReport)?.frame_completion;if(!rev.complete||rev.unknown||!report)continue;
  if(!report.eligible||report.quality_accepted!==false)throw Error('SOURCE_FRAME_TARGET_INVALID');
  const {group_ref,...groupBody}=rev.group;if(sourceDigest(groupBody)!==group_ref)throw Error('SOURCE_GEOMETRY_GROUP_CHANGED');
  const reviewedFacts=(rev.evidence.roles.user_source_facts??[]).map(r=>{const f=all.find(f=>f.receipt_id===r.receipt_id);if(!f)throw Error('SOURCE_FRAME_CONFIRMATION_BINDING');return f;});
  const ids=new Set(rev.evidence.support.report.proposed_item_ids),inside=rev.targets.map(t=>t.item).filter(t=>ids.has(t.id));assertSourceGeometryEvidence(index,rev.group,inside,rev.evidence,reviewedFacts);
  for(const frame of report.frames){const fact=all.find(f=>f.receipt_id===frame.confirmation_id),declared=report.confirmations.find(f=>f.receipt_id===frame.confirmation_id);if(!fact||!declared||sourceDigest(declared)!==sourceDigest(scopedGeometryClassifications([fact],index.source.sha256,fact.bounds)[0]))throw Error('SOURCE_FRAME_CONFIRMATION_BINDING');
   const item=index.items.find(i=>i.id===frame.item_id),state=work.items[frame.item_id];if(!item||item.kind!=='path'||!state)continue;
   if(!['committed','verified'].includes(state.status)||state.pending_path_revision)continue;
   const path=effectiveSourcePath(index,item,state);if(sourceDigest(sourceRectangle(path))!==sourceDigest(frame.bounds)||path.stroke_width!==frame.width)continue;
   const key=sourceDigest({confirmation_id:frame.confirmation_id,bounds:frame.bounds});if(seen.has(key))continue;seen.add(key);used.set(fact.receipt_id,declared);frames.push(structuredClone(frame));
  }
 }
 if(!frames.length)return undefined;if(used.size>8||frames.length>128)throw Error('SOURCE_FRAME_TARGET_CAPACITY');
 return {contract:'source-user-frame-target/1',confirmations:[...used.values()],frames};
}
export function sourceFrameIntentChecks(index:ReferenceIndex,work:SourceWorklist){
 const target=activeSourceFrameTarget(index,work);
 return (work.source_geometry_confirmations??[]).filter(f=>f.classification==='frame-outline-intent').map(f=>{assertSourceGeometryConfirmation(f);const count=target?.frames.filter(r=>r.confirmation_id===f.receipt_id).length??0;return{id:'source_frames_'+f.receipt_id.slice(0,16),status:count===f.restoration!.expected_count?'pass' as const:'fail' as const,evidence:JSON.stringify({confirmation_id:f.receipt_id,expected:f.restoration!.expected_count,current_closed_frame_targets:count,scope:f.bounds,note:'Native consistency and actual visual checks remain independently required'})};});
}

/** User goals are independently outstanding until current acknowledged target
 * evidence exists. A reader saying raw scan pixels match cannot waive them. */
export function sourceFrameRepairState(index:ReferenceIndex,work:SourceWorklist,box:[number,number,number,number]){
 const facts=scopedGeometryClassifications(work.source_geometry_confirmations??[],index.source.sha256,box).filter(f=>f.classification==='frame-outline-intent');
 if(!facts.length)return [];
 const target=activeSourceFrameTarget(index,work);
 return facts.map(f=>{const count=target?.frames.filter(r=>r.confirmation_id===f.receipt_id).length??0;return{confirmation_id:f.receipt_id,bounds:f.bounds,expected_closed_frames:f.restoration!.expected_count,current_acknowledged_frames:count,status:count===f.restoration!.expected_count?'pass' as const:'pending' as const,authority:'Program goal progress only; not a visual verdict or write authorization'};});
}
export function sourceFrameClearance(index:ReferenceIndex,work:SourceWorklist,target:[number,number,number,number],visible:[number,number,number,number],checklist:{requirement_id:string;status:string}[]=[]){
 const facts=scopedGeometryClassifications(work.source_geometry_confirmations??[],index.source.sha256,visible);
 const requirements=sourceFrameVisualRequirements({geometry:facts.map(f=>({confirmation_id:f.receipt_id,classification:f.classification,restoration:f.restoration}))});
 return sourceFrameRepairState(index,work,target).every(f=>f.status==='pass')&&requirements.every(r=>checklist.some(c=>c.requirement_id===r.id&&c.status==='pass'));
}
