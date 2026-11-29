# BUG146/147: child timeout, stale checkpoint and lost budget display

Issue #20 / Milestone3. Observed during the original real-model/AutoCAD attempt30. No Native unknown outcome occurred.

## Confirmed evidence

At21:14:49 a VisionAgent request started and returned cancelled after its120-second profile timeout, without usage. The task deadline was23:00:48. The committed drawing contained3919 entities. Emergency save and P1 readonly reopen/query actually passed; its file hash and3919-entity receipt were retained. The timeout request's unreported usage is recorded separately as unknown billing, not claimed free.

The progressive scheduler omitted `CANCELLED_OR_TIMEOUT` from its recoverable provider-evidence set. Its sticky evidence failure therefore rejected a readonly post-save checkpoint. Cleanup replaced the original drawing/vision cause with a saving-stage failure even though the artifact was verified. Its last observation hash still predated the final known committed drawing suffix.

The next same-owner resume rejected the stale observation as `PROGRESSIVE_CHECKPOINT_CHANGED` before restoring the original budget. It then persisted a fresh runtime's zero counters. This was a new failed preflight; no new model or CAD write occurred, and the original26150303-token manifest still existed unchanged. Treating the zero display as a fresh allowance would be wrong.

## Fixes

- Restore the original budget before any resume preflight/reference staging. If restoration itself fails, retain the supplied budget data in the failed state rather than replacing it with fresh zeros. No model call is permitted by a failed restoration.
- A cancelled/timed-out child evidence request permits controlled readonly checkpoints when the task signal itself is not aborted. `signal.throwIfAborted`, authority, frozen-state, source, Native and ledger checks remain in force. It grants no further drawing or acceptance.
- Preserve the original cause when an already-verified artifact's checkpoint merely echoes the same earlier failure. Genuine save/delivery errors still remain saving failures.
- Reuse the existing `reconcileKnownSourceCheckpoint`: original connection and document, recorded committed prefix/suffix, exact source arguments, no unknown outcomes and a full actual Native/source match are required before updating the observation. Never replace the hash just to match current CAD.

For an already-running legacy process, a trusted classification-only input migration is available. It requires the cancelled vision attempt, measured child-timeout interval, unexpired task deadline, no task-level cancellation, trace/original-manifest hashes, nonzero original budget and no Native unknown/frozen state. It changes the legacy failure classification to TIMEOUT; it does **not** change observation hashes, Native/ledger data, source states, budgets or acceptance. The existing original-connection reconciliation must still execute. This host helper is not an Agent tool.

## Real continuation procedure and evidence boundary

Original paid and failed-preflight JSON bytes are preserved in `attempt-30/child-timeout-input-migration/`, with before/after hashes and an explicit derived-input receipt. Only the active mutable resume input was replaced; neither original operation JSONL nor original manifests/evidence were discarded. No observed hash or confirmed-operation list was manually advanced. The original26150303-token budget and start were restored from the paid manifest; all conditions remain unaccepted. A new same-owner resume was requested, with no new MCP grant or DWG fork.

At this entry, the production reconciliation and further drawing still require actual confirmation. Full-window/global/DWG acceptance is NOT claimed. The current process still uses its previously loaded core; the legacy input migration exists to enter its existing strict reconciliation path, not to hot-patch code.

Typecheck,610/610 tests and component smoke passed. Fourteen new deterministic tests cover classification-only preservation, wrong agent/global abort/early timeout/expired task/unknown/frozen/accepted/invalid evidence rejection, and budget retention on authority or budget-restore preflight failures. These tests make no paid API or CAD calls. Real unmatched usage, reports, save/reopen receipts, original failures and subsequent reconciliation events remain private raw evidence.

## Observed same-owner recovery

The existing production reconciliation actually returned KNOWN_SOURCE_PREFIX_RECONCILED for3919/3919 items, seven recorded suffix operations, no invalid or unexpected entities, and quality_accepted:false. It updated the observation through actual Native/source/argument checks, restored26150303 reported tokens and the original start, and continued with a32-item real-model-selected batch. No new grant/fork, Native hash edit or operation replay occurred. By22:01 the live Native drawing contained4018 entities,0unknown,69 remaining items; complete source windows and final artifact acceptance were still pending. The new core fixes are committed separately; the already-loaded legacy process uses its existing reconciliation path with the auditable derived input.

After the actual same-owner reconciliation, attempt30 continued to4082 confirmed entities with0unknown. A total-token stop then preserved all28023880 reported tokens, saved and independently reopened the pending draft. A fresh strict Native snapshot matched every source ID and the3715-field baseline. Full-window/global acceptance remains outstanding. Explicitly approved attempt31 now loads the fixed core; the legacy timeout and derived input remain sealed.
