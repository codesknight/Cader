import type {createLiveRuntime} from '@cader/dsh-adapter';
import {inspectSourceRepair} from './source-repair-inspection.js';
import type {SourceRepairInspection} from './source-repair-inspection.js';
import {sourceDigest, sourceWindowReviewScope, verifySourceCheckpoint} from './source-worklist.js';
import {scopedSourceUserFacts} from './source-user-facts.js';
import {currentSourceRepairReports} from './source-path-refinement.js';

type Runtime = Awaited<ReturnType<typeof createLiveRuntime>>;
type Options = Parameters<typeof inspectSourceRepair>[0] & {
  question: string;
  persist: () => Promise<void>;
  runtime: Parameters<typeof inspectSourceRepair>[0]['runtime'] & Partial<Pick<Runtime, 'reassessCadView'>>;
};

// A verified capture may cover overlapping owner repair crops. Its single
// reconsideration belongs to this runtime/evidence epoch, not one region's
// history array. The original persisted reservation remains authoritative.
const runtimeReassessments = new WeakMap<Options['runtime'],Map<string,SourceRepairInspection>>();

/** Readback facts, not inferred source meaning or permission to edit. */
function nativeFacts(options: Options, entities: Record<string, any>[], snapshot: string) {
  const {index, tile, crop, document} = options;
  const local = {...index, tiles: index.tiles.map((t, i) => i === tile ?
    {...t, view: [crop.left, crop.top, crop.left + crop.width, crop.top + crop.height] as [number, number, number, number]} : t)};
  const spatial = sourceWindowReviewScope(local, tile, entities, document, snapshot, false).entities;
  const ids = new Set(spatial.map(e => String(e.object_id)));
  // Some supported Native records have exact coordinates but no spatial box.
  // Their acknowledged construction membership is independently checked by
  // verifySourceCheckpoint; it is not a claim of individual rendered pixels.
  for (const item of index.items) {
    const state = options.work.items[item.id];
    const bounds = state?.path_revision?.target.bounds ?? item.bounds;
    if (state && ['committed', 'verified'].includes(state.status) &&
      bounds[0] < crop.left + crop.width && bounds[2] > crop.left &&
      bounds[1] < crop.top + crop.height && bounds[3] > crop.top) {
      for (const id of state.entity_ids) ids.add(String(id));
    }
  }
  const selected = entities.filter(e => ids.has(String(e.object_id)));
  return {
    scope: 'Current Native readback in the existing repair crop; WCS coordinates are NOT image pixels. This proves neither source meaning nor visual acceptance.',
    crop, native_records_sha256: sourceDigest(selected), total: selected.length,
    omitted: Math.max(0, selected.length - 24),
    records: selected.slice(0, 24).map(e => {
      const coordinates = e.coordinates, dimension = e.coordinate_dimension;
      const points = Array.isArray(coordinates) && [2, 3].includes(dimension) &&
        coordinates.length % dimension === 0 && coordinates.every(Number.isFinite) ? coordinates : undefined;
      return {
        entity_id: String(e.object_id), type: e.type, closed: e.closed,
        ...points ? {vertex_count: points.length / dimension,
          first_point: points.slice(0, dimension), last_point: points.slice(-dimension)} : {},
        ...Array.isArray(e.bulges) && e.bulges.every(Number.isFinite) ?
          {nonzero_bulges: e.bulges.filter((b: number) => b !== 0).length} : {},
        ...Number.isFinite(e.constant_width) ? {constant_width: e.constant_width} : {},
        ...typeof e.text_string === 'string' ? {text_string: e.text_string.slice(0, 256)} : {},
        ...Number.isFinite(e.rotation) ? {rotation: e.rotation} : {},
      };
    }),
  };
}

/** One independent reconsideration per unchanged evidence epoch. Main's
 * question is an untrusted hypothesis; it cannot replace scope/requirements.
 * Persist the reservation before awaiting a model, including failed attempts. */
export async function reassessSourceRepair(options: Options) {
  const question = options.question?.trim();
  if (!question || question.length > 2000) throw Error('SOURCE_REPAIR_REASSESSMENT_QUESTION_INVALID');
  if (!options.runtime.reassessCadView) throw Error('SOURCE_REPAIR_REASSESSMENT_UNAVAILABLE');
  let snapshot: Awaited<ReturnType<Options['observe']>> | undefined;
  const current = await inspectSourceRepair({...options, observe: async () => {
    snapshot = await options.observe();
    return snapshot;
  }});
  if (!snapshot) throw Error('SOURCE_REPAIR_REASSESSMENT_NATIVE_REQUIRED');
  const beforeSha = sourceDigest(snapshot.entities), prior = current.review;
  const evidence = prior.evidence as any, scope = evidence?.review_scope;
  let base: any;
  try { base = JSON.parse(prior.requirements); } catch { throw Error('SOURCE_REPAIR_REASSESSMENT_QUESTION_UNBOUND'); }
  const facts = scopedSourceUserFacts(options.work, options.index.source.sha256, scope?.view?.sourceView?.crop);
  if (sourceDigest(base.review_scope) !== sourceDigest(scope) || !Array.isArray(base.requirements) ||
    !base.requirements.length || base.source_user_facts?.sha256 !== facts?.sha256) {
    throw Error('SOURCE_REPAIR_REASSESSMENT_QUESTION_UNBOUND');
  }
  const basisReport = base.reassessment_context?.basis_report_sha256 ?? sourceDigest(prior);
  const epoch = sourceDigest({contract: 'source-repair-reassessment/1', scope: scope.id, basis_report: basisReport,
    source: options.index.source.sha256, snapshot: beforeSha, image: evidence.sha256,
    requirements: base.requirements, facts: facts?.sha256 ?? null, document: options.document});
  let shared=runtimeReassessments.get(options.runtime);
  if(!shared){shared=new Map();runtimeReassessments.set(options.runtime,shared);}
  const sharedEntry=shared.get(epoch);
  const previous = options.history.find(h => h.reassessment?.epoch_sha256 === epoch && h.reassessment.request_status !== 'deferred_budget')??
    (sharedEntry?.reassessment?.request_status!=='deferred_budget'?sharedEntry:undefined);
  if (previous) {
    if (previous.reassessment?.request_status !== 'completed' || !previous.usable_for_replanning ||
      !await options.runtime.isCadReviewCurrent(previous.review)) {
      throw Error('SOURCE_REPAIR_REASSESSMENT_ALREADY_ATTEMPTED');
    }
    return {review: previous.review, reused: true, before_sha256: beforeSha, after_sha256: beforeSha};
  }
  const guard = options.guard();
  const entry: SourceRepairInspection = {contract: 'cader-source-repair-inspection/1',
    crop: structuredClone(scope.view.sourceView.crop),...base.observation_target_source_crop?{target_crop:structuredClone(base.observation_target_source_crop)}:{}, before_sha256: beforeSha, requested_scope: scope,
    review: prior, usable_for_replanning: false, quality_accepted: false,
    reassessment: {epoch_sha256: epoch, question_sha256: sourceDigest(question),
      basis_image_sha256: evidence.sha256, request_status: 'requested'}};
  options.history.push(entry);
  shared.set(epoch,entry);
  await options.persist();
  try {
    const {reassessment_context: _old, ...original} = base;
    options.runtime.setVerificationScope('source-repair-reassessment:' + epoch);
    const review = await options.runtime.reassessCadView(JSON.stringify({...original,
      reassessment_context: {
        basis_report_sha256: basisReport,
        hypothesis: {from: 'Main, unverified', text: question, authority: 'No source fact, edit approval or quality acceptance'},
        current_native: nativeFacts(options, snapshot.entities, beforeSha),
        rule: 'Independently reconsider this SAME actual source/CAD pair and original requirements. Main may be wrong. Use actual pixels and readback to resolve disagreements; retain real defects and uncertainty. A pass applies only to this scope, never to the whole window/task.',
      }}), prior.image_ref, options.signal, options.sourcePath, undefined, scope.view);
    entry.review = review;
    options.onReview(review, beforeSha);
    if (!review.review_valid) throw Error('SOURCE_REPAIR_INSPECTION_INVALID');
    const after = await options.observe();
    entry.after_sha256 = sourceDigest(after.entities);
    await options.assertSource(); guard();
    if (entry.after_sha256 !== beforeSha || !verifySourceCheckpoint(options.index, options.work, after.entities).ok) {
      throw Error('SOURCE_REPAIR_INSPECTION_NATIVE_CHANGED');
    }
    if (sourceDigest((review.evidence as any)?.review_scope) !== sourceDigest(scope) ||
      currentSourceRepairReports(options.index, options.document, after.entities, [review]).length !== 1 ||
      !await options.runtime.isCadReviewCurrent(review)) throw Error('SOURCE_REPAIR_INSPECTION_EVIDENCE_INVALID');
    entry.usable_for_replanning = true;
    entry.reassessment!.request_status = 'completed';
    await options.persist();
    return {review, reused: false, before_sha256: beforeSha, after_sha256: entry.after_sha256};
  } catch (error) {
    entry.reassessment!.request_status = 'failed';
    entry.reassessment!.failure_code = /^[A-Z][A-Z0-9_]{1,119}$/.test((error as Error).message) ?
      (error as Error).message : 'SOURCE_REPAIR_REASSESSMENT_FAILED';
    // This is the existing pre-provider round-budget refusal, not a model
    // opinion. Retain it and permit Scheduler's normal next-round retry.
    if ((error as Error).message === 'EXECUTION_ROUND_EXHAUSTED') entry.reassessment!.request_status = 'deferred_budget';
    await options.persist();
    throw error;
  }
}
