import { createToolRuntime, defineTool, invokeTool } from '@cader/dsh-adapter';
import * as policy from '@cader/cad-policy';
export {sourceWindowPairScopes,sourceDefectScope,reviewSourceWindowPairs,sourceWindowPairsAccepted,sourceWindowRepairParts,sourceRetainedDetailAccepted} from './source-window-review.js';
export type {SourceWindowPairBundle} from './source-window-review.js';
export {extendSourceGapIndex,readFrozenSourceIndex,reviewSourceGapBatch,pendingGapOwnershipNeedsRepair,normalizePendingGapOwnership,sourceGapMayAwaitWindow} from './source-gap.js';
export { runLiveSmoke } from './live-smoke.js';
export { runTask } from './task.js';
export { InteractiveSession, SLASH_COMMANDS } from './interactive.js';
export type { ChatReply, TaskRunner } from './interactive.js';
export { SafeTextStream, terminalText } from './session-store.js';
export { describeFailure, failureFromError,agentFailure } from './failure.js';
export { runControlledCad, reconcileControlledCad } from './controlled-run.js';
export type { CadTransport } from './controlled-run.js';
export { Plan, verifyEntities, contractSchemas, validateCadDto, CAD_DRAFT_REVISION, ManagedRequests, WorkingBinding, VerificationBinding, Status, Job } from './cad-contract.js';
export { auditCadRequest, parseJobForIntent, RequestIntent } from './cad-reconciliation.js';
export { Assessment, validateAssessment, assessmentSchemas } from './perception-contract.js';

export async function runHarnessSmoke() {
  const ctx = await createToolRuntime();
  let writes = 0;
  const events: { callId: string; tool: string; isError: boolean; observedAt: string }[] = [];
  try {
    const fixture = await ctx.plugin({
      name: 'cader-smoke-fixture', inject: ['tools'],
      apply(context) {
        context.tools.register(defineTool({
          name: 'general_ping', description: 'Read-only deterministic fixture probe.',
          parameters: { value: { type: 'string', required: true } },
          output: { schema: { type: 'string' }, render: (_args, value) => [{ type: 'text', text: value }] },
          async execute(args) { return args.value; },
        }));
        context.tools.register(defineTool({
          name: 'general_write_fixture', description: 'Forbidden synthetic write for policy testing.',
          parameters: {},
          output: { schema: { type: 'string' }, render: (_args, value) => [{ type: 'text', text: value }] },
          async execute() { writes++; return 'written'; },
        }));
      },
    });
    await ctx.plugin(policy, { readOnlyTools: ['general_ping'] });
    ctx.on('tools/result', (exec, result) => {
      events.push({ callId: exec.callId, tool: exec.name, isError: result.isError,
        observedAt: new Date().toISOString() });
    });
    const success = await invokeTool(ctx, 'general_ping', { value: 'cader-dsh-smoke' });
    const invalid = await invokeTool(ctx, 'general_ping', { value: 123 });
    const denied = await invokeTool(ctx, 'general_write_fixture', {});
    const controller = new AbortController();
    controller.abort();
    const cancelled = await invokeTool(ctx, 'general_ping', { value: 'cancelled' }, controller.signal);
    await fixture.dispose();
    const checks = {
      plugin_loaded: !success.isError && success.value === 'cader-dsh-smoke',
      argument_validation: invalid.isError,
      write_denied: denied.isError && denied.error.info?.code === 'PERMISSION_DENIED' && writes === 0,
      cancellation_is_error: cancelled.isError && cancelled.error.info?.code === 'ABORTED_BEFORE_DISPATCH',
      result_events: events.length === 3 && events[0]?.tool === 'general_ping'
        && events[1]?.isError === true && events[2]?.tool === 'general_write_fixture',
      plugin_disposal: ctx.tools.get('general_ping') === undefined,
    };
    return {
      ok: Object.values(checks).every(Boolean), kind: 'dsh-component-fixture',
      runtime: 'DeepSeek Harness', dshVersion: '0.2.2-rc.4', checks,
      eventCount: events.length, toolEvents: events, cancelledBeforeDispatch: cancelled.isError,
      realModelEvaluated: false, cadEvaluated: false,
      fullAppProfileEvaluated: false,
    };
  } finally {
    await ctx.fiber.dispose();
  }
}
export { runExecutionSmoke } from './execution-smoke.js';
export { runReliabilitySmoke } from './reliability-smoke.js';
export { runVisualSmoke } from './visual-smoke.js';
export { runFaultSmoke } from './fault-smoke.js';
export { runQualitySmoke } from './quality-smoke.js';
export { runVectorRedraw } from './vector-redraw.js';
export { verifyQuality, requiresQuality, runQualityTask, qualityTaskContext } from './quality.js';
export {runProgressiveTask,verifyProgressiveBatch,progressiveFrame} from './progressive.js';
export {verifyNetlist} from './netlist.js';
export {validateDraftOperation,verifyDraftGeometry,draftCadTrace,draftAcceptancePlan,draftEntityTraces} from './progressive-draft.js';
export {progressiveReviewScope,scopedNativeWindowContainsTargets} from './cad-review-scope.js';
export { taskIntent } from './task-intent.js';
export { ExecutionSession, PERMISSION_MODES } from './execution.js';
export { publishCadInputContract,validateCadArguments } from './cad-arguments.js';
export { replyTextAfterStreaming, toolResultLine } from './terminal-output.js';
export { referencedPaths, importReferenceImage, referenceOutput,referenceLayoutHints,sourcePlanLayout,referencePlanHints } from './reference-input.js';

export { runExecutionEvidenceSmoke } from './execution-evidence-smoke.js';

export { acceptQualityByUser,userReviewStatus } from './quality-acceptance.js';
export {atomicPrivateState,retryPrivateRename} from './session-store.js';
export {readQualityManifest,QUALITY_MANIFEST_MAX_BYTES}from'./quality-store.js';
export{refreshUnexecutedSourceReadings}from'./source-worklist.js';
export{qualityContinuationBlock}from'./quality-continuation.js';
export{prepareCheckpointResume,stageCheckpointReference}from'./checkpoint-resume.js';
export {createSourceWorklist,assertSourceWorklist,sourceSelection,sourceItemOperation,reconcileSourceBatch,verifySourceItem,sourceWorklistPage,sourceDigest,cadRequestDigest,sourceBatchReviewAccepted,bindSourceReview,verifySourceGraph,sourceGroupReviewScope,sourceBatchSelection,sourceWindowReviewScope,sourceNativeTextContext,sourcePrimitiveCoverage,expandSourceIds,sourceRenderScope,verifySourceCheckpoint,reconcileKnownSourceCheckpoint} from './source-worklist.js';

export {runIndexedRegions} from './indexed-regions.js';

export {visualEvidenceSummary} from './quality.js';

export {canReuseValidatedObservation} from './progressive.js';

export {sourceTextBounds,sourceTextRefitOperation} from './source-worklist.js';
export {sourceTypographyInputs,inkProof,prepareTextRefitBatch,typographyCandidates} from './source-typography.js';
export {sourcePathCandidate,sourcePathRejectionKey,sourcePathRepairEvidenceKey,sourceRepairOwnerOrder,prepareSourcePathRefinement,reconcileSourcePathRefinement,sourcePathRepairContext,sourceRepairQueryScope,currentSourceRepairReports} from './source-path-refinement.js';
export {sourceLabelCandidate,sourceLabelGroup,prepareSourceLabelRevision,reconcileSourceLabelRevision,sourceLabelProjection,finalizeSourceLabelRevision} from './source-label-revision.js';
export{normalizeLegacyVisionTimeout}from'./interrupted-source-resume.js';
export {sourceSegmentInterval,splitSourceGeometry,sourceExteriorSegments} from './source-geometry-clip.js';
export {sourceGeometryPixelShapes,sourcePrimitivePath,sourceGeometryTargets,sourceGeometryPenBounds,sourceGeometryScopeFeedback} from './source-geometry-primitives.js';
export {isProgressiveStageSubmission,progressiveStageTools,progressiveResponseCode,progressiveRecoveryEvidence} from './progressive-response.js';
export {sourceGeometryPortReferences,sourceGeometryConnectionFeedback,sourceGeometryResolvedPixelShapes} from './source-geometry-port-references.js';
export {sourceGeometryGroup} from './source-geometry-group.js';
export {sourceGeometryLineHypotheses} from './source-geometry-line-hypotheses.js';
export {SourceStructureCatalog} from './source-structure.js';
export {sourceGeometryCircleHypotheses} from './source-geometry-circle-hypotheses.js';
export {sourceGeometryBoundaryContext,sourceGeometryQueryAlternatives,SOURCE_GEOMETRY_WIDTH_CAPABILITY} from './source-geometry-query-alternatives.js';

export {sourceGeometryMigrationBudget,sourceGeometryPreservationOptions,sourceGeometryCandidate,prepareSourceGeometryRevision,reconcileSourceGeometryRevision,sourceGeometryProjection,finalizeSourceGeometryRevision} from './source-geometry-revision.js';
export {sourceGeometrySupportInput,assertSourceGeometryEvidence} from './source-geometry-evidence.js';
export {inspectSourceRepair,sourceRepairPlanningViews} from './source-repair-inspection.js';
export {reassessSourceRepair} from './source-repair-reassessment.js';

export {knownSourceTexts,knownSourceTextObservation,assertSourceTextRefitScope} from './source-text-inspection.js';

export {recordSourceLabelConfirmation,loadSourceLabelConfirmations,matchingSourceLabelConfirmation,assertSourceLabelConfirmation,pendingSourceLabelQuestions,sourceLabelConfirmationMemberships,pendingConfirmedSourceLabelOwner} from './source-label-confirmation.js';

export {assertSourceLabelEvidence} from './source-label-revision.js';
export {sourceLabelQueryFeedback} from './source-label-revision.js';
export {sourceLabelSpacingRecheck} from './source-label-revision.js';

export {sourceQueryBounds,sourceQueryFrame,sourceNormalizedPorts} from './source-query-frame.js';

export {recordSourceGeometryConfirmation,loadSourceGeometryConfirmations,assertSourceGeometryConfirmation,pendingSourceGeometryQuestions,pendingConfirmedSourceGeometryOwner} from './source-geometry-confirmation.js';
export {sourceRectangle,sourceFrameTarget,sourceFrameVisualRequirements,assertSourceFrameCandidate} from './source-frame-target.js';
export {activeSourceFrameTarget,sourceFrameIntentChecks,sourceFrameRepairState,sourceFrameClearance} from './source-geometry-evidence.js';

export {retainedSourceDetails,sourceDetailState,sourceDetailHistory,sourceDetailCheckId,sourceDetailNativeScope,sourceDetailNativeHash,assertRetainedSourceDetail,sourceDetailTargetsByRegion} from './source-detail-obligations.js';
export {sourceDetailReviewGroups,sourceDetailGroupImageResolved,sourceDetailObservationCrop} from './source-detail-groups.js';
export {scopedSourceUserFacts} from './source-user-facts.js';

export {sourcePathRevisionCount,uniqueSourcePathRevisions,sourceGeometryPathHistory} from './source-path-history.js';

export {sourceWindowVisitKey,rebindReviewedSourceWindowVisit,sourceWindowReviewPriority} from './source-window-visit.js';
export {isSourceLabelHypothesisRefusal} from './source-label-query-refusal.js';
export {recordSourceFidelityConfirmation,loadSourceFidelityConfirmations,assertSourceFidelityConfirmation,activeSourceFidelityConfirmation,sourceFidelityDescription}from'./source-fidelity-confirmation.js';

export {runSheetOcr,parseOcrResponse,recognizeWindow} from './sheet-ocr.js';
export { runEngineering } from './engineering.js';
export { runRepairReview } from './repair-review.js';
export { runPowerReview } from './power-review.js';
export { runContactStudy } from './contact-study.js';
export { runPairStudy } from './pair-study.js';
export { runGroundReview, runSheetReview } from './sheet-review.js';
