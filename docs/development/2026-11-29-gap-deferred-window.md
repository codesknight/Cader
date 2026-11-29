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

## Actual continuation after the code change

With explicit approval, attempt30 restored the saved3715 baseline using a new one-use grant and a20-minute checkpoint timeout chosen before dispatch from two measured303-second strict reads. The original deadline origin and24521344 consumed tokens were retained, with the28M cap unchanged and the approved23:00:48 deadline. At20:48 the actual model had added106 entities with0unknown. A real14-item uncertain/no-defect review produced `task.source_gap_visual_deferred`, `accepted:false`, and subsequent batches executed without replaying it. Three regions later awaited complete-window review. This proves the pending handoff only; no full-task acceptance or new DWG delivery is claimed.

One historical review called unlocatable tiny marks major defects and questioned a legal zero-height path centerline bound. Subsequent controlled read-only review allowed pending continuation; the original report remains. The Skill resource further distinguishes observation failure from an observed mismatch, warns against inferring CAD pixel positions from source-normalized coordinates without a printer mapping, and explains centerline bounds. This does not force a verdict or relax any program gate. Actual crop/plot files and report history are retained privately. New resource loading remains auditable by skill hashes.

Typecheck,596/596 tests and component smoke passed after the guidance update. These automated checks do not turn the still-running real drawing into a completed acceptance.

## Reusing current task facts

The actual trace also exposed avoidable MainAgent cursor0/diagnostic reads and one mixed-gap-group rejection before any Native dispatch. The main Skill now explicitly points to the already supplied Available worklist, current layer facts and exact group_id equality; it retains free choice of a legal group and reads when information is missing. Round renewal remains a Scheduler responsibility. This is a knowledge/cost improvement, not new execution authority or a hardcoded drawing sequence. After this text change, typecheck,596/596 tests and component smoke passed. Its real loading and subsequent tool choices remain in the ongoing trace; overall acceptance is still pending.

Main guidance now also suggests a single pending seed ID for a chosen gap group. The existing tested compiler expands its legal pending siblings; this avoids long copied ID arrays/mixed groups without fixing an execution order or changing admission. Main still chooses the group. Typecheck,610tests and component smoke pass after the text change. It is not a substitute for complete-window/global/DWG acceptance.

## Clarifying the MainAgent handoff

The actual attempt30 trace at22:23 showed a no-write MainAgent cycle spending146494 reported tokens on diagnostics, paging and a controlled review before the next cycle chose a legal source group. The exact runtime instruction still broadly routed committed-but-pending items to local review, despite the Skill distinguishing pending_complete_window. This is confirmed conflicting guidance, not proof every extra read was necessary. Available now exposes pending creation, independently bound deferred-window and unreviewed committed counts. The stable instruction explicitly assigns deferred-window release to Scheduler and reserves local review for outstanding batch checks. Program admission, review reuse, Native checks and completion gates are unchanged. The running legacy actor does not hot-load this assembly change; no real cost reduction or full acceptance is claimed from this edit.

At22:17 all224 protected original/evidence files had unchanged hashes. By22:24 the real drawing contained4071 confirmed entities,16 source items pending,0unknown and27770820 reported tokens; original budget origin and28M cap remained intact. New complete-window/global/DWG acceptance remains outstanding.

## Actual attempt30 safe budget pause

The run stopped before dispatching the next source group on TASK_TOKEN_BUDGET_EXCEEDED. Native drawing contained4082 entities,5 source items remained pending,0unknown. Original24521344 tokens plus3502536 actually reported in this attempt equals28023880; the final27077-token model request began below the cap and returned above it. No later model step occurred. One earlier child-timeout request has no returned usage and is separately retained as unknown billing, not declared free. Main reported2642984 and Vision859552 tokens this attempt.

Emergency save, distinct readonly P1 reopen and entity query passed. The853256-byte DWG hash iscc3589bdf918d7002de526fc859628b2d0b79f691f03dbae27012110a29ff77e. A separate320671ms raw strict Native read matched all4082 source IDs, every original3715 supported Native field by Handle except per-process ObjectID, Saved=true, stable file hash and unchanged active-document identity. No new Open/SaveAs/Activate/Close calls were made by that observer. This proves a saved recovery candidate, NOT whole-sheet acceptance:0/35 current complete windows accepted. Old local uncertainty/failure reports remain unchanged. All224 originally protected files and both saved parents remained unchanged.

The operator explicitly approved32M cumulative tokens and a48-hour duration from the ORIGINAL start (deadline2026-11-30 23:00:48 Shanghai), plus a new reviewed fork. Only the owned writer and fully saved owned AutoCAD were normally ended; no forced kill or extra Save, no other instance touched. A historical queued source-tool seed had never dispatched and had no Native history; it is retained in sealed evidence and recovery origin, not automatically replayed across owners. All five source IDs remain available for fresh Agent choice.

The private next-run driver also accepts separately reviewed cap-only amendments between paused passes on the SAME owner. Its guard checks identity, prior limits, original approval digest/start, exact consumed counter and monotonic approved caps; it edits no Native/state/counter.17 pure fixture assertions including15 invalid-amendment rejections passed and syntax checked; this is private regression infrastructure, not a shipped CLI command or a real same-owner amendment test. The new fork is in progress; further drawing/final acceptance is not yet claimed.
