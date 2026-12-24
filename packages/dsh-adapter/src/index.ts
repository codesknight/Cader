// Keep upstream imports and version-sensitive wiring inside this package.
import { Context } from '@deepseek-ai/cordis';
import SystemPrompt from '@deepseek-ai/dsh-system-prompt';
import * as nativeExecutor from '@deepseek-ai/dsh-tool-executor-native';
import ToolsService, { defineTool } from '@deepseek-ai/dsh-tools';

export { Context, defineTool };
export { invokeTool } from './tool-call.js';
export { assertToolArguments, ToolArgumentsError } from './tool-validation.js';
export { sourceGeometryPrimitiveSchema } from './source-geometry-schema.js';
export { parseEntityPresence } from './entity-presence.js';
export type { EntityPresence } from './entity-presence.js';
export { createLiveRuntime } from './live.js';
export type { AgentResult, PublicEvent } from './live.js';
export type { StreamChunk } from '@deepseek-ai/dsh-llm';
export { LlmError } from '@deepseek-ai/dsh-llm';
export { ChildPool } from './pool.js';
export { ExecutionBudget } from './budget.js';
export {planningOwner,sameUnwrittenPlanningOwner,planningRejectionKey} from './planning-slice.js';
export { createManagedClient, createMcpClient, MANAGED_TOOLS, McpCallError, CadObservationTimeoutError } from './managed-client.js';
export { NativeCreateNotInvokedError } from './managed-client.js';
export { NativeCaptureSafeError } from './managed-client.js';
export { captureEvidence } from './capture-evidence.js';
export type { CaptureReceipt } from './capture-evidence.js';
export {entityCaptureEvidence} from './entity-capture-evidence.js';
export type {EntityCaptureReceipt} from './entity-capture-evidence.js';
export {renderNativeEntityWmf,nativeEntityRendererAvailable} from './native-entity-render.js';
export {paletteOnlyNativeWmf,emptyNativeVisibilityFailure} from './native-negative-observation.js';
export { nativeCreateRejection } from './native-create.js';
export type { ToolDefinition } from '@deepseek-ai/dsh-tools';
export { sheetWindow,sheetOverview,sheetOcrPage,prepareImageView,IMAGE_VIEW_PREPARATION, attachmentToSource, inspectCadImageBorder } from './image-view.js';
export type { ImageView,CadCaptureRequest,CadReviewView } from './image-view.js';
export { DisplayImageViews, imageCropParameters } from './display-image-view.js';
export type { ToolExecution, ToolExecutionResult, PreToolDecision } from '@deepseek-ai/dsh-tools';

export async function createToolRuntime(): Promise<Context> {
  const ctx = new Context();
  try {
    await ctx.plugin(SystemPrompt);
    await ctx.plugin(ToolsService);
    await ctx.plugin(nativeExecutor);
    return ctx;
  } catch (error) {
    await ctx.fiber.dispose();
    throw error;
  }
}

export { comEvidence, parseNativeBinding, observedArguments, parseExecutionEnvelope, receiptOutcome, legacyObservedResult, EvidenceProtocolError, ObservedMcpCallError, ExecutionReceiptError } from './execution-evidence.js';
export type { ComEvidence, NativeBinding, ObservedRequest, ExecutionReceipt } from './execution-evidence.js';

export {parseFileResult} from './file-evidence.js';
export{parseCheckpointFork,checkpointMappingHash}from'./checkpoint-evidence.js';
export type{CheckpointExpectation,CheckpointFork}from'./checkpoint-evidence.js';
export type {ComFileArtifact,VerificationDocument,VerificationQuery} from './file-evidence.js';
export {sourceCoordinates,sourceRegionView,clipSourceView,sourceAspectViews} from './source-coordinates.js';

export {sourceViewContract} from './source-view-contract.js';

export {indexReferenceSource,parseReferenceIndex,fitSourcePaths,MAX_REFERENCE_PATH_POINTS} from './reference-index.js';
export {estimateModelRequest}from'./model-request-budget.js';
export {runSourceHelper,sourceHelperEnvironment,sourceHelperFailureCode} from './source-helper.js';
export type {ReferenceIndex,SourceItem,PixelBox,SheetHint} from './reference-index.js';

export {sourceItemView,sourceLiteralKey,sourceReadingAgreementKey,reviewIndexedSource} from './reference-review.js';
export type {IndexedSourceReading} from './reference-review.js';

export { modelExecutionState, modelExecutionControlResult } from './execution-context.js';

export {parseSourceTypography} from './source-typography.js';
export type {SourceInkProposal,SourceTypographyReport} from './source-typography.js';

export {sourcePathPreview,sourceLabelPathPreview,sourcePathOverlay} from './source-path-preview.js';
export {observeSourceLabel,sourceLabelOrientation,sourceLabelOrientationContext,SOURCE_LABEL_CONTEXT_REVISION,sourceLabelRegionBinding,sameObservedSourceLiteral,SOURCE_LABEL_REPORT_REVISION,SOURCE_LABEL_ORIENTATION_REVISION} from './source-label-observation.js';
export type {SourceLabelProposal,SourceLabelReading,SourceLabelEvidence} from './source-label-observation.js';
export {locateSourceLabels,parseSourceLabelLocations,sourceLabelSearchCrop} from './source-label-locations.js';
export type {SourceLabelLocations,LabelLocationCrop} from './source-label-locations.js';

export {nominalPlotFrame} from './plot-frame.js';

export {checkSourceGeometry} from './reference-index.js';
export {parseSourceGeometrySupport,assertSourceFrameTargetReport} from './source-geometry-support.js';
export type {SourceFrameTargetInput,SourceFrameTargetReport,SourceGeometrySupportInput,SourceGeometryPrimitive,SourceGeometryInputPrimitive,SourceGeometryPortReference,SourceGeometryProposal,SourceGeometrySupportReport,SourceGeometryPort} from './source-geometry-support.js';
export {observeSourceGeometry,scopedGeometryClassifications,SOURCE_GEOMETRY_ROLE_REVISION} from './source-geometry-observation.js';
export type {SourceGeometryRoleEvidence,SourceGeometryRoleReading,SourceGeometryClassification} from './source-geometry-observation.js';

export {SOURCE_GROUNDING_REVISION,sourceGridCells,sourceGroundingBounds,groundingClaim,locateSourceDefect}from'./source-grounding.js';
export type{SourceGroundingEvidence,GroundingClaim,GroundingCrop}from'./source-grounding.js';
