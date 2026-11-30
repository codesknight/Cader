---
name: progressive-drawing
description: Plan and incrementally draw or reconstruct complex CAD drawings using bounded regions, shared anchors, local verification, evidence-driven repair and resumable progress. Grants no tools or execution authority.
---

# Progressive Drawing

## Current Cader bindings
The Harness selects this skill for large references or complex/staged drawing. Use only entries actually present in Available. `cader_submit_progressive_plan` declares scope/dependencies/shared anchors; `cader_split_progressive_region` refines an unexecuted region. `cader_quality_diagnostics` exposes task-scoped errors without reading private directories. `cader_finish_drawing_unit` requests regional checks, not task completion. `cader_review_cad_view` and mandatory Harness checks share eligible regional evidence.

Source observers submit an explicit normalized BASE-crop frame; the Harness performs crop-to-source and source-to-CAD transforms. Main CAD operations use the supplied shared CAD frame, never locally rescaled coordinates. An independently agreed geometric subset is a **partial draft**, with omitted content and topology still pending; `partial_verified` cannot satisfy complete source coverage. A Skill grants no execution rights.

## Activation
Use for complex reference redraw, multi-part CAD creation, dense drawings, explicit requests to draw in stages, or recovery from repeated whole-drawing analysis failures. For simple primitives, use the normal short workflow. For analysis-only requests, produce analysis artifacts without CAD writes. Apply across architectural, mechanical, electrical and general CAD tasks; load domain-specific knowledge only when needed.

## Operating principles
- Plan globally; resolve details locally; integrate and verify globally.
- Preserve user scope, source identity, target document identity, units and authorization. Do not modify a previous task's document by default.
- Never bypass Harness gates, approval, frozen-write barriers, or independent verification. A skill is guidance, not authority.
- Treat uncertainty as explicit data. Do not invent dimensions, symbols, topology or unreadable annotations. Pixel scale is not a physical unit without evidence.
- Prefer small evidence-backed batches to a single large response or patch.
- Automatically verify after each meaningful committed batch when authorized; do not wait for a user to request verification.
- Never claim completion from model text, a tool dispatch, or a partial artifact alone.

## Procedure
1. Identify task intent (analysis, fresh drawing, append, repair or resume). Inspect available capabilities and task state. Reuse an existing checkpoint only if source, scope and document identity match.
2. Read the overview once. Identify global bounds, shared geometry, coordinate transform, scale uncertainty, and candidate regions or semantic parts. Do not attempt exhaustive component recognition at this stage unless required by an existing gate.
3. Create a bounded task plan with region IDs, source bounding boxes, dependencies, shared anchors, intended outputs and local acceptance criteria. Use existing planning/persistence interfaces if available; otherwise retain a concise explicit plan and report that it is not durable. Consult `references/task-decomposition.md` when needed.
4. Establish an authorized isolated target document and shared frame. Check document identity and units before writes. If shared geometry is uncertain, defer dependent regions. Do not create a new document for analysis-only requests.
5. For each ready region, run the loop below. Parallelize read-only analysis only when supported; serialize writes to the same document unless the runtime explicitly guarantees safe transactions.
6. Integrate verified regions, reconcile overlaps and shared anchors, validate cross-region topology and global layout. Perform final independent checks, save and reopen when supported. Report draft/partial/unverified status when evidence is incomplete.

## Region execution loop
For MainAgent indexed construction, use the current Available worklist before requesting it again. When it already provides a suitable nonempty `recommended_ids` group and current Native/layer facts, you may directly choose a legal subset of that group for `cader_apply_source_batch`; fetching cursor0 again or generic diagnostics supplies no new source evidence. Read another page or diagnostics when information is actually missing or you deliberately choose a different group. For gap items, compare the complete `group_id` strings before submitting: ALL selected IDs must share exactly one group, even when several groups appear adjacent on the same page. Native/visual checks and all rejection gates still execute. A round-budget handoff belongs to Scheduler; it does not require a new plan or rediscovery of already supplied IDs.

When the runtime exposes `cader_source_worklist` / `cader_apply_source_batch`, use the frozen ID worklist rather than recounting the region. Choose spatially coherent IDs (the suggested subset is advisory), let Harness compile the original-pixel transform, and continue only pending/accepted items. Native/visual checks remain mandatory. A committed item awaiting verification is not a missing item to redraw. Use the controlled CAD review entry to check it. Unknown outcomes require reconciliation.

That pending-only rule applies to create mode. If Available explicitly offers `refine-source-path` during a failed-window correction pass, MainAgent may propose a bounded replacement for ONE confirmed path at a time. Use original-image pixels, top-left origin and y down; never rescale the defect crop or invent proof/approval. Matching the generated hypothesis does not prove fidelity to the source. Harness independently admits a new hypothesis and handles owned replacement. A pending known prefix must use its stored target and continue only remaining leaves. Several checked path batches/failed regions may share one repair pass; each still needs its own Native/visual checks. Unsupported semantic/block changes remain unresolved, not a reason to rebuild the whole drawing. All complete windows and final gates remain mandatory.

For additive residual groups whose `group_id` starts with `gap_`, choose IDs from exactly ONE group in one execution region per batch. Nearby groups still require separate bounded local checks; do not concatenate them merely to fill the tool's maximum capacity. `recommended_ids` already proposes a legal group; choose that group when suitable, or another single pending group. Harness expands pending siblings across pages, so manually listing nearby groups is unnecessary. A pre-dispatch group rejection is an argument-selection error, not a missing CAD capability or a reason to retry the same IDs. These instructions describe the existing execution gate and grant no permission or acceptance.

For a gap group, prefer submitting ONE pending seed ID from the group you choose. The existing compiler expands its remaining siblings within the current capacity, including siblings outside the displayed page; you do not need to transcribe the complete recommendation list. Choosing a different seed/group remains your decision. This avoids mixing neighboring groups or copying long ID lists and still uses exactly the same source, Native, permission, budget and visual gates. Regular non-gap text/path work follows its actual grouping and tool schema.

Create mode uses pending/accepted IDs. If the actual schema offers `mode: refine-text-layout`, known source TEXT may instead be locally fitted to independently measured original ink bounds. OCR detection rectangles contain padding and are not glyph extents. Select the supplied source-ID candidates; never invent coordinates or rewrite their literal text. This mode preserves entity identity, uses the normal Patch admission/permission/serial writer, and hands back to Scheduler after batch checks. Already aligned text is not a reason to repeat an edit.

For reviewed restores, `awaiting_region_review` means fresh Native preparation only. Harness may certify restored content through NEW complete paired source/CAD windows rather than asking a worker to name every tiny stroke again. A window may expose only a Native catalog count/hash: empty `checked_entity_ids` then means no individual-ID pixel claim, not an empty drawing. All visible source content, global checks and saved-DWG verification remain required.

Prefer meaningful `group_id` neighborhoods. Harness fills pending sibling IDs across pages within the actual Patch capacity; oversized groups continue in bounded batches and their remainder stays pending. Primitive checkpoints never certify a complete label/group/region. A recommended subset can include siblings outside the first displayed page. Continuous source strokes may be assembled into a native path by traversing existing edges; this must not bridge whitespace. Independent source raster support proves only the proposed centerline exists, not its function, width appearance or complete source coverage. Native readback, actual rendered-batch review and final graphical connectivity/residual checks remain separate. Literal TEXT proposals still require actual-pixel reading and bounded local re-observation. Compact model receipts reference the authoritative private operation/source/visual evidence; do not reconstruct a detailed receipt from memory.

The local line-art index separates graphic reproduction from engineering interpretation. Isolated OCR glyphs or stacked typesetting may remain editable native paths instead of guessed TEXT. This preserves source appearance but does not prove a recovered literal, netlist, BOM or functional design. Explicit semantic tasks keep their semantic gates. Whole-image residual checks and final independent visual acceptance are still required; completing the candidate list alone is insufficient.

- OBSERVE: inspect original-resolution crops with source-coordinate mapping; reuse prior observations; identify unresolved details.
- PLAN: make a bounded patch or operation batch, with expected entities/relations and affected scope. Validate geometry, dependencies, target and authorization.
- ACT: use only actual registered and authorized CAD tools. If a region-level write is not permitted, continue useful authorized analysis or request runtime recovery; do not pretend to have drawn.
- VERIFY: query actual entities and capture the drawn region. Compare to independent source evidence, including geometry, labels, connectivity when relevant, and visual appearance. Tool success alone is insufficient.
- REPAIR: use concrete discrepancy feedback to make a minimal correction, then verify again. Preserve previously verified unrelated regions.
- CHECKPOINT: persist accepted observations, operation outcomes, verification evidence and remaining work through available trusted interfaces. Consult `references/checkpoint-and-recovery.md`.

For scoped source observation/OCR, read `references/source-observation.md`; global planning guidance is not an instruction to inventory the whole drawing in a worker.

For Cader partial drafts, Harness compiles acceptance from independently agreed traces; do not invent a broader checklist. Scoped analysis uses the declared BASE frame; indexed label OCR does not relocate labels. During visual review follow the supplied entity-bound scope and actual native closeups; see `references/verification-and-repair.md`.

## Failure handling
Do not repeat identical failed submissions without new evidence or changed inputs. For a repeated failure, obtain sanitized diagnostics, inspect schema and scope, then split the region or switch analysis strategy. If feedback is inaccessible, report the exact error and missing diagnostic interface. Do not guess validator requirements. If a global gate blocks local execution, preserve useful analysis and report the runtime limitation; do not bypass it or claim partial CAD success. Unknown write outcomes require authoritative reconciliation before any retry. Never replay confirmed writes. Stop automatic retries when budget is exhausted or progress cannot be demonstrated. Ask the user only for essential ambiguity, authorization or unrecoverable external dependencies.

## Verification and delivery
Consult `references/verification-and-repair.md`. Distinguish planned, analyzed, written, verified and delivered states. Give the user verified progress, remaining regions, uncertainties and artifact paths actually returned by tools. If final acceptance fails, retain the draft and state why. Do not present an unverified engineering reconstruction as a construction-ready drawing.

When Available offers `cader_source_label_group` and `refine-source-label`, a broken label traced as many path fragments may be repaired as native TEXT. Use a reported source defect to select one bounded complete label box anchored to its owned paths inside the parent perception window, request the complete owned ID group, then propose its exact literal and orientation through the controlled source batch. Two independent source readers must verify the literal and that every retired path belongs exclusively to that label. A diagram line, symbol or uncertain unit must not be removed. A retained pending label proposal is continued exactly; never recreate its acknowledged TEXT or redeletions. The Harness archives old hypotheses and receipts, builds a new immutable index, and requires fresh batch, window, global and DWG checks. This is neither a request to rebuild the whole sheet nor permission supplied by this Skill.
