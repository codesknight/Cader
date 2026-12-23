import {SourceStructureCatalog} from './source-structure.js';
import {isSourceLabelHypothesisRefusal} from './source-label-query-refusal.js';
import {sourceWindowVisitKey,sourceWindowReviewPriority} from './source-window-visit.js';
import {sourcePathRevisionCount} from './source-path-history.js';
import{SOURCE_GROUNDING_REVISION}from'@cader/dsh-adapter';
import{scopedGeometryClassifications}from'@cader/dsh-adapter';
import{assertSourceFrameCandidate}from'./source-frame-target.js';
import{pendingSourceGeometryQuestions,pendingConfirmedSourceGeometryOwner}from'./source-geometry-confirmation.js';
import {sourceQueryBounds,sourceQueryFrame,sourceNormalizedPorts} from './source-query-frame.js';
import {scheduleSourceQueryOwnerHandoff} from './source-query-owner.js';
import {MAX_SOURCE_GEOMETRY_SHAPES,sourceGeometryScopeFeedback} from './source-geometry-primitives.js';
import {matchingSourceLabelConfirmation,pendingSourceLabelQuestions,sourceLabelConfirmationMemberships,pendingConfirmedSourceLabelOwner} from './source-label-confirmation.js';
import {knownSourceTexts,knownSourceTextObservation,assertSourceTextRefitScope} from './source-text-inspection.js';
import {SOURCE_LABEL_REPORT_REVISION,SOURCE_LABEL_ORIENTATION_REVISION,SOURCE_LABEL_CONTEXT_REVISION,sourceLabelSearchCrop,assertToolArguments} from '@cader/dsh-adapter';
import {inspectSourceRepair,sourceRepairPlanningViews} from './source-repair-inspection.js';
import {reassessSourceRepair} from './source-repair-reassessment.js';
import { sourceTypographyInputs, inkProof, prepareTextRefitBatch, typographyCandidates } from './source-typography.js';
import {sourcePathCandidate,prepareSourcePathRefinement,sourcePathRepairContext,sourceRepairQueryScope,sourceRepairOwnerRoutes,currentSourceRepairReports,effectiveSourcePath,sourcePathRejectionKey,sourcePathRepairEvidenceKey,sourceRepairOwnerOrder} from './source-path-refinement.js';
import {IMAGE_VIEW_PREPARATION} from '@cader/dsh-adapter';
import type {SourcePathCandidate} from './source-path-refinement.js';
import {sourceGeometryGroup} from './source-geometry-group.js';
import {sourceGeometryLineHypotheses} from './source-geometry-line-hypotheses.js';
import {sourceGeometryCircleHypotheses} from './source-geometry-circle-hypotheses.js';
import {sourceGeometryPortReferences,sourceGeometryConnectionFeedback} from './source-geometry-port-references.js';
import {sourceGeometryBoundaryContext,sourceGeometryQueryAlternatives,SOURCE_GEOMETRY_WIDTH_CAPABILITY} from './source-geometry-query-alternatives.js';
import {sourceGeometryCandidate,sourceGeometryMigrationBudget,sourceGeometryPreservationOptions,prepareSourceGeometryRevision,finalizeSourceGeometryRevision} from './source-geometry-revision.js';
import type {SourceGeometryProposal} from './source-geometry-revision.js';
import {sourceGeometrySupportInput,assertSourceGeometryEvidence,sourceFrameRepairState,sourceFrameClearance} from './source-geometry-evidence.js';
import {sourceLabelCandidate,sourceLabelGroup,sourceLabelQueryFeedback,sourceLabelSpacingRecheck,assertSourceLabelEvidence,prepareSourceLabelRevision,finalizeSourceLabelRevision} from './source-label-revision.js';
import type {SourceLabelProposal,SourceLabelEvidence} from '@cader/dsh-adapter';
import {discoverReportedSourceGaps,restoreArchivedSourceRepairs} from './source-local-gap.js';
import {reviewSourceWindowPairs,sourceWindowPairsAccepted,sourceRetainedDetailAccepted} from './source-window-review.js';
import {scopedSourceUserFacts,sourceFidelityRequirements} from './source-user-facts.js';
import {retainedSourceDetails,sourceDetailNativeHash,sourceDetailHistory,sourceDetailState,sourceDetailTargetsByRegion} from './source-detail-obligations.js';
import {extendSourceGapIndex,reviewSourceGapBatch,sourceGapMayAwaitWindow,pendingGapOwnershipNeedsRepair,normalizePendingGapOwnership} from './source-gap.js';
import type {SourceWindowPairBundle} from './source-window-review.js';
import {sourceItemView} from '@cader/dsh-adapter';
import type { ReferenceIndex, SourceItem, ToolDefinition, createLiveRuntime } from '@cader/dsh-adapter';
import type { ProgressiveState, ProgressiveRegion } from './progressive.js';
import type { ExecutionSession } from './execution.js';
import type { QualityPhase } from './quality.js';
import { sourceDigest, sourceSelection, sourceItemOperation, reconcileSourceBatch, verifySourceItem, verifySourceCheckpoint, sourceItemOwner, sourceWorklistPage, sourceWorklistSummary, cadRequestDigest, sourceBatchReviewAccepted, sourceGroupReviewScope, sourceBatchSelection, sourceWindowReviewScope, sourcePrimitiveCoverage, expandSourceIds, sourceRenderScope,refreshUnexecutedSourceReadings,sourceTextRefitOperation } from './source-worklist.js';
type Runtime = Awaited<ReturnType<typeof createLiveRuntime>>;
type Model = (instruction: string, request?: Parameters<Runtime['run']>[2]) => Promise<Awaited<ReturnType<Runtime['run']>>>;
type Snapshot = Awaited<ReturnType<ExecutionSession['snapshot']>>;
type Review = Awaited<ReturnType<Runtime['reviewCadView']>>;
interface Context {
    runtime: Runtime;
    textRepairCycle?: number;
    pathRepairPassActive?:boolean;
    verifyPendingOnly?:boolean;
    /** Production Scheduler policy, not an Agent-selected permission. */
    requireCurrentRepairObservation?:boolean;
    onRepairRound?: (round:number)=>void;
    owner: ExecutionSession;
    progressive: ProgressiveState;
    index: ReferenceIndex;
    sourcePath: string;
    task: string;
    signal?: AbortSignal;
    model: Model;
    enter: (phase: QualityPhase) => Promise<void>;
    persist: () => Promise<void>;
    checkpoint: (reason: string, observation?: Snapshot) => Promise<void>;
    assertSource: () => Promise<void>;
    observe: () => Promise<Snapshot>;
    observeTargets?: (ids: number[]) => Promise<Snapshot>;
    observeRecentFull?: () => Promise<Snapshot>;
    emit: (event: {
        type: string;
        [key: string]: unknown;
    }) => void;
    onEvidenceError: (error: unknown) => void;
    onVisual: (review: Review, snapshot: string) => void;
    confirm?: Parameters<ExecutionSession['definitions']>[0];
}
/** A Scheduler mode using the same DSH loop/serial executor/permissions/recovery.
 * Model selects item IDs and local patches. Neither OCR nor a fixed drawing
 * sequence can bypass actual native and visual verification. */
// An explicit resumed task receives a new Runtime and can request new evidence.
// Within one Runtime, an unchanged failed window must hand back to correction.
const unresolvedWindowEpochs = new WeakMap<object, Set<string>>();

export async function runIndexedRegions(c: Context) {
    const structures=new SourceStructureCatalog(c.index.source.sha256);
    const { index, progressive: p, runtime, owner } = c, work = p.source_worklist!;
    for(const row of sourceDetailTargetsByRegion(index,p.regions))if(row.targets.length)p.regions.find(r=>r.id===row.region)!.source_detail_targets=row.targets;
    let evidenceFailed=false;
    const markEvidenceError=(error:unknown)=>{evidenceFailed=true;c.onEvidenceError(error);};
    // Only invalidates maps in the CURRENT invocation. A fresh invocation has
    // already rebuilt those maps and must actually inspect its pending batch.
    for(const region of p.regions){delete region.source_label_migrated;delete region.source_geometry_migrated;}
    const commitLabelRevision=async(snapshot:Snapshot,livePatch=false)=>{
        if(owner.facts().frozen)throw Error('CAD_WRITE_FROZEN');
        const migration=await finalizeSourceLabelRevision(index,work,snapshot.entities,owner.runDirectory);
        if(work.source_label_confirmations?.length)work.source_label_confirmation_memberships=sourceLabelConfirmationMemberships(index,work.source_label_confirmations);
        for(const other of p.regions){(other.source_path_review_history??=[]).push({window:other.window_review,last_review:other.last_review,final_sha256:other.final_sha256,retired_batches:other.batches,reason:'source_label_representation_revision',quality_accepted:false});other.batches=[];other.status='pending';other.failure=null;other.source_path_repair_requested=false;delete other.source_path_pending_review;delete other.source_path_repair_item_ids;delete other.window_review;delete other.last_review;delete other.final_sha256;}
        const state=work.items[migration.target.id]!,region=p.regions.find(r=>r.id==='source_tile_'+sourceItemOwner(index,migration.target));state.native_checks=verifySourceItem(index,migration.target,state,snapshot.entities);if(region){region.checks=state.native_checks;if(livePatch)region.source_label_migrated=true;}
        await c.persist();c.emit({type:'source.label_revision_committed',retired_ids:migration.proposal.ids,new_source_id:migration.target.id,index_sha256:work.index_sha256,source_sha256:index.source.sha256,quality_accepted:false});return migration;
    };
    const commitGeometryRevision=async(snapshot:Snapshot,livePatch=false)=>{
        if(owner.facts().frozen)throw Error('CAD_WRITE_FROZEN');
        const migration=await finalizeSourceGeometryRevision(index,work,snapshot.entities,owner.runDirectory);
        if(work.source_label_confirmations?.length)work.source_label_confirmation_memberships=sourceLabelConfirmationMemberships(index,work.source_label_confirmations);
        for(const other of p.regions){(other.source_path_review_history??=[]).push({window:other.window_review,last_review:other.last_review,final_sha256:other.final_sha256,retired_batches:other.batches,reason:'source_geometry_representation_revision',quality_accepted:false});other.batches=[];other.status='pending';other.failure=null;other.source_path_repair_requested=false;delete other.source_path_pending_review;delete other.source_path_repair_item_ids;delete other.window_review;delete other.last_review;delete other.final_sha256;other.entity_ids=index.items.filter(i=>sourceItemOwner(index,i)===Number(other.id.replace('source_tile_',''))).flatMap(i=>work.items[i.id]!.entity_ids);}
        const tile=migration.group.owner,region=p.regions.find(r=>r.id==='source_tile_'+tile)!;
        if(livePatch)region.source_geometry_migrated=true;
        await c.persist();c.emit({type:'source.geometry_revision_committed',retired_ids:migration.group.prior.filter(p=>!migration.proposal.preserve_ids?.includes(p.item.id)).map(p=>p.item.id),preserved_source_ids:migration.proposal.preserve_ids??[],new_source_ids:migration.targets.map(t=>t.item.id),exterior_certificate:migration.group.exterior_certificate,index_sha256:work.index_sha256,quality_accepted:false});
        // This temporary crop can accept ONLY this local repair. The immutable
        // index retains every original full-window view for final acceptance.
        // The halo is immutable context, not a promised repair. Its Native
        // fields remain checked across this review and all original windows
        // still require independent final acceptance.
        const roi={...index,tiles:index.tiles.map((t,i)=>i===tile?{...t,view:migration.group.bounds}:t)};
        const before=await c.observe(),frontier=sourceDigest(owner.facts().operations);
        if(!verifySourceCheckpoint(index,work,before.entities).ok)throw Error('SOURCE_GEOMETRY_LOCAL_NATIVE_MISMATCH');
        const review=await reviewSourceWindowPairs({runtime,index:roi,tile,entities:before.entities,document:p.document!,snapshot:sourceDigest(before.entities),sourcePath:c.sourcePath,task:c.task,signal:c.signal,sourceUserFacts:work,onReview:r=>c.onVisual(r,sourceDigest(before.entities))});
        const after=await c.observe();await c.assertSource();
        const accepted=!owner.facts().frozen&&sourceDigest(owner.facts().operations)===frontier&&verifySourceCheckpoint(index,work,after.entities).ok&&sourceWindowPairsAccepted(review,roi,tile,before.entities,p.document!,sourceDigest(before.entities),sourceDigest(after.entities),[],work);
        migration.local_review={scope:'bounded-representation-repair-only',review,before_sha256:sourceDigest(before.entities),after_sha256:sourceDigest(after.entities),accepted,quality_accepted:false};
        for(const target of migration.targets){const state=work.items[target.item.id]!;state.native_checks=verifySourceItem(index,target.item,state,after.entities);state.visual_evidence={kind:'bounded-source-geometry',review_sha256:sourceDigest(review),full_source_still_pending:true};if(accepted)state.status='verified';}
        if(accepted)work.pending_review_ids=work.pending_review_ids?.filter(id=>!migration.targets.some(t=>t.item.id===id));
        else {region.source_path_repair_requested=true;region.source_path_pending_review=review;region.failure='SOURCE_GEOMETRY_LOCAL_VISUAL_PENDING';region.status='blocked';}
        await c.checkpoint('source_geometry_local_review',after);await c.persist();
        c.emit({type:'task.source_geometry_review',region:region.id,status:accepted?'pass':'fail',quality_accepted:false});
        if(!accepted)throw Error('SOURCE_GEOMETRY_LOCAL_VISUAL_PENDING');
        return migration;
    };
    if(work.pending_source_geometry&&work.active_batch?.mode==='refine-source-geometry'){reconcileSourceBatch(work,owner.facts().operations);await c.persist();}
    if(work.pending_source_geometry?.unknown)throw Error('SOURCE_GEOMETRY_UNKNOWN_OUTCOME');
    if(work.pending_source_geometry?.complete){await c.assertSource();await commitGeometryRevision(await c.observe());}
    if(work.pending_source_geometry){const region=p.regions.find(r=>r.id==='source_tile_'+work.pending_source_geometry!.group.owner);if(region)region.source_path_repair_requested=true;}
    if(work.pending_source_label?.unknown)throw Error('SOURCE_LABEL_UNKNOWN_OUTCOME');
    if(work.pending_source_label?.complete){await c.assertSource();await commitLabelRevision(await c.observe());await c.checkpoint('source_label_complete_prefix_finalized');}
    if(work.pending_source_label){for(const id of work.pending_source_label.proposal.ids){const item=index.items.find(i=>i.id===id);if(item){const region=p.regions.find(r=>r.id==='source_tile_'+sourceItemOwner(index,item));if(region)region.source_path_repair_requested=true;}}}
    if(Object.values(work.items).some(s=>s.status==='unknown'&&(s.pending_path_revision||s.path_revision)))throw Error('SOURCE_PATH_REFINEMENT_UNKNOWN');
    if(pendingGapOwnershipNeedsRepair(index,work)){
        await c.assertSource();if(owner.facts().frozen)throw Error('CAD_WRITE_FROZEN');const before=await c.observe(),frontier=sourceDigest(owner.facts().operations);
        const migration=await normalizePendingGapOwnership(index,work,before.entities,owner.runDirectory);
        if(owner.facts().frozen||sourceDigest(owner.facts().operations)!==frontier)throw Error('SOURCE_GAP_REGROUP_FRONTIER_CHANGED');
        if(migration){await c.persist();c.emit({type:'task.source_gap_group_repaired',...migration});}
    }
    const pendingNativeLabelRepair=()=>{const ids=work.pending_review_ids?.filter(id=>work.items[id]?.status==='committed')??[];return ids.length>0&&ids.every(id=>p.regions.some(r=>{const b=r.source_path_pending_review;return r.source_path_repair_requested&&b?.contract==='cader-source-native-negative-repair-input/1'&&b.quality_accepted===false&&b.source_sha256===index.source.sha256&&b.source_index_sha256===work.index_sha256&&b.item_ids.includes(id)&&index.items.some(i=>i.id===id&&i.kind==='text')&&work.source_label_revisions?.some(h=>h.complete&&!h.unknown&&h.target.id===id);}));};
    // Finish acknowledged batch observations before restoring historical repair
    // hints. Those hints must never outrank a committed, unobserved prefix.
    if(c.requireCurrentRepairObservation&&!c.verifyPendingOnly&&!pendingNativeLabelRepair()&&!work.active_batch&&!work.pending_source_label&&!work.pending_source_geometry&&!Object.values(work.items).some(s=>s.pending_path_revision)&&work.pending_review_ids?.some(id=>work.items[id]?.status==='committed')){
        await runIndexedRegions({...c,verifyPendingOnly:true});
        if(work.pending_review_ids?.some(id=>work.items[id]?.status==='committed')){await c.persist();return;}
    }
    if(!c.verifyPendingOnly)await restoreArchivedSourceRepairs({...c,progressive:p});
    if(!c.verifyPendingOnly&&await discoverReportedSourceGaps({...c,progressive:p}))c.pathRepairPassActive=false;
    // Observe missing SOURCE contrast before paying for another full-sheet
    // review. New proposals still traverse the existing source/Native/visual
    // batch gates and serial Patch executor. No old item is changed/replayed.
    if(!c.verifyPendingOnly&&runtime.proposeSourceGaps&&p.document&&!work.pending_source_label&&!work.pending_source_geometry&&!p.regions.some(r=>r.source_path_repair_requested)&&Object.values(work.items).every(s=>['committed','verified'].includes(s.status))&&(work.gap_discoveries?.length??0)<3){
        await c.assertSource();const before=await c.observe(),frontier=sourceDigest(owner.facts().operations);
        const gaps=await runtime.proposeSourceGaps(c.sourcePath,index,{source:index.source,entities:before.entities,snapshot_sha256:sourceDigest(before.entities),document:owner.facts().native_target,verified_text_entity_ids:index.items.filter(i=>i.kind==='text').flatMap(i=>work.items[i.id]!.entity_ids),annotation_bounds:((index.engine.annotation_blocks??[])as{bounds:[number,number,number,number]}[]).map(b=>b.bounds)},c.signal);
        if(gaps.report.proposals.length){
            const after=await c.observe();await c.assertSource();if(owner.facts().frozen||sourceDigest(owner.facts().operations)!==frontier||sourceDigest(before.entities)!==sourceDigest(after.entities))throw Error('SOURCE_GAP_NATIVE_CHANGED');
            const extension=await extendSourceGapIndex(index,work,gaps,after.entities,owner.facts().native_target,owner.runDirectory);
            if(extension){for(const region of p.regions){region.status='pending';region.failure=null;delete region.last_review;delete region.window_review;delete region.final_sha256;}await c.persist();c.emit({type:'task.source_gap_candidates',...extension,quality_accepted:false});}
        }
    }
    const itemMap = new Map(index.items.map(i => [i.id, i]));
    const frame = { point: ([x, y]: number[]) => [x! * 1000, (1 - y!) * 1000 * index.source.height / index.source.width], toSource: ([x, y]: number[]) => [x! / 1000, 1 - y! * index.source.width / (1000 * index.source.height)] };
    if (!p.document) {
        // The parent supplies the already approved task's new-document callback.
        throw new Error('SOURCE_WORKLIST_REQUIRES_CONFIRMED_DOCUMENT');
    }
    const definitions = owner.definitions(c.confirm), names = definitions.map(t => t.name);
    const readOnlyGuard = () => {
        const frontier = () => { const f = owner.facts(); return sourceDigest([f.local_connection_id, f.native_target, f.operations?.length ?? 0, f.scratch]); };
        const initial = frontier();
        return () => { if (owner.facts().frozen || frontier() !== initial) throw new Error('SOURCE_READONLY_FRONTIER_CHANGED'); };
    };
    // Missing content first. Restored content receives NEW complete source-window
    // acceptance below, not another visual census of every tiny vector stroke.
    const recoveryFacts = owner.facts();
    const restoredFork = recoveryFacts.operations?.find(op => op.tool === 'fork_checkpoint' && op.outcome === 'committed' && op.execution_receipt?.native_acknowledged === true && op.execution_receipt?.result_document_id === recoveryFacts.native_target?.document_id && op.restored_entity_ids?.length);
    const recovered = Boolean(p.recovered_checkpoint && restoredFork);
    const restoredIds = new Set(restoredFork?.restored_entity_ids ?? []);
    const knownLayers=new Set<string>();
    let restoredObservation: { snapshot: Snapshot; guard: () => void } | undefined;
    const openingStarted = Date.now();
    if(recovered&&c.observeRecentFull&&!Object.values(work.items).some(s=>s.pending_path_revision)){const guard=readOnlyGuard(),snapshot=await c.observeRecentFull();guard();if(!verifySourceCheckpoint(index,work,snapshot.entities).ok)throw Error('SOURCE_RESTORED_NATIVE_MISMATCH');for(const entity of snapshot.entities)if(typeof entity.layer==='string')knownLayers.add(entity.layer);restoredObservation={snapshot,guard};}
    // The recovery census can open exactly one read-only bracket in this
    // invocation. Never promote a recent snapshot from a previous invocation,
    // a targeted read, or a snapshot taken before a different region's work.
    const opening = restoredObservation;
    let available = Boolean(opening && opening.snapshot.scope === 'full_document' &&
        opening.snapshot.document === p.document && Date.parse(opening.snapshot.observed_at) >= openingStarted);
    const reserveOpening = () => {
        if (!available || !opening) return;
        available = false;
        return () => {
            opening.guard();
            if (opening.snapshot.document !== p.document) throw Error('CONTINUATION_BINDING_CHANGED');
            return opening.snapshot;
        };
    };
    const canAwaitWindow = (item: SourceItem) => {
        const state=work.items[item.id]!,revision=state.path_revision;
        // A completed revision retains historical create IDs. The new fork,
        // current source hash/target and fresh full Native bracket supply the
        // NEW identity proof; no historical visual verdict is reused.
        const restoredRevision=recovered&&item.kind==='path'&&state.status==='committed'&&revision?.complete===true&&
            revision.source_sha256===index.source.sha256&&revision.target?.id===item.id&&revision.target_sha256===sourceDigest(revision.target)&&
            state.operation_ids.length===1&&state.operation_ids[0]===restoredFork!.operation_id&&state.entity_ids.length>0&&state.entity_ids.every(id=>restoredIds.has(id));
        if(work.pending_source_label?.proposal.ids.includes(item.id)||state.pending_path_revision||revision&&state.status!=='verified'&&!restoredRevision||state.status!=='verified'&&work.pending_review_ids?.includes(item.id))return false;
        return restoredRevision||sourceGapMayAwaitWindow(index,work,item,p.document!)||state.status==='verified'||state.status==='committed'&&!revision&&(!state.typography?.operation_id||state.typography.restored_by===restoredFork?.operation_id)&&state.entity_ids.length>0&&state.entity_ids.every(id=>restoredIds.has(id));
    };
    const refitTool = names.find(name=>name.endsWith('__refit_text'));
    const repairCycle = c.textRepairCycle ?? 0,maxRounds=runtime.repairRoundLimit?.()??3;
    // A restored/older checkpoint may retain only its observation-window
    // marker. Requeue its SOURCE ROI hints by actual owner exactly once; they
    // grant no Native or visual pass, and never replace an admitted prefix.
    if(!c.verifyPendingOnly&&!owner.facts().frozen&&!work.active_batch&&!work.pending_source_label&&!Object.values(work.items).some(s=>s.pending_path_revision)){
        const retained=p.regions.filter(r=>r.source_path_repair_requested&&r.source_path_pending_review).map(r=>({id:r.id,window_review:r.source_path_pending_review}));
        const routes=sourceRepairOwnerRoutes(index,work,retained,p.regions,maxRounds);let queued=false;
        for(const route of routes){
            const source=retained.find(r=>r.id===route.observed_region)!,report_sha256=sourceDigest(source.window_review),key=sourceDigest({owner:route.owner_region,report_sha256});
            if(work.repair_owner_routes?.some(r=>r.key===key))continue;
            (work.repair_owner_routes??=[]).push({key,observed_region:route.observed_region,owner_region:route.owner_region,report_sha256,quality_accepted:false});
            const target=p.regions.find(r=>r.id===route.owner_region)!;
            if(!target.source_path_repair_requested){target.source_path_repair_requested=true;target.source_path_pending_review=structuredClone(source.window_review);}
            queued=true;c.emit({type:'task.source_repair_routed',...route,retained_source_hint:true,quality_accepted:false});
        }
        for(const source of retained)if(routes.some(r=>r.observed_region===source.id)&&!routes.some(r=>r.observed_region===source.id&&r.owner_region===source.id)){
            const region=p.regions.find(r=>r.id===source.id)!;region.source_path_repair_requested=false;
            c.emit({type:'task.source_review_handoff',reason:'SOURCE_REPAIR_ROUTED_TO_PATH_OWNER',region:region.id,quality_accepted:false});queued=true;
        }
        if(queued)await c.persist();
    }
    if(!c.verifyPendingOnly&&runtime.inspectSourceTypography && repairCycle < maxRounds) {
        const knownText=index.items.filter(i=>i.kind==='text'&&['committed','verified'].includes(work.items[i.id]!.status));
        for(let offset=0;offset<knownText.length;offset+=128){
            await c.assertSource();
            const report=await runtime.inspectSourceTypography(c.sourcePath,index.source.sha256,sourceTypographyInputs(knownText.slice(offset,offset+128),work),c.signal);
            const candidates=typographyCandidates(index,work,report);
            for(const candidate of candidates){const item=itemMap.get(candidate.id)!;const region=p.regions.find(r=>r.id==='source_tile_'+sourceItemOwner(index,item));if(region){region.text_layout_repair_requested=true;region.status='pending';}}
        }
        await c.persist();
    }
    const prefixItem=work.pending_source_geometry?.group.prior[0]?.item??work.pending_source_label?.prior[0]?.item??work.active_batch?.ids.map(id=>index.items.find(i=>i.id===id)).find(i=>i!==undefined)??index.items.find(i=>work.items[i.id]?.pending_path_revision),nativePrefixOwner=prefixItem?'source_tile_'+sourceItemOwner(index,prefixItem):undefined;
    const prefixOwner=nativePrefixOwner??pendingConfirmedSourceLabelOwner(index,work)??pendingConfirmedSourceGeometryOwner(p.regions,work);
    if(work.active_batch&&!nativePrefixOwner)throw Error('SOURCE_REPAIR_PREFIX_OWNER_MISSING');
    const orderedRegions=sourceRepairOwnerOrder(p.regions,work.repair_owner_cursor,prefixOwner);
    const regions = recovered ? orderedRegions.sort((a, b) => {
        const pending = (r: ProgressiveRegion) => index.items.some(i => sourceItemOwner(index, i) === Number(r.id.replace('source_tile_', '')) && !['committed', 'verified'].includes(work.items[i.id]!.status));
        return Number(b.id===prefixOwner)-Number(a.id===prefixOwner)||Number(pending(b)) - Number(pending(a));
    }) : orderedRegions;
    for (const region of regions) {
        const stopped = runtime.executionStop();
        if (stopped)
            throw new Error(stopped);
        const legacyGroup=region.source_path_group_state,legacyReport=region.source_path_pending_review??region.window_review;
        if(!c.verifyPendingOnly&&legacyReport&&legacyGroup&&!legacyGroup.groups&&legacyGroup.round===(c.textRepairCycle??0)&&legacyGroup.evidence_sha256===sourceDigest(legacyReport)){
            const legacy=sourcePathRepairContext(index,work,Number(region.id.replace('source_tile_','')),legacyReport,0,region.source_path_repair_item_ids);
            if(legacyGroup.attempted.every(i=>Number.isSafeInteger(i)&&i>=0&&i<legacy.group_scopes.length)){
                legacyGroup.groups=legacy.group_scopes;
                const next=[{cursor:0,path_count:legacy.paths.length},...legacy.alternatives].find(g=>g.path_count>0&&!legacyGroup.attempted.includes(g.cursor));
                if(next){legacyGroup.cursor=next.cursor;region.source_path_repair_requested=true;region.source_path_pending_review=legacyReport;await c.persist();c.emit({type:'task.source_group_legacy_queue_restored',region:region.id,round_retained:legacyGroup.round,attempted_groups:legacyGroup.attempted.length,next_cursor:next.cursor,quality_accepted:false});}
            }
        }
        if (index.items.some(i=>sourceItemOwner(index,i)===Number(region.id.replace('source_tile_',''))&&work.items[i.id]!.pending_path_revision))region.source_path_repair_requested=true;
        if (!region.source_path_repair_requested&&(region.status === 'verified' || region.status === 'partial_verified'))
            continue;
        p.active_region = region.id;
        const tile = Number(region.id.replace('source_tile_', '')), local = index.items.filter(i => sourceItemOwner(index, i) === tile), localIds = new Set(local.map(i => i.id));
        if ((recovered||local.some(i=>sourceGapMayAwaitWindow(index,work,i,p.document!))) && !region.text_layout_repair_requested && !region.source_path_repair_requested && local.every(canAwaitWindow)) {
            try { restoredObservation?.guard(); } catch { restoredObservation = undefined; }
            if (!restoredObservation) {
                const snapshot = await c.observe(), guard = readOnlyGuard();
                const proof = verifySourceCheckpoint(index, work, snapshot.entities);
                if (!proof.ok) throw Error('SOURCE_RESTORED_NATIVE_MISMATCH');
                restoredObservation = { snapshot, guard };
            }
            const snapshot = restoredObservation.snapshot;
            const ids = local.flatMap(i => work.items[i.id]!.entity_ids), checks = local.flatMap(i => verifySourceItem(index, i, work.items[i.id]!, snapshot.entities));
            if (checks.some(check => check.status !== 'pass')) throw Error('SOURCE_RESTORED_NATIVE_MISMATCH');
            const unchanged = region.status === 'awaiting_region_review' && !region.failure && sourceDigest(region.entity_ids) === sourceDigest(ids) && sourceDigest(region.checks ?? null) === sourceDigest(checks);
            region.entity_ids = ids; region.checks = checks;
            region.status = 'awaiting_region_review'; region.failure = null;
            c.emit({ type: 'task.restored_native_ready', region: region.id, entity_count: region.entity_ids.length, visual_accepted: false, next: 'fresh_complete_source_window' });
            if (!unchanged) await c.persist();
            continue;
        }
        // Entering any active unit consumes the opportunity, even if the
        // unit never asks for an inspection or exits through a handoff.
        const repairOpening = reserveOpening();
        region.status = 'drawing';
        region.failure = null;
        await c.persist();
        let idle = 0;
        let compiledIds: string[] = [];
        const read = () => c.observe();
        const sync = async () => { reconcileSourceBatch(work, owner.facts().operations); await c.persist(); };
        const rememberNativeChecks=(items:SourceItem[],snapshot:Snapshot,reason:string)=>{
            const snapshotHash=sourceDigest(snapshot.entities),checks=items.flatMap(item=>{
                const state=work.items[item.id]!,next=verifySourceItem(index,item,state,snapshot.entities);
                if(sourceDigest(state.native_checks??null)!==sourceDigest(next)){
                    (state.history??=[]).push({reason,previous_native_checks:structuredClone(state.native_checks??null),native_snapshot_sha256:snapshotHash,quality_accepted:false});
                    state.native_checks=next;
                }
                return next;
            });
            region.checks=checks;return checks;
        };
        const afterBatch = async () => {
            await sync();
            if(work.pending_source_geometry){
                if(work.pending_source_geometry.unknown)throw Error('SOURCE_GEOMETRY_UNKNOWN_OUTCOME');
                await c.assertSource();const snapshot=await c.observe();
                if(!verifySourceCheckpoint(index,work,snapshot.entities).ok)throw Error('SOURCE_GEOMETRY_PREFIX_NATIVE_MISMATCH');
                if(work.pending_source_geometry.complete)await commitGeometryRevision(snapshot,true);
                await c.checkpoint('source_geometry_known_prefix_observed',snapshot);return;
            }
            if(region.source_geometry_migrated)return;
            if(work.pending_source_label){
                if(work.pending_source_label.unknown)throw Error('SOURCE_LABEL_UNKNOWN_OUTCOME');
                await c.assertSource();const snapshot=await c.observe();
                if(!verifySourceCheckpoint(index,work,snapshot.entities).ok)throw Error('SOURCE_LABEL_PREFIX_NATIVE_MISMATCH');
                if(work.pending_source_label.complete)await commitLabelRevision(snapshot,true);
                await c.checkpoint(region.source_label_migrated?'source_label_group_migrated':'source_label_known_prefix_observed',snapshot);return;
            }
            if(region.source_label_migrated){await c.checkpoint('source_label_group_migrated');return;}
            const active = work.active_batch;
            const candidates=local.filter(i=>!canAwaitWindow(i)),queued=work.pending_review_ids?.filter(id=>candidates.some(i=>i.id===id));
            const scope = sourceBatchSelection(candidates, work, active?.ids ?? (queued?.length?queued:undefined)), selected = scope.items;
            if (!selected.length)
                return;
            const selectedSourceIds=new Set(selected.map(i=>i.id));
            work.pending_review_ids = [...new Set([...(work.pending_review_ids??[]),...selectedSourceIds])];
            const clearSelectedReview=()=>{const remaining=work.pending_review_ids?.filter(id=>!selectedSourceIds.has(id));if(remaining?.length)work.pending_review_ids=remaining;else delete work.pending_review_ids;};
            const selectedIds = selected.flatMap(i => work.items[i.id]!.entity_ids);
            const readTargets = () => c.observeTargets ? c.observeTargets(selectedIds) : read();
            const snapshot = await readTargets(), assertReadOnly = readOnlyGuard();
            const checks = rememberNativeChecks(selected,snapshot,'native_check_before_batch_visual');
            // A capture, visual request or later full read can fail. Preserve
            // this Native-only result before awaiting them, without releasing
            // pending review IDs or granting visual/task acceptance.
            await c.persist();
            c.emit({ type: 'source.native_checks', region: region.id, checks });
            if (checks.some(check => check.status !== 'pass')) {
                region.status = 'repairing';
                await c.checkpoint('source_native_geometry_pending');
                throw new Error('SOURCE_BATCH_NATIVE_CHECK_FAILED');
            }
            const entities = snapshot.entities.filter(e => selected.some(i => work.items[i.id]!.entity_ids.includes(e.object_id)));
            if(selected.every(i=>Boolean(work.items[i.id]!.gap_origin))){
                const observed=await reviewSourceGapBatch({runtime,index,items:selected,entities,document:p.document!,sourcePath:c.sourcePath,task:c.task,signal:c.signal});assertReadOnly();c.onVisual(observed.review,sourceDigest(snapshot.entities));
                const after=await readTargets();assertReadOnly();const targets=after.entities.filter(e=>selectedIds.includes(e.object_id)),nativeValid=selected.every(i=>verifySourceItem(index,i,work.items[i.id]!,after.entities).every(c=>c.status==='pass'));
                const valid=nativeValid&&observed.accepted(targets),deferred=!valid&&nativeValid&&observed.canDefer(targets);
                const coverage={complete:valid,deferred_to_complete_window:deferred,mode:'source-gap-local-pattern-with-exact-native-targets',entity_ids:selectedIds,scope_id:observed.binding.id,not_individual_pixel_entity_mapping:true};
                const batch:ProgressiveRegion['batches'][number]={id:region.id+'-gap-'+(region.batches.length+1),operation_ids:selected.flatMap(i=>work.items[i.id]!.operation_ids),entity_ids:selectedIds,state_sha256:sourceDigest(snapshot.entities),checks:[...checks,{id:'source_visual_target_coverage',status:valid?'pass':deferred?'not_run':'fail',evidence:JSON.stringify(coverage)}],status:valid?'pass':deferred?'pending':'fail',review:observed.review};region.batches.push(batch);
                for(const item of selected){const state=work.items[item.id]!;state.native_checks=checks.filter(c=>c.id==='source_'+item.id);state.visual_evidence={kind:'source-gap-local-pattern',scope_id:observed.binding.id,image_ref:observed.review.image_ref,report_sha256:sourceDigest(observed.review),native_target_ids:state.entity_ids,full_source_still_pending:true};if(valid){state.status='verified';delete state.visual_deferred;}else if(deferred)state.visual_deferred={reason:'gap_pattern_uncertain',source_sha256:index.source.sha256,source_item_sha256:sourceDigest(item),index_sha256:work.index_sha256,document:p.document!,entity_ids_sha256:sourceDigest(state.entity_ids),scope_id:observed.binding.id,review_sha256:sourceDigest(observed.review),accepted:false};}
                if(valid||deferred)clearSelectedReview();await c.checkpoint('source_gap_batch_observed',after);c.emit({type:'task.batch_verified',region:region.id,batch:batch.id,status:batch.status});if(!valid&&!deferred){
                    const repair=nativeValid?observed.repairInput(targets):null;
                    if(!repair)throw Error('SOURCE_GAP_BATCH_VISUAL_PENDING');
                    region.source_path_repair_requested=true;region.source_path_repair_item_ids=selected.map(i=>i.id);region.source_path_pending_review=repair;region.status='blocked';region.failure='SOURCE_GAP_BATCH_REPAIR_PENDING';clearSelectedReview();
                    await c.persist();c.emit({type:'task.source_review_handoff',reason:'SOURCE_GAP_BATCH_REPAIR_PENDING',region:region.id,source_ids:repair.item_ids,quality_accepted:false});await c.enter('correcting');return;
                }if(deferred)c.emit({type:'task.source_gap_visual_deferred',region:region.id,batch:batch.id,entity_ids:selectedIds,accepted:false,next:'NEW complete source/CAD window, full Native bracket and all final gates required'});region.status='drawing';await c.enter('drawing');return;
            }
            if (!entities.length)
                throw new Error('SOURCE_BATCH_NATIVE_ENTITIES_MISSING');
            const scoped = sourceRenderScope(sourceGroupReviewScope({ region: region.id, mode: 'affected-batch', primitiveOnly: true, document: owner.facts().native_target, snapshot_hash: sourceDigest(snapshot.entities), source_sha256: index.source.sha256, entities, bounds: [[0, 0], [1000, 1000 * index.source.height / index.source.width]], image: index.source, source_bounds: [[0, 0], [1, 1]], toSource: frame.toSource }, selected, work), work.index_sha256, checks);
            const requirements = [{ id: 'indexed_batch_fidelity', description: '仅核对本批已提交图元可见性、独立原生读回支持的轮廓位置及本批原生文字的字面可读性。路径可保留未识别字形，不对片段推断完整词语。线宽、填充、完整标注、邻件和完整关系仍待全部绘制后逐区域及全图验收；本批通过不能代表整图通过。' }];
            await c.enter('vision');
            runtime.setVerificationScope('source-batch:' + sourceDigest(scoped.binding));
            const question = JSON.stringify({ review_scope: scoped.binding, original_request: '检查当前已提交图元的实际CAD渲染，不检查未提交内容或整体原图完整性。', requirements, entity_snapshot: entities.map(e => ({ object_id: e.object_id, type: e.type, ...typeof e.text_string === 'string' ? { text_string: e.text_string } : {} })), source_item_ids: selected.map(i => i.id), source_evidence: selected.filter(i => i.kind === 'text').map(i => ({ id: i.id, reading: work.items[i.id]!.source_evidence })), verification_scope: 'indexed-source-batch', note: 'Only an actual CAD rendering is supplied here. Actual source pixels and exact native geometry were independently checked by program; no source image or full-word completion comparison belongs to this stage. Native bounding boxes are WCS, not image pixels. Inspect only submitted primitive visibility and Native TEXT readability. Full original-image fidelity remains mandatory after all primitives exist.' });
            const previous = region.batches.at(-1), reuse = previous?.state_sha256 === sourceDigest(snapshot.entities) && sourceDigest(previous.entity_ids) === sourceDigest(entities.map(e => e.object_id)) && previous.review && await runtime.isCadReviewCurrent(previous.review);
            assertReadOnly();
            const review = reuse && previous.review?.structured?.verdict === 'pass' ? previous.review : reuse && previous.review && (!previous.review.review_valid || previous.review.structured?.verdict === 'uncertain') ? await runtime.reassessCadView(question, previous.review.image_ref, c.signal, undefined, undefined, scoped.view) : await runtime.reviewCadView(question, c.signal, undefined, undefined, scoped.view);
            assertReadOnly();
            c.onVisual(review, sourceDigest(snapshot.entities));
            const reviews = [review];
            let observations = sourcePrimitiveCoverage(reviews, entities, index.source.sha256, p.document!, sourceDigest(snapshot.entities), undefined, work.index_sha256);
            // Native geometry already matches the source. Missing pixels in a
            // broad plot require actual closer observations, never moving correct
            // CAD geometry to satisfy a visual model's unresolvable thumbnail.
            const unresolved = selected.filter(i => work.items[i.id]!.entity_ids.some(id => observations.unresolved_entity_ids.includes(id)));
            for (let offset = 0; !(review as any).programmatic_negative_evidence && !observations.observed_targets_complete && offset < Math.min(unresolved.length, 24); offset += 3) {
                await c.assertSource(); assertReadOnly();
                const subset = unresolved.slice(offset, offset + 3), native = entities.filter(e => subset.some(i => work.items[i.id]!.entity_ids.includes(e.object_id)));
                const close = sourceRenderScope(sourceGroupReviewScope({ region: region.id, mode: 'affected-batch', primitiveOnly: true, document: owner.facts().native_target, snapshot_hash: sourceDigest(snapshot.entities), source_sha256: index.source.sha256, entities: native, bounds: [[0, 0], [1000, 1000 * index.source.height / index.source.width]], image: index.source, source_bounds: [[0, 0], [1, 1]], toSource: frame.toSource }, subset, work), work.index_sha256, checks.filter(c => subset.some(i => c.id === 'source_' + i.id)));
                runtime.setVerificationScope('source-batch-close:' + sourceDigest(close.binding));
                const detail = await runtime.reviewCadView(JSON.stringify({ review_scope: close.binding, requirements, original_request: '只检查这些已提交图元的实际CAD渲染，不评价完整文字或完整源图。', entity_snapshot: native.map(e => ({ object_id: e.object_id, type: e.type, ...typeof e.text_string === 'string' ? { text_string: e.text_string } : {} })), verification_scope: 'primitive-target-reobservation', note: 'Fresh native close-up of ONLY these submitted targets. Inspect actual primitive visibility and native TEXT readability. Neighboring unsubmitted parts and full-word meaning of outline fragments remain outside this primitive scope. Do not move correct native coordinates.' }), c.signal, undefined, undefined, close.view);
                reviews.push(detail);
                c.onVisual(detail, sourceDigest(snapshot.entities));
                assertReadOnly();
                observations = sourcePrimitiveCoverage(reviews, entities, index.source.sha256, p.document!, sourceDigest(snapshot.entities), undefined, work.index_sha256);
            }
            // All workers in this bounded observation group are read-only.
            // Their reports only choose further views until this FRESH full
            // post-observation query confirms the original native snapshot.
            const after = await readTargets(); assertReadOnly();
            const coverage = sourcePrimitiveCoverage(reviews, entities, index.source.sha256, p.document!, sourceDigest(snapshot.entities), sourceDigest(after.entities), work.index_sha256);
            const batch: ProgressiveRegion['batches'][number] = { id: region.id + '-source-' + (region.batches.length + 1), operation_ids: selected.flatMap(i => work.items[i.id]!.operation_ids), entity_ids: entities.map(e => e.object_id), state_sha256: sourceDigest(snapshot.entities), checks: [...checks, { id: 'source_visual_target_coverage', status: coverage.complete ? 'pass' : 'not_run', evidence: JSON.stringify(coverage) }], status: 'pending', review, review_history: reviews.slice(1) };
            region.batches.push(batch);
            region.entity_ids = [...new Set(local.flatMap(i => work.items[i.id]!.entity_ids))];
            await c.checkpoint('indexed_batch_observed', after);
            const valid = coverage.complete;
            if(valid)clearSelectedReview();
            batch.status = valid ? 'pass' : 'fail';
            for (const item of selected) {
                const state = work.items[item.id]!;
                state.native_checks = checks.filter(v => v.id === 'source_' + item.id).map(v => ({ ...v, evidence: sourceDigest(v) }));
                state.visual_evidence = { scope: 'primitive-only; full region and global review still required', scope_id: scoped.binding.id, image_ref: review.image_ref, reports: reviews.map(r => ({ image_ref: r.image_ref, evidence_sha256: sourceDigest(r.evidence), report_sha256: sourceDigest(r.structured) })), target_coverage: { batch_complete: coverage.complete, checks: coverage.checks.filter(row => state.entity_ids.includes(row.entity_id)) } };
                if (!state.entity_ids.some(id => coverage.unresolved_entity_ids.includes(id)))
                    state.status = 'verified';
            }
            await c.persist();
            c.emit({ type: 'task.batch_verified', region: region.id, batch: batch.id, status: batch.status });
            if (!valid) {
                const generated=selected.filter(i=>i.kind==='text'&&work.source_label_revisions?.some(r=>r.complete&&!r.unknown&&r.target.id===i.id));
                if((review as any).programmatic_negative_evidence&&generated.length){region.source_path_repair_requested=true;region.source_path_repair_item_ids=generated.map(i=>i.id);region.source_path_pending_review={contract:'cader-source-native-negative-repair-input/1',quality_accepted:false,source_sha256:index.source.sha256,source_index_sha256:work.index_sha256,native_snapshot_sha256:sourceDigest(snapshot.entities),item_ids:generated.map(i=>i.id),parts:[{scope:scoped.binding,review}]};region.failure='SOURCE_MACHINE_LABEL_VISIBILITY_PENDING';await c.persist();}
                region.status = 'repairing';
                throw new Error('SOURCE_BATCH_VISUAL_PENDING');
            }
            region.status = 'drawing';
            await c.enter('drawing');
        };
        const finishRegion = async () => {
            const remaining = local.filter(i => work.items[i.id]!.status !== 'verified'&&!(canAwaitWindow(i)));
            if (remaining.length)
                throw new Error('SOURCE_REGION_HAS_PENDING_ITEMS: ' + JSON.stringify({ counts: sourceWorklistSummary(index, work).counts, remaining: remaining.slice(0, 32).map(i => ({ id: i.id, status: work.items[i.id]!.status, entity_ids: work.items[i.id]!.entity_ids })) }));
            const snapshot = c.observeRecentFull ? await c.observeRecentFull() : await read();
            region.entity_ids = [...new Set(local.flatMap(i => work.items[i.id]!.entity_ids))];
            const checks = local.flatMap(i => verifySourceItem(index, i, work.items[i.id]!, snapshot.entities));
            if (checks.some(v => v.status !== 'pass')) {
                region.checks = checks;
                throw new Error('SOURCE_REGION_NATIVE_CHANGED');
            }
            region.status = 'partial_verified';
            region.failure = null;
            region.final_sha256 = sourceDigest(snapshot.entities.filter(e => region.entity_ids.includes(e.object_id)));
            await c.checkpoint('indexed_region_primitives_verified', snapshot);
        };
        const pageTool: ToolDefinition = { name: 'cader_source_worklist', description: 'Read remaining stable source IDs in this region, with exact progress and existing native ownership. Optional cursor pages a frozen source list. Optional assembly_hints locate possible split bodies and open contacts. Verify each part without bridging gaps. Optional sheet_hints show raster leads near these items in original pixels. A paired lead only indicates uninterrupted axial ink. Check text, crossings and each placement independently. Hints cannot select IDs or authorize writes.', parameters: { type: 'object', properties: { cursor: { type: 'integer', minimum: 0 } }, additionalProperties: false }, output: { schema: { type: 'string' }, render: (_a, v) => [{ type: 'text', text: String(v) }] }, async execute(args) {
                return JSON.stringify(sourceWorklistPage(index, work, tile, (args as {
                    cursor?: number;
                }).cursor ?? 0));
            } };
        const finish: ToolDefinition = { name: 'cader_finish_drawing_unit', description: 'Request complete verification of all source IDs in the CURRENT region. Missing IDs cannot pass, and this cannot complete the entire drawing.', parameters: { type: 'object', properties: { unit_id: { const: region.id, type: 'string' } }, required: ['unit_id'], additionalProperties: false }, output: { schema: { type: 'string' }, render: (_a, v) => [{ type: 'text', text: String(v) }] }, async execute(_args, exec) { await finishRegion(); exec.concludeTurn(); return JSON.stringify({ region: region.id, primitive_verified: true, full_region_review: 'pending until all source primitives exist', task_complete: false }); } };
        const curveCandidates=new Map<string,{id:string;path:SourcePathCandidate;state_sha256:string}>();
        const labelProofs=new Map<string,SourceLabelEvidence>();
        const labelInkProofs=new Map<string,ReturnType<typeof inkProof>>();
        const labelProposal=(input:SourceLabelProposal)=>{
            const normalized=(p:SourceLabelProposal):SourceLabelProposal=>({ids:[...p.ids],bounds:[...p.bounds],text:p.text,rotation:p.rotation});
            const pending=work.pending_source_label?.proposal;
            if(pending){if(sourceDigest(normalized(pending))!==sourceDigest(normalized(input)))throw Error('SOURCE_LABEL_PENDING_TARGET_CHANGED');return pending;}
            return normalized(input);
        };
        const labelRecord=(label:SourceLabelProposal,paths:SourceItem[])=>{
            const confirmation=matchingSourceLabelConfirmation(work.source_label_confirmations??[],index.source.sha256,label.bounds,{ids:label.ids,memberships:sourceLabelConfirmationMemberships(index,work.source_label_confirmations??[]),index_sha256:work.index_sha256});
            if(confirmation&&(confirmation.text!==label.text||confirmation.rotation!==label.rotation))throw Error(JSON.stringify({code:'SOURCE_LABEL_EXPLICIT_CONFIRMATION_MISMATCH',dispatched:false,bounds:confirmation.bounds,text:confirmation.text,rotation:confirmation.rotation,confirmation_id:confirmation.receipt_id,not_ocr_success:true}));
            const binding={...confirmation?{user_confirmation_id:confirmation.receipt_id}:{},image_preparation_revision:IMAGE_VIEW_PREPARATION,context_revision:SOURCE_LABEL_CONTEXT_REVISION,report_schema_revision:SOURCE_LABEL_REPORT_REVISION,orientation_revision:SOURCE_LABEL_ORIENTATION_REVISION,contract:'source-label-observation/1',observation:'source-label-source-region/5',source:index.source.sha256,ids:[...label.ids].sort(),bounds:label.bounds.map(n=>Number(n.toFixed(3))),text:label.text,rotation:label.rotation},pathsHash=sourceDigest(paths),key=sourceDigest({...binding,paths_sha256:pathsHash,proposal_sha256:sourceDigest(label)}),legacyKey=sourceDigest(binding);
            const rejected=[...work.source_label_rejections??[]].reverse().find(r=>r.key===key||r.key===legacyKey&&r.evidence.method==='source-label-source-region/5'&&r.evidence.attempts.length===2&&r.evidence.attempts.every(a=>a.numeric_preview?.paths_sha256===pathsHash));
            const spacingRecheck=rejected&&sourceLabelSpacingRecheck(index,label,rejected.evidence,paths,work.source_label_confirmations);
            if(rejected&&!spacingRecheck)throw Error(JSON.stringify({code:'SOURCE_LABEL_PREVIOUSLY_REJECTED',dispatched:false,source_sha256:index.source.sha256,source_feedback:rejected.evidence.attempts,hint:'Same source, geometry and proposal were already refused. localization_hypotheses, if present, are unapproved original-pixel source boxes. Main may choose one, query its complete group through cader_source_label_group, then request two fresh independent reads for that exact new proposal. Do not resample this rejected proposal until agreement.'}));
            if(spacingRecheck&&!labelProofs.has(key))c.emit({type:'source.label_spacing_evidence_recheck',source_sha256:index.source.sha256,retained_rejection_sha256:sourceDigest(rejected),fresh_independent_source_required:true,quality_accepted:false});
            return {key,pathsHash,cached:labelProofs.get(key)};
        };
        const inspectLabel=async(label:SourceLabelProposal,paths:SourceItem[],onFatal:()=>void=()=>{})=>{
            const {key,pathsHash,cached}=labelRecord(label,paths);
            if(typeof runtime.inspectSourceTypography!=='function')throw Error('SOURCE_LABEL_INK_VERIFIER_REQUIRED');
            const inkGuard=readOnlyGuard(),target=sourceLabelCandidate(index,work,label).target;
            let inkReport:Awaited<ReturnType<Runtime['inspectSourceTypography']>>;
            try{await c.assertSource();inkReport=await runtime.inspectSourceTypography(c.sourcePath,index.source.sha256,[{id:target.id,bounds:label.bounds,rotation:label.rotation}],c.signal);await c.assertSource();inkGuard();}catch(error){markEvidenceError(error);onFatal();throw error;}
            if(inkReport.items[0]?.status!=='clear')throw Error(JSON.stringify({code:'SOURCE_LABEL_REGION_NOT_ISOLATED',dispatched:false,source_feedback:inkReport.items,source_bounds:label.bounds,hint:'The proposed box cuts connected source ink or is empty. Optional cut_ink_diagnostic reports original-pixel boundary contacts of the crossing components in the existing 3px halo; it is neither a reading nor a replacement box. Reinspect the source, distinguish a crossing rule from a cut glyph, and choose one complete isolated text box. Blind expansion may retain a neighboring border. A completion_hypothesis, if present, is a bounded original-pixel component box, NOT a source reading or permission. Main may choose that box, query cader_source_label_group again for COMPLETE current IDs, and request two fresh independent label reads. The rejected input stays rejected; never reuse old group IDs/evidence blindly or expand beyond the existing owner/perception gates. Preserve wires/borders and neighboring content; no CAD has been dispatched.'}));
            labelInkProofs.set(key,inkProof(inkReport,target.id));
            if(cached){assertSourceLabelEvidence(index,label,cached,paths,work.source_label_confirmations);c.emit({type:'source.label_evidence_reused',source_sha256:index.source.sha256,paths_sha256:pathsHash,evidence_sha256:sourceDigest(cached),quality_accepted:false});return cached;}
            const guard=readOnlyGuard();let evidence:SourceLabelEvidence;
            try{await c.assertSource();runtime.setVerificationScope('source-label:'+sourceDigest({source:index.source.sha256,proposal:label,image_preparation_revision:IMAGE_VIEW_PREPARATION,context_revision:SOURCE_LABEL_CONTEXT_REVISION,report_schema_revision:SOURCE_LABEL_REPORT_REVISION,orientation_revision:SOURCE_LABEL_ORIENTATION_REVISION}));evidence=await runtime.observeSourceLabel(c.sourcePath,index,label,paths,c.signal);await c.assertSource();guard();}catch(error){markEvidenceError(error);onFatal();throw error;}
            const confirmation=matchingSourceLabelConfirmation(work.source_label_confirmations??[],index.source.sha256,label.bounds,{ids:label.ids,memberships:sourceLabelConfirmationMemberships(index,work.source_label_confirmations??[]),index_sha256:work.index_sha256});
            if(confirmation&&confirmation.text===label.text&&confirmation.rotation===label.rotation){evidence.user_resolution={source:'explicit_user_confirmation',confirmation_id:confirmation.receipt_id};c.emit({type:'source.label_explicit_user_resolution',confirmation_id:confirmation.receipt_id,source_sha256:index.source.sha256,membership_binding:{kind:'current-source-index-observation',index_sha256:work.index_sha256,path_ids_sha256:sourceDigest([...label.ids].sort()),confirmed_bounds:confirmation.bounds,proposal_bounds:label.bounds,historical_membership_not_claimed:true},not_ocr_success:true,quality_accepted:false});}
            try{assertSourceLabelEvidence(index,label,evidence,paths,work.source_label_confirmations);}catch{
                (work.source_label_rejections??=[]).push({key,source_sha256:index.source.sha256,evidence});await c.persist();const questions=pendingSourceLabelQuestions(work);if(questions.length)c.emit({type:'task.source_clarification_required',questions,quality_accepted:false});c.emit({type:'source.label_revision_rejected',ids:label.ids,label_evidence:evidence,quality_accepted:false});throw Error(JSON.stringify({code:'SOURCE_LABEL_SOURCE_PROOF_REQUIRED',dispatched:false,source_sha256:index.source.sha256,source_feedback:evidence.attempts,hint:'Preserve exact case, units and geometry. localization_hypotheses, if present, are unapproved source-only original-pixel boxes mapped by Harness. Main may choose one, query its complete group through cader_source_label_group, then request independent reads for the exact new proposal. These suggestions do not approve deletion, text or CAD.'}));
            }
            labelProofs.set(key,structuredClone(evidence));return evidence;
        };
        const curveState=(id:string)=>sourceDigest({source:index.source.sha256,index:work.index_sha256,entity_ids:work.items[id]?.entity_ids,target:sourceItemOperation(index,itemMap.get(id)!,work.items[id]!).arguments,pending:work.items[id]?.pending_path_revision?.target_sha256??null});
        const sourceBatch = {
            resolveCandidate(id:string,ref:string){const cached=curveCandidates.get(ref);if(!cached||cached.id!==id||cached.state_sha256!==curveState(id))throw Error('SOURCE_CURVE_CANDIDATE_STALE_OR_UNKNOWN');return structuredClone(cached.path);},
            canRefineText:Boolean(refitTool && runtime.inspectSourceTypography),
            canRefinePath:Boolean(typeof runtime.checkSourcePaths==='function'&&typeof runtime.reviewIndexedSource==='function'&&names.some(n=>n.endsWith('__delete_entity'))),
            canRefineGeometry:Boolean(region.source_path_repair_requested&&typeof runtime.checkSourceGeometry==='function'&&typeof runtime.observeSourceGeometry==='function'&&names.some(n=>n.endsWith('__delete_entity'))&&names.some(n=>n.endsWith('__draw_polyline'))),
            canRefineLabel:Boolean(region.source_path_repair_requested&&typeof runtime.observeSourceLabel==='function'&&names.some(n=>n.endsWith('__delete_entity'))&&names.some(n=>n.endsWith('__draw_text'))),
            async compile(ids: string[], callId: string, capacity = 64, mode: 'create'|'refine-text-layout'|'refine-source-path'|'refine-source-label'|'refine-source-geometry' = 'create',path?:SourcePathCandidate,label?:SourceLabelProposal,geometry?:SourceGeometryProposal) {
                await c.assertSource();
                if(work.pending_source_geometry&&mode!=='refine-source-geometry')throw Error('SOURCE_GEOMETRY_PENDING_CONTINUATION_REQUIRED');
                if(mode==='refine-source-geometry'){
                    if(!sourceBatch.canRefineGeometry||!geometry)throw Error('SOURCE_GEOMETRY_REFINEMENT_NOT_SCHEDULED');
                    const scope=sourcePathRepairContext(index,work,tile,region.source_path_pending_review??region.window_review,region.source_path_group_state?.cursor??0,[],region.source_path_group_state?.groups);
                    const group=work.pending_source_geometry?.group??sourceGeometryGroup(index,work,geometry.bounds,sourceRepairQueryScope(index,work,tile,scope));
                    if(sourceDigest(ids)!==sourceDigest(group.prior.map(p=>p.item.id)))throw Error(JSON.stringify({code:'SOURCE_GEOMETRY_COMPLETE_GROUP_REQUIRED',dispatched:false,expected_ids:group.prior.map(p=>p.item.id),group_ref:group.group_ref,bounds:group.bounds,feedback:'Use this complete queried group in this exact order. Membership includes owned paths crossing the queried ROI; only geometry within bounds is proposed, all exterior segments are programmatically preserved. Single-path fitter scope does not limit this separate group transaction. Independent source, Native, permission and visual gates still apply.'}));
                    const confirmedText=sourceLabelConfirmationMemberships(index,work.source_label_confirmations??[]).find(m=>m.ids.some(id=>group.prior.some(p=>p.item.id===id))&&!(work.source_label_confirmations??[]).some(f=>f.supersedes===m.confirmation_id));if(confirmedText)throw Error(JSON.stringify({code:'SOURCE_GEOMETRY_EXPLICIT_TEXT_PROTECTED',dispatched:false,confirmation_id:confirmedText.confirmation_id,next:'These source paths belong to an explicitly user-confirmed text label. Query its complete group and use refine-source-label, not graphic reconstruction. All independent source membership/Native/visual gates remain.'}));
                    let candidate:ReturnType<typeof sourceGeometryCandidate>;
                    try{candidate=sourceGeometryCandidate(index,work,group,geometry);}catch(error){
                        if(error instanceof Error&&error.message==='SOURCE_GEOMETRY_PRESERVE_CAPACITY')
                            throw Error(JSON.stringify({code:error.message,dispatched:false,group_ref:group.group_ref,source_bounds:group.bounds,capacity:error.cause,
                                feedback:'Proposed shapes and explicitly preserved paths share one limit. Query a smaller source-grounded group if the full geometry will not fit. Keep intact paths and protected exterior ports accounted for; do not drop strokes merely to fit.'}));
                        if(['SOURCE_GEOMETRY_EXTERIOR_CONNECTION_REQUIRED','SOURCE_GEOMETRY_PORT_REFERENCE_INVALID','SOURCE_GEOMETRY_TARGET_OUTSIDE_SCOPE','SOURCE_GEOMETRY_FRAME_INVALID','SOURCE_GEOMETRY_NORMALIZED_POINT_INVALID','SOURCE_GEOMETRY_NORMALIZED_RADIUS_INVALID'].includes((error as Error).message))throw Error(JSON.stringify({code:(error as Error).message,dispatched:false,...sourceGeometryScopeFeedback(error,group.bounds),...sourceGeometryConnectionFeedback(error,group),source_bounds:group.bounds,protected_ports:group.protected_ports,protected_port_references:sourceGeometryPortReferences(group),normalized_protected_ports:sourceNormalizedPorts(group.bounds,group.protected_ports),source_crop:{left:group.bounds[0],top:group.bounds[1],width:group.bounds[2]-group.bounds[0],height:group.bounds[3]-group.bounds[1]},feedback:'Keep exact queried group_ref/bounds. Use source-pixels or explicit group-normalized shapes (0..1 in source_crop, circle/arc radius relative to its shorter side, width in source pixels). Use protected_port_references (line/polyline endpoint {protected_port:index}) for exact geometric connection edges, not source_boundary_context.raster_edges last-pixel indices. Numeric coordinates are never snapped. A different box requires a fresh successful readonly cader_source_geometry_group query, never editing this group_ref/bounds. No clamping or CAD dispatch.'}));
                        throw error;
                    }
                    if(!work.pending_source_geometry)assertSourceFrameCandidate(index,group.bounds,candidate.inside,work.source_geometry_confirmations);
                    const needed=(work.pending_source_geometry?work.pending_source_geometry.targets.filter(t=>!t.entity_id).length+candidate.replaced_source_ids.length-work.pending_source_geometry.deleted_entity_ids.length:candidate.targets.length+candidate.replaced_source_ids.length);
                    if(needed>capacity)throw Error('SOURCE_GEOMETRY_PATCH_CAPACITY');
                    const guard=readOnlyGuard();let evidence=work.pending_source_geometry?.evidence;
                    let support:Awaited<ReturnType<Runtime['checkSourceGeometry']>>|undefined;
                    if(!evidence){
                        // Pure source evidence grants no Native authority. Reject
                        // unsupported proposals before paying for a full CAD read;
                        // supported candidates still cross both fresh Native guards.
                        const input=sourceGeometrySupportInput(index,group,candidate.inside,work.source_geometry_confirmations);support=await runtime.checkSourceGeometry(c.sourcePath,input,c.signal);
                        if(!support.report.geometry_supported)throw Error(JSON.stringify({code:'SOURCE_GEOMETRY_SOURCE_SUPPORT_REQUIRED',dispatched:false,source_feedback:support.report,source_bounds:group.bounds}));
                    }
                    await c.assertSource();guard();const before=await c.observe();
                    if(!evidence){
                        if(!verifySourceCheckpoint(index,work,before.entities).ok)throw Error('SOURCE_GEOMETRY_NATIVE_PRECONDITION');
                        runtime.setVerificationScope('source-geometry:'+sourceDigest({source:index.source.sha256,group:group.group_ref,targets:candidate.inside}));
                        let roles:Awaited<ReturnType<Runtime['observeSourceGeometry']>>;
                        try{roles=await runtime.observeSourceGeometry(c.sourcePath,index,group.bounds,c.signal,work.source_geometry_confirmations);}catch(error){markEvidenceError(error);throw error;}
                        evidence={group_ref:group.group_ref,targets_sha256:sourceDigest(candidate.inside),support:support!,roles};
                        c.emit({type:'source.geometry_source_reviewed',evidence,quality_accepted:false});
                        try{assertSourceGeometryEvidence(index,group,candidate.inside,evidence,work.source_geometry_confirmations);}catch(error){if((error as Error).message!=='SOURCE_GEOMETRY_INDEPENDENT_ROLES_REQUIRED')throw error;(work.source_geometry_rejections??=[]).push({source_sha256:index.source.sha256,bounds:[...group.bounds],evidence:structuredClone(roles)});if(work.source_geometry_rejections.length>128)work.source_geometry_rejections.shift();await c.persist();const questions=pendingSourceGeometryQuestions(work);if(questions.length)c.emit({type:'task.source_clarification_required',questions,quality_accepted:false});throw Error(JSON.stringify({code:'SOURCE_GEOMETRY_INDEPENDENT_ROLES_REQUIRED',dispatched:false,source_feedback:roles.attempts,source_bounds:group.bounds}));}
                    }
                    await c.assertSource();const after=await c.observe();guard();if(sourceDigest(before.entities)!==sourceDigest(after.entities))throw Error('SOURCE_GEOMETRY_NATIVE_CHANGED');
                    const compiled=prepareSourceGeometryRevision(index,work,group,geometry,evidence,after.entities,callId,owner.facts().operations.length,capacity);work.pending_source_geometry!.repair_round??=c.textRepairCycle??0;compiledIds=ids;await c.persist();await c.enter('correcting');return compiled;
                }
                if (mode!=='refine-source-label' &&ids.some(id => !localIds.has(id)))
                    throw new Error('SOURCE_BATCH_REGION_OWNERSHIP_REQUIRED');
                if(region.source_path_repair_requested&&!['refine-source-path','refine-source-label','refine-text-layout'].includes(mode))throw Error('SOURCE_LOCAL_REPAIR_REQUIRED');
                if(work.pending_source_label&&mode!=='refine-source-label')throw Error('SOURCE_LABEL_PENDING_CONTINUATION_REQUIRED');
                if(mode==='refine-source-label'){
                    if(!sourceBatch.canRefineLabel||!label||sourceDigest(ids)!==sourceDigest(label.ids))throw Error('SOURCE_LABEL_REFINEMENT_NOT_SCHEDULED');
                    label=labelProposal(label);
                    if(ids.length+1>capacity&&!work.pending_source_label)throw Error('SOURCE_LABEL_PATCH_CAPACITY');
                    const guard=readOnlyGuard();let before:Snapshot,evidence=work.pending_source_label?.evidence,ink=work.pending_source_label?.target_state.initial_typography;
                    if(!work.pending_source_label){
                        const repairScope=sourcePathRepairContext(index,work,tile,region.source_path_pending_review??region.window_review,region.source_path_group_state?.cursor??0,[],region.source_path_group_state?.groups);
                        const candidate=sourceLabelCandidate(index,work,label,sourceRepairQueryScope(index,work,tile,repairScope));
                        labelRecord(label,candidate.paths);
                        before=await c.observe();if(!verifySourceCheckpoint(index,work,before.entities).ok)throw Error('SOURCE_LABEL_NATIVE_PRECONDITION');
                        evidence=await inspectLabel(label,candidate.paths);guard();
                        ink=labelInkProofs.get(labelRecord(label,candidate.paths).key);if(!ink)throw Error('SOURCE_LABEL_REGION_INK_PROOF_REQUIRED');
                    }else before=await c.observe();
                    await c.assertSource();const after=await c.observe();guard();if(sourceDigest(before.entities)!==sourceDigest(after.entities))throw Error('SOURCE_LABEL_NATIVE_CHANGED');
                    const compiled=prepareSourceLabelRevision(index,work,label,evidence!,ink,after.entities,callId,owner.facts().operations.length,capacity);work.pending_source_label!.repair_round??=c.textRepairCycle??0;compiledIds=ids;await c.persist();await c.enter('correcting');return compiled;
                }
                if(mode==='refine-source-path'){
                    if(ids.length!==1||!path||!sourceBatch.canRefinePath||!region.source_path_repair_requested)throw Error('SOURCE_PATH_REFINEMENT_NOT_SCHEDULED');
                    const item=itemMap.get(ids[0]!)!,target=sourcePathCandidate(index,item,path),assertReadOnly=readOnlyGuard();
                    if(capacity<(work.items[item.id]!.pending_path_revision?.created_entity_id?1:2))throw Error('SOURCE_PATH_REFINEMENT_PATCH_CAPACITY');
                    if(!work.items[item.id]!.pending_path_revision&&cadRequestDigest('draw_polyline',sourceItemOperation(index,item,work.items[item.id]!).arguments)===cadRequestDigest('draw_polyline',sourceItemOperation(index,target,{...work.items[item.id]!,path_revision:undefined}).arguments))throw Error(JSON.stringify({code:'SOURCE_PATH_REFINEMENT_UNCHANGED',dispatched:false,id:item.id,hint:'Select an evidence-backed actual change; unchanged geometry needs no new source review.'}));
                    if(!work.items[item.id]!.pending_path_revision&&sourcePathRevisionCount(work.items[item.id]!)>=3)throw Error('SOURCE_PATH_REFINEMENT_LIMIT');
                    const rejectionKey=sourcePathRejectionKey(index,target),rejected=work.items[item.id]!.source_path_rejections?.find(r=>r.key===rejectionKey);
                    if(!work.items[item.id]!.pending_path_revision&&rejected)throw Error(JSON.stringify({code:'SOURCE_PATH_REFINEMENT_PREVIOUSLY_REJECTED',dispatched:false,id:item.id,source_sha256:rejected.source_sha256,source_crop:rejected.source_crop,source_feedback:rejected.source_feedback,evidence_sha256:rejected.evidence_sha256,hint:'Same source pixels and numeric target were already rejected. Do not resample until clear. Change the proposal from actual evidence or select another path; CAD changes elsewhere do not resolve this refusal.'}));
                    const legacyRejection=work.items[item.id]!.source_path_rejections?.find(r=>r.observation_contract==='numeric-source-path-review/3'&&r.key===sourcePathRejectionKey(index,target,'numeric-source-path-review/3'));
                    const snapshot=await c.observe();
                    let evidence:any={};
                    if(!work.items[item.id]!.pending_path_revision){
                        const support=await runtime.checkSourcePaths(c.sourcePath,index,[target],c.signal);
                        if(support.report.checks.some((check:any)=>check.source_supported!==true))throw Error(JSON.stringify({code:'SOURCE_PATH_REFINEMENT_SOURCE_PROOF_REQUIRED',dispatched:false,id:item.id,source_sha256:index.source.sha256,source_feedback:support.report.checks,coordinate_system:'original-pixels-top-left-y-down',hint:'Inspect actual source pixels; do not repeat unsupported geometry or infer a connection.'}));
                        if(!verifySourceCheckpoint(index,work,snapshot.entities).ok)throw Error('SOURCE_PATH_REFINEMENT_NATIVE_PRECONDITION');
                        const crop=sourceItemView(index,[target]).crop;
                        const contextItems=index.items.filter(i=>i.kind==='path'&&i.id!==item.id&&['committed','verified'].includes(work.items[i.id]!.status)).map(i=>effectiveSourcePath(index,i as Extract<SourceItem,{kind:'path'}>,work.items[i.id]!)).filter(i=>Math.min(...i.points.map(p=>p[0]))<=crop.left+crop.width&&Math.max(...i.points.map(p=>p[0]))>=crop.left&&Math.min(...i.points.map(p=>p[1]))<=crop.top+crop.height&&Math.max(...i.points.map(p=>p[1]))>=crop.top);
                        const contextAllowed=contextItems.length<=256&&contextItems.reduce((n,i)=>n+i.points.length,0)<=16384;
                        if(!contextAllowed)c.emit({type:'source.path_context_unavailable',id:item.id,reason:'Bounded numeric context exceeds limit; target-only diagnostic retained',quality_accepted:false});
                        const reading=await runtime.reviewIndexedSource(c.sourcePath,index,[target],c.task,c.signal,false,true,contextAllowed?{items:contextItems,snapshot_sha256:sourceDigest(snapshot.entities)}:undefined,Boolean(legacyRejection));
                        if(legacyRejection&&(reading.observation_contract!=='numeric-source-path-review/4'||reading.attempts.length!==2||new Set(reading.attempts.map(a=>a.id)).size!==2||reading.attempts.some(a=>a.numeric_source_overlay?.source_sha256!==index.source.sha256||a.numeric_source_overlay?.target_sha256!==sourceDigest(target)||reading.items.every(r=>r.status==='clear')&&(a.items.length!==1||a.items[0]?.id!==item.id||a.items[0]?.status!=='clear'||a.items[0]?.text!==null||a.items[0]?.rotation!==null))))throw Error('SOURCE_PATH_RECONCILIATION_EVIDENCE_INVALID');
                        if(legacyRejection)c.emit({type:'source.path_disagreement_reconciled',id:item.id,previous_evidence_sha256:legacyRejection.evidence_sha256,reading,quality_accepted:false});
                        evidence={support:support.report,reading};
                        c.emit({type:'source.path_refinement_reviewed',region:region.id,id:item.id,support_path:support.path,reading,quality_accepted:false});
                        if(reading.items.some(row=>row.status!=='clear')){
                            (work.items[item.id]!.source_path_rejections??=[]).push({key:rejectionKey,contract:'source-path-rejection/1',observation_contract:'numeric-source-path-review/4',source_sha256:index.source.sha256,target_sha256:sourceDigest(target),evidence_sha256:sourceDigest(evidence),source_crop:reading.view.crop,source_feedback:structuredClone(reading.items)});
                            await c.persist();
                            throw Error(JSON.stringify({code:'SOURCE_PATH_REFINEMENT_SOURCE_PROOF_REQUIRED',dispatched:false,id:item.id,source_sha256:index.source.sha256,source_crop:reading.view.crop,source_feedback:reading.items,coordinate_system:'original-pixels-top-left-y-down; review prose refers to source_crop',hint:'Use cader_view_image for source closeups. Correct the rejected shape from actual pixels or choose another supported path; this is not a CAD write failure.'}));
                        }
                    }
                    assertReadOnly();await c.assertSource();const after=await c.observe();assertReadOnly();
                    if(sourceDigest(snapshot.entities)!==sourceDigest(after.entities))throw Error('SOURCE_PATH_REFINEMENT_NATIVE_CHANGED');
                    const compiled=prepareSourcePathRefinement(index,work,item.id,target,evidence,after.entities,callId,owner.facts().operations.length,capacity);
                    work.items[item.id]!.pending_path_revision!.repair_round=c.textRepairCycle??0;
                    compiledIds=ids;await c.persist();await c.enter('correcting');return compiled;
                }
                if(mode==='refine-text-layout'){
                    if(!refitTool||!sourceBatch.canRefineText)throw Error('SOURCE_TEXT_REFIT_BACKEND_UNAVAILABLE');
                    const scope=region.source_path_repair_requested?sourcePathRepairContext(index,work,tile,region.source_path_pending_review??region.window_review,region.source_path_group_state?.cursor??0,[],region.source_path_group_state?.groups):undefined;
                    assertSourceTextRefitScope(index,ids,localIds,scope?{tile,crop:scope.crop}:undefined);
                    if(ids.length>capacity)throw Error('SOURCE_TEXT_REFIT_BATCH_CAPACITY');
                    const items=ids.map(id=>itemMap.get(id)!);
                    if(items.some(i=>i.kind!=='text'||!['committed','verified'].includes(work.items[i.id]!.status)||work.items[i.id]!.entity_ids.length!==1))throw Error('SOURCE_TEXT_REFIT_TARGET_INVALID');
                    const report=await runtime.inspectSourceTypography(c.sourcePath,index.source.sha256,sourceTypographyInputs(items,work),c.signal);
                    const snapshot=c.observeTargets?await c.observeTargets(items.flatMap(i=>work.items[i.id]!.entity_ids)):await c.observe();
                    const compiled=prepareTextRefitBatch(index,work,ids,report,snapshot.entities,callId,owner.facts().operations.length,refitTool);
                    compiledIds=ids;await c.persist();await c.enter('correcting');return compiled;
                }
                if (local.some(i => work.items[i.id]!.status === 'committed'&&!(canAwaitWindow(i))))
                    throw new Error('SOURCE_COMMITTED_REVIEW_REQUIRED: Verify the confirmed pending batch before dispatching new geometry; never replay it.');
                ids = expandSourceIds(index, work, ids, capacity);
                const gapItems=ids.map(id=>itemMap.get(id)!);if(gapItems.some(i=>work.items[i.id]!.gap_origin)&&(!gapItems.every(i=>work.items[i.id]!.gap_origin)||new Set(gapItems.map(i=>i.group_id)).size!==1))throw Error('SOURCE_GAP_BATCH_ONE_SPATIAL_GROUP_REQUIRED: select one gap group; every group has at most32 IDs and uses a bounded local source/CAD check');
                if (ids.some(id => !localIds.has(id)))
                    throw new Error(ids.some(id=>Boolean(work.items[id]?.gap_origin))?'SOURCE_GAP_GROUP_METADATA_REPAIR_REQUIRED':'SOURCE_BATCH_REGION_OWNERSHIP_REQUIRED');
                compiledIds = ids;
                const items = sourceSelection(index, work, ids, true), unread = items.filter(i => work.items[i.id]!.status === 'pending');
                const pathItems = unread.filter(i => i.kind === 'path');
                for (let offset = 0; offset < pathItems.length; offset += 32) {
                    await c.enter('reference');
                    let proof:Awaited<ReturnType<Runtime['checkSourcePaths']>>;
                    try { proof = await runtime.checkSourcePaths(c.sourcePath, index, pathItems.slice(offset, offset + 32), c.signal); }
                    catch (error) { markEvidenceError(error); await c.persist(); throw error; }
                    for (const check of proof.report.checks) {
                        const state = work.items[check.id]!;
                        state.status = check.source_supported ? 'accepted' : 'uncertain';
                        state.source_evidence = { kind: 'independent-raster-source-support', source_sha256: index.source.sha256, proof_path: proof.path, input_sha256: proof.report.input_sha256, check, semantic_pending: true, scope: 'Only actual source strokes, not literal meaning or complete coverage' };
                    }
                    c.emit({ type: 'source.paths_verified', region: region.id, items: proof.report.checks.length, proof: proof.path, accepted: proof.report.checks.filter((v: any) => v.source_supported).length, semantics: 'not_verified' });
                    await c.persist();
                }
                const textItems = unread.filter(i => i.kind === 'text');
                for (let offset = 0; offset < textItems.length; offset += 32) {
                    await c.enter('reference');
                    runtime.setVerificationScope('source-read:' + region.id + ':' + work.rounds++);
                    let report: Awaited<ReturnType<Runtime['reviewIndexedSource']>>;
                    const priorUncertain=new Set(textItems.slice(offset,offset+32).filter(i=>work.items[i.id]!.status==='uncertain').map(i=>i.id));
                    try {
                        report = await runtime.reviewIndexedSource(c.sourcePath, index, textItems.slice(offset, offset + 32), c.task, c.signal,priorUncertain.size>0);
                    }
                    catch (error) {
                        markEvidenceError(error);
                        throw error;
                    }
                    c.emit({ type: 'source.items_reviewed', region: region.id, report });
                    const refreshed=report.items.filter(row=>row.status==='clear'&&priorUncertain.has(row.id)).map(row=>row.id);
                    if(refreshed.length)refreshUnexecutedSourceReadings(index,work,report,refreshed);
                    for (const row of report.items) {
                        if(refreshed.includes(row.id))continue;
                        const state = work.items[row.id]!;
                        state.source_evidence = { source_sha256: report.source_sha256, view: report.view, attempt_ids: report.attempts.map(a => a.id), reading: row };
                        state.status = row.status === 'clear' ? 'accepted' : 'uncertain';
                        if (row.text !== null)
                            state.text = row.text;
                        if (row.rotation !== null)
                            state.rotation = row.rotation;
                    }
                    await c.persist();
                }
                const blocked = items.filter(i => work.items[i.id]!.status !== 'accepted');
                if (blocked.length)
                    throw new Error('SOURCE_BATCH_NOT_FULLY_ACCEPTED: ' + JSON.stringify({ accepted: items.filter(i => work.items[i.id]!.status === 'accepted').map(i => i.id), unresolved: blocked.map(i => ({ id: i.id, evidence: work.items[i.id]!.source_evidence })), next: 'Select accepted IDs; preserve unresolved facts for bounded clarification, never repeat the entire source inventory.' }));
                const inkTextItems=items.filter(i=>i.kind==='text');
                if(inkTextItems.length){const report=await runtime.inspectSourceTypography(c.sourcePath,index.source.sha256,sourceTypographyInputs(inkTextItems,work),c.signal);for(const item of inkTextItems)work.items[item.id]!.initial_typography=inkProof(report,item.id);}
                const operations = items.map(i => sourceItemOperation(index, i, work.items[i.id]!));
                work.active_batch = { root_call_id: callId, ids, operation_mark: owner.facts().operations.length, arguments_sha256: operations.map(o => cadRequestDigest(o.tool, o.arguments)) };
                await c.persist();
                await c.enter('drawing');
                return { operations };
            },
            async settled() { await sync();
                if(work.pending_source_label?.complete&&!work.pending_source_label.unknown){
                    await c.assertSource();await commitLabelRevision(await c.observe(),true);
                }
                if(work.pending_source_geometry?.complete&&!work.pending_source_geometry.unknown){await c.assertSource();await commitGeometryRevision(await c.observe(),true);}
                if(!work.active_batch?.ids.some(id=>work.items[id]?.status==='unknown')&&!work.pending_source_geometry?.unknown)work.active_batch = null; await c.persist(); },
            summary: (ids: string[]) => ({ requested_ids: ids, expanded_source_ids: compiledIds, items: compiledIds.map(id => work.items[id]?({id,status:work.items[id]!.status,entity_ids:work.items[id]!.entity_ids,operation_ids:work.items[id]!.operation_ids}):({id,status:work.source_geometry_revisions?.some(r=>r.group.prior.some(p=>p.item.id===id))?'retired_by_acknowledged_geometry_revision':'retired_by_acknowledged_label_revision',replacement_ids:work.source_geometry_revisions?.find(r=>r.group.prior.some(p=>p.item.id===id))?.targets.map(t=>t.item.id),replacement_id:work.source_label_revisions?.find(r=>r.proposal.ids.includes(id))?.target.id,entity_ids:[],operation_ids:[]})), native_checks: { passed: region.checks?.filter(c => c.status === 'pass').length ?? 0, failures: region.checks?.filter(c => c.status !== 'pass').slice(0, 8) }, visual: region.batches.at(-1)?.status ?? 'pending', full_evidence: 'Private execution journal, source worklist and bounded native/visual reports retained by Harness' })
        };
        const beforeCad = async (name: string, args: unknown) => {
            await c.assertSource();
            const tool = name.split('__').at(-1)!, a = args as Record<string, unknown>;
            if(work.active_batch?.mode==='refine-source-geometry'){if(!work.active_batch.geometry_operations?.some(op=>cadRequestDigest(op.tool,op.arguments)===cadRequestDigest(name,args as Record<string,unknown>)))throw Error('SOURCE_GEOMETRY_LEAF_NOT_BOUND');return;}
            if(work.active_batch?.mode==='refine-source-label'){
                if(!work.active_batch.label_operations?.some(op=>cadRequestDigest(op.tool,op.arguments)===cadRequestDigest(name,args as Record<string,unknown>)))throw Error('SOURCE_LABEL_LEAF_NOT_BOUND');return;
            }
            if(work.active_batch?.mode==='refine-source-path'){
                if(!work.active_batch.path_operations?.some(op=>cadRequestDigest(op.tool,op.arguments)===cadRequestDigest(name,args as Record<string,unknown>)))throw Error('SOURCE_PATH_REFINEMENT_LEAF_NOT_BOUND');
                return;
            }
            if (tool === 'create_layer' && ['CADER_SOURCE_GEOMETRY', 'CADER_SOURCE_TEXT'].includes(String(a.name)))
                return;
            if (['draw_polyline', 'draw_text'].includes(tool)) {
                if (!work.active_batch || !work.active_batch.ids.some(id => sourceDigest(sourceItemOperation(index, itemMap.get(id)!, work.items[id]!).arguments) === sourceDigest(a)))
                    throw new Error('SOURCE_ITEM_ID_EXECUTION_REQUIRED');
                return;
            }
            if(tool==='refit_text'){
                if(work.active_batch?.mode!=='refine-text-layout'||!work.active_batch.ids.some(id=>{const proof=work.active_batch!.typography_proofs?.[id];return proof&&sourceDigest(sourceTextRefitOperation(index,itemMap.get(id)!,work.items[id]!,proof).arguments)===sourceDigest(a);}))throw Error('SOURCE_TEXT_INK_PATCH_REQUIRED');
                return;
            }
            if (['move_entity', 'rotate_entity', 'scale_entity'].includes(tool)) {
                const item = local.find(i => work.items[i.id]!.entity_ids.includes(Number(a.object_id)));
                if (item) {
                    const current = await read();
                    if (verifySourceItem(index, item, work.items[item.id]!, current.entities).every(check => check.status === 'pass'))
                        throw new Error('SOURCE_NATIVE_GEOMETRY_MATCHES_USE_VISUAL_REOBSERVATION');
                    const state = work.items[item.id]!;
                    if (state.status === 'verified') {
                        state.history = [...state.history ?? [], { visual: state.visual_evidence, native: state.native_checks }];
                        state.status = 'committed';
                        await c.persist();
                    }
                    return;
                }
            }
            throw new Error('SOURCE_REGION_WRITE_NOT_AUTHORIZED');
        };
        if(region.source_path_repair_requested&&!c.verifyPendingOnly){
            const continuingPrefix=Boolean(work.pending_source_geometry?.repair_round===(c.textRepairCycle??0))||Boolean(work.pending_source_label?.repair_round===(c.textRepairCycle??0))||local.some(i=>{const pending=work.items[i.id]!.pending_path_revision;return pending&&pending.repair_round===(c.textRepairCycle??0);});
            const savedPass=region.source_path_group_state,repairReport=region.source_path_pending_review??region.window_review,repairEvidence=sourcePathRepairEvidenceKey(index,work,tile,repairReport,savedPass?.evidence_sha256);
            if(typeof runtime.locateSourceDefect==='function'&&!continuingPrefix&&(repairReport as any)?.contract==='cader-source-window-pairs/1'&&(repairReport as any)?.grounding_revision!==SOURCE_GROUNDING_REVISION){(region.source_path_review_history??=[]).push({reason:'SOURCE_LEGACY_LOCATION_UNVERIFIED',review:structuredClone(repairReport),group_state:structuredClone(savedPass??null),quality_accepted:false});region.source_path_repair_requested=false;delete region.source_path_pending_review;delete region.source_path_group_state;region.status='awaiting_region_review';c.emit({type:'task.source_review_handoff',reason:'SOURCE_FRESH_TARGET_LOCALIZATION_REQUIRED',region:region.id,quality_accepted:false});await c.persist();continue;}
            if(savedPass?.groups?.length&&!savedPass.query_owner_queued&&savedPass.round===(c.textRepairCycle??0)&&savedPass.evidence_sha256===repairEvidence&&savedPass.groups.some((_,i)=>!savedPass.attempted.includes(i)))c.pathRepairPassActive=true;
            const samePass=c.pathRepairPassActive&&region.source_path_group_state?.round===(c.textRepairCycle??0);
            if((!sourceBatch.canRefinePath&&!sourceBatch.canRefineText&&!sourceBatch.canRefineLabel)||!continuingPrefix&&(!c.pathRepairPassActive&&(c.textRepairCycle??0)>=maxRounds||!samePass&&(region.source_path_repair_attempts??0)>=maxRounds)){region.status='blocked';region.failure='SOURCE_PATH_REFINEMENT_LIMIT_OR_UNAVAILABLE';await c.persist();continue;}
            if(!continuingPrefix&&!owner.facts().frozen&&!owner.facts().session_counts?.unknown){
                const prior=region.source_path_group_state,same=prior?.evidence_sha256===repairEvidence;
                const candidateScope=sourcePathRepairContext(index,work,tile,repairReport,same?prior!.cursor:0,region.source_path_repair_item_ids,same?prior!.groups:undefined);
                const handoff=scheduleSourceQueryOwnerHandoff(index,work,p.regions,region,tile,candidateScope,repairReport,c.textRepairCycle??0,maxRounds,{label:Boolean(sourceBatch.canRefineLabel),geometry:Boolean(sourceBatch.canRefineGeometry)});
                if(handoff){c.emit({type:'task.source_review_handoff',reason:'SOURCE_QUERY_OWNER_HANDOFF',...handoff.proof,already_delegated:handoff.already_delegated,readonly_membership_only:true,native_writes_dispatched:0,quality_accepted:false});await c.persist();return runIndexedRegions(c);}
            }
            if(!c.pathRepairPassActive){if(!continuingPrefix){c.textRepairCycle=(c.textRepairCycle??0)+1;c.onRepairRound?.(c.textRepairCycle);}c.pathRepairPassActive=true;}
            const previousGroup=region.source_path_group_state,newPass=Boolean(previousGroup?.query_owner_queued)||previousGroup?.round!==(c.textRepairCycle??0),sameEvidence=previousGroup?.evidence_sha256===repairEvidence;
            if(previousGroup?.evidence_sha256===sourceDigest(repairReport??null)&&!sameEvidence)c.emit({type:'source.path_worklist_measurement_upgrade',region:region.id,previous_group:structuredClone(previousGroup),next_evidence_sha256:repairEvidence,contract:'numeric-source-path-review/4',native_replay:false,quality_accepted:false});
            if(continuingPrefix||newPass||!sameEvidence)region.source_path_group_state={evidence_sha256:repairEvidence,round:c.textRepairCycle??0,cursor:!continuingPrefix&&sameEvidence?previousGroup!.cursor:0,attempted:sameEvidence?[...previousGroup!.attempted]:[],pass_attempts:0,...sameEvidence?{groups:previousGroup?.groups,native_progress:previousGroup?.native_progress}:{} };
            const group=region.source_path_group_state!,mark=owner.facts().operations.length;
            if(!continuingPrefix&&newPass)region.source_path_repair_attempts=(region.source_path_repair_attempts??0)+1;await c.persist();
            const {group_scopes,...repair}=sourcePathRepairContext(index,work,tile,repairReport,group.cursor,region.source_path_repair_item_ids,group.groups);group.groups??=group_scopes;group.native_progress??=0;await c.persist();
            if((repairReport as any)?.grounding_revision===SOURCE_GROUNDING_REVISION&&!repair.paths.length&&!('native_labels' in repair&&repair.native_labels?.length)){region.status='blocked';region.failure='SOURCE_TARGET_LOCALIZATION_PENDING';region.source_path_repair_requested=false;c.emit({type:'task.source_review_handoff',reason:'SOURCE_TARGET_LOCALIZATION_PENDING',region:region.id,quality_accepted:false});await c.persist();continue;}
            let queryCrop={...repair.crop};
            const queryFrame=()=>({...sourceQueryFrame(queryCrop,repair.crop),source_sha256:index.source.sha256,index_sha256:work.index_sha256,owner_view:index.tiles[tile]!.view});
            const queryRefusal=(error:unknown,details?:Record<string,unknown>)=>Error(JSON.stringify({code:(error as Error).message,dispatched:false,source_query_frame:queryFrame(),...details,next:'Use source-pixels, or repair-normalized in the PRIMARY supplied source image (not CAD or a later lookup). The selected box must still meet current defect/owner/membership limits. No scope is widened.'}));
            const queryBox=(args:unknown)=>{try{const a=args as {bounds:number[];coordinate_space?:'source-pixels'|'repair-normalized'};return sourceQueryBounds(a.bounds,a.coordinate_space,queryCrop);}catch(error){throw queryRefusal(error);}};
            const pending_candidates=repair.paths.filter(row=>row.pending_path_revision).map(row=>{
                const target=row.pending_path_revision!,path={points:target.points,closed:target.closed,stroke_width:target.stroke_width??1},state_sha256=curveState(row.item.id),candidate_ref=sourceDigest({id:row.item.id,state_sha256,path});
                curveCandidates.set(candidate_ref,{id:row.item.id,path:structuredClone(path),state_sha256});return {id:row.item.id,candidate_ref,scope:'Existing admitted target; only finish the verified known prefix, no new create or source approval'};
            });
            const prepareCurveCandidates=async(ids:string[],origin:'agent-tool'|'harness-preparation')=>{
                const rows=ids.map(id=>{const row=repair.paths.find(p=>p.item.id===id),state=work.items[id];if(!row||!state||state.pending_path_revision)throw Error('SOURCE_CURVE_SCOPE_INVALID');return {row,state};});
                await c.assertSource();const assertReadOnly=readOnlyGuard(),items=rows.map(({row,state})=>effectiveSourcePath(index,row.item,state));
                const result=await runtime.fitSourcePaths(c.sourcePath,index,items,c.signal);await c.assertSource();assertReadOnly();
                for(const proposal of result.report.proposals){const row=rows.find(r=>r.row.item.id===proposal.id);if(!row)throw Error('SOURCE_CURVE_REPORT_INVALID');sourcePathCandidate(index,row.row.item,proposal.path);}
                const proposals=result.report.proposals.map(proposal=>{const id=proposal.id,state_sha256=curveState(id),candidate_ref=sourceDigest({id,state_sha256,path:proposal.path});curveCandidates.set(candidate_ref,{id,path:structuredClone(proposal.path),state_sha256});return {id,candidate_ref,point_count:proposal.path.points.length,closed:proposal.path.closed,stroke_width:proposal.path.stroke_width,fit_method:proposal.fit_method,source_support:proposal.source_support};});
                c.emit({type:'source.curve_candidate',origin,region:region.id,ids,source_sha256:index.source.sha256,report_path:result.path,report_sha256:sourceDigest(result.report),candidate_refs:proposals.map(p=>p.candidate_ref),candidates:proposals.length,quality_accepted:false});
                return {...result.report,proposals,source_index_sha256:work.index_sha256,report_path:result.path,note:'Select candidate_ref through refine-source-path; host retains exact coordinates. No source-model or CAD acceptance granted.'};
            };
            const fitTool:ToolDefinition|undefined=typeof runtime.fitSourcePaths==='function'&&repair.paths.some(p=>!p.pending_path_revision)?{
                name:'cader_fit_source_path',description:'Read-only local source-pixel path candidate for ONE offered path ID. Fits source curves/connected strokes or a continuous-ink chord. Arc/connected fits retain ordered anchors; a chord may remove only small internal digitization kinks while keeping endpoints/direction. No white gap bridging or semantic reconstruction. If no curve fits, Harness may inspect ONE isolated source-label hypothesis using independent readers. Paths and missing Native TEXT do not establish non-text semantics. A supported source_label_alternative may be selected by Main through refine-source-label. No CAD writes or quality acceptance.',
                parameters:{type:'object',properties:{id:{type:'string',enum:repair.paths.filter(p=>!p.pending_path_revision).map(p=>p.item.id)}},required:['id'],additionalProperties:false},
                output:{schema:{type:'string'},render:(_args,value)=>[{type:'text',text:String(value)}]},
                async execute(args,exec){
                    const id=(args as {id:string}).id;
                    if(!repair.paths.some(row=>row.item.id===id)||!work.items[id]||work.items[id]!.pending_path_revision)throw Error('SOURCE_CURVE_SCOPE_INVALID');
                    try{const result=await prepareCurveCandidates([id],'agent-tool');return JSON.stringify({...result,...!result.proposals.length?{source_label_alternative:await reviewUnclassifiedInk(id,()=>exec.concludeTurn())}:{}});}
                    catch(error){markEvidenceError(error);exec.concludeTurn();throw error;}
                }
            }:undefined;
            const locationCache=new Map<string,Awaited<ReturnType<Runtime['locateSourceLabels']>>>();
            const localizeLabels=async(bounds:number[],onFatal:()=>void=()=>{})=>{
                if(typeof runtime.locateSourceLabels!=='function')return {available:false,reason:'LOCAL_OCR_NOT_CONFIGURED',quality_accepted:false};
                try{
                    const crop=sourceLabelSearchCrop(bounds,index.tiles[tile]!.view),key=sourceDigest(crop);await c.assertSource();
                    if(!locationCache.has(key)){const guard=readOnlyGuard(),report=await runtime.locateSourceLabels(c.sourcePath,index.source.sha256,crop,c.signal);guard();await c.assertSource();locationCache.set(key,report);}
                    return {...locationCache.get(key)!,coordinate_system:'original-pixel-edges-top-left-y-down',meaning:'Local machine hypotheses only. separated_ocr uses a derived line-suppressed image for search only. Recheck every literal and its full membership on the unchanged original. Scores and OCR literals are NOT source approval. Query complete owned group for a selected box and obtain two independent actual-source reads; image rotation is not CAD angle.'};
                }catch(error){
                    const reason=(error as Error).message;
                    if(/IMAGE_CHANGED|REFERENCE_CHANGED|RESOURCE_EXHAUSTED|READONLY_FRONTIER_CHANGED/.test(reason)){markEvidenceError(error);onFatal();throw error;}
                    return {available:false,reason,quality_accepted:false};
                }
            };
            // Native representation is not a semantic role. A failed curve fit
            // may be a damaged traced glyph. Try ONE source-only label hypothesis;
            // neither OCR nor absence of Native TEXT authorizes a replacement.
            const labelFallbacks=new Map<string,unknown>();
            const reviewUnclassifiedInk=async(id:string,onFatal:()=>void,anchors:string[]=[id],searchBounds:number[]=itemMap.get(id)!.bounds)=>{
                const key=sourceDigest({anchors:anchors.map(id=>({id,state:curveState(id)})),searchBounds,crop:repair.crop,revision:'unclassified-source-ink/3'});
                if(labelFallbacks.has(key))return labelFallbacks.get(key);
                const remember=(result:unknown)=>{labelFallbacks.set(key,result);c.emit({type:'source.label_role_fallback',region:region.id,id,source_sha256:index.source.sha256,source_index_sha256:work.index_sha256,result,read_only:true,native_writes_dispatched:0,quality_accepted:false});return result;};
                const unresolved=(reason:string)=>{
                    let next_readonly_action:unknown,query_refusal:unknown;
                    if(['LOCAL_OCR_NOT_AVAILABLE','NO_COMPLETE_ISOLATED_LABEL_HYPOTHESIS'].includes(reason)&&sourceBatch.canRefineLabel&&!work.pending_source_label&&!work.pending_source_geometry){
                        // A machine locator failing to offer a label is not an
                        // independent source rejection. Offer the existing probe
                        // only after validating the COMPLETE current group.
                        try{const paths=sourceLabelGroup(index,work,searchBounds,sourceRepairQueryScope(index,work,tile,repair));next_readonly_action={tool:'cader_review_source_label',arguments:{ids:paths.map(p=>p.id),bounds:[...searchBounds]},agent_must_supply:['text','rotation'],source_sha256:index.source.sha256,index_sha256:work.index_sha256,source_reading:'not_attempted_by_this_locator_fallback',previous_source_rejections_still_apply:true,instruction:'If the actual source is readable, propose ONE complete literal and CAD direction to this independent read-only probe. An empty OCR list is not a prohibition. A cut box must still be corrected and its complete current IDs queried. Do not infer a literal from component shapes.',native_writes_dispatched:0,quality_accepted:false};}
                        catch(error){if(!isSourceLabelHypothesisRefusal(error))throw error;query_refusal={code:(error as Error).message,dispatched:false,bounds:[...searchBounds],next:'Choose one complete smaller observed label within the current defect/owner bounds and query it afresh. This optional hypothesis remains unavailable; no source reading, CAD or task acceptance.'};}
                    }
                    return remember({status:'unresolved',reason,classification:'unclassified-source-ink',...next_readonly_action?{next_readonly_action}:{},...query_refusal?{query_refusal}:{},read_only:true,native_writes_dispatched:0,quality_accepted:false});
                };
                if(!sourceBatch.canRefineLabel||work.pending_source_label)return unresolved('SOURCE_LABEL_REVIEW_NOT_AVAILABLE');
                const locations=await localizeLabels(searchBounds,onFatal);
                if(!('candidates'in locations))return unresolved('LOCAL_OCR_NOT_AVAILABLE');
                let proposal:SourceLabelProposal|undefined;
                for(const h of locations.candidates){
                    if(h.isolation_status!=='clear'||h.touches_crop_edge)continue;
                    let paths:ReturnType<typeof sourceLabelGroup>;
                    try{paths=sourceLabelGroup(index,work,h.bounds,sourceRepairQueryScope(index,work,tile,repair));}
                    catch(error){if(isSourceLabelHypothesisRefusal(error))continue;throw error;}
                    if(!paths.some(p=>anchors.includes(p.id)))continue;
                    const ids=paths.map(p=>p.id),confirmation=matchingSourceLabelConfirmation(work.source_label_confirmations??[],index.source.sha256,h.bounds,{ids,memberships:sourceLabelConfirmationMemberships(index,work.source_label_confirmations??[]),index_sha256:work.index_sha256});
                    // Reading rotation is only a proposal. Independent source
                    // readers must confirm the literal AND actual CAD direction.
                    try{const hypothesis=labelProposal({ids,bounds:h.bounds,text:confirmation?.text??h.text_hypothesis,rotation:confirmation?.rotation??h.input_rotation_clockwise});sourceLabelCandidate(index,work,hypothesis,sourceRepairQueryScope(index,work,tile,repair));proposal=hypothesis;break;}catch(error){if(isSourceLabelHypothesisRefusal(error))continue;throw error;}
                }
                if(!proposal)return unresolved('NO_COMPLETE_ISOLATED_LABEL_HYPOTHESIS');
                const candidate=sourceLabelCandidate(index,work,proposal,sourceRepairQueryScope(index,work,tile,repair));
                try{const evidence=await inspectLabel(proposal,candidate.paths,onFatal);return remember({status:'source_supported',source_approved:true,proposal,evidence_sha256:sourceDigest(evidence),read_only:true,native_writes_dispatched:0,quality_accepted:false,next:'Main may select this exact proposal through refine-source-label. Fresh Native, permissions, serial receipts and local/full visual gates still apply.'});}
                catch(error){if(evidenceFailed)throw error;let code:string;try{code=JSON.parse((error as Error).message).code;}catch{throw error;}if(!['SOURCE_LABEL_SOURCE_PROOF_REQUIRED','SOURCE_LABEL_REGION_NOT_ISOLATED','SOURCE_LABEL_PREVIOUSLY_REJECTED'].includes(code))throw error;return unresolved((error as Error).message);}
            };
            const labelLocationTool:ToolDefinition|undefined=sourceBatch.canRefineLabel&&typeof runtime.locateSourceLabels==='function'?{
                name:'cader_locate_source_labels',description:'Read-only bounded local OCR and raw connected-ink/row-box observations near THIS source repair group. Optional bounds selects a smaller original-source area (or explicit repair-normalized PRIMARY source frame). Numeric components and row hypotheses are NOT text, semantic objects, Native IDs or approval. Use actual source views to choose ONE complete readable string, query its full contained Native path group and request two independent source reads. A multi-row formula/table is not one TEXT label; large/border-touching components are context, not glyph evidence. No global inventory/CAD/new fact. OCR image rotation or row axis is NOT CAD angle.',parameters:{type:'object',properties:{bounds:{type:'array',minItems:4,maxItems:4,items:{type:'number'}},coordinate_space:{type:'string',enum:['source-pixels','repair-normalized']}},additionalProperties:false},output:{schema:{type:'string'},render:(_a,v)=>[{type:'text',text:String(v)}]},execute:async(args,exec)=>{assertToolArguments(labelLocationTool!,args);const a=args as {bounds?:number[];coordinate_space?:string};if(a.coordinate_space&&!a.bounds)throw queryRefusal(Error('SOURCE_LABEL_LOCATION_SCOPE_INVALID'));const bounds=a.bounds?queryBox(args):[repair.crop.left,repair.crop.top,repair.crop.left+repair.crop.width,repair.crop.top+repair.crop.height];if(bounds[0]!>=repair.crop.left+repair.crop.width||bounds[2]!<=repair.crop.left||bounds[1]!>=repair.crop.top+repair.crop.height||bounds[3]!<=repair.crop.top)throw queryRefusal(Error('SOURCE_LABEL_LOCATION_SCOPE_INVALID'));const report=await localizeLabels(bounds,()=>exec.concludeTurn());if('available'in report&&report.available===false){if(report.reason==='SOURCE_LABEL_LOCATION_SCOPE_INVALID')throw queryRefusal(Error(report.reason),{next_readonly_action:{tool:'cader_locate_source_labels',arguments:{},purpose:'Retry the unchanged current defect crop within the supplied owner_view, or query a complete observed label through cader_source_label_group. This was a scope refusal, not an OCR/service failure or source verdict.'}});throw Error(JSON.stringify({code:'SOURCE_LABEL_LOCALIZATION_UNAVAILABLE',...report}));}return JSON.stringify(report);}
            }:undefined;
            const labelGroupTool:ToolDefinition|undefined=sourceBatch.canRefineLabel||sourceBatch.canRefineText?{
                name:'cader_source_label_group',description:'READ ONLY: return complete owned path membership plus separate nearby Native TEXT context. A path is unclassified source ink, not proof of non-text; absent nearby TEXT also does not classify it. For one complete isolated anchored local OCR hypothesis Harness may supply source_label_alternative from the existing independent source readers. Main may choose an exact supported proposal via refine-source-label; no CAD, Native, permission, visual or task approval. Bounds default to ORIGINAL pixels. Explicit repair-normalized uses0..1 in the PRIMARY source image initially attached to this repair (not CAD or a later lookup); Harness maps it first. Final bounds remain at most512px and within the current defect/owner views. The first16 planning paths are hints: Harness recomputes all acknowledged owned membership in the SAME reported defect crop for this query and later dispatch. A smaller complete child need not appear in those hints. All contained fragments and original owners remain mandatory; capacity/scope errors cannot authorize partial migration. Native TEXT-only diagnostics support bounded layout checks, not guessed literal changes.',
                parameters:{type:'object',additionalProperties:false,properties:{bounds:{type:'array',minItems:4,maxItems:4,items:{type:'number'}},coordinate_space:{type:'string',enum:['source-pixels','repair-normalized'],description:'Default source-pixels. repair-normalized is 0..1 in the PRIMARY source image initially attached to this repair, not CAD or a later lookup.'}},required:['bounds']},output:{schema:{type:'string'},render:(_a,v)=>[{type:'text',text:String(v)}]},
                async execute(args,exec){
                    await c.assertSource();if(work.pending_source_label)return JSON.stringify({pending_label_proposal:work.pending_source_label.proposal,created_entity_id:work.pending_source_label.created_entity_id,acknowledged_deleted_ids:work.pending_source_label.deleted_entity_ids,quality_accepted:false});
                    const b=queryBox(args);if(b.length!==4||b.some(n=>!Number.isFinite(n))||b[2]!<=b[0]!||b[3]!<=b[1]!||Math.max(b[2]!-b[0]!,b[3]!-b[1]!)>512)throw queryRefusal(Error('SOURCE_LABEL_OUTSIDE_REPAIR_SCOPE'));
                    let nativeTexts:ReturnType<typeof knownSourceTexts>;try{nativeTexts=knownSourceTexts(index,work,b,{tile,crop:repair.crop});}catch(error){if(/^SOURCE_TEXT_INSPECTION_(SCOPE_INVALID|CAPACITY)$/.test((error as Error).message))throw queryRefusal(error);throw error;}
                    let nativeContext:ReturnType<typeof knownSourceTextObservation>=[];
                    if(nativeTexts.length){
                        try{const guard=readOnlyGuard(),snapshot=c.observeTargets?await c.observeTargets(nativeTexts.flatMap(i=>work.items[i.id]!.entity_ids)):await c.observe();guard();await c.assertSource();nativeContext=knownSourceTextObservation(index,work,nativeTexts,snapshot.entities);}catch(error){markEvidenceError(error);exec.concludeTurn();throw error;}
                    }
                    const context=nativeContext.map(text=>{let eligible=true;try{assertSourceTextRefitScope(index,[text.source_id],localIds,{tile,crop:repair.crop});}catch{eligible=false;}return{...text,refit_eligible_in_current_defect:eligible,meaning:'Native bounding-box intersection is context only. It does not classify, replace or authorize edits to the separate path group.'};});
                    let items:ReturnType<typeof sourceLabelGroup>;
                    try{items=sourceLabelGroup(index,work,b,sourceRepairQueryScope(index,work,tile,repair));}catch(error){
                        if((error as Error).message==='SOURCE_LABEL_GROUP_CAPACITY_OR_INCOMPLETE'&&(error as Error&{cause?:{path_count?:number}}).cause?.path_count===0&&context.length)return JSON.stringify({kind:'known-native-text-without-contained-paths',source_query_frame:queryFrame(),source_crop:{left:b[0],top:b[1],width:b[2]-b[0],height:b[3]-b[1]},texts:context,source_sha256:index.source.sha256,quality_accepted:false,next:'No complete contained path group was found. Native TEXT is independently read context, not proof this query targets that label. Use refine-text-layout only when refit_eligible_in_current_defect and actual evidence identifies that text. Do not relabel nearby glyphs as graphics from a bounding-box overlap.'});
                        if(/^SOURCE_LABEL_(OUTSIDE_REPAIR_SCOPE|GROUP_CAPACITY_OR_INCOMPLETE|CROSS_OWNER_VIEW_REQUIRED|TARGET_OUTSIDE_OWNER_VIEW|GROUP_INCOMPLETE|PATH_OUTSIDE_BOX)$/.test((error as Error).message))throw queryRefusal(error,sourceLabelQueryFeedback(error,Boolean(labelLocationTool)));
                        throw error;
                    }
                    const ids=items.map(i=>i.id),confirmation=matchingSourceLabelConfirmation(work.source_label_confirmations??[],index.source.sha256,b,{ids,memberships:sourceLabelConfirmationMemberships(index,work.source_label_confirmations??[]),index_sha256:work.index_sha256});
                    return JSON.stringify({kind:items[0]?.kind==='text'?'complete-machine-native-text-revision-group':'complete-source-path-group',source_query_frame:queryFrame(),source_crop:{left:b[0],top:b[1],width:b[2]-b[0],height:b[3]-b[1]},semantic_role:'unclassified-source-ink',ids,owners:items.map(i=>({id:i.id,tile:sourceItemOwner(index,i)})),target_owner:tile,bounds:b,source_sha256:index.source.sha256,index_sha256:work.index_sha256,nearby_native_text:context,...confirmation?{explicit_user_source_label:{text:confirmation.text,rotation:confirmation.rotation,confirmation_id:confirmation.receipt_id,not_ocr_success:true}}:{},machine_localization:await localizeLabels(b,()=>exec.concludeTurn()),...items[0]?.kind==='path'&&sourceBatch.canRefineLabel&&typeof runtime.locateSourceLabels==='function'?{source_label_alternative:await reviewUnclassifiedInk(ids[0]!,()=>exec.concludeTurn(),ids,b)}:{},meaning:'A complete machine-native-text-revision-group can correct ONE machine-generated label only after two NEW independent original-source readings plus ink/Native/receipt/visual gates; current Native text is not source truth. User-resolved ancestors are protected. Complete path group retained even if another Native TEXT bounding box slightly intersects. Nearby Native TEXT is a separate object, not a classification of these paths. A confirmed source label uses refine-source-label with these exact IDs/bounds/literal/rotation, still requiring two independent pure-region observations, source isolation, Native and visual gates.',quality_accepted:false});

                }
            }:undefined;
            const geometryMeasurements=new Map<string,unknown>();
            const geometryGroupTool:ToolDefinition|undefined=sourceBatch.canRefineGeometry?{
                name:'cader_source_geometry_group',description:'READ ONLY: query complete known path membership in one actual reported graphic defect ROI. Bounds default to ORIGINAL source pixels; explicit repair-normalized uses0..1 in the PRIMARY supplied source image. Harness maps before the unchanged maximum480px/14px halo/owner gates. Returns exact IDs/group_ref, raw source spans and optional measured_line_hypotheses/measured_circle_hypotheses shapes with exact measured positions/radii/effective widths. Optional structure_regions groups local subquery boxes by identical ink. Requery one box at a time within ownership. Optional structure_hypothesis is a standalone unclassified stroke graph with measured source ports. Reused geometry still requires new group, role and source checks. Optional symbol_hypothesis is a local P2 shape resemblance, never identity or connectivity. Its shapes and disjoint copies use original pixels. lead_shapes are independently measured local wires. Verify each placement and port. Vector-only examples lack registered image evidence. Main may select these unclassified shapes or explicit port variants, not an automatically chosen complete plan or graphic classification. Partial circle extents remain explicit omissions, never clamped. All source/Native gates remain. Wholly interior unchanged known paths may be explicitly selected in geometry.preserve_ids from preservation_options; their Native IDs remain untouched while complete combined source/Native gates still apply. Crossing paths are split and exact exterior segments retained. Rejects source-index TEXT; a mixed query may return program-validated text-free subqueries within that same box, not write approval. Independent source-role readers also reject literal text. Main may propose local line/rectangle/circle/arc/polyline geometry with explicit width in original source pixels through refine-source-geometry. No CAD or completion.',parameters:{type:'object',properties:{bounds:{type:'array',minItems:4,maxItems:4,items:{type:'number'}},coordinate_space:{type:'string',enum:['source-pixels','repair-normalized'],description:'Default source-pixels; repair-normalized selects 0..1 in the PRIMARY supplied source image, not CAD.'}},required:['bounds'],additionalProperties:false},output:{schema:{type:'string'},render:(_a,v)=>[{type:'text',text:String(v)}]},async execute(args,exec){
                    assertToolArguments(geometryGroupTool!,args);await c.assertSource();
                    if(work.pending_source_geometry)return JSON.stringify({pending_geometry_proposal:work.pending_source_geometry.proposal,ids:work.pending_source_geometry.group.prior.map(p=>p.item.id),quality_accepted:false});
                    const scope=sourcePathRepairContext(index,work,tile,region.source_path_pending_review??region.window_review,region.source_path_group_state?.cursor??0,[],region.source_path_group_state?.groups),bounds=queryBox(args),groupScope=sourceRepairQueryScope(index,work,tile,scope);let g:ReturnType<typeof sourceGeometryGroup>;try{g=sourceGeometryGroup(index,work,bounds,groupScope);}catch(error){if((error as Error).message==='SOURCE_GEOMETRY_LITERAL_TEXT_PROTECTED')throw queryRefusal(error,{query_alternatives:sourceGeometryQueryAlternatives(index,work,bounds,groupScope)});if(/^SOURCE_GEOMETRY_(GROUP_SCOPE|OUTSIDE_PERCEPTION|GROUP_CAPACITY_OR_UNRELATED|EXTERIOR_CAPACITY|PORT_CAPACITY)$/.test((error as Error).message))throw queryRefusal(error);throw error;}
                    if(!geometryMeasurements.has(g.group_ref)){try{const guard=readOnlyGuard();const measured=await runtime.checkSourceGeometry(c.sourcePath,{...sourceGeometrySupportInput(index,g,[]),...structures.known(),observations_only:true},c.signal);guard();await c.assertSource();geometryMeasurements.set(g.group_ref,{structure_regions:measured.report.structure_regions,structure_hypothesis:structures.resolve(measured.report),symbol_hypothesis:measured.report.symbol_hypothesis,source_circle_observations:measured.report.source_circle_observations,source_observations:measured.report.source_observations??{available:false,reason:'SOURCE_OBSERVATIONS_NOT_SUPPLIED',quality_accepted:false},source_boundary_context:sourceGeometryBoundaryContext(index,work,g,groupScope,measured.report)});c.emit({type:'source.geometry_observed',region:region.id,group_ref:g.group_ref,bounds:g.bounds,source_sha256:index.source.sha256,report_path:measured.path,report_sha256:sourceDigest(measured.report),read_only:true,native_writes_dispatched:0,quality_accepted:false});}catch(error){markEvidenceError(error);exec.concludeTurn();throw error;}}
                    return JSON.stringify({measured_circle_hypotheses:sourceGeometryCircleHypotheses(g,(geometryMeasurements.get(g.group_ref) as {source_circle_observations?:import('@cader/dsh-adapter').SourceGeometrySupportReport['source_circle_observations']}).source_circle_observations),source_geometry_capabilities:SOURCE_GEOMETRY_WIDTH_CAPABILITY,scoped_source_user_facts:scopedSourceUserFacts(work,index.source.sha256,{left:g.bounds[0],top:g.bounds[1],width:g.bounds[2]-g.bounds[0],height:g.bounds[3]-g.bounds[1]}),...(geometryMeasurements.get(g.group_ref) as Record<string,unknown>),measured_line_hypotheses:sourceGeometryLineHypotheses(g,(geometryMeasurements.get(g.group_ref) as {source_observations?:import('@cader/dsh-adapter').SourceGeometrySupportReport['source_observations']}).source_observations),observation_meaning:'Raw axis spans and optional circular-ink measurements, not semantic lines/symbols, target geometry or approval; glyphs/false detections and omitted curves remain possible. Main chooses a source-supported complete proposal; all independent source-role, coverage, topology, Native and visual gates remain.',bounds:g.bounds,source_query_frame:queryFrame(),source_crop:{left:g.bounds[0],top:g.bounds[1],width:g.bounds[2]-g.bounds[0],height:g.bounds[3]-g.bounds[1]},group_normalized_frame:{axes:'top-left of source_crop, x right/y down, no rotation; each coordinate 0..1',radius_unit:'shorter side of source_crop',width_unit:'original source pixels'},normalized_protected_ports:sourceNormalizedPorts(g.bounds,g.protected_ports),effect_bounds:g.effect_bounds,group_ref:g.group_ref,ids:g.prior.map(p=>p.item.id),exterior_count:g.outside.length,membership_scope:{authority:'complete readonly queried ROI membership, not independent source approval',reported_defect_ids:g.prior.filter(p=>scope.source_ids.includes(p.item.id)).map(p=>p.item.id),additional_crossing_or_local_ids:g.prior.filter(p=>!scope.source_ids.includes(p.item.id)).map(p=>p.item.id),propose_only_within_bounds:true,exterior_segments_preserved_by_program:true,single_path_fitter_not_required:true,effect_bounds_is_readonly_validation_halo:true,geometry_target_scope:'bounds, not effect_bounds'},protected_ports:g.protected_ports,protected_port_references:sourceGeometryPortReferences(g),protected_port_reference_frame:"Endpoint objects bind to THIS group_ref only. source_point is the exact geometric clip edge, not the last raster pixel. References are allowed only for line endpoints/polyline vertices; all source/Native gates remain.",exterior_certificate:g.exterior_certificate,migration_budget:sourceGeometryMigrationBudget(work,g),preservation_options:sourceGeometryPreservationOptions(g),representation_capacity:{max_shapes:MAX_SOURCE_GEOMETRY_SHAPES,prior_path_count:g.prior.length,prior_path_count_is_not_required_new_shape_count:true,unit:'One line/rectangle/circle/arc/nonbacktracking polyline is one new shape, not one per old path or segment. Main must propose complete source-supported geometry; count the actual shapes array. Whole-Patch leaf capacity and every source/Native/visual gate remain separate.'},prior_path_revision_counts:g.prior.map(p=>({id:p.item.id,count:sourcePathRevisionCount(p.state)})),coordinate_system:'ORIGINAL source pixels, top-left origin, y down; degrees clockwise',quality_accepted:false});
                }
            }:undefined;
            const labelReviewTool:ToolDefinition|undefined=sourceBatch.canRefineLabel?{
                name:'cader_review_source_label',description:'READ-ONLY independent source-label preflight. Use when unsure that a complete offered group is text, including when your own image-view allowance is exhausted. Propose exact IDs, original-pixel bounds, literal and rotation; two independent source readers inspect a single complete text-only source region. Damaged old fragments need not already match glyphs; program checks their complete bounded Native ownership. Actual upright source views supply character-order direction, mapped by program to CAD angle. Rotation is CAD WCS:0 right,90 up,180 left,270 down. NO CAD creation or deletion, NO native or task acceptance. A refusal returns source feedback. A supported identical proposal can subsequently be submitted through refine-source-label; its source evidence is reused while all Native and write permissions are checked afresh.',
                parameters:{type:'object',additionalProperties:false,properties:{ids:{type:'array',minItems:1,maxItems:63,items:{type:'string'}},bounds:{type:'array',minItems:4,maxItems:4,items:{type:'number'}},text:{type:'string',minLength:1,maxLength:256},rotation:{type:'integer',enum:[0,90,180,270]}},required:['ids','bounds','text','rotation']},output:{schema:{type:'string'},render:(_a,v)=>[{type:'text',text:String(v)}]},
                async execute(args,exec){
                    await c.assertSource();if(work.pending_source_label)throw Error('SOURCE_LABEL_PENDING_CONTINUATION_REQUIRED');
                    const proposal=labelProposal(args as SourceLabelProposal),scope=sourcePathRepairContext(index,work,tile,region.source_path_pending_review??region.window_review,region.source_path_group_state?.cursor??0,[],region.source_path_group_state?.groups),candidate=sourceLabelCandidate(index,work,proposal,sourceRepairQueryScope(index,work,tile,scope));
                    const evidence=await inspectLabel(proposal,candidate.paths,()=>exec.concludeTurn());
                    return JSON.stringify({source_approved:true,read_only:true,native_writes_dispatched:0,proposal,evidence_sha256:sourceDigest(evidence),source_sha256:index.source.sha256,paths_sha256:sourceDigest(candidate.paths),quality_accepted:false,next:'Main may submit this exact proposal through refine-source-label. Source approval is not Native, permission, visual or task acceptance.'});
                }
            }:undefined;
            let inspectionSnapshot: Snapshot | undefined;
            let currentObservation:Review|undefined;let reassessmentRequested=false,observationRequestedByMain=false;
            const repairBox:[number,number,number,number]=[repair.crop.left,repair.crop.top,repair.crop.left+repair.crop.width,repair.crop.top+repair.crop.height];
            const scopePass=(review:Review|undefined)=>{const visible=(review?.evidence as any)?.review_scope?.view?.sourceView?.crop??repair.crop;return Boolean(review?.review_valid&&review.structured?.verdict==='pass'&&review.structured.checklist?.length&&review.structured.checklist.every(row=>row.status==='pass')&&sourceFrameClearance(index,work,repairBox,[visible.left,visible.top,visible.left+visible.width,visible.top+visible.height],review.structured.checklist)&&sourceFidelityRequirements(scopedSourceUserFacts(work,index.source.sha256,visible)).every(r=>review.structured!.checklist.some(row=>row.requirement_id===r.id&&row.status==='pass')));};
            let initialOpening = repairOpening;
            const inspectRepair=async(question?:string,reviewSignal?:AbortSignal)=>{
                try{
                    const pending=region.source_path_pending_review as SourceWindowPairBundle|undefined;
                    const reports=[...Array.isArray(pending?.parts)?pending.parts.flatMap(part=>[...part.local_reviews?.map(v=>v.review)??[],part.review]):[],...region.batches.slice().reverse().flatMap(b=>[...b.review_history??[],b.review]),...region.window_review?.parts.flatMap(part=>[...part.local_reviews?.map(v=>v.review)??[],part.review])??[]].filter((r):r is Review=>Boolean(r));
                    // Only the automatic first inspection can use the census.
                    // A model question, reassessment and every post-read go live.
                    let start = question === undefined ? initialOpening : undefined;
                    initialOpening = undefined;
                    const shared = Boolean(start);
                    const inspectionOptions={index,work,tile,crop:repair.crop,document:p.document!,sourcePath:c.sourcePath,task:c.task,signal:reviewSignal??c.signal,runtime,reports,history:region.source_path_inspection_history??=[],observe:async()=>{
                        const take = start;
                        start = undefined;
                        inspectionSnapshot = take ? take() : await c.observe();
                        return inspectionSnapshot;
                    },assertSource:c.assertSource,guard:readOnlyGuard,onReview:(review:Review,hash:string)=>c.onVisual(review,hash)};
                    const reconsider=question!==undefined&&Boolean(currentObservation);
                    const result=reconsider?await reassessSourceRepair({...inspectionOptions,question:question!,persist:c.persist}):await inspectSourceRepair(inspectionOptions);
                    // A historical planning report normally returns after a
                    // single read. Close the longer shared bracket explicitly.
                    if (shared && result.reused) {
                        const after = await c.observe();
                        await c.assertSource();
                        opening!.guard();
                        if (sourceDigest(after.entities) !== result.before_sha256 || !verifySourceCheckpoint(index,work,after.entities).ok)
                            throw Error('SOURCE_REPAIR_INSPECTION_NATIVE_CHANGED');
                        inspectionSnapshot = after;
                    }
                    if(question!==undefined){currentObservation=result.review;observationRequestedByMain=true;if(reconsider)reassessmentRequested=true;}
                    c.emit({type:'source.repair_inspection',region:region.id,reused:result.reused,source_sha256:index.source.sha256,snapshot_sha256:result.before_sha256,review_sha256:sourceDigest(result.review),quality_accepted:false});
                    return {...result.review,inspection_only:true,requested_source_crop:repair.crop,quality_accepted:false,reused_for_replanning:result.reused};
                }catch(error){markEvidenceError(error);throw error;}finally{await c.persist();}
            };
            await c.enter('correcting');
            // Reference pixels describe the desired drawing, not the current
            // CAD. Obtain a current, identity-bound pair before planning edits.
            currentObservation=c.requireCurrentRepairObservation&&!continuingPrefix?await inspectRepair():undefined;
            let observedScopePass=scopePass(currentObservation);
            const frameGoals=sourceFrameRepairState(index,work,repairBox);if(frameGoals.some(f=>f.status==='pending'))c.emit({type:'task.source_frame_intent_pending',region:region.id,frame_goals:frameGoals,observed_verdict:currentObservation?.structured?.verdict??null,scope_clearance:false,quality_accepted:false});
            const planningViews=currentObservation&&!observedScopePass?sourceRepairPlanningViews(currentObservation,repair.crop):{imageView:{crop:repair.crop,display_scale:Math.min(8,Math.max(1,Math.ceil(768/Math.max(repair.crop.width,repair.crop.height))))}};
            queryCrop={...planningViews.imageView.crop};
            const preparable=fitTool?repair.paths.filter(p=>!p.pending_path_revision&&p.item.points.length>=8&&Math.min(p.item.bounds[2]-p.item.bounds[0],p.item.bounds[3]-p.item.bounds[1])>=8&&Math.max(p.item.bounds[2]-p.item.bounds[0],p.item.bounds[3]-p.item.bounds[1])<=503).sort((a,b)=>Math.min(b.item.bounds[2]-b.item.bounds[0],b.item.bounds[3]-b.item.bounds[1])-Math.min(a.item.bounds[2]-a.item.bounds[0],a.item.bounds[3]-a.item.bounds[1])).slice(0,8).map(p=>p.item.id):[];
            let prepared_candidates:Awaited<ReturnType<typeof prepareCurveCandidates>>|null=null;
            if(!observedScopePass&&preparable.length){try{prepared_candidates=await prepareCurveCandidates(preparable,'harness-preparation');}catch(error){markEvidenceError(error);throw error;}}
            if(currentObservation&&!await runtime.isCadReviewCurrent(currentObservation))throw Error('SOURCE_REPAIR_INSPECTION_IMAGE_CHANGED');
            const repairResult=observedScopePass?undefined:await c.model((sourceBatch.canRefineText?'Native TEXT布局模式：cader_source_label_group的nearby_native_text仅是独立上下文，不能给其它路径分类。只有目标实际匹配返回的原生source_id且与当前缺陷相交时，才可选择refine-text-layout；程序保持实体ID/字面值并测量源墨迹拟合。此模式不改字、不删除路径，其它纯文字路径或图形组使用各自独立受控入口。布局已对齐不是视觉通过；继续核对实际报告目标，不能重复扰动正确文字。':'')+'当前修正证据中 source/reference 图是目标原图，CAD 图才是当前绘制结果；不得从原图字形完整推断 CAD 正确。以 current_cad_observation 为当前差异依据，历史提示仅供定位。'+JSON.stringify({source_frame_goal_state:sourceFrameRepairState(index,work,repairBox),current_cad_observation:currentObservation??null,source_query_frame:queryFrame(),explicit_source_geometry_classifications:scopedGeometryClassifications(work.source_geometry_confirmations??[],index.source.sha256,[repair.crop.left,repair.crop.top,repair.crop.left+repair.crop.width,repair.crop.top+repair.crop.height]),explicit_source_user_confirmations:(work.source_label_confirmations??[]).filter(f=>f.source_sha256===index.source.sha256&&!(work.source_label_confirmations??[]).some(n=>n.supersedes===f.receipt_id)&&f.bounds[0]<repair.crop.left+repair.crop.width&&f.bounds[2]>repair.crop.left&&f.bounds[1]<repair.crop.top+repair.crop.height&&f.bounds[3]>repair.crop.top).map(f=>({bounds:f.bounds,text:f.text,rotation:f.rotation,confirmation_id:f.receipt_id,authority:"Explicit user source fact, not OCR or Native/visual acceptance; still require two pure-region membership observations"}))})+(geometryGroupTool?'若旧路径表示本身失真（错误分组、漏边、多余连线、圆变多边形），可用cader_source_geometry_group查询一个实际缺陷的局部原图框，取得完整组ids/group_ref，再通过cader_apply_source_batch mode=refine-source-geometry提供geometry={group_ref,bounds,shapes}。shapes最多16个line(start/end)、rectangle(bounds)、circle(center/radius)、arc(center/radius/start_degrees/sweep_degrees)、polyline(points/closed)，可给width，默认原图像素坐标、y向下。可显式设置geometry.coordinate_space=group-normalized，points/center/rectangle bounds用查询返回source_crop内0..1坐标，radius按该框短边归一化，width仍为原图像素；程序转换后仍走全部原门，禁止猜测框架。可复制normalized_protected_ports保留精确边界。编译为可编辑多段线，不承诺原生圆类型；不提供文字、HATCH/SOLID填充或颜色重建；只支持声明的几何轮廓及width线宽，点状墨迹是否可覆盖仍须通过全部源图/拓扑/Native/视觉门。框内全部实际图形必须覆盖，不能只重画其一；两次实际源图读取确认无文字，栅格覆盖/孔洞/连通及边界端口必须一致，再走Native括号/整批容量/授权/串行ACK/局部实际视觉。框外线段精确保留，旧计数和历史不清零，局部迁移最多3次，全部原始窗口/全局/DWG仍待独立验收。几何源门失败先看反馈并修正真实可见假设，不重复原样重试。':'')+(labelLocationTool?'可先调用cader_locate_source_labels取得当前源缺陷附近的局部OCR与原图连通墨迹组件/行框数值线索；可用bounds缩小本缺陷范围。source_ink_regions里的组件和row_hypotheses不是文字或CAD实体，不能据尺寸把表格框线认成字形；必须结合真实原图，选一个完整可读字符串/单行标注，分别处理复合分式的独立文字，不把整表/多行公式当成一个TEXT。机器候选不可用不等同源不可读；truncated只表示本次局部数值列表有限，可先处理一个已观察、可独立验收的小文字块，或缩小bounds，不要求穷尽组件才绘图。未观察内容保持待验，不能按组件框臆测字面值；不要先请求用户选择技术算法。避免手算显示裁片坐标；cader_source_label_group也返回所提框附近的机器定位。它们不是字面值或归属批准，采纳新框必须重新查询完整组并经两次独立实际源图读取。':'')+(labelReviewTool?'不确定路径是否纯文字、或主Agent看图额度用尽时，可先调用只读cader_review_source_label；这只是待核实假设，不会写CAD或删除路径。独立读者有自己的受控源图观察入口。通过后再自主提交完全相同的refine-source-label，复用同份源证据；Native/授权/实际CAD视觉仍独立校验。':'')+(sourceBatch.canRefineLabel?'若实际缺陷是由碎片路径描出的文字，可先用cader_source_label_group指定原图像素文字框，取得完整owned路径组（完整单条字形也可）。文字框可超过缺陷裁片，但须在同一父感知窗口内、最大512像素、与缺陷相交且包含本组报告路径；不得为绕过错误移动真实文字框。再调用cader_apply_source_batch的refine-source-label模式，ids必须用返回完整组，label提供bounds/text/rotation；程序检查完整owned路径组均在受限框内，再由两次独立原图读取确认框内恰为一个完整纯文字标签；旧描边允许破损，不要求它已经像正确字形。文字方向由实际源图视图的字符阅读方向程序换算为CAD角度（0右、90上、180左、270下）。通过后才串行新建原生TEXT再删除旧组。含导线/符号/其它标签或字面值不确定会拒绝；不能靠猜测改字。pending_label_proposal存在时只续同一提案，不能另选组。'+JSON.stringify({pending_label_proposal:work.pending_source_label?.proposal}):'')+(work.source_geometry_confirmations?.some(f=>f.classification==='frame-outline-intent'&&f.bounds[0]<repair.crop.left+repair.crop.width&&f.bounds[2]>repair.crop.left&&f.bounds[1]<repair.crop.top+repair.crop.height&&f.bounds[3]>repair.crop.top)?'当前范围有明确frame-outline-intent：只按用户所指框线补扫描断缝，不改其它导线或框内笔画类别。可查询完整局部几何组，以rectangle图元表达有真实原图角点与至少三条边支持的完整框线；程序验证作用域、线宽、目标数量和原有墨迹，生成绑定确认回执的期望目标，全部Native/串行Patch/独立源角色/视觉门仍必须通过。不得把用户意图当作候选或完成批准；没有该意图的框不受豁免。':'')+'使用中文。完整原图/CAD窗口验证未通过。仅对当前缺陷选择Available实际提供的受控修正模式，不新增全图清点。单路径模式可调用cader_apply_source_batch，mode=refine-source-path，ids只能一个已确认path ID，path提供原图像素坐标（左上原点、y向下）的points、closed、stroke_width。范围只许原目标边界外4像素内。程序独立核对源墨迹和外观后复用整批预算/权限/串行Patch；新建替代路径后才删除本任务旧路径。pending_path_revision存在时必须使用同一target，仅续未完成删除，不能重建。如提供cader_fit_source_path，可先调用它取得源像素支持的数值路径候选（圆弧/连通笔画保留原锚点；连续墨迹直线候选可移除小于等于1.25像素的内部折点，但保留端点及方向，不跨白缝），使用返回的candidate_ref提交refine-source-path，不手抄完整点列；候选不是批准，仍需自主选择并提交现有refine-source-path入口，全部源/Native/视觉检查不变。可以用cader_view_image自主查看原图局部；显示放大只是已有像素复制，不增加源信息。cader_review_cad_view复用绑定当前Native的实际评审作为修正输入，不授予通过。源门拒绝会返回具体source_feedback和source_crop；先读取反馈、局部观察并修正假设，不因一次未派发拒绝就等待用户提供本来可自主查看的裁片。不能把细灰抗锯齿间隙猜成连接，不能用整图重建或文字语义臆测替代观察；无法安全修复就保留失败。工具自动读回和视觉检查；prepared_candidates是本组源像素的只读数值候选，可自主选择其candidate_ref提交，仍须独立源复核；本组方法不可用不代表整图不可辨，Scheduler可继续其它实际缺陷组。本轮可继续选择其它有证据路径，每批仍独立检查；预算交接交由Scheduler。全部源窗口/全局/DWG验收仍必须重做。'+JSON.stringify({region:region.id,...repair,pending_candidates,prepared_candidates}),{cadAction:true,image:c.sourcePath,...planningViews,maxImageViews:3,onlyTools:[...names.filter(n=>/__(?:draw_polyline|draw_text|delete_entity|refit_text)$/.test(n)),'cader_apply_source_batch','cader_apply_cad_patch','cader_view_image','cader_review_cad_view',...fitTool?[fitTool.name]:[],...labelGroupTool?[labelGroupTool.name]:[],...labelReviewTool?[labelReviewTool.name]:[],...labelLocationTool?[labelLocationTool.name]:[],...geometryGroupTool?[geometryGroupTool.name]:[]],extraTools:[...fitTool?[fitTool]:[],...labelGroupTool?[labelGroupTool]:[],...labelReviewTool?[labelReviewTool]:[],...labelLocationTool?[labelLocationTool]:[],...geometryGroupTool?[geometryGroupTool]:[]],sourceBatch,beforeCadOperation:beforeCad,afterCadBatch:afterBatch,controlledReview:inspectRepair,reviewPurpose:'repair-observation',schedulerStepSlice:8,schedulerPlanningContinuation:{maxRenewals:1,review:async()=>{
                await c.assertSource();const facts=owner.facts();
                const allowed=!evidenceFailed&&!facts.frozen&&p.active_region===region.id&&facts.local_connection_id===p.connection&&facts.scratch===p.document&&work.source_sha256===index.source.sha256&&!work.active_batch&&!work.pending_source_label&&!work.pending_source_geometry&&!Object.values(work.items).some(s=>s.pending_path_revision);
                if(allowed){c.emit({type:'task.source_planning_continuation_reviewed',region:region.id,reason:'Recoverable preflight and no pending CAD transaction; fresh write/evidence gates remain',source_sha256:index.source.sha256,quality_accepted:false});await c.persist();}
                return{allowed,reason:allowed?'SOURCE_PREFLIGHT_REPLAN_SAME_OWNER':'SOURCE_PLANNING_HANDOFF_REQUIRED'};
            }}});
            await sync();if(owner.facts().frozen)throw Error('CAD_WRITE_FROZEN');
            const sourceProposalsRejected=repairResult?.handoff?.code==='SOURCE_GEOMETRY_GROUP_SOURCE_REJECTIONS';
            const noRepairWrites=()=>!owner.facts().operations.slice(mark).some(op=>op.outcome==='committed')&&!work.active_batch&&!work.pending_source_label&&!work.pending_source_geometry&&!Object.values(work.items).some(s=>s.pending_path_revision);
            // Main's readonly explanation is NOT acceptance. If it omitted the
            // offered controlled entry, return its bounded hypothesis to the
            // SAME independent entry once, retaining all earlier reports.
            if(!sourceProposalsRejected&&!sourceFrameRepairState(index,work,repairBox).some(f=>f.status==='pending')&&!scopePass(currentObservation)&&!reassessmentRequested&&currentObservation&&repairResult?.status==='succeeded'&&repairResult.text?.trim()&&!evidenceFailed&&noRepairWrites()&&typeof runtime.reassessCadView==='function'){
                const stopBeforeReview=runtime.executionStop();if(stopBeforeReview)throw Error(stopBeforeReview);
                await inspectRepair('Main只读复核假设（未验证，不授予通过）：'+repairResult.text.slice(0,1500));
                c.emit({type:'task.source_readonly_reassessment',region:region.id,automatic:true,quality_accepted:false});
            }
            if(observationRequestedByMain&&scopePass(currentObservation)&&noRepairWrites()){
                const afterMain=await c.observe();await c.assertSource();
                if(!verifySourceCheckpoint(index,work,afterMain.entities).ok||sourceDigest(afterMain.entities)!==(currentObservation?.evidence as any)?.review_scope?.snapshot_hash||!await runtime.isCadReviewCurrent(currentObservation!))throw Error('SOURCE_REPAIR_INSPECTION_NATIVE_CHANGED');
                inspectionSnapshot=afterMain;observedScopePass=true;
            }else if(observationRequestedByMain){observedScopePass=false;}
            const geometryMigrated=Boolean(region.source_geometry_migrated);delete region.source_geometry_migrated;
            if(work.pending_source_geometry){region.source_path_repair_requested=true;region.status='blocked';region.failure='SOURCE_GEOMETRY_PREFIX_PENDING';await c.persist();return;}
            if(geometryMigrated){await c.persist();return runIndexedRegions(c);}
            const labelMigrated=Boolean(region.source_label_migrated);delete region.source_label_migrated;
            if(work.pending_source_label){region.source_path_repair_requested=true;region.status='blocked';region.failure='SOURCE_LABEL_PREFIX_PENDING';await c.persist();return;}
            if(!labelMigrated&&local.some(i=>work.items[i.id]!.pending_path_revision)){region.source_path_repair_requested=true;region.status='blocked';region.failure='SOURCE_PATH_REFINEMENT_PREFIX_PENDING';await c.persist();return;}
            if(evidenceFailed||repairResult?.status==='cancelled'||repairResult?.status==='failed'&&repairResult.errorCode!==undefined&&repairResult.errorCode!=='AGENT_FAILED'){region.status='blocked';region.failure='SOURCE_PATH_REFINEMENT_NO_PROGRESS';c.emit({type:'task.source_review_handoff',reason:'SOURCE_REPAIR_EVIDENCE_OR_MODEL_FAILED',region:region.id,code:repairResult?.errorCode??null,quality_accepted:false});await c.persist();return;}
            if(labelMigrated){
                await runIndexedRegions({...c,verifyPendingOnly:true});
                if(work.pending_review_ids?.some(id=>work.items[id]?.status==='committed')){if(pendingNativeLabelRepair())return runIndexedRegions(c);region.status='blocked';region.failure='SOURCE_LABEL_BATCH_VISUAL_PENDING';await c.persist();return;}
            }
            region.source_path_repair_requested=false;
            const changed=owner.facts().operations.slice(mark).some(op=>op.outcome==='committed');
            (region.source_path_group_history??=[]).push({evidence_sha256:repairEvidence,round:group.round,cursor:group.cursor,outcome:changed?'native_prefix_changed':sourceProposalsRejected?'source_proposals_rejected':'no_native_progress'});
            if(!group.attempted.includes(group.cursor))group.attempted.push(group.cursor);
            group.pass_attempts=(group.pass_attempts??0)+1;if(changed)group.native_progress=(group.native_progress??0)+1;
            work.repair_owner_cursor=region.id;
            await c.assertSource();const stopped=runtime.executionStop();if(stopped)throw Error(stopped);
            const remaining=sourcePathRepairContext(index,work,tile,repairReport,group.cursor,region.source_path_repair_item_ids,group.groups);
            const next=remaining.alternatives.find(option=>option.path_count>0&&!group.attempted.includes(option.cursor));
            if(next){
                group.cursor=next.cursor;region.source_path_group_state=group;region.source_path_pending_review=repairReport;region.source_path_repair_requested=true;region.status='blocked';region.failure='SOURCE_REPAIR_GROUP_PENDING';
                await c.persist();c.emit({type:'task.source_review_handoff',reason:observedScopePass?'SOURCE_REPAIR_SCOPE_CURRENTLY_CLEAR_NEXT':changed?'SOURCE_REPAIRED_GROUP_NEXT':'SOURCE_REPAIR_GROUP_UNAVAILABLE_NEXT',region:region.id,next_cursor:next.cursor,used_groups:group.attempted.length,round:group.round,quality_accepted:false});
                // A complete recovered drawing gets a current readonly window
                // before another historical group. The fresh Native bracket
                // below still decides eligibility and never trusts this hint.
                if(recovered&&!labelMigrated&&!work.active_batch&&!work.pending_source_label&&index.items.every(item=>work.items[item.id]!.status==='verified'||canAwaitWindow(item))){
                    c.emit({type:'task.source_review_handoff',reason:'SOURCE_REPAIR_SLICE_COMPLETE_WINDOW_NEXT',region:region.id,remaining_groups:remaining.alternatives.filter(option=>option.path_count>0&&!group.attempted.includes(option.cursor)).length,quality_accepted:false});
                    continue;
                }
                return runIndexedRegions(c);
            }
            if(labelMigrated){delete region.source_path_pending_review;delete region.source_path_repair_item_ids;await c.persist();return runIndexedRegions(c);}
            if(!changed&&!(group.native_progress??0)&&!observedScopePass){region.status='blocked';region.failure=sourceFrameRepairState(index,work,repairBox).some(f=>f.status==='pending')?'SOURCE_FRAME_INTENT_PENDING':'SOURCE_PATH_REFINEMENT_NO_PROGRESS';await c.persist();continue;}
            if(observedScopePass){region.status='awaiting_region_review';region.failure=null;c.emit({type:'task.source_review_handoff',reason:'SOURCE_REPAIR_SCOPE_CURRENTLY_CLEAR',region:region.id,quality_accepted:false});}
            const retiredIds=new Set(Object.values(work.items).flatMap(s=>s.path_revision?[s.path_revision.prior.entity_id]:[]));
            // A readonly local pass grants no complete-window acceptance. It
            // also does not retire another window that STILL passes the exact
            // existing full-window validator against this fresh Native bracket.
            const inspectionHash = inspectionSnapshot && sourceDigest(inspectionSnapshot.entities);
            let readonlySnapshot = !changed && observedScopePass && inspectionSnapshot && inspectionHash === (currentObservation?.evidence as any)?.review_scope?.snapshot_hash ? inspectionSnapshot : undefined;
            // A prior slice may have changed Native before another window was
            // verified. Historical group progress is not a write in this slice.
            // Bring the mandatory checkpoint read forward; never promote the
            // failing region or grant a local pass from historical progress.
            if (!observedScopePass && !labelMigrated && group.native_progress && noRepairWrites() &&
                owner.facts().operations.length === mark && p.regions.some(r=>r!==region && r.status==='verified')) {
                const guard = readOnlyGuard();
                const current = await c.observe();
                await c.assertSource();
                guard();
                if (!verifySourceCheckpoint(index,work,current.entities).ok) throw Error('SOURCE_RESTORED_NATIVE_MISMATCH');
                readonlySnapshot = current;
            }
            const retentionHash = readonlySnapshot && sourceDigest(readonlySnapshot.entities);
            let retained = 0;
            for(const other of p.regions){
                const otherTile=Number(other.id.replace('source_tile_',''));
                const otherDetails=readonlySnapshot&&other.status==='verified'?retainedSourceDetails(index,otherTile,sourceDetailHistory(other),other.source_detail_resolutions??[],readonlySnapshot.entities,p.document!,other.source_detail_targets??[],work):[];
                const windowValid=readonlySnapshot&&other.window_review&&sourceWindowPairsAccepted(other.window_review,index,otherTile,readonlySnapshot.entities,p.document!,retentionHash!,retentionHash!,otherDetails,work);
                if(readonlySnapshot&&(other.status==='verified' ? other!==region && windowValid : observedScopePass)){if(other.status==='verified')retained++;continue;}
                (other.source_path_review_history??=[]).push({window:other.window_review,last_review:other.last_review,final_sha256:other.final_sha256,retired_batches:other.batches.filter(b=>b.entity_ids.some(id=>retiredIds.has(id))),reason:'native_path_revision_invalidates_whole_snapshot',quality_accepted:false});other.batches=other.batches.filter(b=>!b.entity_ids.some(id=>retiredIds.has(id)));other.status='awaiting_region_review';delete other.final_sha256;delete other.window_review;
            }
            if(readonlySnapshot)c.emit({type:'task.source_readonly_evidence_retained',region:region.id,verified_windows:retained,native_writes:0,quality_accepted:false});
            await c.checkpoint('source_path_refinement_observed', readonlySnapshot);
            // A partial known prefix cannot be admitted as complete geometry.
            if(local.some(i=>work.items[i.id]!.pending_path_revision)){region.source_path_repair_requested=true;region.status='blocked';region.failure='SOURCE_PATH_REFINEMENT_PREFIX_PENDING';await c.persist();return;}
            delete region.source_path_pending_review;delete region.source_path_repair_item_ids;
        }
        if(region.text_layout_repair_requested&&!c.verifyPendingOnly){
            if(!refitTool||repairCycle>=maxRounds){region.status='blocked';region.failure='SOURCE_TEXT_LAYOUT_REPAIR_UNAVAILABLE';continue;}
            await c.enter('correcting');
            const report=await runtime.inspectSourceTypography(c.sourcePath,index.source.sha256,sourceTypographyInputs(local,work),c.signal),candidates=typographyCandidates(index,work,report);
            if(candidates.length){
                const mark=owner.facts().operations.length;
                await c.model('使用中文。独立原图墨迹检查发现本区文字被拟合到含留白的OCR检测框，可能拉高/挤压行距。候选来自实际原图像素，不是新文字或新几何猜测。自主选择需要修正的source IDs，调用cader_apply_source_batch，mode必须refine-text-layout；程序计算墨迹框，保留原文与实体ID，通过同一Patch预算、权限、串行MCP和自动原生/视觉检查。不要重建、改字、移动正确路径或清点其他区域。该修正批次后由Scheduler继续完整源图验收，不调用finish绘图单元。'+JSON.stringify({region:region.id,candidates,last_window_review:region.last_review?.structured??null}),{cadAction:true,image:c.sourcePath,imageView:{crop:{left:index.tiles[tile]!.view[0],top:index.tiles[tile]!.view[1],width:index.tiles[tile]!.view[2]-index.tiles[tile]!.view[0],height:index.tiles[tile]!.view[3]-index.tiles[tile]!.view[1]}},onlyTools:[refitTool,'cader_apply_cad_patch','cader_apply_source_batch','cader_review_cad_view'],sourceBatch,beforeCadOperation:beforeCad,afterCadBatch:afterBatch,controlledReview:async()=>{await afterBatch();const latest=region.batches.at(-1);if(!latest?.review)throw Error('SOURCE_BATCH_VISUAL_EVIDENCE_MISSING');return latest.review;},reviewEndsTurn:true,schedulerStepSlice:8});
                if(owner.facts().frozen)throw Error('CAD_WRITE_FROZEN');
                if(owner.facts().operations.length===mark){region.status='blocked';region.failure='SOURCE_TEXT_LAYOUT_NO_PROGRESS';region.text_layout_repair_requested=false;await c.persist();continue;}
                region.repairs++;c.onRepairRound?.(Math.max(repairCycle+1,1));
                for(const other of p.regions)if(candidates.some(candidate=>{const b=itemMap.get(candidate.id)!.bounds,v=index.tiles[Number(other.id.replace('source_tile_',''))]!.view;return b[0]<=v[2]&&b[2]>=v[0]&&b[1]<=v[3]&&b[3]>=v[1];})){if(other.status==='verified')other.status='awaiting_region_review';delete other.final_sha256;}
            }
            region.text_layout_repair_requested=false;await c.persist();
        }
        for (;;) {
            const stopped = runtime.executionStop();
            if (stopped)
                throw new Error(stopped);
            if(local.every(canAwaitWindow)&&!local.every(i=>work.items[i.id]!.status==='verified')){region.entity_ids=local.flatMap(i=>work.items[i.id]!.entity_ids);region.status='awaiting_region_review';await c.persist();break;}
            if (local.every(i => work.items[i.id]!.status === 'verified'||canAwaitWindow(i))) {
                await finishRegion();
                break;
            }
            if (local.every(i => ['verified', 'uncertain', 'unknown'].includes(work.items[i.id]!.status)||canAwaitWindow(i))) {
                region.status = 'blocked';
                region.failure = 'SOURCE_ITEMS_REQUIRE_CLARIFICATION';
                await c.persist();
                break;
            }
            const waiting = local.filter(i => work.items[i.id]!.status === 'committed'&&!(canAwaitWindow(i)));
            if(c.verifyPendingOnly&&work.pending_review_ids?.some(id=>waiting.some(i=>i.id===id))&&
                waiting.some(i=>!work.items[i.id]!.native_checks?.length||work.items[i.id]!.native_checks!.some(check=>check.status!=='pass'))&&
                !work.active_batch&&!work.pending_source_label&&!work.pending_source_geometry&&!Object.values(work.items).some(s=>s.pending_path_revision||s.status==='unknown')){
                // Older/interrupted observations can lack the admission cache.
                // Obtain real current Native evidence instead of requiring the
                // missing cache before the readonly verifier can run. No Agent
                // turn, CAD replay, status promotion or visual pass occurs here.
                await c.assertSource();const guard=readOnlyGuard();guard();
                const ids=[...new Set(waiting.flatMap(i=>work.items[i.id]!.entity_ids))];
                const targeted=Boolean(c.observeTargets&&ids.length&&ids.length<=64);
                const snapshot=targeted?await c.observeTargets!(ids):await c.observe();
                guard();await c.assertSource();guard();
                if(!targeted&&!verifySourceCheckpoint(index,work,snapshot.entities).ok)throw Error('SOURCE_RESTORED_NATIVE_MISMATCH');
                const checks=rememberNativeChecks(waiting,snapshot,'pending_batch_native_observation_refreshed');
                if(checks.some(check=>check.status!=='pass')){region.status='repairing';await c.persist();throw Error('SOURCE_BATCH_NATIVE_CHECK_FAILED');}
                await c.persist();c.emit({type:'task.source_pending_native_refreshed',region:region.id,source_ids:waiting.map(i=>i.id),entity_count:ids.length,snapshot_sha256:sourceDigest(snapshot.entities),cad_replayed:false,quality_accepted:false});
            }
            // Finish a bounded read-only observation before giving the Agent
            // another drawing turn. A missing closeup is not a CAD defect.
            if (waiting.length && (region.checks?.length ? region.checks.every(c => c.status === 'pass') : Boolean(p.recovered_checkpoint)) && waiting.every(i => work.items[i.id]!.native_checks?.length && work.items[i.id]!.native_checks!.every(c => c.status === 'pass'))) {
                const queued=work.pending_review_ids?.filter(id=>waiting.some(i=>i.id===id));
                const key = region.id + ':' + owner.facts().operations.length+(p.recovered_checkpoint?':'+sourceDigest(queued?.length?queued:waiting.slice(0,64).map(i=>i.id)):'');
                const rounds = work.observation_rounds ??= {}, used = rounds[key] ?? 0;
                if (!Number.isSafeInteger(used) || used < 0) throw new Error('SOURCE_OBSERVATION_CHECKPOINT_INVALID');
                if (used >= 2) {
                    region.status = 'blocked'; region.failure = 'SOURCE_VISUAL_REOBSERVATION_LIMIT';
                    await c.persist(); break;
                }
                rounds[key] = used + 1;
                c.emit({type:'task.source_observation_resume',region:region.id,round:used+1,pending_entities:waiting.flatMap(i=>work.items[i.id]!.entity_ids),cad_replayed:false});
                await c.persist();
                try { await afterBatch();if(region.source_path_repair_requested)return runIndexedRegions(c); }
                catch (error) { if (!(error instanceof Error) || error.message !== 'SOURCE_BATCH_VISUAL_PENDING') throw error; region.status = 'repairing'; await c.persist();if(region.source_path_repair_requested){if(c.verifyPendingOnly)return;return runIndexedRegions(c);} }
                continue;
            }
            if(c.verifyPendingOnly){region.status='blocked';region.failure='SOURCE_PENDING_BATCH_VERIFICATION_REQUIRED';await c.persist();break;}
            const mark = owner.facts().operations.length, progress = sourceDigest(Object.entries(work.items).map(([id, s]) => [id, s.status, s.entity_ids, s.text ?? null, s.rotation ?? null]));
            await c.enter(region.status === 'repairing' ? 'correcting' : 'drawing');
            const schedulerState = { pending_creation: local.filter(i => ['accepted', 'pending'].includes(work.items[i.id]!.status)).length, awaiting_complete_window: local.filter(i => sourceGapMayAwaitWindow(index, work, i, p.document!)).length, committed_needing_batch_review: local.filter(i => work.items[i.id]!.status === 'committed' && !canAwaitWindow(i)).length, full_region_accepted: false, next: 'Choose a remaining source group when available. Deferred complete-window evidence is NOT a missing batch review; Scheduler owns its later full-window release.' };
            const layerInstruction=['CADER_SOURCE_GEOMETRY','CADER_SOURCE_TEXT'].every(name=>knownLayers.has(name))?'程序的新鲜Native读回已确认两个CADER_SOURCE图层存在，请直接复用，不必重复list_layers；当前worklist已附推荐ID，信息足够时直接选择一组调用source batch。':'需要图层事实时先用list_layers核对CADER_SOURCE_GEOMETRY、CADER_SOURCE_TEXT，已有则复用，缺少时才create_layer。';
            const result = await c.model(layerInstruction+'使用中文。根据当前工作清单自主选择源图ID并实际绘制，不重新清点全图、不手抄坐标、不重放已确认项。cader_apply_source_batch接受本区最多64个ID（仍受当前工具schema及单轮容量约束），程序复用原Patch预检/权限/预算和串行MCP，自动源复核、原生读回及视觉检查。若文字与路径跨度过大可拆批。源图不可辨项保持待确认，可继续其他accepted/pending项；不要重复提交同一uncertain集合。已提交且尚未完成本批检查的项才用cader_review_cad_view交回受控检查；pending_complete_window已完成本批自动检查但仍未验收，由Scheduler在全部图元完成后做NEW完整窗口复核，不为清除该状态反复请求相同局部视图；具体几何失败用本区局部移动/旋转/缩放patch，不删除重建全图。所有ID通过后调用cader_finish_drawing_unit；任务完整性由全图独立验收决定。' + JSON.stringify({ task: c.task, scheduler: schedulerState, region: p.plan!.regions.find(r => r.id === region.id), worklist: sourceWorklistPage(index, work, tile), native_checks: { passed: region.checks?.filter(c => c.status === 'pass').length ?? 0, failures: region.checks?.filter(c => c.status !== 'pass').slice(0, 8) }, last_visual: { status: region.batches.at(-1)?.status, closeup_reports: region.batches.at(-1)?.review_history?.length ?? 0, scope: 'Primitive evidence only; full-region/global still pending' } }), { cadAction: true, image: c.sourcePath, imageView: { crop: { left: index.tiles[tile]!.view[0], top: index.tiles[tile]!.view[1], width: index.tiles[tile]!.view[2] - index.tiles[tile]!.view[0], height: index.tiles[tile]!.view[3] - index.tiles[tile]!.view[1] } }, maxImageViews: 2, onlyTools: [...names.filter(n => /__(?:refit_text|draw_polyline|draw_text|create_layer|move_entity|rotate_entity|scale_entity|get_entity|list_layers)$/.test(n)), 'cader_apply_cad_patch', 'cader_review_cad_view', 'cader_view_image', pageTool.name, finish.name], extraTools: [pageTool, finish], sourceBatch, beforeCadOperation: beforeCad, afterCadBatch: afterBatch, controlledReview: async () => {
                    await afterBatch();
                    const latest = region.batches.at(-1);
                    const review = latest?.review_history?.at(-1) ?? latest?.review;
                    if (!review)
                        throw new Error('SOURCE_BATCH_VISUAL_EVIDENCE_MISSING');
                    return review;
                }, reviewEndsTurn: true, schedulerStepSlice: 12, completeDrawingUnit: finishRegion });
            if (owner.facts().frozen)
                throw new Error('CAD_WRITE_FROZEN');
            if(result.handoff?.code==='SOURCE_GAP_GROUP_METADATA_REPAIR_REQUIRED')throw Error(result.handoff.code);
            if(region.source_path_repair_requested)return runIndexedRegions(c);
            if (['verified', 'partial_verified'].includes((region as ProgressiveRegion).status))
                break;
            const now = sourceDigest(Object.entries(work.items).map(([id, s]) => [id, s.status, s.entity_ids, s.text ?? null, s.rotation ?? null]));
            if (mark === owner.facts().operations.length && now === progress) {
                if (++idle >= 3) {
                    region.status = 'blocked';
                    region.failure = 'SOURCE_REGION_NO_PROGRESS';
                    await c.persist();
                    break;
                }
            }
            else
                idle = 0;
            if (result.handoff?.kind === 'verification' && region.batches.at(-1)?.status === 'fail') {
                if (region.checks?.some(c => c.status !== 'pass') && ++region.repairs >= maxRounds) {
                    region.status = 'blocked';
                    region.failure = 'REGION_REPAIR_LIMIT';
                    await c.persist();
                    break;
                }
                region.status = 'repairing';
            }
        }
        c.emit({ type: 'task.region', region: region.id, status: region.status, failure: region.failure, entities: region.entity_ids.length, batches: region.batches.length });
    }
    p.active_region = null;
    if(c.verifyPendingOnly)return;
    c.pathRepairPassActive=false;
    const terminalFacts=owner.facts(),nativeOperations=new Map((terminalFacts.operations??[]).map(op=>[op.operation_id,op]));
    const allItemsAcknowledged=Boolean(terminalFacts.native_target?.document_id)&&index.items.length>0&&index.items.every(item=>{const state=work.items[item.id]!;return state.operation_ids.length>0&&state.operation_ids.every(id=>{const op=nativeOperations.get(id),receipt=op?.execution_receipt;return op?.outcome==='committed'&&receipt?.native_acknowledged===true&&receipt.status==='succeeded'&&receipt.result_document_id===terminalFacts.native_target?.document_id;});});
    const completeNativeRequired=recovered||allItemsAcknowledged||index.items.some(i=>sourceGapMayAwaitWindow(index,work,i,p.document!));
    if(p.regions.some(r=>['SOURCE_TEXT_LAYOUT_NO_PROGRESS','SOURCE_TEXT_LAYOUT_REPAIR_UNAVAILABLE'].includes(r.failure??'')))return;
    if(!completeNativeRequired&&p.regions.some(r=>['SOURCE_PATH_REFINEMENT_NO_PROGRESS','SOURCE_PATH_REFINEMENT_LIMIT_OR_UNAVAILABLE'].includes(r.failure??'')))return;
    // A failed repair attempt is not a current visual verdict. Proven complete
    // Native content may still undergo the mandatory read-only window sweep.
    // Partial/unknown transactions remain hard barriers, never acceptance.
    if(terminalFacts.frozen||work.active_batch||work.pending_source_label||work.pending_source_geometry||
        Object.values(work.items).some(s=>s.pending_path_revision||s.status==='unknown')||
        p.regions.some(r=>r.failure==='SOURCE_PATH_REFINEMENT_PREFIX_PENDING'))return;
    // No primitive-only checkpoint can release complete coverage. Every source
    // window is independently compared AFTER all source IDs have native proof.
    if (!index.items.every(item => work.items[item.id]!.status === 'verified' || canAwaitWindow(item)))
        return;
    // Inspect unseen windows before revisiting a retained failure. A known bad
    // first window must not permanently starve the rest of the drawing.
    // Representation revisions must retire acceptance, but must not erase
    // which original windows THIS owner has actually inspected. Otherwise a
    // repair of the first failed window resets every window to "unseen" and
    // permanently starves the rest. This marker affects ordering ONLY.
    const windowVisitKey=(r:ProgressiveRegion)=>sourceWindowVisitKey({region:r.id,view:index.tiles[Number(r.id.replace('source_tile_',''))]?.view,source:index.source.sha256,request:c.task,connection:terminalFacts.local_connection_id,native_target:terminalFacts.native_target,document:p.document});
    const pendingRegions = p.regions.filter(r => r.status !== 'verified').sort((a,b)=>sourceWindowReviewPriority(a,windowVisitKey(a))-sourceWindowReviewPriority(b,windowVisitKey(b)));
    // At most eight read-only full-window reviews share a real native bracket.
    // No region is accepted until a fresh full post-query confirms the bracket.
    for (let offset = 0; offset < pendingRegions.length; offset += 8) {
        await c.assertSource();
        const windowOpening = reserveOpening();
        const before = windowOpening ? windowOpening() : await readFull(), hash = sourceDigest(before.entities), assertReadOnly = readOnlyGuard();
        if (completeNativeRequired && !verifySourceCheckpoint(index, work, before.entities).ok) throw Error('SOURCE_RESTORED_NATIVE_MISMATCH');
        const observed: {region: ProgressiveRegion; bundle: SourceWindowPairBundle}[] = [];
        for (const region of pendingRegions.slice(offset, offset + 8)) {
            await c.assertSource(); assertReadOnly(); p.active_region = region.id;
            const tile = Number(region.id.replace('source_tile_', ''));
            const epoch=sourceDigest({region:region.id,document:p.document,connection:owner.facts().local_connection_id,native_target:owner.facts().native_target,snapshot:hash,source:index.source.sha256,request:c.task});
            if (unresolvedWindowEpochs.get(runtime)?.has(epoch)) {
                region.status='blocked';region.failure='SOURCE_FULL_REGION_VISUAL_PENDING';
                p.active_region=null;
                c.emit({type:'task.source_review_handoff',reason:'SOURCE_WINDOW_UNCHANGED_REFINEMENT_REQUIRED',region:region.id,quality_accepted:false,reused_unaccepted_evidence:true});
                await c.checkpoint('indexed_failed_window_unchanged',before);
                continue;
            }
            const detailState=sourceDetailState(index,tile,sourceDetailHistory(region),region.source_detail_resolutions??[],before.entities,p.document!,region.source_detail_targets??[],work);
            region.source_detail_targets=detailState.targets;const requiredDetails=detailState.pending;
            await c.enter('vision');
            const bundle=await reviewSourceWindowPairs({runtime,index,tile,entities:before.entities,document:p.document!,snapshot:hash,sourcePath:c.sourcePath,task:c.task,signal:c.signal,yieldOnGroundedFailure:true,requiredDetails,sourceUserFacts:work,onReview:async(review,part,pending,retainedKey)=>{c.onVisual(review,hash);assertReadOnly();region.last_review=review;region.window_review=structuredClone(pending);c.emit({type:retainedKey?'task.source_required_detail_reviewed':'task.window_pair_reviewed',region:region.id,part,retained_detail_key:retainedKey,verdict:review.structured?.verdict,task_complete:false});await c.persist();}});
            assertReadOnly(); observed.push({region, bundle});
            region.window_review=bundle;region.status = 'partial_verified';
            await c.persist();
            // Stop the paid sweep at the first failed/invalid complete pair.
            // This is NOT acceptance: the fresh post-query below still binds
            // every collected report before returning actionable evidence.
            if (bundle.parts.some(part=>!part.review.review_valid||part.review.structured?.verdict==='fail'||part.local_reviews?.some(local=>!local.review.review_valid||local.review.structured?.verdict==='fail'))||bundle.required_details?.some(detail=>!sourceRetainedDetailAccepted(detail,index,tile,before.entities,p.document!,hash,hash,bundle,work))) break;
        }
        if(!observed.length)continue; // All were unchanged refusals, no new report to bracket.
        const after = await readFull(); assertReadOnly();
        if (windowOpening && sourceDigest(after.entities) !== hash) throw Error('SOURCE_RESTORED_NATIVE_MISMATCH');
        for (const {region, bundle} of observed) {
            const tile=Number(region.id.replace('source_tile_',''));
            const detailState=sourceDetailState(index,tile,sourceDetailHistory(region),region.source_detail_resolutions??[],before.entities,p.document!,region.source_detail_targets??[],work);
            region.source_detail_targets=detailState.targets;const requiredDetails=detailState.pending;
            const valid=sourceWindowPairsAccepted(bundle,index,tile,before.entities,p.document!,hash,sourceDigest(after.entities),requiredDetails,work);
            for(const detail of bundle.required_details??[]){
                if(!sourceRetainedDetailAccepted(detail,index,tile,before.entities,p.document!,hash,sourceDigest(after.entities),bundle,work))continue;
                const observed=detail.bundle??bundle.detail_groups?.find(g=>g.group.key===detail.group_key)?.bundle,observation_crop=observed!.parent_scope.view.sourceView.crop;
                const native=sourceDetailNativeHash(index,tile,observation_crop,after.entities,p.document!);
                const resolution={key:detail.target.key,claims_sha256:sourceDigest(detail.target.claims),document:p.document!,native_detail_sha256:native,review_bundle_sha256:sourceDigest(observed),observation_crop:structuredClone(observation_crop),source_user_facts_sha256:scopedSourceUserFacts(work,index.source.sha256,observation_crop)?.sha256};
                if(!(region.source_detail_resolutions??=[]).some(r=>sourceDigest(r)===sourceDigest(resolution)))region.source_detail_resolutions.push(resolution);
            }
            region.source_window_visit={binding_sha256:windowVisitKey(region),review_sha256:sourceDigest(bundle),observed_at:new Date().toISOString(),purpose:'scheduling-only'};
            region.status = valid ? 'verified' : 'blocked';
            region.failure = valid ? null : 'SOURCE_FULL_REGION_VISUAL_PENDING';
            if(valid&&(region.source_path_repair_requested||region.source_path_pending_review||region.text_layout_repair_requested)){
                (region.source_path_review_history??=[]).push({window:region.source_path_pending_review,reason:'superseded_by_current_complete_window',bundle_sha256:sourceDigest(bundle),native_sha256:hash,source_sha256:index.source.sha256,quality_accepted:false});
                region.source_path_repair_requested=false;region.text_layout_repair_requested=false;
                delete region.source_path_pending_review;delete region.source_path_repair_item_ids;
            }
            if(!valid&&sourceDigest(after.entities)===hash){const epochs=unresolvedWindowEpochs.get(runtime)??new Set<string>();epochs.add(sourceDigest({region:region.id,document:p.document,connection:owner.facts().local_connection_id,native_target:owner.facts().native_target,snapshot:hash,source:index.source.sha256,request:c.task}));unresolvedWindowEpochs.set(runtime,epochs);}
            if (valid && completeNativeRequired) for (const item of index.items.filter(i => sourceItemOwner(index, i) === Number(region.id.replace('source_tile_', '')))) {
                const state = work.items[item.id]!;
                state.native_checks = verifySourceItem(index, item, state, after.entities);
                if (state.native_checks.some(check => check.status !== 'pass')) throw Error('SOURCE_RESTORED_NATIVE_MISMATCH');
                if(state.visual_deferred){(state.history??=[]).push({reason:'deferred_gap_resolved_by_complete_window',pending_evidence:state.visual_deferred,bundle_sha256:sourceDigest(bundle)});delete state.visual_deferred;}
                state.status = 'verified';
                state.visual_evidence = { scope: 'NEW independent source/CAD pairs covering complete source-window and fresh Native bracket; no historical visual pass reused', pair_image_refs:bundle.parts.map(p=>p.review.image_ref), scope_id: bundle.parent_scope.id, bundle_sha256:sourceDigest(bundle) };
            }
            if(valid)for(const batch of region.batches){
                if(batch.status!=='pending'||!batch.checks.some(c=>c.id==='source_visual_target_coverage'&&c.status==='not_run'&&JSON.parse(c.evidence).deferred_to_complete_window===true))continue;
                if(!batch.entity_ids.every(id=>region.entity_ids.includes(id)&&after.entities.some(e=>e.object_id===id)))throw Error('SOURCE_DEFERRED_WINDOW_TARGETS_MISSING');
                batch.complete_window_resolution={bundle_sha256:sourceDigest(bundle),scope_id:bundle.parent_scope.id,image_refs:bundle.parts.map(p=>p.review.image_ref),native_sha256:hash,source_sha256:index.source.sha256,accepted:true};
            }
            // Ownership checkpoints are independent of overlapping review windows.
            region.final_sha256 = sourceDigest(after.entities.filter(e => region.entity_ids.includes(e.object_id)));
            if(bundle.scheduler_handoff)c.emit({type:'task.source_grounded_repair_handoff',region:region.id,handoff:bundle.scheduler_handoff,Native_bracket_unchanged:hash===sourceDigest(after.entities),quality_accepted:false});
            c.emit({ type: 'task.region', region: region.id, status: region.status, failure: region.failure });
        }
        await c.checkpoint('indexed_full_region_review_group', after);
        if (observed.some(({region}) => region.status !== 'verified')) {
            p.active_region = null;
            c.emit({type:'task.source_review_handoff',reason:'SOURCE_WINDOW_REFINEMENT_REQUIRED',observed_regions:observed.map(({region})=>region.id),remaining_regions:pendingRegions.filter(r=>r.status!=='verified').map(r=>r.id),quality_accepted:false});
            break;
        }
    }
    p.active_region = null;
    const currentCycle=c.textRepairCycle??repairCycle;
    if(refitTool&&runtime.inspectSourceTypography&&currentCycle<maxRounds&&p.regions.some(r=>r.status==='blocked')){
        const candidates=index.items.filter(i=>i.kind==='text'&&p.regions.some(r=>r.status==='blocked'&&r.id==='source_tile_'+sourceItemOwner(index,i)));
        if(candidates.length){const report=await runtime.inspectSourceTypography(c.sourcePath,index.source.sha256,sourceTypographyInputs(candidates.slice(0,128),work),c.signal);if(typographyCandidates(index,work,report).length){c.onRepairRound?.(currentCycle+1);return runIndexedRegions({...c,textRepairCycle:currentCycle+1});}}
    }
    // The same MainAgent chooses the local replacement; Scheduler merely opens
    // a bounded repair opportunity. Failed evidence can never complete a task.
    if(typeof runtime.checkSourcePaths==='function'&&typeof runtime.reviewIndexedSource==='function'&&names.some(n=>n.endsWith('__delete_entity'))){
        const failed=p.regions.filter(r=>r.status==='blocked'&&r.failure==='SOURCE_FULL_REGION_VISUAL_PENDING'&&(c.textRepairCycle??0)<maxRounds);
        const routes=sourceRepairOwnerRoutes(index,work,failed,p.regions,maxRounds);
        for(const region of failed)if(!routes.some(r=>r.observed_region===region.id))c.emit({type:'task.source_review_handoff',reason:'SOURCE_PATH_REFINEMENT_NO_LOCAL_TARGET',region:region.id,quality_accepted:false});
        if(routes.length){
            for(const route of routes){const region=p.regions.find(r=>r.id===route.owner_region)!,source=p.regions.find(r=>r.id===route.observed_region)!;region.source_path_repair_requested=true;region.source_path_pending_review=structuredClone(source.window_review);const report_sha256=sourceDigest(source.window_review),key=sourceDigest({owner:route.owner_region,report_sha256});if(!work.repair_owner_routes?.some(r=>r.key===key))(work.repair_owner_routes??=[]).push({key,observed_region:source.id,owner_region:region.id,report_sha256,quality_accepted:false});c.emit({type:'task.source_repair_routed',...route,quality_accepted:false});}
            await c.persist();return runIndexedRegions(c);
        }
    }
    async function readFull() { return c.observe(); }
}
