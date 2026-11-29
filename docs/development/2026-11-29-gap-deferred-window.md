# BUG145: preserve local uncertainty without abandoning the whole drawing

Issue #20 / Milestone 3. Requirement: progressive drawing must continue safe unfinished work, retain uncertainty and independently verify the complete result. A local visual failure must not become an automatic task pass.

## Confirmed failure and limits of the Skill fix

attempt29 restored3641 entities and added74 through actual MainAgent choices and serial MCP operations. It saved3715 entities with0unknown. Several real local pattern reviews passed; other reviews returned uncertain with no concrete defect, although source-pixel support and exact Native geometry passed. In one retained review, the model described no visible local disruption but could not identify a microscopic source mark. Correcting the Skill scope helped some reviews but did not reliably resolve the execution stop. The task still had372 unexecuted source items and had NOT passed.

The previous Harness threw `SOURCE_GAP_BATCH_VISUAL_PENDING` for both concrete local defects and pure uncertainty. Repeated local observations could therefore stop a large task and trigger another lengthy DWG save without new actionable evidence. This is a scheduling problem, not proof of source unreadability, unknown CAD execution or insufficient API balance.

## Program change

The automatic batch check remains mandatory. Only an actual, Schema-valid uncertain report with an empty defect list and the one uncertain gap-pattern requirement may be deferred. The capture must be complete, high resolution, restored and cleaned up; source/document/scope/image binding and before/after Native equality must hold. Every affected entity must independently pass actual source support and exact Native checks. A fail, concrete defect, malformed report, missing evidence, foreign document or changed Native data cannot take this path.

Deferral leaves the item committed and visually UNVERIFIED. Its batch stays pending and its original uncertain report is retained. A bound `visual_deferred` record identifies the original review/index, current source item, document and Native IDs. The dynamic worklist reports `pending_complete_window`, with `accepted:false`, so MainAgent can choose other pending items without replaying these entities or repeatedly requesting identical views. No deletion, recovery authority or additional budget is granted.

The Scheduler may continue serial batches and prepare complete source windows. Deferred items cannot make a task complete. Before any release it must freshly bracket the complete source/CAD paired-window reviews with full Native reads and verify the complete source checkpoint. Every necessary pair and bounded local reconciliation must pass. Only then may the source state become verified; the old batch/report remain pending/uncertain and receive a separate `complete_window_resolution` reference to the actual accepted bundle, source hash, Native bracket and image references. A failed complete-window review leaves the item unverified. Global graphical connectivity, source coverage/rendering and saved-DWG gates remain mandatory.

Known source items are bound by their own immutable hash so legitimate additive index extensions do not silently invalidate an earlier uncertainty record. A new reviewed fork clears the old owner-bound deferral and uses new Native/full-window evidence; the sealed original state and report remain historical evidence.

## Verification

The tests cover both restored and ordinary indexed work: one real-source proposal goes through the deterministic serial Patch fixture; uncertain local evidence allows further verification but cannot itself pass; a complete-window pass independently releases it and retains the original report; a complete-window uncertainty does not release it. Native changes, capture restoration failure, wrong source/document, defects, invalid reports and missing requirements reject deferral. Checkpoint preparation clears stale owner-bound uncertainty. These are Harness/Native/model fixtures, not real CAD success.

Initial full-suite testing exposed four regressions from applying the restored/deferred preparation path to unrelated already-verified ordinary fixtures. The preparation and additional full-checkpoint requirement were narrowed to their actual restored/deferred scope; existing fresh Native brackets and ordinary completion behavior remain intact. Actual final commands/results are in testing.md.

The old live process cannot safely receive this code update. It remains paused with its saved DWG and original backend. A new code-loaded recovery requires a fresh strict Native snapshot, preserved ledger and a new locally reviewed one-use MCP grant. No such additional recovery or final real-model/CAD pass is claimed by this document.
