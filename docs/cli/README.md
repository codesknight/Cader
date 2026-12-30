# Cader CLI User Guide

## P3.97 (2026-12-29) · Review an unassigned pad and a remote crossing between nets

Prepare the original Hothouse `.sch` and `.brd` using the [registered edition and example](../../benchmark/README.md#p397-远端异网交叉与板侧图例). From the repository root, run `node benchmark/eagle_power_agent.mjs --help`. This campaign takes exactly two SHA-256 digests in 64 lowercase hex digits each, schematic first and board second. Omit the damaged copy and any PDF.

```text
node benchmark/eagle_power_agent.mjs p397-20261229 <schematic-sha256> <board-sha256>
```

1. For `next=review_unassigned_pad_touch`, inspect `supply_peer.traces`. A rectangular pad has no pin mapping or signal assignment. Its bounding box touches that of a shared ground pad on the same component and layer. Compare the footprint with manufacturing records for this revision.
2. Separately, check `supply_peer.schematic`. Two leads on different nets cross without a junction mark and run to distinct pins of one component. Only the supply pin has a corresponding trace endpoint on the board. The layer 16 check compares projected pad centers with the polygon formed by joining its vertices with straight chords. It cannot establish copper fill or continuity. Follow `review_tasks` to compare the arm groups, board legends and records for the same revision.
3. Exit 0 still reports `needs_evidence` and `mapping=refused`. On exit 1 with `unverified`, check the revision, file locations and digests. Wrong argument counts, malformed digests or duplicate digests return exit 2. The deterministic DSH review runs without CAD or paid models and grants no repair or sign-off authority.

## P3.96 (2026-12-29) · Check label clearance and remote supply on switch 35

From the repository root, run `node benchmark/eagle_agent.mjs --help`. Read-only review covers cases 9 through 35. Case 35 uses the same schematic and board as 34 with two labels repositioned. Use [the projections, plan and eight receipts for 35](../../benchmark/README.md#p396-五向开关净距与独立四臂诊断). Replace the placeholders with the last directory name of the repair run and the repaired DWG's SHA-256 digest in 64 lowercase hex digits, both from the repair receipt.

```text
node benchmark/eagle_agent.mjs p396-20261229 35 <fixed-run-id> <fixed-dwg-sha256>
```

- For `next=check_label_clearance`, inspect `switch_tee.contacts`. The labels do not cross or touch the outlines on any of the four proofs. The printed gaps for S1's GND pad label and the JP1 reference are 1.26 and 1.32 pt. The fields `ground_pad_gap_mpt` and `connector_name_gap_mpt` report 1260 and 1320 in thousandths of a point. Case 34 retains its two crossings and `review_text_crossings`.
- Follow `review_tasks` to trace the remote supply, both tees and six repaired endpoints. The repair restored 14 pad pairs. For the separate central four-arm trial in `supply_cross`, use `compare_supply_partitions` and `check_secondary_forks` to review the arm groups and two secondary branches. Two groupings match the local pads. Including the remote pad leaves one. The status `bounded_candidate_only` applies only to the tested candidates.
- The deterministic DSH stream runs without AutoCAD or a paid model. A `scoped_match` grants no write access, release approval or electrical sign-off. On exit 1 with `unverified`, check the campaign, repaired copy and receipts before taking further action. Do not replay writes. Invalid arguments or an out-of-range case return exit 2.

## P3.95 (2026-12-29) · Check two tees and text crossings on switch 34

From the repository root, run `node benchmark/eagle_agent.mjs --help` for the registered case range. Use `node benchmark/eagle_agent.mjs p395-20261229 34 <fixed-run-id> <fixed-dwg-sha256>` with the final directory name of the repair run and the 64 lowercase hex digits of the repaired DWG digest. Keep the matching schematic, board, projections and [eight local receipts](../../benchmark/README.md#p395-五向开关副本核验) together. This read-only check uses a deterministic DSH stream. It calls neither AutoCAD nor a paid model.

- Start with `review_text_crossings`. In `switch_tee.contacts`, check the switch ground pad text against its left outline and the connector name against its bottom outline. Six pairs of segments cross at these two labels. Check the remote supply, both tees, all six endpoints and the central four-way junction. Then compare the mirrored labels and printed strokes.
- `scoped_match` applies to the recorded repair. Both crossings remain on all four proofs and require human review. The check grants no write access, release approval or electrical sign-off. Case 33 has a separate campaign despite having six edits too.
- On exit 1 with `unverified`, check the campaign, repaired file and receipt chain. Avoid replaying any writes. Malformed arguments or an unregistered case number return exit 2.

## P3.94 (2026-12-29) · Trace three sides of a frame and compare printed supply labels

Run `/drawing --terminal-plan "sheet.dxf"` or `/drawing --terminal-review "sheet.dxf"` in an interactive session. A path can run east, south and west from the upper lead of a labelled group to the original east arm. Follow `check_frame_side_paths` to review its corners, line properties and junction legend. Only the near ends of other arms at the three new corners are covered.

- `terminal_followup.group_frame_side_paths` counts qualifying paths. `group_frame_side_steps` includes the final step on each path, which traverses the original east arm in reverse.
- `group_frame_side_arms` counts the other arms at those new corners. If these counts are absent, inspect the original drawing. Geometry cannot establish a short or electrical continuity.

Prepare the Boron schematic, board and author's schematic PDF using the [registered edition and example](../../benchmark/README.md#p394-供电标注与样式依赖). Run `node benchmark/eagle_power_agent.mjs p394-20261229 <schematic-sha256> <board-sha256> <publication-sha256>` from the repository root. Check `supply_print` for comparisons with the explicit net and default name. Follow `review_excluded_supply_symbols` to inspect boundary crossings and mirroring, then `confirm_supply_intent` to check the design intent. The read-only result remains `needs_evidence`. The earlier two-file command remains available.

## P3.93 (2026-12-29) · Review device labels on north arms and power discrepancies

Run `/drawing --terminal-plan "sheet.dxf"` or `/drawing --terminal-review "sheet.dxf"` in an interactive session. The optional `terminal_followup.group_frame_north_labels` counts groups at the far end of a north arm outside the frame. Both point markers, original fields, label, endpoints and an existing block definition must agree. Coverage is local. If the count is absent, check the original drawing. Use `check_frame_north_labels` to consult the equipment register. Identical text cannot establish equipment identity, cable core assignment or continuity.

Follow the [file list and examples](../../benchmark/README.md#p393-异名供电与局部地线). From the repository root run `node benchmark/eagle_power_agent.mjs p393-20261229 <schematic-sha256> <board-sha256> [publication-sha256]`.

- Boron requires exactly two files. Follow `check_supply_value_override` to compare the instance value with the default pin name and explicit net.
- TOS100-Shield requires all three files. Check the shared supply first, then follow `compare_shifted_ground_sites` and `verify_printed_pin_order` to review local positions and pin order.

Both reviews retain `needs_evidence` and provide no edit.

## P3.92 (2026-12-29) · Check four-arm junctions outside a frame and locate a single pad

In an interactive session run `/drawing --terminal-plan "sheet.dxf"` or `/drawing --terminal-review "sheet.dxf"`. For each blank-title frame, the following counts appear only if every identified top-edge lead can be followed to a four-arm junction under the same rules.

- `terminal_followup.group_frame_outer_junctions` counts the junctions. `group_frame_outer_steps` counts the path segments after each initial lead.
- `group_frame_outer_reused` counts north arms already seen as leads on independent block instances. Count each line only once. Follow `check_frame_outer_junctions` to compare the alternating properties, four endpoints and junction legend. Missing counts leave the question open. The check stops at the junction. It provides no edit or inference of continuity.

After [preparing the registered edition](../../benchmark/README.md#p392-位置图与供电分支), run `node benchmark/eagle_power_agent.mjs p392-20261229 <schematic-sha256> <board-sha256> <publication-sha256>` from the repository root. Only the three registered uClouds files qualify. Check the board-only contact first. Use `compare_pin_one_orientation` to check pin 1 and mirroring, then `check_unmatched_ground_pads` to inspect the ground pads without matching trace endpoints. The read-only plan remains `needs_evidence`. The assembly map cannot establish continuity. The earlier two-file command remains available.

## P3.91 (2026-12-29) · Review multi-sheet power contacts and two tees

Prepare the [registered editions](../../benchmark/README.md#p391-多页触点与双三臂复核) first. Both read-only benchmark commands run from the repository root using a local deterministic model.

- `node benchmark/eagle_power_agent.mjs p391-20261229 <schematic-sha256> <board-sha256>` checks either SOM revision or the four-sheet uClouds pair. For `check_single_contact_signals`, inspect the board-only contact, then verify rotation and mirroring. For `check_cross_page_labels`, compare repeated net names and label-only segments. Matching explicit contacts leaves the single-sheet restriction in place.
- `node benchmark/eagle_agent.mjs p391-20261229 33 <fixed-run-id> <fixed-dwg-sha256>` checks eight existing receipts for case 33. Start with `check_both_tees`, then review six endpoints, branch membership and printed paths. The result applies only to that copy and those proofs. Neither command launches CAD, edits a drawing or grants engineering sign-off.

## P3.90 (2026-12-29) · Distinguish a frame edge from a lead

Use `/drawing --terminal-review "sheet.dxf"` or `/drawing --terminal-plan "sheet.dxf"`. A marked point on a lead may also lie along the top edge of a rectangular frame. If at least two such contacts can be checked together and the title is blank, `terminal_followup.group_frame_contacts` counts the frames and `group_frame_symbols` counts the block instances. These contacts stay separate from `group_symbol_pairs`.

Follow `check_group_frame_contacts` to distinguish the frame from the leads using the legend. Check missing equipment identifiers against the register. Matching blank titles do not identify a device. Only the top edge was checked for these contacts. The plan remains `needs_evidence`, with no edit or inference of continuity.

## P3.89 (2026-12-29) · Review both ends of a block

Run `/drawing --terminal-plan "sheet.dxf"` or `/drawing --terminal-review "sheet.dxf"`. If a group contains a simple block and two side marks, Cader checks each mark against a line end inside that block instance and a separate lead outside it. `terminal_followup.group_symbol_pairs` counts complete instances. Two ends of a single line in one instance count as one pair. The private report keeps the original start and end labels for each line.

Follow `check_group_symbol_pairs` to compare the symbol with the legend and device records. If `group_symbol_unverified` appears, use `check_device_source` to check the source and group membership. Both results keep the plan at `needs_evidence`, even without a terminal row. Neither establishes wire numbers, core assignments or continuity. No edits are offered.

## P3.88 (2026-12-29) · Compare the next junction along each axis

With `/drawing --terminal-plan "sheet.dxf"` or `/drawing --terminal-review "sheet.dxf"`, look for `compare_group_forward_fills` after `check_group_crossing_symbols`. It appears only when all three secondary intersections have a verified straight continuation through two further segments on each axis. Compare the resulting three-way and four-way junctions with the drawing legend.

`terminal_followup.group_forward_stops` counts these junctions. `group_forward_fills` counts matching circular fills and `group_forward_three_arms` counts three-way junctions. Both counts may be zero. The private `separate_branch.secondary.forward.stops` list follows the secondary intersection order. These observations leave the original gap open and authorize no edits or electrical conclusions.

## P3.87 (2026-12-29) · Compare symbols at successive intersections

In `/drawing --terminal-plan "sheet.dxf"` and `/drawing --terminal-review "sheet.dxf"`, `check_group_crossing_symbols` asks you to compare a filled four-way intersection with further intersections reached along its three outgoing arms. All three paths must pass the geometric checks. No matching circular fill was observed at the later intersections. Check the drawing legend and terminal records before interpreting them.

`terminal_followup.group_secondary_crossings` counts the later intersections. `group_secondary_lines` totals only the new segments between them and the original arms. It excludes those arms and the three additional arms at each destination. The private `separate_branch.secondary.crossings` list follows the parent arm order. The original gap remains open for review. Missing fill alone cannot establish an open circuit or authorize an edit.

## P3.86 (2026-12-29) · Review a separate branch across a gap

With `/drawing --terminal-plan "sheet.dxf"` or `/drawing --terminal-review "sheet.dxf"`, look for `check_group_branch_legend`. This task compares a circular solid fill at a four-way intersection with the drawing legend. The near lead still stops at the gap. A second trace starts on the opposite line and follows exact endpoints independently.

`terminal_followup.group_separate_branches` counts these intersections. `group_separate_lines` counts the approach segments, including the opposite line once per branch and excluding the three remaining arms. The private report lists the extra segments, arms and fill in `group_point_conflicts[].other_trace.separate_branch`. The evidence establishes neither electrical continuity nor a wire number. No join or edit is authorized.

## P3.85 (2026-12-29) · Trace the other lead without crossing a gap

Run `/drawing --terminal-plan "sheet.dxf"` or `/drawing --terminal-review "sheet.dxf"`. For an unresolved two-position label, `terminal_followup.group_conflict_traces` counts opposite leads that stop just short of a perpendicular line. `group_conflict_spans` totals the intervening runs where the line properties change and return to the previous values. These fields appear together only when the chain can be checked.

Follow `check_group_trace_gaps` to compare the original coordinates and wire numbers at both ends. In the private report, `group_point_conflicts[].other_trace.near_line` identifies the line across the gap. The trace stops before it. A tiny separation can vary between DXF encodings. It establishes neither continuity nor permission to join the lines.

## P3.84 (2026-12-29) · Review two positions with the same device and terminal number

Run `/drawing --terminal-plan "sheet.dxf"` or `/drawing --terminal-review "sheet.dxf"`. An unresolved label may lie beside a lead in a group where two points share a device code and terminal number but differ in position fields. `terminal_followup.group_point_conflicts` counts such labels once each. They remain in `group_unmatched_texts`. The count is omitted without sufficient evidence. Existing terminal counts stay unchanged.

Follow `check_group_point_conflicts` to compare both positions with the device register and core records for the same revision. The private `group_point_conflicts[].positions` list retains both candidates. `near_point` indicates the side near the label and `step_line` identifies its continuation. Proximity cannot determine ownership, verify continuity or authorize an edit.

## P3.83 (2026-12-29) · Compare repeated labels across groups

Run `/drawing --terminal-plan "sheet.dxf"` or `/drawing --terminal-review "sheet.dxf"`. When the same text occurs near first leads in at least two groups and all occurrences can be checked, `terminal_followup.group_text_repeats` counts distinct repeated labels. `group_additional_lead_texts` counts additional first-lead observations at points with a different end label. `group_unmatched_texts` counts occurrences without a unique match. Earlier lead and end counts retain their meaning.

Use `compare_group_text_repeats` to check each occurrence against records for the same revision. The private report lists existing first-lead references under `group_text_repeats[].anchors`, new observations under `additional` and unresolved text under `unmatched`. All three counts are omitted when evidence is insufficient. Repeated wording cannot establish wire numbers, core identity, continuity or edit permission.

## P3.82 (2026-12-29) · Review text near a lead and other lines

Use `/drawing --terminal-plan "sheet.dxf"` or `/drawing --terminal-review "sheet.dxf"`. When a nearby text anchor is also close to the interior of another verified middle segment, `terminal_followup.group_text_interiors` counts that observation. It is a subset of `group_text_ends`. The private `continuation.far_end.interior_line` references the other segment.

For straight continuations without a qualifying end label, `group_lead_text_ends` counts text anchors alongside the first lead. `group_repeated_lead_text_ends` counts the subset with repeated wording. Both fields are absent if there is no such observation. Private details are in `continuation.far_end.lead_text`. Follow `check_group_text_context` to compare competing lines and verify the intended label using the original drawing and wire schedule. These counts provide no wire assignment, electrical verification or edit permission.

## P3.81 (2026-12-29) · Check nearby text before assigning a wire number

Use `/drawing --terminal-plan "sheet.dxf"` or `/drawing --terminal-review "sheet.dxf"`. For stopped leads with no further LINE contact, the reader checks the position and orientation of nearby TEXT. When evidence is available, `terminal_followup.group_text_ends` counts qualifying ends and `group_text_anchors` counts distinct TEXT entities. Among those ends, `group_repeated_text_ends` counts ones whose literal text occurs more than once in model space. `group_shared_text_ends` counts ends near a TEXT entity shared with another lead. An end may belong to both sets. The four fields are omitted when no observation qualifies.

Follow `check_group_text_anchors` to compare placement and the wire schedule for that drawing revision. Private evidence is in `continuation.far_end.nearby_text`. Proximity cannot establish a wire number, continuity or core assignment. This task grants no edit permission.

## P3.80 (2026-12-29) · Review a change in line properties

Use `/drawing --terminal-plan "sheet.dxf"` or `/drawing --terminal-review "sheet.dxf"`. For some ends counted in `group_far_ends.profile_change`, the line style and extended data on the two sides of a different middle segment match. The optional `terminal_followup.group_profile_spans` counts these observations. Its subset `group_transverse_spans` counts middle segments where two opposing perpendicular arms end at the same interior point. The latter can be zero. Both counts are omitted if no span qualifies.

Follow `check_group_profile_spans` to compare junction symbols, the source drawing and the wire schedule. The private record is `continuation.far_end.profile_span`. These observations cannot determine continuity, assign a wire number or authorize an edit.

## P3.79 (2026-12-29) · Check a filled circle at a branch

Run `/drawing --terminal-plan "sheet.dxf"` or `/drawing --terminal-review "sheet.dxf"`. An optional `terminal_followup.group_round_fills` counts multiple-line ends where three or four distinct arms share the center of a solid circular HATCH on another layer. The private observation is `continuation.far_end.round_fill`. Each one is already in `group_far_ends.multiple`.

Follow `compare_group_fill_legend` to check the symbol against the same edition of the legend and the terminal records. This observation cannot confirm an electrical junction or authorize a change. If the count is absent, the symbol remains unverified.

## P3.78 (2026-12-29) · Inspect the far end of the second segment

Use `/drawing --terminal-plan "sheet.dxf"` or `/drawing --terminal-review "sheet.dxf"`. When `terminal_followup.group_far_ends` is present, every traced second segment has a local `continuation.far_end` observation. The six counts cover all `group_line_steps` exactly once.

- `no_line` means no other model-space LINE was found at this end. `multiple` means two or more candidates.
- `near` records a nearby line. `group` marks a group endpoint. `profile_change` flags a change in extended data along a straight lead. Check `other` cases individually.

Follow `check_group_far_ends` on the original drawing. A missing LINE does not prove an open circuit. Wire identity and continuity need independent evidence. This review cannot authorize edits.

For a failed native read, `dwg-read/identity-check/presence.json` may bind a private trace of group 2 filters. Compare it with normal references offline. A filter miss cannot establish a missing block name or identify the target block.

## P3.77 (2026-12-29) · Check the next segment of a grouped lead

Use `/drawing --terminal-plan "sheet.dxf"` or `/drawing --terminal-review "sheet.dxf"`. When a grouped terminal lead has a unique continuation, `terminal_followup.group_line_steps` counts the leads and `group_line_elbows` counts right-angle turns among them. On straight continuations, `adjacent_group_steps` flags how many joints differ by one floating-point step. This count is separate from `adjacent_group_ends` at the device. The same lead can contribute to both counts. The local review includes a `continuation` on each eligible row.

Follow `check_group_leads` to check these joints and any later branches on the drawing. Only the next model-space LINE is considered. The two segments must have matching layer, style and three supported settings in XDATA. Those settings do not identify a wire. Missing or ambiguous continuations remain unresolved. The checklist grants no edit permission.

After a failed DWG read, `dwg-read/identity-check/origin.json` can record whether fixed coordinate tests agree with a small region around the origin. The optional `paper-names.json` binds a private transcript for offline comparison against paper-space controls. Neither file establishes an exact point, a target block or a successful read.

## P3.76 (2026-12-29) · Review grouped terminals

Use `/drawing --terminal-plan "sheet.dxf"` or `/drawing --terminal-review "sheet.dxf"`. For eligible drawings with device and port data in XDATA, `terminal_followup.grouped_terminal_ends` counts verified associations between a labelled terminal point and a line end. `terminal_device_groups` counts distinct drawing groups. The reader cross-checks the original GROUP members, reverse links, visible labels, device stroke and external line. Ambiguous or incomplete associations are omitted.

When present, `adjacent_group_ends` counts the subset where one coordinate differs by a single floating-point step. These rows carry `adjacent_coordinate: true` in the local review. Check them against the original. Use `check_group_terminals` to compare the group and terminal labels with the device register and independent wire schedule. If `group_terminal_unverified` appears, check the source DXF first. Neither outcome authorizes a repair or verifies a wire number, electrical continuity or cable core.

After a failed DWG read, an optional local `dwg-read/identity-check/bands.json` records how many references gave consistent results in calibrated X and Y selection tests. The counts do not establish insertion points or block definitions. The failed command still exits with code 1.

## P3.75 (2026-12-29) · Follow a device lead to its far end

Run `/drawing --terminal-plan "sheet.dxf"` or `/drawing --terminal-review "sheet.dxf"`. When an eligible device lead meets a single perpendicular model-space line on the same layer and both explicitly reference the same wire label, `terminal_followup.device_wire_contacts` counts the observed far ends. The two counts `wire_interior_contacts` and `wire_endpoint_contacts` split the total by position on the other line. Several leads can touch one line. A missing count leaves the contact unknown.

Use `check_wire_contacts` to check the location and junction symbol against the source. The reader currently checks horizontal leads and vertical LINE entities. It omits ambiguous, unsupported or unverified contacts. Geometry alone cannot establish continuity or core ownership. The plan remains read-only.

A failed DWG read can also produce a local `dwg-read/identity-check/model-names.json`. It extends the default-layer name check across model-space layers. A zero match covers only calibrated names. Untested names and block ownership remain unresolved.

## P3.74 (2026-12-29) · Check device evidence against the original DXF

Both `/drawing --terminal-review "sheet.dxf"` and `/drawing --terminal-plan "sheet.dxf"` check device clues against the original records. A reader can silently reassign a misplaced attribute when opening a drawing. If the block, attribute owner or lead geometry cannot be confirmed, the report withholds the affected device evidence. When `terminal_followup.device_evidence_unverified` is true, begin with `check_device_source`. Compare the original block definitions, attribute owners and line endpoints, obtain a fresh export and repeat the diagnosis. The plan stays at `needs_evidence` even if there are no multi-lead markers. It cannot authorize edits.

Certain failed DWG reads can leave an optional local `dwg-read/identity-check/names.json` with counts from paired block name filters. A zero match applies only to names tested with model-space controls on the default layer. It cannot identify a missing block, establish a complete read or justify retrying an operation.

## P3.73 (2026-12-29) · Shared wire references and duplicate labels

Run `/drawing --terminal-plan "sheet.dxf"`. For explicit links between device terminals and wire labels, `terminal_followup` distinguishes two checks.

- `shared_wire_targets` counts label instances referenced by at least two terminal records. `shared_wire_links` counts the affected records. Trace each line and terminal to that instance.
- `repeated_wire_labels` counts records whose label text appears more than once. Check the individual instances separately. The record counts can overlap, so do not add them.
- Two records pointing to one label with unique text give 1, 2 and 0 respectively. Only the shared reference check is added in this example. Keep the checks for both endpoints and measured continuity. These observations grant no write permission.

## P3.72 (2026-12-28) · Device terminals and wire labels

Run `/drawing --terminal-plan "sheet.dxf"` locally. An explicit reference from a terminal to a line and a wire label can produce a checklist even without multi-lead markers.

- `terminal_followup.device_wire_links` counts references with a visible terminal label, one matching line endpoint and an explicit wire pointer. Only horizontal X4TERM01 and X1TERM02 locators are supported. Locator values cannot supply missing terminal numbers.
- `repeated_wire_labels` counts links whose wire label occurs more than once. Matching text does not establish core ownership. Check the device register, both endpoints and measured continuity for this drawing revision. The plan stays at `needs_evidence` with no executable edits.
- When a DWG import fails, the private `dwg-read/identity-check/selection.json` may contain type, layer and intersection checks. Each filter needs positive and negative controls on readable entities. A matching reference still lacks a verified block target and position. Preserve the failed import receipt for review. Do not retry automatically.

## P3.71 (2026-12-28) · Tapered strokes and repair review

Use `/drawing --terminal-plan "sheet.dxf"` to inspect lead contacts locally. On Windows with AutoCAD, check a fresh DWG copy with `pnpm live-smoke --engineering "copy.dwg" --authorize-write --terminal-review`.

- Optional `terminal_followup.tapered_overlays` counts repeated tapered strokes at withheld contacts. Check the symbol legend and device register. These observations establish neither equipment identity nor electrical continuity. A contact stays on the review list.
- During an independent check of unreadable references, Cader can test a fixed set of native properties against readable blocks first. The private `dwg-read/identity-check/properties.json` can record a missing function binding or a failed control. Skipped properties remain unknown. The import still exits 1.
- The [offline repair benchmark](../../benchmark/README.md#p371-大板图与-agent-复检) exercises a single read-only Agent tool with existing local receipts and a deterministic model stream. A scoped match requires the fixed copy, rollback, independent reference and four complete prints. It provides no permission to edit or sign off.

## P3.70 (2026-12-28) · Cross-check unreadable references

On Windows with AutoCAD, use a fresh copy for a local review.

```powershell
pnpm live-smoke --engineering "review.dwg" --authorize-write --terminal-review
```

- If an export stops at a model-space INSERT, the local review can run one extra read-only scan on another private copy. This requires a no-fix audit, a confirmed interrupted reference and 2–64 paired unreadable objects matching the audit count. No earlier run or external file supplies the targets.
- On exit 1, `native_truncation.audited_references` gives the number of invalid references matched individually to both enumerations. For example, 5 means five identified references. It cannot establish the missing geometry or the total number of drawing errors. This optional count is omitted when either scan lacks evidence. Private details stay under `dwg-read/identity-check/`. No retry, save or repair follows.
- For an unnamed block, `block_index.members` and `types` include only direct members, now including POINT. Optional `linked` counts INSERT groups, attached ATTRIB rows and SEQEND markers separately. A verified difference in SEQEND ownership between the original stream and the in-memory reader is recorded in `linked.seqend_owner`. The index remains read-only. Empty definitions and unsupported dependencies can still block import.

## P3.69 (2026-12-28) · Read-only indexing of an unnamed block

A normal import, `--terminal-review` or `--terminal-plan` checks for unnamed block contents omitted by the layout reader. Try `/drawing --terminal-plan "sheet.dxf"` in a session. For a new DWG working copy on Windows with AutoCAD, run the following command.

```powershell
pnpm live-smoke --engineering "sheet.dwg" --authorize-write --terminal-plan
```

- For a single unreferenced unnamed block, Cader can index supported members in memory after matching the raw table entry, boundaries, object identities, types and owners. The DXF stays byte-for-byte intact. `sheets[0].route.block_index` reports counts by type and in total. Both `complete_database` and `write_authorized` are `false`.
- Model-space follow-up tasks remain available locally. Terminal planning stops at `needs_evidence` without executable edits. Editing, saving a DWG, network acceptance and proof plotting are blocked. Check the original definition and references against the same revision. Ambiguous or unsupported cases still fail import.
- Some DWG exports end prematurely at a block reference in the entities section. A standalone `--terminal-review` may leave `dwg-read/model-only/entity-identity.json` in the failed run. It checks unreadable positions in the same native process, the interrupted reference and the read-only audit. Count audit errors, matched unreadable pairs and confirmed identifiers separately. Exit 1 and no automatic retry still apply.

## P3.68 (2026-12-28) · Follow up on multiple leads and interrupted DWG exports

Use `/drawing --terminal-plan "sheet.dxf"` in a session to see what to verify before a repair. For a DWG copy on Windows with AutoCAD, run the following command.

```powershell
pnpm live-smoke --engineering "sheet.dwg" --authorize-write --terminal-plan
```

- A successful `--terminal-review` or `--terminal-plan` can include `sheets[0].route.terminal_followup`. It lists counts and ordered checks for markers with multiple leads. Check stopped paths, match repeated side strokes to the same revision's legend, compare device clues to the register where applicable, then verify both ends and the measured continuity record. Run the diagnosis again after resolving the evidence. A plan with `needs_evidence` has no edits to apply.
- In the private `terminal-review.json`, `lateral_pair.line_context` examines visible planar LINE geometry around the circle, diameter and vertical paths. `review` flags events. `observed` and absence of this optional evidence give no clearance. The checklist stays local even with `--explain`.
- If a separate DWG `--terminal-review` fails, `native_truncation` may pinpoint an INSERT in BLOCKS or ENTITIES even when the model count cannot be verified. The name and insertion point are missing from the export. Loss in the source remains unverified. The survey covers selected entity types across layouts. See `dwg-read/truncation.json` and, if present, `dwg-read/model-only/entity-slots.json` in that run. Do not add unreadable counts from two scans or infer damaged objects from them. Exit 1, no automatic retry and no repair still apply.
- Cader omits `native_truncation` when it cannot establish the physical owner of an entity in the preceding records or when a child chain is incomplete. Group 330 can also refer to a reactor or a counted HATCH boundary source. Keep the existing export and receipts for review. A missing location gives no evidence of a valid block target.
- During terminal review of a truncated export, a block probe needs a verified prefix and unchanged diagnostic receipts. Conflicting block records, layout links or names on a complete INSERT can prevent the probe. An independent model-space observation may still be available. A reverse reference cannot supply the missing block name on the interrupted INSERT. Preserve the failed run for review. In a full supported AUDIT transcript the mode, reply, individual diagnostics and totals must agree. A conflicting transcript cannot confirm a block target. Keep the audit log with the failed export.
- On a full DWG readback, Cader matches the surveyed core entity types and handles to direct members of model space and all paper layouts, including inactive ones. A missing entry or a block member reported as a top-level entity fails verification. Linked attributes are checked separately. Two empty sets show only that no direct core entities were observed. The survey has no layout IDs or geometry. It cannot detect two objects of the same type trading layouts. Keep the original run for reconciliation if a save is unconfirmed.

## P3.67 (2026-12-28) · Partial diagnostics after a DWG import failure

Run `/drawing --terminal-review "sheet.dwg"` in a session or use the PowerShell command below. This requires Windows AutoCAD and permission to create the current working copy.

```powershell
pnpm live-smoke --engineering "sheet.dwg" --authorize-write --terminal-review
```

A truncated export still exits with code 1, `ENGINEERING_UNVERIFIED`, `ok: false` and `retry: false`. Do not replay the request. The optional `native_failure` field requires corroborating evidence from this run, including the source, both model enumerations and the incomplete export. The interactive command shows verified counts. Even with `--explain`, it does not send this failure to a model.

- `partial_model` confirms only the main model entities in `model.main_entities` and the core subset in `model.survey_core`. Block references remain unverified.
- `partial_model_and_block_audit` adds `blocks`. Inspect `invalid_reference_ids`, `unreadable_slots`, and `reachable_model_roots` and `reachable_paper_roots` traced via readable references. Invalid identifiers and unreadable slots are separate observations. Do not add them or infer a count of visible missing graphics.
- Check `dwg-read/model-only/summary.json` in the failed run. Insufficient evidence leaves the original failure. Partial observations do not produce a plan, grant write access, verify printing or establish sign-off. Obtain an intact source for the same drawing and revision.
- On a successful review, `multi_stem_paths[].lateral_pair` in `terminal-review.json` may describe repeated pairs of lateral paths, peer counts and an optional internal `diameter_line`. This evidence covers geometry only. It cannot establish device identity, core ownership or electrical continuity.

## P3.66 (2026-12-28) · Verify terminal repairs and rollbacks

After confirmation, `/drawing --apply-terminal-plan` and `/drawing --undo-terminal` automatically check the published copy. Each operation uses the existing readback of its new working copy and makes no online model call. The source, edits, marker, lead, endpoint side and fault class must match the approved plan.

In batch mode, combine `--terminal-check` with `--edits`. Set `$edits` to the reviewed workspace path of `terminal-edits.json`. Use the output of one successful repair and its matching `rollback.json` for `$copy` and `$undo`. Each command is a separate authorization.

```powershell
pnpm cader drawing --input "sheet.dxf" --permissions workspace-write --edits "$edits" --terminal-check
pnpm cader drawing --input "$copy" --permissions workspace-write --edits "$undo" --terminal-check
pnpm live-smoke --engineering "sheet.dwg" --authorize-write --edits "$edits" --terminal-check
```

- Use one DXF or DWG and a complete terminal endpoint plan. Other drawing options, including planning, review, network, save and proof modes, are excluded. Plain `--edits` keeps its existing behavior.
- Before native dispatch, Cader re-derives the full set of 1 to 8 candidates from the damaged state and checks blockers and simulated fingerprints. It checks contact correspondence, bystanders and the inverse against the published DXF or the actual native re-export of the new DWG. Rollback must reproduce the original faults.
- Inspect `sheets[0].route.terminal_check` and `sheet-1/terminal-check.json`. Status `leads_restored` means each original candidate matches a lead with no remaining proposals. Status `damage_reproduced` means rollback restored the original candidates. Check `matched`, `candidates_before`, `candidates_after` and `unchanged_entities`. Cable cores, printed output and engineering sign-off still require independent review.
- On `ENGINEERING_UNVERIFIED`, do not replay. Inspect `failure.json`, `stderr.log` and the dispatch, save and readback records under `sheet-1/dwg-save`. A completed native copy may exist even when the final check fails.
- Inspect `coincident_markers` and `stem_contacts` in the private review for overlapping circles and line-interior contacts. Device clues alone cannot establish physical wiring.

A conservative clearance check may reject a repair if the changed span overlaps the bounds of a curve or geometry in a nested block.

If DWG export stops in a block definition during a standalone `--terminal-review`, inspect `dwg-read/model-only/` in the failed run. Where available, `block-observations.json` lists block references and affected model instances. A failed probe may leave `block-observation-failure.json`. These files are for diagnosis only. The command still fails. Never substitute the partial index or an automatically cleaned drawing for the full source.

## P3.65 (2026-12-28) · Plan and review terminal repairs

Enter `plan terminal repair "sheet.dxf"`, `规划端子修复 "图纸.dxf"` or `/drawing --terminal-plan "sheet.dxf"` in chat. Planning runs locally with no model call. The copy permissions below apply. Use this mode alone, without `--explain` or other drawing options. DXF works offline. DWG requires Windows AutoCAD.

```powershell
pnpm cader drawing --input "sheet.dxf" --permissions workspace-write --terminal-plan
pnpm live-smoke --engineering "sheet.dwg" --authorize-write --terminal-plan
```

1. Open `runDirectory/sheet-1/terminal-plan.json` for `tasks` and `blockers`. Check `sheets[0].route.terminal_plan`. Even on exit 0, `needs_evidence` gives follow-up checks only. Grid axes, shared bars, multiple leads, drawing warnings, unresolved evidence or failed simulation block the entire batch. With no candidates, check independent records too.
2. For `ready_for_review`, 1 to 8 unique candidates passed a temporary dry run including reopened contact correspondence, unchanged bystanders and inverse checks. Compare `terminal-review.json` and `terminal-edits.json` with the source, equipment terminals and independent cable core records. This is still unsigned.
3. After review, enter `/drawing --apply-terminal-plan` in the same session. Separate confirmation is required even in `workspace-write` and `full-access`. Check the full sheet and electrical intent after readback. Use `/drawing --undo-terminal` with its own confirmation to make a rollback copy. Both actions create new copies. General `/undo` cannot perform this operation.
4. Each dispatch consumes the pending action. A new import, workspace change, clear or resume discards it. Replan if the source or edit file checksum changes. If a result is uncertain, reconcile the files and receipts in the run directory before any further action.

For batch operation, check the target and edit file checksum yourself and use the existing `--edits` option to authorize the reviewed file separately. Apply the matching `rollback.json` to the output copy. It is in `sheet-1` for DXF or `sheet-1/dwg-save` for DWG.

The private review includes `grid_axes` for excluded architectural grids and `multi_stem_paths` for same-layer leads and nested device clues. Neither establishes electrical connectivity. Only `--terminal-review` can cross-check model-space entities on another isolated copy when a completed binary DWG export lacks ENDSEC and EOF. If available, see `runDirectory/dwg-read/model-only/index.json`. The command still exits 1. The index has main entity types, handles and raw group 10 location hints. It excludes complete geometry, block definitions, subentities and paper space. Never use it to edit.

## P3.64 (2026-12-28) · Read-only terminal review

In chat, enter `review terminals "sheet.dxf"` or `/drawing --terminal-review "sheet.dxf"`. The Chinese shortcut is `诊断端子 "图纸.dxf"`. Review one local DXF or DWG at a time. Cader writes a private snapshot and a report in the workspace and leaves the source unchanged. The default ask mode prompts first. Read-only permissions and a frozen workspace block staging. DXF works offline. DWG requires AutoCAD Core Console on Windows.

```powershell
pnpm cader drawing --input "sheet.dxf" --permissions workspace-write --terminal-review
pnpm live-smoke --engineering "sheet.dwg" --authorize-write --terminal-review
```

The batch `drawing` command also accepts `full-access`. Use `--terminal-review` on its own, without edits, network, repair, save, page, plot or small-text options. No online model is needed. To ask the selected model to explain the counts, use `/drawing --terminal-review --explain "sheet.dxf"` **in chat only**. This may incur charges. The tool-free turn receives only the status and seven counts from this run, with no file names, paths, digests, labels, coordinates or chat history. The local report remains available if explanation fails.

Open `runDirectory/sheet-1/terminal-review.json` and compare the summary at `sheets[0].route.terminal_review`. It counts rows, contacts, schedule entries, ground bars, annotation paths, lead candidates and unresolved items. Each candidate identifies the line, endpoint side and supporting evidence. The report contains no edit plan. Keep it private as it may contain drawing labels.

| Lead status | What to check |
|---|---|
| `review` | Check each candidate against the entity and endpoint |
| `ambiguous` / `blocked` | Inspect `unresolved` for competing interpretations or safeguards |
| `no_proposal` | No lead changes proposed. Schedules, holes or unsupported structures may still exist |
| `unavailable` | The import produced a limited index and skipped diagnosis |

CLI exit code 0 means the artifacts were checked. Inspect the status separately. For import or verification failures, check `failure.json` and `stderr.log` in the run directory. This review only covers supported model-space geometry. Holes, reciprocal labels and absence of proposals cannot establish physical core IDs or certify a drawing. A report never grants write access. Plain `/drawing` keeps its existing behavior.

## P3.29 (2026-12-26) · Inclined small print and chat trials

On Windows with AutoCAD 2026, run `pnpm live-smoke --chat-redraw <sheet.png> --authorize-write --local-only` to exercise local chat redraw. For an authorized single, full-sheet PNG in chat, the Agent attempts a single local text trial after DWG reopening and readback if write access still holds. The trial runs offline. Without `--local-only`, the usual full-page review may send the source and the reopened plot to the configured model and incur charges.

Check `text-trial-receipt.json` in the private job directory. With `ready`, inspect the separate `text-trial/candidate.dxf`. An `empty` result has no additions. A trial can be `held` or `unavailable` when checks fail or local dependencies are missing. It needs the vision dependencies and pinned small-text models. A timeout or rejection never replays CAD operations. Check the spelling and print a separate proof before using a candidate that passed the geometry checks. Both the parent DXF and the verified DWG stay unchanged.

Shallow inclines in dense notes are review only. In chat, see `text-trial/review-only.json` for any inclined suggestions. With `drawing --small-text` or `--small-text-trial`, `route.small_text.candidates` counts orthogonal windows. See `oblique_candidates` for the additional count and `oblique_rows` in the small-text file for details. They share the same budget of 960 windows, or 1,440 for a trial. Counts include unconfirmed windows.

For eligible shallow inclines in chat, the same private file includes `inclined_notes.checks`. Match each zero-based `index` to `oblique_rows`. For example, `spaces_after_marker` of 2 suggests two ASCII spaces between the list marker and the text. Zero suggests removing those spaces. A `null` value means no spacing change is suggested. Check `content_disagreement` and `identifier_disagreement` for discrepancies between the grayscale and binary readings. This step reuses those readings without more OCR, keeps the hints off the model path and leaves DXF and DWG unchanged. Steep or out-of-range observations and older receipts retain their original evidence.

When a shape needs a closer look, `cader.inclined-notes.v2` adds `geometry` to that row's check. For `double_chevron`, inspect whether the opening `<` at `at` should be doubled. Compare it with the intact pair at `reference` in the same grayscale reading. Both offsets count Unicode code points from zero. For `left_bar`, check whether a vertical line was read as the first Chinese character. Here `at` is zero and `reference` indexes a separate entry in `oblique_rows` with matching remaining text. Review the source before making any edit. These flags never change the original readings, insert text or remove lines. Spacing-only records still use v1.

An optional v2 `triplet` flag identifies one disputed Chinese character in three short labels on the same sheet. For example, `{"at":1,"literal":4,"bar":8}` asks you to compare the second character in this row and `oblique_rows[4]` with the second character after the possible vertical line in `oblique_rows[8]`. Inspect all three on the source image. Similar shapes can share the same reading error. The check reuses existing crops without extra OCR or automatic replacement. Older records can omit this flag.

When `geometry.reason` is `dash_dot`, inspect both line endings and the area above and below them. One vertical dash-dot line may have been read as two final colons. The two checks point to each other by `reference` in `oblique_rows`, and `at` points to the colon in each grayscale reading. For example, if the third row has `reference` 6, inspect indices 2 and 6. Check disputed identifiers separately. This flag uses no additional OCR and leaves punctuation, identifiers and lines untouched.

For `geometry.reason` equal to `han_glyph`, compare the same character position in two long Chinese lines. With `at` 5 and `reference` 2, check the sixth character of the current grayscale reading and of `oblique_rows[2]` against both source regions. The reference character fits both images better, but the wording may genuinely differ. This check uses only existing readings and eight calibrated Windows font files on the local machine. It skips numbered lines and abstains if the required font versions are missing or evidence conflicts. It adds no OCR calls and never replaces text.

An optional `identifier_review` points to a disputed letter or digit in two similar paragraphs. For example, with `at` 12 and `peer` 3, inspect the thirteenth character in the current original grayscale reading. Find the other position in `inclined_notes.checks[3].identifier_review.at` and inspect the corresponding character in `oblique_rows[3]`. Both offsets count Unicode code points from zero before any punctuation suggestions. They may differ. Verify each device code against its own source region. The codes can legitimately differ. This local check adds no OCR calls, proposes no value and never edits an identifier.

For `leader_review`, inspect the first character of a short label. A slanted stroke running into a horizontal line can look like punctuation or a digit. `at` is always 0. If `first` is 2 and `second` is 5, compare the source image with both `oblique_rows[2]` and `oblique_rows[5]`. These rows have matching label bodies. A true prefix can still be meaningful. `protected: true` marks a digit for manual verification. No character is removed, no replacement is suggested and no additional OCR is run.

Up to 96 unused slots can capture lettering with 20–21 pixels of visible ink height. Check `tall_candidates` in the engineering summary, `review_only.tall` in the chat receipt and `tall_rows` for details. These extra suggestions never displace primary windows or enter a trial drawing.

Spare slots can also check fragmented codes, digits with conflicting orientations and recurring short codes on the same page. On sparse sheets, a strong line direction around 5°–20° triggers local deskewing and line removal near those segments to reread short Chinese labels. Suggestions stay separate from the primary list. Start with `pnpm cader drawing --input "sheet.png" --permissions workspace-write --small-text`.

| Local evidence | Engineering summary | Details |
| --- | --- | --- |
| Code review | `code_candidates` | `code_rows` with zero-based primary indices in `covered` for proposed splits |
| Recurring short codes | `repeat_candidates` | `repeat_rows`. Check both edges for adjacent characters |
| Widely spaced Chinese | `spaced_candidates` | `spaced_rows` preserves both readings. Check `proposal` for inferred spaces and `fragments` for indices into the orthogonal queue |
| Inclined Chinese labels | Included in `oblique_candidates` | `steep_local` in `oblique_rows` |
| Attempts | `review_attempts` | Includes discarded windows. Retained counts alone do not measure budget use |

Code and recurrence checks each use at most 192 windows. The steeper-angle pass can use up to 20 tiles and 104 windows. The shared limit still applies. When there are suggestions, chat receipts report `review_only.code` and `review_only.repeat` separately from `added`. The review notice stays in the local transcript. Subsequent dialogue and `/compact` requests omit it from model history. Older receipts may lack the new fields.

The spacing check uses up to 96 spare slots. It estimates character advance from at least three distinct compact Chinese words on the same page, then checks horizontal and 90° labels. Compare `pitch` in pixels and `witnesses` (calibration word count) with the image. Gaps can also come from different width factors, separate entities or table columns. Chat receipts count suggestions under `review_only.spaced`. Trial drawings exclude these inferred spaces and joins.

After a chat redraw, inspect `stroke_check` in the run's `native/content.json`. With `weight-gray-v2`, labels supported only after fitting heavier strokes also need matching grayscale readings of the original crop and a two-pixel margin. A high-confidence disagreement is marked `conflict`. Cader does not write the alternative reading to the DWG. Older receipts retain their original decisions.

## P3.28 (2026-12-26) · Frozen local print trials

The existing chat redraw checks stroke weight on uncertain or possibly truncated glyphs only after the source and reopened plot agreed. The private `content.json` records `stroke_check=weight-contrast-v1`. This can recover a vetoed reading. Conflicting OCR results remain under review.

For a prepared research trial, run `pnpm live-smoke --sheet-series <trial/final> --inputs <trial/inputs> --authorize-write`. The local Python helper `cader_mcp.frozen_render.stage` prepares the private inputs and a matching `<id>.freeze.json` from a verified parent and a separately checked splice. Keep both source directories available under `.cader/runs/`. The runner rechecks the bindings, uses the parent’s final text and print window, skips page-wide layout changes and reopens a new DWG. A control uses no splice. Regular exports without this file retain the usual feedback passes.

Check the proof with `frozen_render.inspect_trial` before evaluating content independently. A successful CAD run alone does not certify a print or authorize delivery. Font tests, including 270° MTEXT, stay in work copies. A round-cap preview warning can trigger an isolated diagnostic print and still blocks automatic acceptance.

## P3.27 (2026-12-25) · Arbitrate local OCR results and stage an isolated DXF

The existing `--small-text-trial` option also compares conflicting or low-confidence readings. Up to 384 eligible windows receive additional local recognition. Two alternative crops from the same recognizer test consistency. Character and sequence models, an independent classifier trained on AutoCAD prints, and nearby strokes supply additional evidence. An ambiguous digit string read identically at low confidence requires specialist support. The trial never sends crops to an external service.

Read `route.small_text_trial.arbitration` for the number of suggestions (`suggested`), the subset eligible for geometry checks (`eligible`), and those inserted in the experimental drawing (`inserted`). These counts cover arbitration only. `added` covers all additions. The local `small-text-trial/B<first 12 characters of the pixel hash>.receipt.json` contains the suggested text keyed by zero-based window index and the final outcome for each window. `receipt_sha256` binds that file. A suggestion may still fail line, style or ownership checks. Review all text before use.

The chat redraw uses an additional local visual veto (`print-pair-v1`) on text supported by both OCR readings. Weak glyph evidence can downgrade even a correct label. Legacy receipts can be inspected but cannot pass this quality check. These checks do not automatically merge the trial DXF into the chat DWG.

```powershell
pnpm cader drawing --input "sheet.png" --permissions workspace-write --small-text-trial
pnpm live-smoke --engineering "sheet.jpg" --authorize-write --small-text-trial
```

This option accepts PNG, JPG and JPEG. It includes the review below and raises its limit to 1,440 windows per image. Standalone `--small-text` keeps its 960-window limit. Staging also requires `.cader/skills/cad-small-text/single.bin` with the digest pinned in `small_replay.py`. Missing or unverified models stop the run. Allow extra local processing time for analysis, redraw and reopening.

The trial replaces only complete strokes owned by the proposed text on Cader’s `TEXT_HINT` and `OUTLINES` layers. It preserves the original handles and bytes of every other entity. It skips shared strokes, protected leads and ambiguous regions. Additional candidates require evidence from glyphs, repeated text or the local recognizer. Reopening checks the edit journal, baseline entities, wiring, fixed port connections and vector changes outside each box plus a two-pixel margin.

Staging checks for truncated words along the baseline and uses local character, sequence and repeated-glyph evidence. Even two readings can agree on part of a longer identifier. When optional models are absent, unsupported additions are skipped. A true `content_review_required` means the content still needs independent review.

The standard drawing stays at `runDirectory/sheet-1/drawing.dxf`. Any DWG export uses only that standard drawing. The local experiment runs in a separate directory. Inspect `sheets[0].route.small_text_trial` in `manifest.json`.

Full-sheet chat redraw and `live-smoke --chat-redraw` reread corresponding text regions in the input and the reopened DWG plot. See `native/content.json` for decisions by label index and `receipt.content` for counts of supported, conflicting, possibly truncated and uncertain readings. The check covers up to 1,800 regions. Remaining labels count as uncertain. Missing evidence, no readable labels or any unsupported reading blocks quality acceptance. Both readings can share an error. The check never removes text, changes spelling or promotes staged edits automatically.

- `candidate` indicates additions that passed offline reopening, existing entity and wiring checks. The `file` path is relative to `runDirectory`. The `sha256` value identifies that DXF and `verification_sha256` identifies `small-text-trial/verification.json`.
- `empty` means zero additions. `rejected` means verification failed. Both omit the candidate path. Interrupted runs or digest mismatches may fail the whole command with `ENGINEERING_UNVERIFIED`.

`added` counts experimental additions. `ok` only indicates workflow success. Both `delivery` and `printed` are false. Review the result separately before use. This step does not validate actual prints, reference text or an external engineering netlist. Keep the readings, experimental drawings and verification records private.

## P3.23 (2026-12-25) · Review small labels in images

```powershell
pnpm cader drawing --input "sheet.png" --permissions workspace-write --small-text
pnpm live-smoke --engineering "sheet.png" --authorize-write --small-text
```

Use the Python environment below from the repository root. This option accepts PNG, JPG and JPEG. It requires local OCR weights and the private [locally trained](../development/2026-12-25-p323.md) ranker at `.cader/skills/cad-small-text/ranker.json`. The ranker is installed on the development machine and excluded from source control. A missing file or a mismatch with the SHA-256 pinned in `small_review.py` stops the run. Omit the option to keep the standard drawing workflow. Reviewing up to 960 extra windows per image can add significant time on dense drawings.

Open `small-text.json` in the returned `runDirectory`. It includes hashes of the source and normalized PNG, half-open pixel bounds from the top left, rotations, estimated character boxes, and binary and grayscale readings. Same-sheet suggestions in `adaptation.readings` follow the order of `rows`. The manifest records the file, digest and window count in `route.small_text`. The `review_only` step preserves the existing CAD reconstruction. Keep the file private as it can contain engineering text.

In the optional `--network` JSON below, set `"reference_attribute":"REFDES"` to identify ports by designator, for example `"R1:p"`. Each checked INSERT needs exactly one attribute with that tag (case insensitive) and a unique nonempty value matching the reference exactly. Ambiguous values and fields block verification. Omit this option to use insertion handles.

## P3.63 (2026-12-28) · Recheck legacy DWG plots

For an AC1015 source and a nonempty `--edits` plan containing only endpoint changes, the native writer saves the working copy in DWG 2000 format. A changed output version fails verification. Other plans keep the existing DWG 2018 save path. For example, run `pnpm live-smoke --engineering <copy.dwg> --authorize-write --edits <plan.json>`, then run `pnpm live-smoke --engineering <reopened.dwg> --authorize-write --proof-window X1,Y1,X2,Y2 --proof-monochrome` separately on the source and the saved copy with identical bounds. Check the plotted changes against the intended edits. Version preservation alone cannot verify the plot or electrical connectivity.

## P3.60 (2026-12-28) · Preserve source block flags

When exporting a copy for `live-smoke --engineering`, Cader preserves the source BLOCK attribute-definition flag if the DXF writer clears that bit alone. Readback still checks the full fingerprint. A mismatch stops the export. Terminal planning and review use the same [checks](../../benchmark/README.md). Neither report authorizes edits.

## P3.50 (2026-12-27) · Check equipment across projects and repair independent faults

Check a native DXF or DWG against an independent design netlist bound to the input digest. Supply the intended port groups in `expected_nets`. Keep the design independent of the extracted connections. Try the [synthetic sheet and symbol library](../../benchmark/README.md).

```powershell
uv run --project cader-mcp --locked --group corpus python benchmark/make_repair_demo.py .cader/runs/dual-new
$d = ".cader/runs/dual-new"
pnpm cader drawing --input "$d/multiple.dxf" --network "$d/multiple-equipment.json" --permissions workspace-write
pnpm cader drawing --input "$d/multiple.dxf" --network "$d/multiple-equipment.json" --repair-multiple 7 --permissions workspace-write
pnpm cader drawing --input "$d/same-net.dxf" --network "$d/same-net-equipment.json" --repair-multiple 7 --permissions workspace-write
pnpm cader drawing --input "$d/joint.dxf" --network "$d/joint.json" --repair-multiple 7 --permissions workspace-write
pnpm cader drawing --input "$d/three-arm.dxf" --network "$d/three-arm.json" --repair-multiple 7 --permissions workspace-write
pnpm cader drawing --input "$d/routed.dxf" --network "$d/routed.json" --repair-multiple 7 --permissions workspace-write
pnpm cader drawing --input "$d/routed-mixed.dxf" --network "$d/routed-mixed.json" --repair-multiple 7 --permissions workspace-write
pnpm cader drawing --input "$d/mixed.dxf" --network "$d/mixed.json" --repair-multiple 7 --permissions workspace-write
pnpm cader drawing --input "$d/chains.dxf" --network "$d/chains.json" --repair-multiple 7 --permissions workspace-write
pnpm cader drawing --input "$d/fork.dxf" --network "$d/fork.json" --repair-multiple 7 --permissions workspace-write
pnpm live-smoke --engineering "faults.dwg" --authorize-write --network faults.json --repair-multiple 7
```

The first drawing command should exit 1. Inspect `sheet-1/network-failure.json` under `runDirectory`. Read `issues` for individual problems and `fault_groups` for full partitions. The `net` and `nets` fields use zero-based indices into `expected_nets`. A `split_net` is missing connections, `merged_nets` indicates a short between groups and `unresolved_net` includes unknown ports. One break can affect many pairs.

`--repair-multiple` permits 2 to 8 independent extensions in a new copy. This limit counts edits across all affected nets. Detached branches on a net may extend perpendicularly to the same intact backbone. The `joint` case also supports two isolated straight leads from two distinct devices ending short of one open physical pin on a third device. The three-port net must have a matching point in `junctions`. Both leads must approach on different axis-aligned rays with clear paths. In `three-arm`, each of three isolated leads on a separate device returns to the same pinless junction along a distinct axis-aligned ray. The declared point must coincide with a unique visible model-space circle whose radius exceeds the tolerance and is smaller than every gap. The `junction` records include the circle handle and coordinates. The example restores all 19 connections. In `routed`, one lead follows five connected LINE segments. Both joint modes accept an unbranched, planar orthogonal path from a single physical port. The `arm_handles` list records its traversal order for multi-segment leads. Only the final segment may extend and its own length sets the quarter-length limit. Backtracking, loops, ambiguous contacts and gaps along the path block the batch. In `--repair-multiple`, a two-terminal connection may also follow a continuous path of orthogonal LINE segments. Its `terminal` record includes `arm_handles` for a multi-segment path. Both physical pins must face the adjoining segments. The last segment must reach the open pin by a straight extension within the same gap limits. The `routed-mixed` example has six shortfalls across three nets. The single-fault `--repair-terminal` mode still requires a single straight wire. The `same-net` example restores 9 missing pairs with 2 edits. Each extension is limited to the smaller of the supplied drawing distance and one quarter of the existing wire length. Supply a complete named single-layer network. Do not combine this option with another repair mode, `--edits` or `--proof-window`. The batch stops on incomplete recovery, shorts, intersecting extensions, chained repairs, competing backbones or insufficient evidence. If diagnostic data is available, see `network-diagnostic.json` in the run directory. Successful runs keep original observations, decisions, edits and simulation in `sheet-1/multiple-repair.json`. The reported `gap` is the maximum displacement. Verify the reopened sheet. Undo the batch with its matching `rollback.json`, using `sheet-1/dwg-save/rollback.json` for DWG. Reconcile unexpected CAD outcomes before any retry.

The `mixed` example should exit 1 without an edited sheet. In `network-diagnostic.json`, each `merged_nets` group lists `split_members` and `contact_evidence`. A `wire` directly carries conflicting port assignments, a `contact` locates a connection between wires with different terminal evidence, and a `bridge` links distinct contacts on an unassigned conductor. These are local observations. In `chains`, two parallel cross-net paths contain two and three unassigned wires. The command exits 1. Each `chain` lists `wires` in traversal order, `contacts` with the two reference net indices, and intermediate `via` points. The `fork` example exits 1 and reports a separate bridge, a three-way short and a split net. A `fork` entry requires three paths from the same `point` to three different known nets. Each item in `arms` lists `wires` and `via` points from the center to a single `contact`. An open leg, a mid-span tap, a second fork, a cycle or a missing reference can prevent this trace. Unmarked interior crossings do not create contact. Never infer a deletion or the number of distinct physical faults from the list alone.

An optional `equipment` object in the network JSON supplies the target project `family`, a complete map of reference designators to `expected` categories and a list of `prototypes`. Each prototype has a `family`, `category` and `outline` from an independently labelled reference library. The sample above illustrates the format. The target family is excluded from voting. The supplied project grouping is trusted and cannot establish source independence on its own. Missing evidence, definition-only matches (`definition_only`), conflicts and mismatched categories block acceptance and repair. See `verification.network.equipment` in `sheet-1/model.json` on success. Omitting the field skips category checks. A category match alone cannot establish part identity, pin intent or engineering correctness.

## P3.40 (2026-12-26) · Plot a DWG window for review

On Windows with AutoCAD 2026 and the corpus dependencies, provide the lower left and upper right corners in model space using world coordinates. The native database and optional network check run before a separate copy of the same DWG is plotted. These examples use the synthetic A3 sheet.

```powershell
pnpm cader drawing --input "before.dwg" --permissions workspace-write --proof-window 0,0,420,297
pnpm live-smoke --engineering "fixed.dwg" --authorize-write --network fixed.json --proof-window 0,0,420,297 --proof-monochrome
```

- `--proof-window X1,Y1,X2,Y2` accepts a DWG only. Use comma-separated decimal values without spaces, at most six decimal places and absolute values up to one billion. X2 must exceed X1 and Y2 must exceed Y1. Edits, repairs and `--save-dwg` are mutually exclusive with plotting. Save the revised DWG first. Bind any network reference to the file being plotted.
- `DWG To PDF.pc3` fits and centers the window on landscape or portrait A3 with lineweights enabled. Color is the default. `--proof-monochrome` requires CTB mode and a local `monochrome.ctb`. The original drawing and its page setup stay unchanged. Check scale, paper layouts and physical printer output separately.
- Open `dwg-proof/proof.pdf` under `runDirectory`. The manifest's `plot` record binds the original and PDF digests, window, paper size, monochrome option and `review_only`. The check requires one nonblank page of the expected size and orientation, with a raster color check in monochrome mode. Review the drawing content, labels and connectivity separately. `engineering_verified` remains false.

## P3.37 (2026-12-26) · Reconnect a direct device wire

```powershell
pnpm cader drawing --input "pins.dxf" --network pins.json --repair-terminal 0.5 --permissions workspace-write
pnpm live-smoke --engineering "pins.dwg" --authorize-write --network pins.json --repair-terminal 0.5
```

Use a finite positive extension limit in drawing units. Follow the next section to bind a single-layer netlist to the input. The example assumes LOAD blocks with REF values X1 and X2, each with a pin ending at the block base point.

```json
{"sha256":"<lowercase SHA-256 of input>","wire_layers":["WIRE"],"reference_attribute":"REF","block_ports":{"LOAD":{"p":[0,0,0]}},"expected_nets":[["X1:p","X2:p"]]}
```

One isolated straight wire must lead from an attached named port toward an open terminal on a different device. Only this pair may be missing. Both block definitions need unique, facing pin tips on LINE or open straight-segment LWPOLYLINE entities. The segment next to the tip determines its direction. Internal vertex conflicts, closed paths and zero-length tips block repair. Off-axis, nonplanar or obstructed paths, unclear device bounds and extensions longer than one quarter of the wire are refused. Do not combine `--repair-terminal` with `--repair-branch` or `--edits`. The branch mode rules for reference data, write access, readback and rollback apply. Inspect `terminal_repair` and private `sheet-1/terminal-repair.json`. Verify the rest of the drawing separately.

## P3.36 (2026-12-26) · Verify block terminals

Full-sheet redraw aligns a unique terminal and wire only where the original ink and the remaining trace support a continuous run. Private `engine/final/*.semantic.json` records the repairs. The `aligned_endpoints` count includes only adjusted endpoints confirmed on DXF readback. Check plotted gaps, reference designators and independent electrical connectivity separately.

## P3.35 (2026-12-26) · Ports and junctions in image redraws

Full-sheet redraw checks both leads of hollow rectangles, circular outlines, stroke centres and solid junction dots. Unmarked crossings remain uncertain and do not join the axes. Observed locations and ports do not confirm equipment type or design intent. Check port connectivity, editable entities and reopened plots separately, including small gaps at device leads.

## P3.34 (2026-12-26) · Repair one open perpendicular branch from a named netlist

```powershell
pnpm cader drawing --input "sheet.dxf" --network nets.json --repair-branch 0.5 --permissions workspace-write
pnpm live-smoke --engineering "sheet.dwg" --authorize-write --network nets.json --repair-branch 0.5
```

Pass a finite positive extension limit in drawing units. The extension also cannot exceed one quarter of the present straight segment length. Use native DXF or DWG with `--network`. Do not combine `--repair-branch` with `--edits`. Add `--save-dwg` for DWG output from DXF. Supply independent design connectivity and bind the netlist to the input file. This example assumes three PIN inserts with REF values A, B and C and ports at the block base point. Check the hash, layer, block and connections for each input. Duplicate JSON keys are rejected.

```json
{"sha256":"<lowercase SHA-256 of input>","wire_layers":["WIRE"],"reference_attribute":"REF","block_ports":{"PIN":{"p":[0,0,0]}},"expected_nets":[["A:p","B:p","C:p"]],"tolerance":0.000001}
```

Use one conductor layer and tolerance at most 0.00001. The check requires a single open wire end, missing connections and no false connections. The fixed end needs a unique named port. Forward projection must reach the interior of one perpendicular conductor segment. Ambiguity, a healthy drawing, multiple faults or a failed simulation stop the repair. Verification only covers declared conductors and ports. Other layers, equipment selection and ratings still require review.

On success, `branch_repair.gap` and `missed_pairs` give the extension and original count of missing port pairs. Private `sheet-1/branch-repair.json` records source and netlist hashes, initial checks, one edit and the simulation. The reopened copy is checked again. See `network-reopened.json` for DWG checks. Use the rollback procedure below. Restoring the original open branch will violate the repair target netlist. Whole-drawing status remains `engineering_verified=false`.

## P3.22 (2026-12-25) · Read drawings and edit a copy

Supply the original DXF or DWG when available. Run `uv sync --project cader-mcp --locked --group corpus --extra vision` from the repository root. Processing is local without paid model calls. DWG input and `--save-dwg` launch AutoCAD 2026 Core Console on Windows. Use trusted files only. Select one regular local file up to 256 MiB with a matching extension and signature.

```powershell
pnpm cader drawing --input "sheet.dxf" --permissions workspace-write
pnpm cader drawing --input "sheet.pdf" --page 2 --permissions workspace-write
pnpm cader drawing --input "sheet.dxf" --edits plan.json --network nets.json --permissions workspace-write
pnpm live-smoke --engineering "sheet.dwg" --authorize-write --edits plan.json
```

Use explicit `workspace-write` or `full-access` with `drawing`. For integration runs use `live-smoke --engineering <file> --authorize-write`. Both accept optional `--edits`, `--network`, `--repair-branch`, `--page` and `--save-dwg`. In chat use `/drawing "sheet.dxf"` or `parse "sheet.dxf"` to create a copy. The default ask mode prompts. Read-only mode and a frozen workspace block the operation. The current drawing and original file remain untouched. The existing `/open` reference workflow stays separate.

- Unedited DXF imports retain every original byte. DWG imports export the database from an isolated copy. Blocks and attached attributes retain handle links. DWG edits also save and reopen a new DWG. Other inputs require `--save-dwg` for DWG output. AutoCAD must open a DWG before external dependencies can be checked. Active external references stop the export.
- After saving a DWG, Cader compares the four stored vertices of each `SOLID`, `TRACE` and `3DFACE` by handle, including paper space and block definitions. It checks thickness on solids and traces and the hidden-edge flags on 3D faces. Missing coordinates or changes beyond the existing numerical tolerance stop verification. A DWG can already exist at that point. Keep the output and dispatch record for reconciliation before attempting another save. Check appearance and fills separately.
- Vector PDF pages use text, lines and curves. Mixed pages mask decoded labels before local OCR of embedded image regions. Outlined lettering retains paths with separate OCR proposals. Scans, PNG and JPEG use pixel reconstruction. All pages run by default. For documents over 50 pages select one with one-based `--page`. Paper millimetres and pixels do not establish model dimensions. Check substituted fonts, overlapping objects, fills and scale.
- Find `manifest.json` under the returned `runDirectory`. It binds source and output digests. Inspect `drawing.entities` in `sheet-N/model.json` for `handle`, `type`, `layer`, `geometry` and `editable`. Each sheet contains `drawing.dxf` and optionally `dwg-save/result.dwg`. For PDF or image edits, use that DXF as the new input with its `backing.sha256`. Review `route.review` and `route.warnings` locally. No automatic vision upload occurs.

Use workspace UTF-8 JSON files for edits and independent network checks on DXF/DWG only. Replace the example digest, handles, raw text and coordinates with values for your input. Each handle accepts one permitted operation. Use plain text replacements or a translation from the current `anchor` in drawing units. Locked layers, complex formatting, shared definition content, stale values and unsupported operations are blocked. AC1015 drawings with missing arrow blocks may use a restricted group-value replacement for simple TEXT, ATTRIB or a short, plain single-line MTEXT. For MTEXT both values must encode to fewer than 250 bytes each with one group 1, no group 3, no columns and no formatting.

```json
{"sha256":"64 lowercase hex characters","edits":[{"handle":"3A","expected":"QF-1","text":"QF-2"},{"handle":"40","expected":[10,20,0],"move":[2,0,0]}]}
```

Moving an INSERT also moves its attached attributes. To change one attribute, use its ATTRIB handle with `text` and leave the parent out of the batch. For a LINE or a straight open horizontal-plane LWPOLYLINE with `endpoint` in `editable`, copy the indexed `endpoints` to `expected`. Supply an absolute WCS coordinate for either `start` or `end`. An omitted Z means zero. Keep the original polyline elevation.

```json
{"sha256":"64 lowercase hex characters","edits":[{"handle":"51","expected":[[0,0,0],[8,0,0]],"endpoint":{"end":[10,0,0]}}]}
```

The editor checks untouched entities and rehearses the inverse on the reopened DXF. It rejects operations that cannot restore the exact entity fingerprint, including some translations with floating-point rounding. Find the receipt in `sheet-1/model.json` under `verification.revision`. Keep the adjacent `rollback.json` private because it contains the old values. Replace `RUN` below with the successful edit's `runDirectory` to restore a separate copy.

```sh
pnpm cader drawing --input "RUN/sheet-1/drawing.dxf" --edits "RUN/sheet-1/rollback.json" --permissions workspace-write
```

Rollback checks the edited file digest and the restored entity fingerprint. Confirm `verification.revision.rollback_verified` is true. Verification covers normalized DXF entities and indexed table fields. Byte identity, DWG fidelity and print quality require separate checks. Endpoint edits can change connectivity. For network validation, supply `--network` separately for each run with that run's input digest. See [validation and limits](../development/2026-12-25-p325-edit.md).

P3.26 uses binary DXFOUT for native DWG indexing and reopen checks. Refresh the index before editing if you took coordinates from an earlier decimal export. The last few digits may differ.

For a DWG input with `--edits`, P3.26 applies the changes by handle inside a new binary working copy. Use the DWG plan next to the verified `result.dwg` to restore another DWG copy. The DXF projection has its own separate plan. The two inverse plans are bound to different file digests.

```sh
pnpm live-smoke --engineering "RUN/sheet-1/dwg-save/result.dwg" --authorize-write --edits "RUN/sheet-1/dwg-save/rollback.json"
```

Inspect `verification.dwg_revision` in `sheet-1/model.json` and check `rollback_verified` on restoration. This workflow compares reopened AutoCAD database exports, including unselected entities and indexed tables. The original DWG remains intact. Plain MTEXT replacements require both strings to be shorter than 250 UTF-8 bytes. A changed proxy, OLE payload or coordinate can prevent verification. In that case keep the source and reconcile the run before any further write. [DWG tests and limitations](../development/2026-12-25-p326-dwg.md)

The optional network file specifies offsets from block base points and independent groups of insertion handles and port names. Checks cover model-space LINE and straight open LWPOLYLINE wires on named layers. Endpoint contacts and T connections join. Internal crossings require explicit WCS junctions. Unresolved inserts, open ends, missing and extra connections block acceptance.

```json
{"sha256":"64 lowercase hex characters","wire_layers":["WIRE"],"block_ports":{"T":{"p":[0,0]}},"expected_nets":[["31:p","33:p"]],"junctions":[]}
```

Success exits 0. Invalid arguments or missing authorization return nonzero. On `ENGINEERING_UNVERIFIED`, check private `stderr.log`, `failure.json`, existing receipts and, where applicable, `sheet-N/network-failure.json` or `network-reopened.json`. Withhold incomplete artifacts and reconcile uncertain writes before retrying. A null `network_passed` means no netlist was supplied. Full engineering acceptance remains `engineering_verified: false`. See the [validation report](../development/2026-12-25-p322.md).

## P3.21 (2026-12-25) · Per-character fitting and reopened plots

Chat redraw, `--vector-redraw` and `--sheet-series` use the same local batch engine under the existing permissions. Inspect `alignment` in the private `*.text.json` for decisions based on repeated codes, column ends and cell margins. With matching font measurements, up to 320 disjoint areas can participate in one baseline and up to ten layout plots, superseding the six layout trials described below.

For separable centred characters, the engine estimates individual widths, spacing and differences in stroke weight. Small labels require a clear gutter beyond any grey fringe. In `native/typeset.json`, paragraph `runs` hold individual width and tracking factors and `family` identifies a font trial. With `bottom: true`, MTEXT uses bottom-left attachment at the original left baseline point. Other winning paragraphs use middle attachment. Both preserve the preceding value and insertion point. Clearing inline formatting or opening on a machine with missing fonts can change the appearance.

Check `local_verified` in `native/report.json`. Layout replacements must reproduce the winning pixels after reopening with no changes outside the selected areas. Agent `verification.json` separately records visual review and `quality_accepted`. Saving a DWG and passing local checks alone cannot certify electrical correctness or overall drawing quality. See the [validation record](../development/2026-12-25-p321.md).

## P3.20 (2026-12-24) · Native paragraph layout

Local redraw checks enclosed digits and identifiers against glyphs, and can separate blurred text from grayscale input. The grayscale pass requires at least eight independently confirmed labels with similar height across multiple rows and columns. See `recovery.residual_writeback` and `recovery.lowres_writeback` in the private `*.text.json`.

On authorized `--vector-redraw` and `--sheet-series` runs with matching local font measurements, semantic batches may add one baseline print and up to six layout prints after P3.19. At most 320 large isolated cells compete. A winning editable MTEXT retains the preceding TEXT insertion point and plain value. Clearing its leading empty format run in a CAD editor can alter the appearance.

Keep the original run directory for reassessment. Check `native/changes.json`, `native/typeset.json`, `native/report.json` and `native/proof.pdf` together. Sizing and paragraph counts may overlap. The original engine DXF precedes native print corrections. See [P3.20 evaluation and limits](../development/2026-12-24-p320.md).

## P3.19 (2026-12-24) · Checking text placement and print fidelity

Redraw can infer RIGHT justification for horizontal decimal values in repeated columns. Inspect `alignment` and `recovery.additional_writeback` in the private `*.text.json` report. The supplemental pass checks up to 192 additional windows per sheet. It needs consistent local rereads, isolated ink and a matching font. A single digit also needs independent character confirmation. Uncertain labels retain their original geometry.

For an authorized native print with `text_trials=1`, a matching local `.cader/skills/cad-font-metrics/metrics.json` and eligible large, isolated MIDDLE cells can trigger **two more trial plots** after the P3.18 comparisons. The size pass fixes spelling, style, orientation and insertion point at the previous winner. Check `native/fidelity.json` and the reopened `proof.pdf` before delivery. Unsupported or missing measurements skip this pass. No fonts are installed. See [calibration](../development/2026-12-24-p319-metrics.md) and [evaluation limits](../development/2026-12-24-p319.md).

## P3.18 (2026-12-24) · Writing verified labels

PNG redraw can recheck up to 512 unclaimed OCR windows per drawing. It separates supported crossing lines, compares local glyphs against rendered fonts and rereads the cleaned crop. Single characters also need the local character model. Missing evidence leaves the strokes in place. Inspect `writeback.counts`, `writeback.labels` and `alignment` in `engine/final/*.text.json`. A line crossing the OCR window may only be a nearby table border. Check the tight label box and adjoining wires independently.

New semantic batches set `text_trials=1`. With the existing source-bound CAD write authorization, the local workflow may make up to two additional trial prints for position, font and spelling alternatives. Inspect `native/competition.json`, `changes.json` and the reopened `proof.pdf`. A competing spelling only triggers review. It cannot replace an identifier automatically. New `MIDDLE` alignment uses the full font height. Check both insertion points and print appearance, especially inside tables. See [P3.18 results and limitations](../development/2026-12-24-p318.md).

## P3.17 (2026-12-24) · Additional text detection

In the existing PNG redraw workflow, Cader can search for small and rotated text outside earlier OCR boxes. The local detector requires the verified private `.cader/skills/cad-instance-detector/regions.bin`. If unavailable, the workflow skips this pass. The optional print reader uses `.cader/skills/cad-print-ocr/sequence.bin` for small text and identifiers. Cader can compare original and rule-separated crops before supplementing a label. The local pass does not authorize a cloud request or change the existing approval flags.

Inspect `engine/ocr/*.json` for candidate boxes (`detected`), the number of distinct views read (`detector_views`), and recognized proposals (`instances`). Only the last group counts toward OCR coverage. Check `engine/final/*.text.json` under `recovery` for verified windows and newly written labels (`detection_recovered`). Per drawing, the additional pass allows up to 2,400 regions, 2,200 initial views and 480 verification crops. Densely lettered pages may take several minutes. Review numbers, orientation and connections before delivery. See [training and evaluation](../development/2026-12-24-p317.md).

## P3.16 (2026-12-24) · Input checks and optional OCR comparison

Local redraw records text size, unusual characters and repeated rectangular boxes in `engine/final/*.text.json` under `preflight`. These are warnings. Unclaimed text can use the pinned local sequence model as supporting evidence. A missing model disables its vote. For a standalone check in an environment with the vision and corpus dependencies, run `python -m cader_mcp.sheet_preflight sheet.png` or pass a DXF to inspect native TEXT definitions and local font resolution. Add `--ocr` for PNG text size measurements with RapidOCR. Prepare local weights first.

To **send paid crops to Baidu** after explicit approval, set `BAIDU_API_KEY` in the environment or private root `.env`, then run `pnpm live-smoke --sheet-ocr .cader/runs/plan.json --line --baidu --authorize-model`. The private plan is a JSON array such as `[{"path":"inputs/sheet.png","sha256":"<64 lowercase hex digits>","windows":[[20,30,80,24,0]]}]`. Paths start in `.cader/runs`. Supply left, top, width, height in original pixels and a clockwise angle of 0, 90 or 270. Each side must span 16–680 pixels. Each plan permits up to 12 crops, cumulatively up to one quarter of each source by area. The client sends only a numbered composite of those crops. Its `readable` count measures assigned rows, not accuracy. Check the private `baidu-page-v1/<page>.json` receipt in the runs directory. Claims prevent automatic resubmission of the same page. This command never edits CAD. Regular redraw does not contact Baidu.

For real synthetic training samples on Windows with AutoCAD 2026, run `pnpm live-smoke --cad-training pilot --authorize-write`. Replace `pilot` with `a`, `b` or `c` for standard, small or rotated text. Each batch creates a fresh working drawing once under `.cader/runs/p316-20261224/cad` and refuses to overwrite it. See [training prerequisites, export and read-only verification](../development/2026-12-24-p316-cad.md).

## P3.14 (2026-12-24) · Local OCR retries and plot calibration

Local PNG redraw reads up to 128 uncertain narrow labels at two widths. Candidates must pass stroke isolation, font matching and another local read. The recovery pass protects through-lines, ports, occupied labels and disputed identifiers. Inspect `recovery.local_recovered` and its `width_recovered` subset in `engine/final/*.text.json`. See `alignment` for rotated placement decisions. Recognition can degrade on compressed images.

For source-bound `live-smoke --sheet-series` and `--vector-redraw`, Cader masks text and estimates a uniform plot scale and offset from surrounding lines. Sparse controls preserve the original window. A fresh AutoCAD print must improve overall F1 by at least 0.002 and preserve or improve mean F1 across measurable text windows. This changes the proof window only. DWG coordinates and user plot defaults stay intact. Local trials, rollback and reopen checks follow. Inspect `native/calibration.json` for original and trial measurements. The `before` and `after` fields in `report.json` measure the selected baseline and the reopened proof. Verify text and connections separately.

Maintainers with the required local source manifest can also use the format below under `.cader/runs/p314-20261224/blind/`. Existing conversions cannot be replayed. See [P3.14 measurements](../development/2026-12-24-p314.md).

## P3.13 (2026-12-23) · Horizontal labels and a held-out drawing set

PNG redraw checks numeric grids, column centers, flanking strokes and individual rules. It measures the ink bounds, width and baseline for eligible TrueType text. Inspect `alignment`, `metrics` and `recovery` in `engine/final/*.text.json` for placement changes and disputed identifiers. Context checks only reconsider supplied readings. Conflicting characters may remain unchanged. Inspect anchor accuracy and plotted appearance separately. [Measurements and limits](../development/2026-12-23-p313.md).

The following maintainer command prepares inputs in the existing P0, P1 and P2 evaluation workspace on Windows. It needs Simplified Chinese AutoCAD 2026 and the Python environment described below.

```powershell
pnpm live-smoke --blind-dxf .cader/runs/p313-20261223/blind/batch.json --authorize-write
```

Place the JSON manifest under the private blind directory above. Set `root` to the trusted dataset's absolute local path and `drawings` to 1–40 unique DWG SHA-256 strings eligible under the source split. The command converts hash-checked private copies locally without model calls. Check `converted/<digest>/source.dxf` and its `converted.json` receipt. Existing directories are preserved. A missing write authorization, invalid input or any unconfirmed conversion produces a nonzero exit status.

## P3.12 (2026-12-23) · Audit a DWG and repair fonts in a copy

Use the Python environment and private font bundle described below on Windows with Simplified Chinese AutoCAD 2026. Run `pnpm cader fonts scan` once to refresh legacy SHX and BIGFONT coverage. Use trusted local DWGs only. The offline commands support common revisions from AC1014 through AC1032 up to 128 MiB.

```powershell
pnpm live-smoke --dwg-fonts "D:\work\example.dwg"
pnpm live-smoke --dwg-fonts "D:\work\example.dwg" --authorize-write
```

- The first command audits styles, block text and attributes in isolation without saving changes. The second works on a fresh copy. Verified substitutions can include the configured Chinese fallback when glyph coverage permits. No system fonts are installed and the original stays untouched.
- Inspect per-style decisions in `audit.json` and the outcome in `report.json` under `.cader/runs/font-dwg-*/`. Use `result.dwg` only when `ok`, `edited_and_restored`, `reopened` and `original_unchanged` are true. Keep companion `cf*.shx` files beside it. AutoCAD may upgrade older copies to AC1032. Verification changes and restores one TEXT or MTEXT height before saving and checks the copy in another process.
- Check `manual_review` for uncertain encodings, outline fonts, conflicting versions or unsupported styles. Inspect glyphs and external references separately. On nonzero exit, inspect the private receipts. A `save-dispatch.json` without the final receipt indicates an unconfirmed save. Cader does not retry it automatically.
- PNG redraw now checks smaller text and competing alignment evidence on rotated groups. The `registration` field in shortlisted plot inspections reports surrounding line offsets for diagnosis only. [Measurements and limitations](../development/2026-12-23-p312.md).

## P3.11 (2026-12-23) · CAD fonts

`pnpm cader skills show cad-fonts` displays the guidance available to main and vision roles. It grants no write, installation or network permission. Local commands use the project Python environment prepared with `uv sync --project cader-mcp --locked --extra vision --group corpus`.

```powershell
pnpm cader fonts status
pnpm cader fonts search "电气回路"
pnpm cader fonts lookup missing.shx "电气QF-12"
pnpm cader fonts prepare "D:\work\example.dxf"
```

- For first use, run `pnpm cader fonts build <directory> <Chinese-bigfont.shx>` followed by `pnpm cader fonts scan`. Existing bundles are never overwritten. The builder skips scripts. To move a bundle, place it at `.cader/skills/cad-fonts/cad-fonts.zip` and rescan in the new workspace.
- `search` returns up to 20 candidate faces. `lookup` checks glyphs and accepts `--sha256 <full-digest>` to pin a version. Chinese substitutions use the selected BIGFONT with a primary Latin font. Check encoding and version warnings and any unresolved text.
- `prepare` makes a private DXF copy under `.cader/runs/font-copy-*/drawing.dxf` with SHX companions and `fonts.json`. It checks text and style readback. Review inline overrides, existing encoding damage and substitutions on other hosts. It leaves existing DWGs and system fonts untouched.
- PNG reconstruction tries the private pack automatically when present. The `CADER_HZ` style pairs `simplex.shx` with a digest-named `cf*.shx`. **Keep companion SHX files next to the DXF or DWG.** The original font path remains available without a bundle. [Results and limitations](../development/2026-12-23-p311.md).

## P3.10 (2026-12-23) · Editable text

PNG redraw checks for unassigned words, small glyph clusters and table cells. It separates long rules from strokes and tests native TEXT placement. Inspect `recovery` and `alignment` in `engine/final/*.text.json` for accepted labels, skipped conflicts and anchor changes. The existing `--authorize-ocr` limit includes unassigned line crops. External font inventories are offline diagnostics only. [Evaluation and limits](../development/2026-12-23-p310.md).

## P3.9 (2026-12-23) · Text recovery

- `pnpm cader skills show text-recovery` describes the read-only skill for main and vision roles. The PNG redraw engine runs the local specialist automatically. It examines additional native lines, rereads difficult characters with clear gaps, fits installed fonts, and checks proposed content changes against the same region at two scales. Reading this skill grants no tools. Chat keeps the usual CAD approval and does not enable the paid OCR endpoint.
- `pnpm live-smoke --vector-redraw <sheet.png> --authorize-write --authorize-ocr` permits up to two paid DeepSeek OCR crops from different categories and one independent vision read of the first disputed crop if the budget permits. Normal planning and final visual review still apply. Omit `--authorize-ocr` for local OCR only. Use `--local-only` to disable all model calls. Combining those switches is rejected. Inspect `line-receipt.json` in the private run when crops were selected. A cached line still needs authorization for a new vision call. An unreadable third opinion vetoes that correction.
- As of 2026-12-24 the optional [local CAD character classifier](../development/2026-12-24-p315-dataset.md) checks unclaimed labels. The pinned private file is `.cader/skills/cad-character-ocr/characters.bin` under the working directory. A missing or mismatched model sets `recovery.cad_unavailable` in `engine/final/*.text.json` and local OCR continues. Inspect `cad_checked`, `cad_recovered` and the `adaptive` font trials separately. A font match or a successful replot cannot certify the transcription.
- For an explicit plan, `pnpm live-smoke --sheet-ocr .cader/runs/plan.json --line --authorize-model` requests text_recognition for each crop, up to 680 pixels per side before 3× enlargement. The P3.8 plan schema and per-plan limits apply. Line caches and pending claims live in .cader/runs/ocr-line-v2. Conflicting, incomplete and unverified readings do not authorize a CAD edit. [Evaluation and known limits](../development/2026-12-23-p39.md).

## P3.8 (2026-12-23) · Native OCR and regional verification

- The single-sheet PNG engine now also reads original-size word crops locally. Use `--local-only` on the existing redraw command to keep model calls off. The native folder contains inspection.json with ranked pixel windows, density and alignment warnings. Rotate or resize the view only after selecting the source rectangle.
- `pnpm live-smoke --sheet-ocr .cader/runs/plan.json --authorize-model` explicitly sends paid PNG crops to DeepSeek OCR using the configured vision credential. The plan is an array of 1–50 objects shaped like `{"path":"inputs/sheet.png","sha256":"<64 lowercase hex>","windows":[[10,20,640,512,0]]}`. Paths start at .cader/runs. Use 1–24 rectangles per sheet in left, top, width, height, clockwise degrees order. Each side spans 16–2048 native pixels and rotation is 0, 90 or 270. Private results and request markers stay under .cader/runs/ocr-layout-v1. A failed or outstanding claim is never automatically resent. Check the summary and claims before continuing. Four failures stop scheduling further sheets. See the [local fusion and evaluation workflow](../development/2026-12-23-p38.md). Ordinary redraw never calls this endpoint.
- Add `--window 10,20,640,512` to `pnpm live-smoke --review-sheet <exports> --image <authorized.png> --authorize-model` for a paid check of aligned original and reopened plot crops. Planning still receives a sheet overview. Read review_window and review in verification.json. A window cannot approve a sheet. Exit 0 means the procedure succeeded, 1 signals failure and 2 indicates incorrect usage.

## P3.7 (2026-12-23) · Automatic PNG redraw in chat

From the Windows repository root run `pnpm cader chat --workspace "D:\drawings"` with an existing directory. Start a fresh session with the default main model. Use `/open "D:\drawings\sheet.png"` followed by **Redraw this drawing**, or submit `Please redraw @"D:\drawings\sheet.png"`. Selecting an image alone does not draw. The main agent can request one isolated batch. Chat reports the DWG path, readback count, corrections and review status. Continue shows the previous record without replaying the drawing.

- Default ask requires confirmation. Read-only mode and a write barrier block execution. Workspace-write and full-access still write to a fresh drawing only. The configured models receive an overview, reference view and actual plot view. Charges may apply. Use **Local only redraw this drawing** to skip model calls. See prerequisites below.
- Automatic selection is limited to a plain whole-sheet copy of one PNG. Explicit filenames, custom edits, selected skills and pending quality work keep their existing routes. The vector entry accepts PNG up to 10 MiB and 64 million pixels. Ordinary image limits are unchanged. Above 6 million pixels, independent review uses paired views up to 2,304 pixels on the long edge. Reconstruction and pixel checks keep the original resolution. Check small labels separately.
- `pnpm live-smoke --chat-redraw <sheet.png> --authorize-write [--local-only]` exercises InteractiveSession in a new private test workspace. Existing barriers are preserved.
- `pnpm live-smoke --sheet-series <exports> --inputs <inputs> --authorize-write [--wait-for-exports]` processes 1–50 unique PNGs. Use directories under .cader/runs containing manifest.jsonl and PNGs in inputs, with matching .cad.json, .semantic.json and .metrics.json in exports. Optionally wait up to one hour for the preview PNGs. Check exports/acceptance/summary.json and per-sheet native records. Existing output directories are refused. Reconcile failed runs before another attempt.
- `pnpm live-smoke --review-sheet <exports> --image <authorized.png> --authorize-model` requests paid review of one existing batch. It verifies a private snapshot and leaves the original DWG intact. See review and quality_accepted in verification.json. For these three commands, exit 0 indicates workflow and local verification success, 1 failure and 2 usage error. Check visual and engineering quality separately.

## P3.6 (2026-12-23) · Redraw one PNG as an editable DWG

Run from the repository root. This mode needs Windows, Simplified Chinese AutoCAD 2026 Core Console with full-bleed A3 in DWG To PDF.pc3, SimHei, pdftoppm on PATH and available RapidOCR weights. Use a local PNG with both dimensions in 32–32000 pixels and at most 64 million pixels. Check physical scale separately. Coordinates use the input pixel grid.

~~~powershell
uv sync --project cader-mcp --locked --extra vision --group corpus
pnpm cader redraw --image "D:\drawings\sheet.png" --permissions workspace-write
~~~

By default the configured agents receive a layout thumbnail, the reference image and the plot from the reopened DWG. Model fees may apply. Use authorized images only. With `--local-only`, local reconstruction, native correction and reopening run without a model request. Provision OCR weights first. This noninteractive command requires explicit `--permissions workspace-write` or `full-access`. Both restrict writes to a fresh private drawing. Omitted permissions, ask, read-only and --mcp are rejected. The existing `exec --intent redraw` uses its original MCP workflow.

The equivalent acceptance command is `pnpm live-smoke --vector-redraw <sheet.png> --authorize-write [--local-only]`. Each invocation creates a new run. To verify an existing private batch, use `pnpm live-smoke --sheet-redraw <private.cad.json> --authorize-write [--plot-size WxH]`. Supplying the original dimensions adds proof.pdf. This batch-only command skips automatic layout correction.

- Follow runDirectory under `.cader/runs/vector-*/`. Deliver `native/result.dwg`. Compare `native/draft.png` with `native/proof.png`. See `native/changes.json` for corrections and reversions and `verification.json` for review and checks. The intermediate DXF predates native corrections.
- One correction pass adjusts the position and height of eligible horizontal MTEXT only. Exit 0 indicates workflow and local verification success, 1 failure and 2 usage error. A drawing can be available for inspection even after a negative or uncertain review. Check `quality_accepted` separately. It requires four consistent visual judgments, local checks and no differences in the internal connectivity comparison. It is false in local-only mode. Independent netlist, text and scale checks are still required, so `engineering_verified` stays false. If a write is unresolved, preserve the directory and reconcile dispatch.json, native files and readback before any further action.

## P3.5 interactive redraw

**P3.5 (2026-12-23)** Test the interactive redraw workflow with one authorized local PNG or JPG. This sends the input and review screenshots to the configured models and may incur charges. Substitute your input path.

```powershell
pnpm live-smoke --mcp configs/mcp/AutoCAD.local.yaml --quality --image .cader/runs/sample.png --authorize-write
```

This combination uses a fixed redraw request in a fresh session. It authorizes CAD writes in a newly bound working drawing and requests delivery of a uniquely named redraw-xxxxxxxx.dwg. Omit `--task` and `--expected-image`. Inspect source binding, quality checks and file verification in `.cader/runs/quality-*/verification.json`. Follow `redraw.runDirectory` for repair rounds and the actual DWG path. Reconcile any failure before retrying. Check device identities and connectivity independently.

In new v14 indexes, `sheet_hints` may contain a read-only `device_hint`. The score measures OCR confidence for the tag alone. The standalone `--sheet-redraw` below also checks restricted block definitions, INSERT and rotated TEXT after reopening. This separate path runs without the Agent. See [offline semantic reconstruction and repair limits](../development/2026-12-23-p35.md).

If the save succeeded and the final reopen was refused before dispatch with `OTHER_EMPTY_DOCUMENT_OPEN`, use this independent copy check on Windows with Simplified Chinese AutoCAD 2026. Substitute a trusted local session directory name. It checks the path, size, digest and save receipt, then compares a reopened copy against the pre-save LINE, CIRCLE and TEXT snapshot. Unsupported types and failures exit nonzero. The check leaves the original drawing, COM operations, barriers and session verdict unchanged.

```powershell
pnpm live-smoke --verify-agent-save quality-<session-uuid>
```

**P3.4 (2026-12-23).** New v13 indexes may show `assembly_hints` in `cader_source_worklist` for possible open contacts and bodies split by wires. Verify each location and preserve gaps. These hints add no writable IDs.

On Windows with Simplified Chinese AutoCAD 2026, run a native check on the private entity list produced from a reopened DXF by the [offline workflow](../development/2026-12-23-p34.md). Substitute the name of your export.

```powershell
pnpm live-smoke --sheet-redraw .cader/runs/p34-new/final/SHEET.cad.json --authorize-write
```

This standalone mode requires explicit write authorization and a `.cad.json` under `.cader/runs/`. The repository Python environment starts Core Console with a new empty drawing and saves a unique `.cader/runs/sheet-cad-*/result.dwg`. It edits and restores one object per type, reopens the drawing and checks each entity. See report.json in the same directory. It uses no MCP or paid model and cannot be combined with other live-smoke options. Usage errors exit 2. On failure (exit 1), inspect the run before considering another attempt. Exit 0 covers the serialization and edit checks only.

**P3.3 (2026-12-22).** New v12 indexes scan the sheet for candidate bodies and leads. In indexed redraw, `cader_source_worklist` may show up to eight `sheet_hints` near the current page. For example, `paired: true` means two facing ports share uninterrupted axial ink. `branch` stops a trace. Check labels, crossings and transformed copies against the source. These hints add no selectable IDs or permissions. An empty list can reflect OCR overlap or a lack of visible leads. The 40 MP index limit still applies. [Offline full-sheet replay](../development/2026-12-22-p33.md)

**P3.2 (2026-12-22).** In a controlled `cader_source_geometry_group` observation, `structure_regions` groups suggested subqueries by matching local ink. Requery each location within the current owner scope. `structure_hypothesis.shapes` can suggest lines, polylines, arcs or circles without a symbol library. `reused` indicates a shape translated within the same drawing during this invocation. Check the visible contacts, glyphs and actual group membership again. Raster adjacency cannot establish electrical connectivity. [Replay and limitations](../development/2026-12-22-p32.md).

**P3.1 (2026-12-22).** The [expanded local library](../development/2026-12-22-p31.md) adds eight orientations. For a matched symbol, `basis` distinguishes registered and vector-only examples. `copies[].shapes` suggests same-size, same-orientation occurrences inside the current query, with `lead_shapes` measured separately. Check each one against the source, especially glyphs, junctions and ports. There is no automatic placement. Additional OCR requires nearby possible glyph ink. Move v2.json out of the cache to restore v1 matching.

**Local P2 hints (2026-12-22).** When the [private P2 asset](../development/2026-12-22-p3.md) is installed, `cader_source_geometry_group` may return `symbol_hypothesis` with a tentative category, bounds and up to 16 line or circle shapes in original pixels. Empty shapes mean classification only. For nearby wires, label searches may include `separated_ocr.alternatives` from an extra OCR pass on a copy. Use these to locate a detail, then verify it on the original. Main still selects the proposal. Source checks, permissions and visual review remain required. If absent, check the working directory and asset checksum. Missing or invalid assets leave the original tools available.

Controlled `cader_source_geometry_group` queries may offer `measured_circle_hypotheses` beside line measurements. These are incomplete, unclassified source-pixel measurements, including measured grayscale widths; glyphs and false detections remain possible. Only complete in-bounds circles become optional shape hypotheses. Omitted extents and detection limits stay explicit, with no clamping, automatic scope expansion or selected drawing plan. Main chooses a complete proposal, including other strokes; retained Native members still undergo combined source support. Source roles, coverage/grayscale/topology, Native, permissions, budgets and actual visual acceptance remain required.


During a complete-source sweep, a valid independently located failure in an actual bound local source/CAD pair can return control to Scheduler before the rest of that failed window is checked. Unseen parts and retained details remain pending; the partial bundle cannot pass acceptance. Scheduler still obtains the fresh Native post-query before routing a controlled repair. Guess-only locations, uncertainty or invalid capture bindings cannot use this route. Post-edit local verification and final complete-window/global/DWG checks remain required.


During bounded compound-graphic repair, `cader_source_geometry_group` offers current `preservation_options`. Main may explicitly select eligible unchanged whole interior members through `geometry.preserve_ids` of the existing `cader_apply_source_batch` tool. The outer `ids` must still name the complete queried group. Retained Native IDs/history are unchanged; replacement plus retained paths undergo the same whole-ROI source, role, topology and Native gates. New inside shapes plus retained paths are limited to16, each retained path to256 points. Crossing paths, text and unknown members are ineligible. At least one member must change; all-retained no-op/add-only proposals are refused. A delete-only replacement still requires combined source support and actual local visual review. Original complete-window/global/DWG acceptance, permissions and cumulative limits remain mandatory. Omit `preserve_ids` for the prior complete replacement behavior.

Visual retry allowances follow the source, document and current Native evidence. Edited geometry requires fresh verification; unchanged evidence retains its retry limit across resumes. Cumulative task costs and deadlines remain in force, and local passes do not replace whole-sheet or DWG acceptance.

`max_correction_rounds` in `configs/runtime.yaml` defaults to `3` and accepts an explicit `1..256`. This supported range does not automatically extend an existing task budget. In `ask` mode, task approval discloses the actual round limit; declining an extension creates no new authorization record. Approval, task state and CLI output show the actual limit. Increasing it preserves consumed rounds, costs and the original clock, without releasing barriers or weakening acceptance. MainAgent cannot change this setting. During complex path repair, the dynamically offered `cader_fit_source_path` can supply local source-pixel curve candidates for the existing controlled refinement entry; this readonly tool grants neither write authority nor quality acceptance.

If one reported defect group has no safe progress, Scheduler can offer another within the same correction pass. Up to4 groups share a pass; later passes retain attempted groups and the next cursor. The host can also prepare readonly numeric candidates for up to8 already scoped paths. Main still chooses operations and all source, Native and visual gates remain mandatory.


**English** · [简体中文](README.zh-CN.md) · [Project home](../../README.md) · [Documentation](../README.md)

**Applies to Cader 0.4.0-dev.17 · Updated 2026-11-28**

## dev.17: source worklists for large line drawings

Large (at least 8 million pixels) monochrome reference redraws can use a local OCR/path proposal index when the optional vision environment and updated AutoCAD-MCP `draw_polyline.width` / `draw_text.fit_box` support are available. Install explicitly from the repository: `uv sync --project cader-mcp --extra vision`; startup never installs packages. Missing dependencies or unsupported color imagery use the existing progressive observation flow. Simple drawings load no index. Tasks explicitly requesting engineering analysis, a netlist or BOM retain semantic verification.

The Agent chooses region order and stable source IDs. Harness compiles coordinates, uses the existing whole-Patch admission/permissions/serial writer, and verifies native geometry and actual rendered batches. Only unfinished IDs continue on the original live binding; committed/unknown requests are never replayed. Isolated OCR glyphs and unsupported stacked text remain editable native paths, with semantic interpretation unverified. Source proposals and residual scores cannot accept the task: full coverage, native readback, controlled visual review and requested DWG checks remain required. Local optional dependencies are separate from the AutoCAD-MCP conda environment. See [research, implementation and actual evidence](../development/2026-11-27-source-worklist-research.md).

Indexed construction returns compact acknowledgements for direct CAD writes as well as source batches. Full native postflight remains in the execution audit and independent verifier; creating a layer does not copy the entire drawing into model history. Explicit entity queries retain their native results. This changes context projection, not verification or permission checks.

Read-only closeups share a fresh native snapshot before and after the bounded observation group. Full-source windows are reviewed in groups of at most eight, with every window still required. Observations cannot accept an item or region before the fresh post-query; changed geometry, local writes, connection/target changes, frozen state or failed readback prevent acceptance. Native COM revision remains unsupported; this is guarded snapshot comparison, not an authoritative revision counter.

Batch native observations query the exact submitted IDs; they cannot replace the full-document count/cache. Full checkpoints still query and verify all known committed/verified source entities, including earlier batches, and reject unexpected entities. Region primitive completion and immediate round handoff may reuse the exact guarded full snapshot for at most five seconds, preserving its original timestamp; expiry or changed identity/operation count requires a new full read. Full-source windows and final acceptance retain fresh full reads. A name-only layer request reuses a fresh `list_layers` match without native creation (`native_creation_dispatched: false`); explicit color changes still dispatch and verify.

Indexed primitive closeups retain at least ten original source pixels of context on each side, and at least twice the native stroke width. This prevents a one-pixel residual stroke from filling the entire viewport. Entity IDs, exact native geometry checks and final paired full-source windows remain mandatory; framing changes do not modify geometry or constitute acceptance.

Confirmed indexed entities awaiting primitive evidence take priority over another drawing batch in the same region. Harness performs at most two additional read-only observation passes at that native write frontier; this does not consume CAD repair rounds or replay creations. Unresolved evidence blocks the region. Source recommendations can fill 64 spatially bounded IDs across the 32-item display pages; the Agent can still choose a different subset/order, with the same admission checks.

If the local source helper fails, the task pauses with its actual helper error and a private diagnostic containing bounded stderr and exit status. Explicit resource failures are reported separately. Harness stops further model/region retries and automatic SaveAs; it preserves the task rather than declaring the reference unreadable. After repairing resources/dependencies, `/quality resume` requires the original live connection and binding. This does not authorize inheriting an old drawing after a process exit. Fixed local CV workers use one numerical-library thread and receive no model credentials.

## dev.16: named source views

Scoped source workers submit positions in BASE, DETAIL_n or a returned LOOKUP_n image, using that image own normalized 0..1 coordinates. Harness owns the transforms; original dimensions and crop origins are withheld from these workers. Their crop tool also uses BASE normalized coordinates; global image viewing keeps its original-pixel interface. Crop slots cannot be rebound or expand the source scope. Dense unexecuted regions can refine within bounded depth, area and region-count limits; verified batches and whole-drawing acceptance remain distinct.


Region uncertainty and boundary-net reviews expose the same bounded high-resolution crop entry (at most two views per stage). Anchor locations are converted to BASE by Harness. A draft-text geometry failure reports actual native bounding boxes and the admitted source bounds; visual readability alone cannot override misplaced text.

A confirmed label-count overflow may refine a smaller unexecuted source region within depth 6, minimum pixel-size and the existing 64-region cap. It does not raise the observation label limit or waive coverage.

## dev.15: Request recovery and target checks

DSH retries a failed open model request at most twice for TRANSPORT/TIMEOUT/SERVER/RATE_LIMIT/EMPTY_RESPONSE. It preserves confirmed tool history, discards failed-stream tool calls and accumulates task time/tokens. QUOTA/auth failures are not retried. Exhaustion pauses the task with preserved progress instead of treating a provider failure as an unreadable region. geometry_only reports require per-target checks. Independent source/vision workers can read role-authorized registered skills; permissions are unchanged.

## dev.14: scoped source and native visual checks

Scoped analysis uses the BASE crop frame. Indexed label OCR reads a fixed location without resubmitting bounds. A partial-draft checklist is compiled from independently agreed traces; whole-source coverage stays pending.

Batch reports bind the actual document, snapshot, scope ID and entity IDs. Native WCS-window PNGs and small-text closeups require the updated AutoCAD-MCP; unsupported services leave verification pending, never claiming an enlarged extents image is native high resolution. Window, actual pixel dimensions, hashes and restored plot state are checked. Unobservable pixels without proven geometry defects retain REGION_VISUAL_EVIDENCE_UNCERTAIN rather than triggering blind repair loops. `/quality` and same-connection `/quality resume` retain evidence; unknown outcomes and cross-process ownership rules remain enforced.

A partial draft checks independently admitted primitives and text. Unobserved stroke weight, fill, color, font style and complete topology remain pending for later acceptance. Small text and tiny primitives receive up to three native close-ups from actual bounding boxes. Independent source/vision workers do not inherit another region’s stale capture state.

A background line may cross a local image edge. It does not block the batch only when verified native window settings match the scope and all declared target bounding boxes lie inside. Visual and geometry checks must still pass.

A geometry_only local report must provide per-entity geometry_checks for visibility, text readability or expected absence, consistent with its scoped verdict. Harness keeps full-source style, coverage and topology pending separately. Actual unobservable targets remain pending.

## Progressive complex drawing (dev.13)

A successful readonly lookup is not a stage submission and cannot hide truncation or an empty response. Drawing/correction retains bounded checkpoint/readback/replanning recovery, without raising output limits or replaying confirmed operations. Recovery context carries complete evidence hashes/counts and the latest 32 operation IDs; omitted history remains durable.

Switching verification scopes consumes no retry slot; actual review reservations do. Legacy zero placeholders may be omitted by the new runtime while all positive counts, per-scope retry limits and cumulative task budgets remain. `VERIFICATION_SCOPE_LIMIT`/`VERIFICATION_SCOPE_INVALID` identify scope ledger/binding failures, not provider balance, a frozen CAD write or accepted quality. Clearing history is not a recovery method.

A paired source-window explicitly permitting crossing crops evaluates actual content inside that window. Matching boundary fragments neither verify an invisible complete literal nor alone require an outside-window uncertainty. Unobservable required in-window content, misalignment or CAD-only truncation remains unresolved. Original full-window unions, global checks and DWG gates are unchanged; a report with unresolved necessary evidence cannot pass.

An out-of-scope geometry proposal may return bounded `scope_diagnostic` facts: zero-based primitive/point indices, resolved original-source pixel coordinates, and separate allowed centreline and pen-envelope bounds. This explains a rejection, not drawing approval; the request is not dispatched. Agent must inspect the source and correct its proposal or query a new complete group within the existing authorized area. No snapping, widened bounds or skipped verification is implied.

Batch review receives only committed batch requirements/entities; regional and final review retain the full original request. An unbuilt canopy is not a defect in a trunk-only batch. Batch handoff does not request full-region acceptance. Two unchanged read-only preparation slices (up to 12 DSH model steps each) are allowed; the third consecutive slice with no entity or confirmed-operation progress stops safely. Confirmed layer setup counts as progress.

Optional `generation.progressive_reasoning_effort` in `configs/models/MainAgent.yaml` applies to bounded progressive decomposition, local planning and drawing/correction (`off` for progressive stages in the shipped configuration; ordinary MainAgent requests use `low`). The 8192 output limit is unchanged. Omit it to inherit the ordinary setting. `model.route` records the request; this setting neither replaces verification nor guarantees against truncation. Existing task budgets and output-truncation recovery still apply.


`progressive-drawing` is a registered, read-only workflow skill for MainAgent and VisionAgent. A reference of at least eight million pixels, an explicitly complex request, or staged/region-based drawing selects it automatically. Simple drawings keep the short workflow. Catalog descriptions remain available; skill text and decomposition, verification or recovery references load by stage, with resource hashes in `skill.loaded`. Skills grant no write authority.

The selected skill body is loaded on demand and remains stable within one Agent run. It belongs to the stable prompt projection, so each budget update does not append another copy to history. Task phase, permissions, allowances and image evidence still refresh each step; subsequent stages select their own resources. This does not compact the operation ledger, reset usage, expand permissions or constitute acceptance.

The verification/repair resource separates Main planning from evidence roles and puts complete groups, primitive counts/extents, ports and explicit repair goals first. Historical faults remain in development records. Registration and stage-based loading are unchanged. A loaded or shorter prompt does not substitute for actual writes and independent acceptance.

At the eight-step indexed repair planning boundary, a new explicit non-dispatched, recoverable preflight refusal can qualify for one reviewed continuation in the same DSH conversation. Source/connection/document binding must hold, with no CAD writes, unknown outcome, active batch or pending revision. An unchanged repeated refusal does not qualify. Up to eight additional planning steps retain feedback, actual usage and image allowances; invocation and total-task caps still apply. Writes and unresolved transactions return to the existing scheduling/verification path; planning continuation grants no write approval.

Local geometry candidates receive source-only numeric preflight first. Unsupported proposals return the existing refusal without an additional full-CAD observation for that candidate. Supported proposals still require fresh Native preconditions, independent source roles and a post-review Native bracket before the existing approval, serial writes and visual acceptance. Known partial prefixes retain their original transaction recovery.

The readonly geometry-group query can also present existing axis measurements as `measured_line_hypotheses`: up to16 unclassified line candidates retaining exact fractional coordinates and effective ink widths, with separate optional port-reference variants. Main selects from the actual source and submits the same complete group IDs, group_ref and source-pixels coordinates. This incomplete list is neither an automatic drawing plan nor approval; curves and short strokes may be absent. Source coverage, independent roles, Native, permissions, budgets and visual acceptance still apply. Simple tasks do not load progressive drawing context for this capability.

If an initially short reference workflow fails its semantic source Gate before any native writes, Harness may select the progressive skill once on the same task/runtime without resetting budgets. It never adopts earlier CAD progress or retries provider/budget failures through this route.

Harness obtains a full-scope region plan (explicit rectangles or program-derived cells from model-selected cuts), authorizes a new owned document under the existing policy, then observes and draws each region. Every effective batch receives native readback, structural checks and actual vision review. Failure returns control to Scheduler; local corrections allow at most three attempts. Unrecognized regions may split. Geometry agreed by two independent source readings can form a **partial pending draft**, never complete coverage. Acceptance still requires all regions, shared boundaries, cross-region conditions and requested DWG delivery proof.

On the same live connection, `/quality resume` verifies the original request, source/plan hashes, document, confirmed ledger and fresh native state before continuing unfinished progressive regions. Verified regions are skipped; budgets, visual evidence and correction counts persist. Restart, reconnect, external document changes, unknown writes, readback failure or checkpoint failure cannot automatically resume writing. Checkpoints use a temporary file, fsync and rename; failures retain the old checkpoint and temporary evidence.

```text
Create a new drawing and reproduce this complex reference in regions: D:\CAD\source.png. Save the completed drawing to D:\CAD\result.dwg.
/quality
/quality resume
```

The cumulative scheduled-task limit `max_task_model_steps: 400` is separate from ordinary `max_model_steps: 100`. Default total duration remains 30 minutes; token/tool/CAD/round limits still apply. An explicit `max_task_duration_ms` may allow up to 24 hours (for example, `21600000` for six hours); resumption preserves the original start and totals. The higher configurable ceiling grants no automatic time or token allowance. Source/visual allowances are bounded per region and also share task-wide usage limits. Large references may remain pending because of unresolved source facts or total budgets. Skill registration does not prove arbitrary large-drawing reconstruction. See [actual regression and limitations](../validation/2026-11-27-progressive-drawing.md).


The original two-task P1 client regression passed: house 6/6 and complex sketch 13/13, with 37/83 entities in the actual read-only verification documents and independent native checks; the circuit also passed eight-net/nine-label validation.

2026-11-26 ordinary COM file-artifact P1: a capable MCP saves DWGs in an exclusive `artifact-*` subdirectory of the requested parent. Use the returned actual path; the original intent is retained as `requested_path`. Files are not overwritten or moved back. Later saves on this working document keep the original requested parent. COM SaveAs changes its label/FullName without transferring lifecycle identity.

The main Agent can call `cader_verify_dwg_artifact`; the Harness also verifies delivery before completion. Only the current authorized task's registered artifact is eligible, with no arbitrary path/document arguments. Verification documents remain separate, read-only and unmanaged. Repeated verification queries the registered document rather than reopening it again. `/quality` exposes the actual path, SHA, delivery state and `legacy_summary_partial` scope; file-verification counters are separate from CAD writes. Unknown file dispatch and ACK-after-observation failure retain a barrier that geometry recovery cannot clear. A proven pre-dispatch refusal can be retried against the same artifact. Older services retain legacy saves with no independent-reopen claim. [Integration and joint validation](../validation/2026-11-26-com-artifact-p1-integration.md).


Final live regression (b062b51): the original red-roof/blue-wall/tree case passed 7/7 and the original complex sketch 12/12, including automatic quality checks and independent read-only DWG reopening. Original drawings and old barriers remain intact. [Results and limits](../validation/2026-11-25-p0-quality-fixes.md).

The current P0 patch adds these behaviors; full live-regression results are tracked separately:

- A complete custom reference-schematic plan must share one global axis scale/translation with the source observation. Components, pins and label guides use the same transform. Drift is rejected before CAD dispatch; `source_layout:true` remains available. Arbitrary per-component rearrangement or rotation is not supported by this entry.
- When required deterministic checks pass but vision remains uncertain, Harness permits one additional evidence review using the same verified capture. Original reports remain intact; the program does not force a pass. Remaining uncertainty stays pending.
- `/quality accept [review comment]` is a user-only final-DWG review entry. Explicit natural-language manual-review declarations use the same confirmation flow. The terminal proactively asks for review when a verified DWG has only visual conditions unresolved. CAD-tool approval does not count as human acceptance.
- Human acceptance binds the task, original automatic manifest, source/image evidence and DWG hashes. Changed files or evidence invalidate it. `/quality` shows automatic and human results separately. Acceptance covers only the delivered DWG; it grants no continuation authority, does not clear unknown barriers and cannot override structural failures. File review after restarting does not adopt an old CAD document.

2026-11-25 human acceptance: the user inspected both final DWGs and confirmed no issues. Their hashes still match the regression artifacts; both deliverables are now human-accepted. Historical automatic visual uncertainty is retained separately, without claiming a model pass or treating it as proof of a final drawing defect. Those historical cold-start and coordinate-frame defects are addressed by the current P0 patch; see [the current validation report](../validation/2026-11-25-p0-quality-fixes.md) for actual live results. [Human acceptance and automatic history](../validation/2026-11-25-original-joint-regression.md).

Recorded automatic regression (14ada93): the warm house/red-roof/blue-wall/tree case passed 7/7 and independent DWG reopening. Cold new-document creation failed during MCP name observation. The original circuit passed eight-net/nine-label/native-DWG checks, but visual layout acceptance remains pending. That historical version did not consistently remap source-projected label guides. The current patch adds shared-frame validation; the historical defect is not a description of current code. The read-only receipt contract passed 7/7 with an active document, which is separate from drawing acceptance. [Current results and open defects](../validation/2026-11-25-original-joint-regression.md). Earlier original-circuit success refers to another historical run.

2026-11-25 execution evidence: when a COM server advertises `autocad-backend-evidence/1`, the execution owner selects its new receipt entrypoint per operation. Models retain the controlled CAD tools. Requests are persisted before dispatch; instance/document/request identity, native ACKs, observation stages and affected entity sets are checked. Uncovered operations such as polylines and layers retain their legacy entrypoints with working-document identity checks, without equivalent receipt guarantees. Old servers remain compatible. Broken advertised contracts fail connection; a failed dispatch never falls back to another mutator.

Document names are labels. Different IDs with the same name block writes; SaveAs on the same ID does not transfer ownership. Status distinguishes cached labels from the last explicit identity observation. COM revision remains unsupported. New drawing creation does not require an active document; only a verified working document created by this connection gains write authority.

| Valid receipt evidence | Execution behavior |
| --- | --- |
| `not_dispatched`, no native invocation or claimed effects | Pre-dispatch failure without freezing; corrections use a fresh request ID |
| All native actions ACKed, then `observation_failed` | Committed with failed observation; read-only reconciliation requires the original connection/document |
| Missing ACK, contradictory/foreign/missing receipt or dispatch timeout | Unknown and frozen; no replay or automatic unlocking |

With this contract, the main Agent can call `cader_cad_execution_status` to read its original current-connection request; it cannot supply an arbitrary request ID. The terminal states that this is read-only and leaves the barrier unchanged. Missing, expired, restarted or foreign records never prove non-execution. This entry does not automatically promote unknown outcomes. Capture still requires the independent plot-state restoration receipt; an execution ACK does not replace it.

Opt-in contract check: `pnpm live-smoke --mcp configs/mcp/AutoCAD.local.yaml --execution-evidence`. It uses no paid model, valid drawing operation or existing-document adoption. It performs real discovery, explicit read-only binding observation, deliberately invalid pre-native admission and journal negative checks. Without an active document, binding checks remain unevaluated and the command exits nonzero while retaining the other results. This is not drawing or quality acceptance. [Implementation, actual results and limits](../validation/2026-11-25-cader-execution-evidence.md).

2026-11-25 validation: the original complex reference circuit passed 12/12 checks with real models and AutoCAD, including safe response/budget continuation. Independent native DWG-copy reopening, eight nets, nine human-confirmed labels and source-symbol outline checks passed. This is one assisted reference case, not general OCR/physical-scale certification. Default CLI saving checks headers/hash/post-save CAD; native reopening was an additional regression check. [Evidence and limits](../validation/2026-11-24-reference-circuit-fix.md).

dev.12: reference circuits use model-planned components, named pins and external netlists, including branches and three-terminal devices. Harness schedules component, net and label units with readback checkpoints; all units still require independent geometry, topology, source-image and DWG acceptance. A unit check-in is progress, never task acceptance. The terminal reports unit progress and truncation retries.

Source-label units receive transformed placement boxes and font-size guides; check actual CAD text bounds and keep labels clear of symbols. Punctuation-only polarity/arrows are component details and are not redrawn as duplicate label units or imposed as unrequested literal-text counts. Active units receive their own data without repeating the full source report; the complete evidence remains on disk.

For reference schematics, explicit label confirmations are scheduled in batches of at most four, followed by connection confirmation and acceptance planning. The internal planning tool can select `source_layout:true` with its requirements instead of copying the complete source graph. This reuses model-observed objects/net groups, records any projection of approximate image ports onto component boundaries and applies the same plan checks before approval. It is a semantic layout reference, not a CAD operation sequence or physical scale; full custom plans remain supported.

Each component also receives its original `source_appearance` and sealed `appearance_requirements`; an abstract component kind must not replace the observed outline, fill, polarity or arrow with a merely similar convention. Visual models can still miss such differences; a passed model report alone does not prove exact symbol fidelity.

Every drawing unit receives the sealed measurable requirements and required layer names. Setup creates those layers; symbol/label work follows the plan's explicit layer constraints. Example names such as TEXT or SYMBOL do not override the accepted plan.

The per-response output limit remains 8192 tokens. Drawing/correction truncation, malformed model responses or model-response timeout permit at most two recovery attempts per verified drawing unit (two task-wide when no units exist): persist the ledger, verify the original connection/document and read back entities, then generate only missing short batches (at most eight operations per quality-task Patch). Native CAD timeouts are not replayed. Unknown writes, failed readback, changed bindings or exhausted total budgets stop continuation. Units share round allowances instead of resetting them. Internal source inspection has separate reservations bounded by its existing stages (at most 48: two partial-draft observations, two initial reads, one component inventory, two net reads, one label inventory, eight first-pass batches and 32 single-label retries). These are not Agent delegation slots. Final visual review retains its own capture/format limits, while all phases share the same task token/time/cost budget. Controlled visual exceptions save only a pending draft when the original binding, known writes, fresh guarded readback and file protection permit; unknown writes still stop saving.

Planning confirmation units share execution-round allowances instead of resetting them. CAD visual reports have at most two formatting attempts with up to four model requests each, reusing the same capture; a still-invalid report remains pending.

Default task limits are 400 cumulative model steps, 30 minutes and 16 explicit Agent delegations; cumulative tool/CAD/token limits and individual API timeouts still apply. Continuation is in-process only; `/quality resume` can continue unfinished progressive regions on the original live binding; other tasks retain verification-only behavior.

Before tracing schematic nets, an independent full-image component inventory checks position/port coverage, including unlabelled symbols. Existing pin indices are preserved; missing components are added with unresolved connectivity until traced. Unmatched prior components block drawing with `SOURCE_COMPONENT_INVENTORY_FAILED`. This check is separate from label inventory and cannot guarantee every visual interpretation.

Batch label rereading returns index/text/certainty without redefining image boxes. Single-item review may refine original-image bounds. Each reading permits up to three model requests; exhausted format repair preserves uncertainty. A later explicit user confirmation can resolve the task evidence while the failed reading/status remains recorded as human-resolved, never OCR success. Supplementary source crops are limited to two per reading.

The two label inventories are associated one-to-one. Independent inventory boxes remain the crop targets; shifted old boxes do not grow across neighboring labels. Case folding is used only to associate readings: conflicting case-sensitive values remain uncertain and must be reread or actually confirmed.

An independent source-net review checks terminal groups; a separate full-image inventory preserves every label occurrence. All labels are reread in batches of at most four, uncertain first, with one wider-context retry for unresolved crops. Unreadable labels/connections remain pending. `series_cycle` is reserved for explicit simple two-terminal series loops. Netlist verification checks queried straight-wire connectivity: interior crossings do not join automatically, and declared interior junctions need actual small circle markers. It does not simulate transistor behavior or certify electrical functionality.

Clear source observations that disagree must use the existing bounded local adjudication before drawing. A corroborated original can be restored; an unsupported changed grouping cannot silently become the contract. Historical disagreement still requires final source-fidelity review. If a clear final source partition contradicts the frozen plan, Scheduler saves a pending draft instead of attempting geometric edits toward that contract, even when native geometry has not yet passed.

A clear source rereading may correct an initially uncertain relationship while unrelated uncertainty stays pending. Only relations clear in both observations count as hard conflicts; bounded local rereading preserves already established clear groups.

Source-net review exposes a dynamic `membership` schema requiring every known terminal key exactly once; the program derives net groups and validates added component terminals. `SOURCE_NET_REPORT_INVALID` means the review failed to produce a valid structured report, not that the source image was proven ambiguous. `SOURCE_TOPOLOGY_UNCERTAIN` remains separate for unresolved source relationships.

When final source-topology fidelity is required, Vision reports original-image pin groups in `source_topology`; the program compares them with the CAD groups and native verification state. A clear matching source map and verified CAD contacts cannot be contradicted by demanding extra dots at T joints or pixel proof of microscopic CAD gaps. Genuine source uncertainty/mismatches still block acceptance. Overlap defects include wire IDs and intervals for local correction. Planning has up to two supplementary source crops per run; the attached image and independent observations remain available.

Explicit label clarifications may accompany the original request. The program records the submitted quote, source hash/position and original OCR reading; human confirmation is not reported as OCR success. An uncertain net is not a proven disconnection: a candidate may continue only when other clear terminal relations agree, and must pass the dedicated `source_topology_fidelity` image comparison. Clear conflicts or unresolved final vision still prevent completion. Final review includes relevant original-image details and coordinate transforms alongside the same CAD capture.

When the request contains a clarification, planning must review every remaining uncertain label. An explicit label clarification (`补充确认`, `标注确认` or `label clarification`) additionally requires reviewing all required labels, including clear OCR readings; genuinely uncovered indices need reasons and keep their original certainty. Quote binding is serialized and rolls back on persistence failure. Applicable values require exact user-quote bindings; uncovered indices need explicit `unconfirmed` reasons and remain pending. Source-inspection events are immutable snapshots. Image symbols do not imply a requirement for CAD block references; unrequested block-count gates are rejected before drawing.

For an ambiguous source connection, append `connection confirmation:` (or `连接确认：`) and your confirmed relationship to the request. Before sealing the plan, the Agent must bind the exact quote and source pins through `cader_confirm_source_connections`, or record why it cannot apply. Only confirmed merges are supported; unrelated uncertainty remains pending. Independent source review receives these confirmations and retains its raw reading separately. Human confirmation does not clear an unknown CAD write, authorize adopting another document, or imply unassisted image recognition.

For circuit redraws, “hand-drawn” identifies the source medium. Rough strokes and handwritten fonts are output requirements only when explicitly requested. Independent final vision compares the actual source and CAD images; preliminary model opinions are withheld to reduce anchoring.

If a queued Patch encounters a proven pre-dispatch rejection after budget renewal, the model receives its actual partial results and may replan missing operations. This requires the original connection/document and an unfrozen execution ledger; confirmed leaves are never replayed. Uncertain native outcomes still stop execution. Failed reservations remain spent.

Symbols must actually reach their declared ports; a polyline bounding box is not endpoint evidence. Proven coincident ports may touch directly without a zero-length wire. A final Patch may request program readback/check-in with `unit_complete`, avoiding an extra model request; missing contacts return acknowledged results and missing items for continuation without replay.

Cader CLI is a CAD agent terminal built on DeepSeek Harness. Describe tasks in a persistent conversation, select models and skills, reference images, inspect CAD status, or use a single command from a script.

This guide is versioned alongside the implementation. Proposed features are tracked in the [roadmap](../development/roadmap.md).

dev.11 separates visual business results from control handoff: `× cader_review_cad_view` means visual defects; `!` means capture/readback failure, an invalid report, clipping or uncertainty. Only a valid pass report receives `✓`, and independent Harness task acceptance still applies. `/quality` and historical status distinguish capture attempts from admitted vision-model request steps; failed captures do not count as vision calls, and these counters are not billing receipts.

With the updated independent AutoCAD-MCP, capture preflights before changing plot state and verifies restoration by readback. Only complete evidence matching this request, drawing and path can classify an unchanged/fully restored failure as pending without freezing. Other outcomes remain protected. Capture currently requires the model layout; paper layouts are rejected before changes, without switching user layouts. Restart the CLI and its MCP child process to load the update. Historic unknown barriers remain intact and old drawings are never automatically adopted. See [real original-house regression](../validation/2026-11-24-capture-restoration-fix.md).

dev.10 quality tasks automatically renew execution rounds within the original process: stop new dispatch, read and checkpoint progress, then continue on the same task, connection, drawing and grant. A Patch reserves its wrapper and all leaves before any mutation. An insufficient round admits none of its leaves; Scheduler dispatches only never-dispatched requests through the original tools before fresh model reasoning. Confirmed or unknown writes are never replayed. Changed bindings, failed readback or unknown writes stop continuation. Failed vision or post-review readback immediately returns control to Scheduler.

In [`configs/runtime.yaml`](../../configs/runtime.yaml), `max_tool_calls: 100` limits each execution round. `max_task_tool_calls: 600` counts total tool reservations, including Patch wrappers/leaves and vision tools. `max_cad_operations_per_round: 64` and `max_cad_operations: 400` limit round/task CAD writes. Reservations precede dispatch and do not mean entities committed. `validation_tool_reserve: 8` protects validation capacity. Patch schemas adapt to round capacity, at most 32 operations. Total limits do not reset: `max_execution_rounds: 12`, `max_task_model_steps: 400` and the default 30-minute task duration apply across rounds; `max_model_steps: 100` remains the ordinary invocation limit.

`max_task_tokens: 2000000` stops later requests using reported provider usage as a cost proxy, not an exact currency cap; it cannot undo an in-flight paid request. The CLI shows checkpoints, automatic renewal and total-limit pauses. The task's private `quality.json` retains observations, connection identity, confirmed operations, never-dispatched requests and budget counts. A paused task has not passed acceptance. Renewal is in-process only; restarting never restores write authority. `/quality resume` continues unfinished progressive regions or safely rechecks other tasks on the original binding, without replaying confirmed drawing or bypassing barriers.

Explicit live validation: `pnpm live-smoke --mcp configs/mcp/AutoCAD.local.yaml --quality --round-cad-budget 4 --task "Create a new drawing with 10 separate circles and verify it"`. `--round-cad-budget` is valid only with `--quality`, accepts 1–64, and reduces this test's round CAD allowance; the report also requires actual automatic renewal. This uses paid models and real AutoCAD in a private test workspace. See [implementation and evidence](../validation/2026-11-24-budget-continuation.md).

## Contents

- [Install and launch](#install)
- [Your first session](#first-session)
- [Interactive commands](#slash-commands)
- [References, keyboard shortcuts and Shell](#interaction)
- [Model, MCP and Skill configuration](#configuration)
- [Single commands and scripting](#commands)
- [Sessions and data](#sessions)
- [CAD capabilities and verification](#cad)
- [Troubleshooting](#troubleshooting)
- [Updates and feedback](#updates)

<a id="install"></a>

## Install and launch

### Requirements

| Dependency | Requirement |
|---|---|
| Node.js | 24.9.0 or newer |
| pnpm | 11.28.5; the examples below assume Corepack is available |
| Git | Fetch and update the source |
| AutoCAD and AutoCAD-MCP | Only for real CAD operations; keep the MCP environment separate |
| uv / Python | Optional Python MCP diagnostics |

Cader currently uses a **source build and local launcher**. A public `npm install -g` package has not been released. Terminal startup, help and offline smoke need neither a model credential nor AutoCAD.

### Windows PowerShell

With a supported Node.js already on PATH:

```powershell
git clone https://github.com/codesknight/Cader.git
cd Cader
corepack.cmd enable
corepack.cmd prepare pnpm@11.28.5 --activate
pnpm.cmd install --frozen-lockfile
pnpm.cmd build
.\cader.cmd
```

The `.cmd` entry avoids PowerShell resolving `pnpm` to a blocked `pnpm.ps1`. You do not need to relax the execution policy.

To type `cader` directly, install the launcher into a user-writable directory **already on PATH**. Use this example only if that user directory is on your PATH:

```powershell
pnpm.cmd run cli:install --bin-dir "$env:USERPROFILE\.local\bin"
cader --version
cader
```

The installer does not change PATH, overwrite an unrelated launcher, or install alongside a potentially shadowing `cader.ps1`. Otherwise, keep using `.\cader.cmd` in the repository.
The launcher points to this checkout; reinstall it after moving the checkout. A previously provisioned `.cader/tools/node-v24.9.0-win-x64/node.exe` can be selected by the Windows launcher; a fresh clone does not download it automatically.

### Linux / macOS

```sh
git clone https://github.com/codesknight/Cader.git
cd Cader
corepack enable
corepack prepare pnpm@11.28.5 --activate
pnpm install --frozen-lockfile
pnpm build
pnpm exec cader
```

The remaining examples use `cader` for the installed entry. Without a global launcher, substitute `.\cader.cmd` on Windows or `pnpm exec cader` on Linux/macOS. Run commands from the repository root unless changing the interactive workspace.

<a id="first-session"></a>

## Your first session

Create a root `.env` only if it does not exist; edit an existing file instead:

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

On Linux/macOS use `test -f .env || cp .env.example .env`. Set `DEEPSEEK_API_KEY` in your local editor, or provide it through the process environment. Do not commit or share `.env`. Natural-language tasks and `/compact` make paid model requests.

Launch `cader`, then enter these lines below the colored CADER banner:

```text
/help
/model
/skills list
/domain electrical
Explain which symbols, text and connections should be checked in a circuit diagram. Do not call tools.
/context
/exit
```

These are input examples, not an expected verbatim model answer. Startup automatically connects `configs/mcp/AutoCAD.local.yaml` when present and shows connection, discovered and exposed tool counts. COM `not_probed` is lifecycle metadata, not proof of a detected CAD version; actual CAD calls establish the native connection.

| Entry | Behavior |
|---|---|
| `cader` | Persistent session in a TTY; without a TTY, prints help and exits 0 |
| `cader chat --workspace "path"` | Starts a session in an existing directory |
| `cader chat --stdio` | Explicit piped text input; output remains human-readable and Shell approval is unavailable |
| `cader --help` / `cader --version` | No project configuration, model or MCP required |

<a id="slash-commands"></a>

## Interactive commands

Enter Slash commands inside the Cader session. Angle brackets denote a value to replace; square brackets denote an optional argument. Omit those brackets when typing.

| Command | Usage and current behavior |
|---|---|
| `/help` | Show commands and shortcuts |
| `/open <path>` | Select PNG/JPEG for subsequent turns; DWG registers metadata and reports `CAD_OPEN_UNAVAILABLE`, without opening AutoCAD |
| `/cd [path]` | Show or change workspace and clear reference grants; the parent Shell directory is unchanged |
| `/status` | Show workspace, model, permissions, MCP connection and scratch binding; COM reports lifecycle metadata |
| `/model [ID]` | List or select a configured model, e.g. `/model MainAgent`; changes the current main conversation selection |
| `/mcp list` | List configuration files |
| `/mcp barrier` | Read-only review of a legacy missing-argument barrier, its original journal and current tool schema |
| `/mcp resolve` | User-only review; matching evidence and explicit confirmation archive the old barrier and require a new scratch drawing |
| `/mcp use <config-path>` | Select MCP, e.g. `/mcp use configs/mcp/AutoCAD.local.yaml` |
| `/mcp tools` / `/mcp off` | Discover tools or disable subsequent connections; discovery does not grant the agent every tool |
| `/skills list` | List skills visible to the main agent |
| `/skills use <name>` / `/skills off` | Select or cancel preloading; the role-visible catalog remains available on demand |
| `/domain [ID]` | List or select guidance; currently `general` and `electrical` |
| `/context` | Show estimated text tokens, latest provider usage and reference count; the estimate excludes image/tool tokens |
| `/compact` | Request a model summary while preserving the archive; tools, MCP and delegation are disabled for this request; failure keeps the original context |
| `/clear` | Save the old session and start a blank conversation, retaining preferences |
| `/resume [session-ID]` | List or restore visible dialogue, summary and selections; never replay tools, Shell or CAD requests |
| `/undo` | General undo reports `CAD_UNDO_UNAVAILABLE`. Use `/drawing --undo-terminal` for a terminal copy in the current session |
| `/checkpoint` | Save the conversation and project-reference hashes; not a DWG backup or CAD database restore point |
| `/permissions [mode]` | read-only / ask (default) / workspace-write / full-access; also supports shell ask / shell deny |
| `/quality` / `/quality resume` | Inspect quality state or recheck on the same connection without drawing replay; at most three cumulative repairs |
| `/exit` | Save and exit |

Subcommands are expanded above; there are 17 Slash root commands. MCP connections persist across turns. Switching configuration/workspace, clearing/resuming a session, disabling MCP or exiting releases the connection. Resume resets permission to ask and grants no prior CAD write binding; a fresh connection requires a fresh scratch drawing.

| Mode | Queries | Scratch drawing/editing | Delete/overwrite |
|---|---|---|---|
| read-only | Automatic | Denied | Denied |
| ask (default) | Automatic | Approval | Approval |
| workspace-write | Automatic | Automatic within this connection's scratch drawing | Approval |
| full-access | Automatic | Automatic within this connection's scratch drawing | Automatic within authorized scope |

CAD writes target only scratch drawings created through this connection's `new_drawing`, never an inherited desktop drawing. Saving outside the workspace requires approval in workspace-write. Writes query actual entities afterward. Uncertain outcomes persist `.cader/locks/managed-write.json` and freeze further writes; COM lacks request reconciliation, so inspect the original journal and drawing manually without deleting the lock and retrying. The fixed-plan scheduler shares this write lock.

<a id="interaction"></a>

## References, keyboard shortcuts and Shell

### Reference images and drawings

```text
Assess directly observable facts in @benchmark/fixtures/vision-calibration.png.
/open "tests/images/my reference.png"
List unreadable regions in the selected image that need a closer view.
Record the file identity of @drawing.dwg without inferring its entities.
```

Apart from the bundled calibration image, these filenames are examples; replace them with existing files inside your workspace.

- Use `@draft.png`, `@"path with spaces.jpg"`, a plain local PNG/JPEG path or `/open <path>`. Explicitly selected external images are copied into hash-bound workspace `.cader/references/` snapshots, without expanding Agent file/Shell access. Quote paths containing spaces. DWG references must remain inside the workspace.
- PNG/JPEG limits are 10 MiB and 40 million pixels. One original image is active per turn; a newly selected image replaces it. The selection persists into later turns and is sent to a model configured for image input.
- DWG is limited to 64 MiB. Only its header, size and SHA-256 are recorded; drawing content is not decoded. PDF is unsupported.
- Snapshot hashes are checked before each turn. Reselect altered snapshots; changing an external original does not silently replace the selected image. `/cd` clears references and pending redraw requests. Images, Skills and drawing references cannot authorize writes.

```text
Reproduce the symbols, readable text and connections in "D:\sketches\draft.jpg" on a new blank drawing. Save as result.dwg.
```

Alternatively use `/open "D:\sketches\draft.jpg"` before your drawing request. A missing-image request is retained; select its path and say `继续` to continue. No GUI upload is required. The Harness reads source structure, plans/draws, compares the original with a real CAD capture and reports the actual DWG path. An omitted destination gets a unique workspace filename. Task approval includes saving that new file; overwriting another or externally changed file still requires approval. Completion requires both quality and file checks. When quality remains pending but saving is safe, output is explicitly a draft.

On the same connection, `继续` or `/quality resume` retains the original request, source hash, destination and repair limit without replaying confirmed geometry. Continuing a completed task does not draw it again. Reconnect/restart grants no old CAD write authority and cannot clear an unknown-write barrier.

### Keyboard shortcuts

| Key | Behavior |
|---|---|
| Tab | Complete Slash names, `@` references and `/open` or `/cd` paths; quote paths containing spaces |
| ↑ / ↓ | Browse this process's input history |
| Esc | Cancel running work; clear the input line when idle |
| Ctrl+C | Request cancellation and wait for cleanup when busy; exit when idle |
| Ctrl+D | Close input and exit |

Cancellation waits for the current runtime to clean up and never replays requests automatically. VT-capable terminals provide full editing; `TERM=dumb` uses simplified input.

### Run a user Shell command

```text
!dir
/permissions shell deny
/permissions shell ask
```

On Linux/macOS use an appropriate command such as `!ls`. Only direct user `!` input triggers Shell execution. Inspect the command and workspace, then type `y` to approve that invocation; the default is no. Windows uses PowerShell; Linux/macOS uses `/bin/sh`.
Execution uses your OS account and **is not sandboxed**. User `!` commands always ask and keep output outside model context. The separate `cader_shell` model tool returns output to the model: denied in read-only, approval in ask/workspace-write, automatic in full-access. `shell deny` hides Agent Shell and blocks user Shell.
The time limit is 30 seconds and the output cap is 64 KiB. Cancellation targets the owned process tree; prior side effects are not rolled back. Piped sessions cannot approve Shell.

<a id="configuration"></a>

## Model, MCP and Skill configuration

Editable assets live in `configs/`; credentials come from the root `.env` or process environment. Restart the terminal after configuration changes.

| Path | Purpose |
|---|---|
| [`configs/models/`](../../configs/models/) | Endpoint, model name, `api_key_env`, input capabilities and generation settings |
| [`configs/runtime.yaml`](../../configs/runtime.yaml) | Registered profiles, budgets, read-only tools and delegation limits |
| [`configs/mcp/`](../../configs/mcp/) | Separate MCP process and environment references |
| [`configs/skills/catalog.yaml`](../../configs/skills/catalog.yaml) | Skill names, role visibility and resource registration |
| [`configs/domains/catalog.yaml`](../../configs/domains/catalog.yaml) | Domain guidance |
| [`configs/prompts/static/`](../../configs/prompts/static/) | Stable coordination and role prompts |

### Choose a model

| Profile ID | Current model | Declared input |
|---|---|---|
| `MainAgent` | `deepseek-flash` | Text, images |
| `SubAgent` | `deepseek-v4-pro` | Text |
| `VisionAgent` | `deepseek-flash` | Text, images |

```text
/model SubAgent
/model MainAgent
```

Profiles reference credentials through `api_key_env: DEEPSEEK_API_KEY`; the configured `base_url` is `https://api.deepseek.com`. Never put the key value in YAML.
`/model` does not change worker configurations or permissions. Only the main agent delegates: up to five concurrent children, depth one. Declared image input does not prove recognition accuracy.

### Connect MCP and draw through natural language

Copy the example only when no local configuration exists:

```powershell
if (-not (Test-Path configs/mcp/AutoCAD.local.yaml)) {
  Copy-Item configs/mcp/AutoCAD.example.yaml configs/mcp/AutoCAD.local.yaml
}
```

Set `command` to the Python executable of your separate AutoCAD-MCP environment and `cwd` to that project. Relative `cwd` is resolved against the YAML directory. Start the required CAD environment, then enter:

```text
/mcp use configs/mcp/AutoCAD.local.yaml
/mcp tools
/status
Read and summarize the current layers without editing the drawing.
```

The MCP config path is relative to, and must stay inside, the Cader configuration root. Ordinary and managed HTTP profiles have different purposes. Selection does not start AutoCAD or switch backends.

Short names such as `/mcp use AutoCAD.local.yaml` also work. `/mcp tools`, status or the next task establishes the selected connection. Discovery of 44 tools does not expose them all: the dynamic executor reviews a subset of ordinary COM tools and excludes incompatible HTTP atomic APIs, VQA and arbitrary scripts.

```text
/permissions ask
Create a blank scratch drawing, a red layer, a 100 by 60 rectangle and a centered circle of radius 15. Query the result.
Move that circle five units right and save as test.dwg in the workspace.
```

The model chooses tools; the program shows concrete arguments and waits for `y`. A blank drawing requires no existing DWG or reference image. Agent file tools include `cader_read_file`, `cader_write_file`, `cader_edit_file`, `cader_glob` and `cader_list_files`, plus controlled Shell. File tools handle workspace UTF-8 text up to 64 KiB and exclude `.env*`, `.git`, `.cader` and CAD files. Overwrite/Edit ask except in full-access. Glob skips symlinks and private directories. Explicitly authorized host Shell does not provide a filesystem sandbox.
The current agent exposes only reviewed backend-status, layer and symbol-library reads; discovery may list additional tools.

### Select a Skill and domain

Managed checkpoint services may configure `checkpoint_timeout_ms: 600000` (1000–1800000 milliseconds). Only `execute_observed_operation` for `fork_checkpoint` and `get_checkpoint_snapshot` uses this deadline. Ordinary tools retain `tool_timeout_ms`; omitting the option preserves the ordinary deadline. Full Native snapshots of large drawings can take several minutes. A timeout still preserves an unknown outcome and requires reconciliation on the original connection: it never authorizes replay, reconnect or unlocking. This option does not implement background jobs or cross-connection recovery.

```text
/skills use cad-redraw-review
/domain electrical
Assess @benchmark/fixtures/vision-calibration.png, separating observable facts from unknowns.
```

| Bundled skill | Selection |
| --- | --- |
| `progressive-drawing` | Selected for large or complex drawing requests, explicit staging, progressive checkpoint resumption, and eligible whole-reference planning failures. MainAgent and VisionAgent load the relevant resources by stage. |
| `cad-execution` | Default for the CAD quality workflow without a reference image when no skill is selected explicitly. |
| `cad-redraw-review` | Default for authorized image tasks outside the progressive workflow when no skill is selected explicitly. |
| `electrical-quality` | Domain guidance after the acceptance plan identifies an electrical schematic. |
| `cad-inspection` | Available on demand to the main, subagent and vision roles for read-only CAD inspection. |

`/skills list` shows role-visible skills. `/skills use <name>` sets a manual preload, and `/skills off` clears it. The Scheduler still loads the resources required by the task and stage. New skills require explicit catalog registration.

During progressive repair, the second source-support refusal for the same geometry group in a repair turn returns control to the Scheduler before any CAD dispatch for that proposal. The failed group stays pending and other eligible scopes can continue.
Skill and domain guidance support planning and checking, without Shell, COM or CAD write permission. See the [model and MCP guide](../development/model-configuration.md) for configuration details.

<a id="commands"></a>

## Single commands and scripting

### Command reference

| Command | Purpose | Model / CAD access |
|---|---|---|
| `cader --help` / `cader --version` | Help / version; aliases `help`, `-v` | None |
| `cader chat [--workspace <directory>] [--stdio]` | Persistent conversation | Depends on input |
| `cader doctor` | Check Node version; not a complete CAD diagnostic | None |
| `cader models` | Show redacted model settings and whether credentials are configured | None |
| `cader skills list` | List main-agent skills | None |
| `cader skills show <name> [--resource <ID>]` | Read registered content or a resource | None |
| `cader exec "<task>" [options]` | Single natural-language task, default ask; calls requiring approval are denied without an interactive approver | Paid model; optional MCP |
| `cader harness-smoke` | Offline DSH component check; pnpm script name is `smoke` | No real model/CAD |
| `cader live-smoke --mcp <config> [--image <image> --expected-image <JSON>]` | Fixed read-only diagnostic; image expectation is optional | Real model and selected MCP/CAD |
| `cader cad-contract` | Export the controlled CAD contract | None |
| `cader cad-test --backend http --mcp <config> --plan <JSON> --output <DWG> [--authorize-write]` | Controlled reviewed geometry fixture | No model; real CAD writes after authorization |
| `cader cad-reconcile --run <run-directory> --mcp <config>` | Query an unknown request; never replay or unlock | Selected MCP |
| `cader assessment-check --assessment <JSON> --expect <JSON>` | Independent facts and abstract connectivity checks | None |

### Tasks and image regions

```powershell
cader exec "Summarize layers without edits" --mcp configs/mcp/AutoCAD.local.yaml
cader exec "Assess this image" --skill cad-redraw-review --image benchmark/fixtures/vision-calibration.png
cader exec "Inspect the upper-left region" --image benchmark/fixtures/vision-calibration.png --crop 0,0,128,128 --rotate 90
```

Ensure crop coordinates fit the original image. `exec` accepts `--permissions read-only|ask|workspace-write|full-access`, `--mcp`, `--skill`, `--image`, `--crop x,y,w,h`, `--rotate 0|90|180|270` and `--intent assess|redraw`. Cropping uses original pixels before clockwise rotation. Exec has no interactive approver; explicitly select workspace-write for automatic drawing and create a scratch drawing in that same task.
`assess` is the default. `redraw` requires `--image`, connected MCP and write permission, and uses the same source/fresh-drawing/file quality flow. Read-only or missing-image requests still return `blocked / WRITE_CAPABILITY_UNAVAILABLE`. Example: `cader exec "Redraw the reference on a new blank drawing and save as result.dwg" --intent redraw --image draft.jpg --mcp configs/mcp/AutoCAD.local.yaml --permissions workspace-write`. New workspace files can be saved automatically; exec does not auto-approve operations requiring confirmation.
Selections made with `/model`, `/mcp` or `/skills` do not affect a separate `exec`; that command uses configuration and its own arguments.

### JSON and exit codes

For strict JSON, call the built entry directly to avoid build logs from `pnpm run cader`:

```powershell
node apps/cli/dist/index.js exec "Explain the checks without tools"
```

Single-task reports are one JSON object on stdout; startup exceptions are redacted JSON on stderr. Help is plain text. The interactive terminal and `chat --stdio` do not implement a stable JSONL interface.

| Exit code | Meaning |
|---|---|
| 0 | Command or run succeeded; a read-only task can still have `task_status=unverified` |
| 1 | Runtime, configuration, model or connection failure |
| 2 | Invalid command or arguments |
| 3 | Task blocked or verification failed; `cad-reconcile` also returns 3 while preserving the freeze |

Read `run_status`, `task_status`, `verification`, `blocked_reasons` and `artifact` together. Neither `ok=true` nor model prose proves a DWG was created and verified.

<a id="sessions"></a>

## Sessions and data

```text
/context
/compact
/checkpoint
/resume
/resume session-00000000-0000-0000-0000-000000000000
```

The last line only illustrates the ID format; use an actual ID from `/resume`. `/clear` saves the old session and creates a blank one. Resuming never replays operations.

| Location | Content |
|---|---|
| Config root `.cader/sessions/` | Visible dialogue, summary, selections and reference identities; separate Shell audit events |
| Config root `.cader/checkpoints/` | Conversation and project-reference manifests, without drawing backups |
| Workspace `.cader/runs/` | Agent events and task verification reports |
| `.cader/artifacts/` | Explicit private output directory, including DWGs from controlled fixture runs |

Interactive configuration is discovered above the current directory or in the launcher's Cader checkout. `/cd` changes only the workspace. This is not arbitrary project initialization or layered configuration merging.
Visible dialogue can contain project information even after credential redaction. Keep `.cader/` private. Images are sent through the explicitly invoked model path and run records may include attachments; do not attach full sessions or original material to public Issues.

<a id="cad"></a>

## CAD capabilities and verification

The interactive agent and `exec` default to ask. A real text model has autonomously created a drawing/layer, drawn a line/rectangle/circle, moved the circle and saved a DWG with independent checks; see [execution acceptance](../validation/2026-11-20-agent-execution.md). The separate fixed-plan HTTP scheduler retains its save/reopen acceptance. Dynamic COM has no controlled reopen capability; these are distinct evidence paths.

Explicit paid-model/real-CAD acceptance (creates a scratch drawing and saves to the private run directory; approves CAD operations only):

```powershell
pnpm live-smoke --mcp configs/mcp/AutoCAD.local.yaml --execution
```

For advanced integration testing, first follow the [controlled execution guide](../development/cli.md#controlled-execution), configure the dedicated HTTP profile and authenticated Bridge, and choose a fresh output name. The following writes a real new working drawing; run it only after preparing that environment and deciding to execute:

```powershell
cader cad-test --backend http --mcp configs/mcp/AutoCAD.managed.local.yaml --plan benchmark/fixtures/managed-geometry.plan.json --output .cader/artifacts/geometry-001.dwg --authorize-write
```

`--backend http` requires a capability and does not switch the server automatically. Only the reviewed fixture hash is permitted; files are not overwritten by default. Unknown writes freeze further writes. Reconcile the original request without replay; do not delete locks and resubmit.

Unavailable features include arbitrary existing-DWG editing, controlled COM reopen, CAD undo, CAD snapshot recovery, full image-to-DWG execution, stable RunEvent JSONL and a public npm release.
See the [write policy](../architecture/controlled-writes.md), [real fixed-geometry report](../validation/2026-11-19-cader-cli-real-loop.md) and [terminal validation](../validation/2026-11-19-interactive-terminal.md).

<a id="troubleshooting"></a>

## Troubleshooting

| Symptom / error | Action |
|---|---|
| PowerShell blocks `pnpm.ps1` | Use `pnpm.cmd` or `.\cader.cmd`, without changing the execution policy |
| `cader` not found | Use `.\cader.cmd` or `pnpm exec cader` in the checkout; verify the installed launcher directory is on PATH |
| Old Node / missing build | Check `node --version`, use Node >=24.9, install dependencies and build; portable Node is not bundled in a fresh clone |
| Launcher installation returns `EPERM` | Choose a writable directory already on PATH, or use the repository launcher |
| `QUOTA` / `ACCOUNT_QUOTA` | Check provider balance, quota and model entitlement; this does not diagnose MCP connectivity |
| `AUTH` / `RATE_LIMIT` | Check credentials and endpoint, or wait for rate-limit recovery; never paste keys into Issues |
| `CONFIG_NOT_FOUND` / `CONFIG_INVALID` | Run one-shot commands from the checkout root; check YAML, environment references and image limits |
| `MCP_CONNECTION_FAILED` | Check the independent MCP Python, `cwd`, startup environment and server stderr; ordinary and managed profiles differ |
| `MODEL_IMAGE_UNSUPPORTED` | Select a profile declaring image input, e.g. `/model MainAgent` |
| `REFERENCE_CHANGED_RESELECT_REQUIRED` | Reselect the modified file with `/open` or `@` before another request |
| No Tab completion or color | Check TTY, `TERM=dumb` and `NO_COLOR`; only VT-capable terminals should use `TERM=xterm-256color`; `FORCE_COLOR=1` enables color |
| DWG `/open` or `/undo` unavailable | A current interface gap; do not expand the read-only tool list to bypass it |

The latest live terminal model probe returned `QUOTA`. Offline multi-turn behavior and Windows terminal interactions passed; successful live model multi-turn behavior is still unverified. Historical results do not determine your current account status.

<a id="updates"></a>

## Updates and feedback

After updating source, install locked dependencies and rebuild before launching:

```powershell
git pull --ff-only
pnpm.cmd install --frozen-lockfile
pnpm.cmd build
```

On Linux/macOS use `pnpm` instead of `pnpm.cmd`. Preserve `.env`, `*.local.yaml` and `.cader/`; resolve local Git changes before upgrading instead of forcing an overwrite.

When reporting an issue on [GitHub](https://github.com/codesknight/Cader/issues), include Cader/Node versions, OS and terminal, the command, a sanitized `errorCode`, and expected/actual behavior. Upload images only if they are explicitly cleared for publication.

CLI changes must update both language guides, help and examples in the same commit. Resolve documentation/implementation differences before acceptance. The [development process](../development/process.md) describes the checks; unavailable features retain an explicit status.


## v0.4 development snapshot: evidence, recovery and view feedback

`0.4.0-dev.1` introduced the reliability behavior below. Current dev.2 quality scheduling is described next; full v0.4 acceptance remains open.

- `/mcp doctor` queries the backend and separates transport, cached observations, scratch ownership and freeze state. The current COM backend may lazily launch CAD/create a default document when none exists; this is not an independent native side-effect-free health API.
- `/mcp recover` reconciles an acknowledged mutation/postflight read failure on the original connection. For a timed-out capture, it may also query that exact live backend request: matching completed execution identity, full `autocad-capture/1` restoration/cleanup proof, unchanged document binding and fresh Native readback are mandatory. A single original-status check is also attempted immediately after a capture timeout. This never repeats the export or accepts its old image; quality remains pending. Missing/pending/expired proof, other unknown writes, reconnects and historical barriers remain frozen. No lock deletion, CAD restart or implicit rebinding.
- Model tools `cader_cad_health` and `cader_cad_recover` expose those operations. Frozen mutation tools disappear from subsequent model steps. Already queued sibling requests return blocked_not_dispatched, distinct from an unknown dispatched operation.
- Private JSONL records preflight/dispatch/acknowledgement/postflight/artifact verification, original MCP failures, extractable HRESULT, call/operation IDs and stacks. Unavailable native thread/revision/MCP wire IDs are not invented.
- Entity-specific postflight uses get_entity with the returned ObjectID and labels observation_scope=affected_entity. It is not a full drawing listing. Document operations and explicit final queries still inspect the full drawing. Health counts are timestamped cached full observations.
- Polyline/hatch points must explicitly contain finite [x,y,z] values. Invalid arguments are rejected before dispatch without freezing.
- Reports include execution_evidence; a freeze forces ok=false and task_status=blocked even when the model finished normally. Terminal counts refer to operations, not entities.
- `cader_review_cad_view` captures the owned scratch view and automatically sends a real image attachment to the vision worker; no user reference or prior DWG save is required. Export changes viewport/plot settings and writes a private PNG under existing approval/serialization. max_visual_reviews_per_turn defaults to 4 (range 1–5). No authoritative pixel-to-CAD mapping is available; edits still require entity coordinates. Actual export timeout evidence means the complete visual correction gate has not passed.

Explicit mutually exclusive live entries, all using isolated new scratch targets:

```powershell
pnpm live-smoke --mcp configs/mcp/AutoCAD.local.yaml --reliability
pnpm live-smoke --mcp configs/mcp/AutoCAD.local.yaml --faults
pnpm live-smoke --mcp configs/mcp/AutoCAD.local.yaml --visual
```

Reliability is deterministic real-CAD A/B/E reproduction, with no model calls. Faults inject client-boundary response suppression/read failure/cancellation around real CAD writes; they do not claim native COM crashes or real packet loss. Visual uses paid real models to autonomously draw a seeded defect and request correction; implementation alone does not establish acceptance.

See [actual results and failures](../validation/2026-11-20-reliable-execution.md). The original Drawing8 barrier remains intact. Full-access and model changes cannot clear it. Adjacent MCP changes require separate authorization and have not been applied.

CAD failure lines display the code, stage and dispatched/not-dispatched status; full errors stay in private JSONL.

A CAD freeze also hides and blocks Agent Shell, including full-access, to prevent bypassing the write barrier. Direct user ! commands remain a separate individually approved host channel.

## dev.2: autonomous drawing quality tasks

Drawing, design/generation, redraw, diagram, layout and text-addition requests enter application-owned quality scheduling. Chinese polite drawing questions also count as tasks; capability questions remain inquiries. Simple move/rotate requests retain deterministic post-write observation without mandatory visual round trips. Complex drawings route to VisionAgent automatically; users need not request review or switch agents.

The CLI shows planning, drawing, geometry, topology, vision, correcting and complete/pending/blocked phases. The model submits an immutable requirement checklist and absolute component layout. Preflight rejects overlapping components, interior ports and nonexistent entity types. Actual CAD queries check supported counts, labels, segment/bounding-box intersections and two-terminal series graphs. Electrical tasks load the registered data-only `electrical-quality` skill; it contains no fixed drawing sequence or authority.

Default ask approves the concrete plan and owned scratch once, covering layers, drawing, captures and safe local patches to task-created entities, with at most three cumulative corrections. The approval explicitly includes deletion of those entities. Foreign deletion, saving/overwrite, files and Shell retain existing permission checks. Grants expire at task end. `cader_apply_cad_patch` batches drawing/edit/delete operations through the original schemas, guards, serial owner and journal. It stops at the first failure; committed operations must never be replayed.

Vision uses a strict report schema and one format repair on the same captured image; MainAgent and VisionAgent each allow up to 8192 output tokens by default. Quality tasks share 400 cumulative model steps; each ordinary verification scope allows four view reviews; the 100-tool execution-round allowance renews automatically within separate cumulative tool/CAD/time/usage limits. Ordinary nonscheduled turns retain the 100-tool limit. Cancellation, invalid reports, failed vision, unknown entity references, changed observations and suspected capture clipping cannot complete. Nonessential observations and geometry already proven by queries should not become visual defects. Uncertainty without a localized defect remains pending instead of triggering speculative edits.

```text
画一个带有 5V 电源和一个灯泡的串联电路图。
/quality
/quality resume
```

These are input examples, **not a claim that full real-CAD acceptance has passed**. `/quality` shows the latest checklist/evidence; `resume` rechecks on the same live connection and scratch, continues unfinished progressive regions (other tasks skip original drawing), and preserves the three-correction limit. Reconnect, exit or ordinary session restore invalidates that ownership. Quality resume never clears a write barrier; `/mcp recover` retains its existing conditions.

Private `quality.json`, `verification.json`, `events.jsonl` and execution journals retain requirements, phases, per-round checks, visual results, image hashes, observed-state digests and failures. Native `document_revision` and `pixel_to_cad` are unavailable and explicitly null. Referenced ObjectIDs must exist in queries; pixel-only edits are not authorized. The border test is conservative clipping evidence, not proof of full image coverage.

Explicit paid-model/real-CAD entry, creating an isolated workspace and actual scratch:

```powershell
pnpm live-smoke --mcp configs/mcp/AutoCAD.local.yaml --quality
```

The configured default MainAgent (currently Flash) receives one original request; Harness routes Flash visual review automatically and first checks a deterministic missing-argument input against the real discovered schema. The callback approves CAD operations only, which is separate from human terminal approval testing. This case does not save a DWG or establish arbitrary circuit, native revision or pixel-mapping acceptance. See [actual results and retained failures](../validation/2026-11-20-autonomous-quality.md).

## dev.3: input rejection, diagnostics and recovery display

Direct CAD calls and the program MCP client validate schemas before sending. Composite patches prevalidate every operation's schema before any operation runs. Missing required fields such as height, wrong types/enums and nested constraints report `TOOL_ARGUMENTS_INVALID` or `CAD_FAILED_BEFORE_DISPATCH`, preflight, not dispatched, without freezing. No defaults are inserted and no types are coerced. The agent may correct unexecuted requests. Patches are not rollback transactions: subsequent permission/native failures can retain prior committed operations; never blindly replay the whole batch.

Remote isError, timeout or a lost response does not prove absence of side effects, even if its message contains “validation.” Unacknowledged writes still freeze; recovery remains limited to acknowledged writes with failed postflight observation on the original connection. Old Drawing6 or other persisted unknown locks are never automatically removed.

Facts add `counts_scope`, `operation_mark`, `session_counts`, `freeze_operation`/`freeze_evidence`, `recovery.eligible/reason` and `cad_observation.stale_due_to_mutations`. The terminal separates turn and cumulative session counts. Historical barriers are not counted as operations in a restarted session, but retain their source/error. Stale counts and empty filtered results do not establish an empty drawing; empty COM lifecycle metadata does not establish disconnection.

```text
为什么阻塞了
为何冻结
查看冻结原因
恢复
/mcp recover
```

These Chinese diagnostic/recovery shortcuts are program-owned and do not invoke a model. Refused recovery is displayed explicitly; model-tool `recovered:false` no longer receives a success checkmark. Controlled reads remain available during a freeze; reconnect/restart grants no inherited ownership. Once streamed, answers receive only application status afterward rather than being printed twice on failure.

A closed or replaced original connection reports `ORIGINAL_CONNECTION_REQUIRED`; an unacknowledged dispatch on the live connection reports `DISPATCH_OUTCOME_UNCONFIRMED`. Repeated recovery does not authorize writes in either case.

Real Flash/AutoCAD validation now reaches text creation and automatic vision; the missing-input probe was rejected without dispatch or freeze. Full circuit acceptance still fails on suspected capture clipping and plan constraints. See [dev.3 fix and actual evidence](../validation/2026-11-20-schema-preflight-fix.md).

## dev.4: reviewing legacy argument barriers

Startup reads workspace barriers and displays the cause even without MCP configured. A drawing quality task with a known freeze goes directly to `blocked`, before constructing or calling the model. Reports record `model_run_status: not_started`; `run_status: succeeded` means the application handled the request, while business status remains `ok: false`, `task_status: blocked`. Zero current-turn writes do not disprove an older barrier.

Upgrading does not automatically remove an old missing-height barrier. Exit any old Cader sessions, then in a new session using the original workspace:

```text
/mcp barrier
/mcp resolve
```

Select the original MCP configuration first. The application correlates the original argument error, request, target, journal and current schema. Acknowledged writes, timeouts, captures, native errors, changed evidence and another live writer process are refused. `eligible: true` means reviewable, **not proof that CAD never executed**. Every permission mode, including `full-access`, requires explicit confirmation that the original request did not execute, has ended, and no running or delayed CAD operation remains. If unsure, decline and preserve the barrier; do not delete the lock manually. This is not a general reset and is not exposed as an Agent tool.

After operator adjudication, the original unknown barrier, journal snapshot and hashed decision receipt remain in workspace `.cader/barriers/`. Old unknown outcomes are not rewritten, operations are not replayed and old documents are not adopted. The transport closes and document/task grants are dropped; resend the task to create a fresh scratch. `/quality resume` cannot continue the old task. Review mutex and filesystem failures block release; stale review mutexes are never removed automatically.

The actual Drawing6 record was reviewed read-only against real MCP discovery and remains unchanged. Operator approval and a complete new drawing were not performed on the user's behalf. See [diagnosis and limits](../validation/2026-11-21-legacy-barrier-review.md).

## dev.5: preventing avoidable write barriers

Writes naming a layer query `list_layers` immediately before dispatch. Missing layers, failed reads and invalid responses reject the mutation as `failed_before_dispatch` without freezing. The Agent receives an actionable instruction to call `create_layer` and retry only the unexecuted operation. No hidden layer creation or whole-patch replay occurs. Failed patch results include `not_dispatched` indices; committed operations remain committed.

Native failures may leave partial geometry. Tool and final CLI results now display the original native error. An unproven terminal outcome still retains the barrier. The corresponding AutoCAD-MCP changes validate layers before entity creation and attempt cleanup only of entities created by that call. This is not a transaction receipt: failed cleanup or lost responses remain uncertain. Upgrading does not retire the existing partial Drawing2 barrier, and `/mcp resolve` is not applicable to it.

MCP export also uses foreground plotting, explicit fit-to-page and complete plot-setting restoration, and refuses existing output targets. This reduces background-job capture delays; uncertain exports are never automatically replotted or declared complete. Restart Cader to reload the updated MCP child process.

Planning model failures now enter `blocked`, preserve `quality.failure` and planning `model_runs`, and display QUOTA or the actual failure before drawing. They are no longer described as pending quality verification. A missing valid plan produces `ACCEPTANCE_PLAN_MISSING`. QUOTA alone does not establish insufficient balance.

Explicit real-model/CAD validation can use a custom quality task (paid API calls and real scratch drawings; the default remains the series circuit):

```powershell
pnpm live-smoke --mcp configs/mcp/AutoCAD.local.yaml --quality --task "Create a blank drawing with a house and a tree beside it."
```

`--task` is accepted only with `--quality`. The model receives the request, never a fixed operation sequence. See [actual tests, failures and limits](../validation/2026-11-21-dependency-and-partial-execution.md).

Do not use missing-argument adjudication to continue a partially executed frozen task. To preserve that evidence and begin an independent new task, use a new project workspace from the Cader source directory:

```powershell
New-Item -ItemType Directory -Force .cader/workspaces/new-task
cader chat --workspace .cader/workspaces/new-task
```

The new workspace still defaults to ask, requires a fresh scratch and retains the same write guards. It does not reconcile the old operation, adopt its drawing or replay its requests.

## dev.6: reference image to fresh CAD and DWG

Explicit image paths register real pixels without a GUI upload. Reproduce/trace/redraw requests enter quality scheduling, with source-reading and DWG-saving phases. Agent `cader_open_image` reads workspace PNG/JPEG pixels and enables crop tools; text Read is not semantic image inspection. The program binds the task's fresh drawing, confirmed geometry, source hash and destination, preventing reviews of an older drawing from becoming redraw results.

MainAgent/VisionAgent each default to at most 8192 output tokens, retaining overall budgets and one format repair. Forbidden component-interior wires are rejected before dispatch; nonexistent visual entity IDs require report correction. If a model fails during drawing/repair, confirmed task geometry may be saved as a draft when the connection remains unfrozen, uncancelled and file protections allow it. The original QUOTA or other failure remains; this never completes the task. Frozen/cancelled or geometry-free tasks are not automatically saved or replayed.

Real reference runs produced DWG files and independently reopened them, while full quality still has unmet conditions. [Evidence and known issues](../validation/2026-11-21-reference-redraw-fix.md). Restart the CLI and check `cader -v` for dev.6; restart its MCP child to load native capture margins too.

## dev.7: full-quality retesting and source label protection

After source observation, up to four label regions are reread with actual pixel crops. Clear source labels must appear in literal plan checks without replacing values or SI prefixes. Unresolved labels allow drawing and a draft file, but prevent completion. This applies to annotated references, without adding visual calls to simple move tasks.

Text checks normalize layout whitespace, compatible glyphs and mathematical minus, while matching complete labels, retaining SI case and checking quantity: `5V` differs from `15V`, and `m` from `M`. Visual reports must use each supplied acceptance ID exactly once; errors return to the model for correction.

Topology failures now identify coordinates, node degrees, wire IDs, nearest endpoint gaps, component bounds and unsupported entities. The current series verifier needs `AcDbLine` wires: this MCP exposes no polyline/arc wire endpoints, so such creations on the wire layer are rejected before dispatch with a line-segment alternative. Symbol layers may still use them. Ordinary drawing requests cannot acquire an invented mandatory save condition.

Component tasks also cannot acquire an unrequested line-entity ceiling. An uncertain visual verdict must identify an affected required check; all-pass checklists with unrelated global uncertainty require bounded report repair, never automatic promotion to pass. Updated 2026-11-22: the local reference and power/lamp cases passed real testing; this does not guarantee arbitrary drawing quality.

MainAgent defaults to `reasoning_effort: low`, while vision remains `off`; output/step/tool/repair limits are unchanged. Adjust the MainAgent model YAML if needed. Bounded reasoning still incurs provider costs and cannot guarantee acceptance of every drawing. After restart, `cader -v` should report dev.7. [Actual retesting and limits](../validation/2026-11-21-complete-quality-retest.md).

## dev.9: native creation and bounded recovery (2026-11-23)

The paired AutoCAD-MCP fix attaches without implicit creation. Explicit new_drawing resolves Add metadata with bounded read-only readiness, invokes once, and binds only a uniquely new active document. An old ActiveDocument is not successful creation.

Optional request_id is correlation, not idempotency or replay permission; successful names remain compatible. Cader supplies its operation ID. Only complete, matched native preflight evidence proving no invocation/implicit creation avoids freezing. The terminal distinguishes MCP receipt from native invocation. Legacy text, mismatched requests and failures/timeouts after invocation remain frozen.

Agent-requested quality review yields to Scheduler immediately. API request timeouts remain unchanged; scheduled main turns use the existing task deadline (600 seconds by default), avoiding premature cancellation of nested vision. Child limits, shared budgets, user cancellation and at most three corrections remain enforced.

A truncated plan with no valid submission gets one compact retry before CAD authorization; QUOTA is not retried. Generic illustrations may omit topology ports, and unrequested primitive ceilings are rejected. Visual malformed/truncated output gets one same-image repair. Only fully accepted current evidence supersedes prior failed visual attempts; failures remain recorded. Main failures and unmet requirements still block success.

Old unknown barriers are not retrospectively released. Exit the old CLI and start a new workspace to load a new MCP process. Existing recover/resolve cannot adjudicate the old Add outcome. Isolation neither confirms the historical request nor adopts its drawing. Check dev.9 with cader -v. See [fix and layered validation](../validation/2026-11-23-native-document-create-fix.md).

## dev.8: capability catalog, agent review and task evidence (2026-11-23)

Each model step receives a unified tool/worker/Skill catalog with purpose, trigger, input/output, invocation entry, availability and refusal reason. Input references point to that step's actual tool schemas; availability is projected from the resolved DSH toolSet. Availability does not grant write permission. Model profiles accept optional description/when_to_use, and the Skill catalog accepts optional when_to_use. Explicit registration and lazy Markdown/resource loading remain enforced.

The main agent can call `cader_review_cad_view`. In quality tasks the Harness binds this entry to frozen requirements and actual CAD observations. If omitted, mandatory Harness review still runs; model prose cannot complete a task. Valid reports are reused only within the same task with matching connection, document, write history, entity snapshot and reference image. Edits trigger revalidation. This is not a native revision guarantee; reuse never transfers across tasks, processes or resume. Clipping, invalid/cancelled reports, changed observations and unknown writes still block acceptance.

Dynamic task_state supplies phase, original requirements, visual call count, latest report/image hash, checks and unmet conditions. `/quality` exposes the same evidence, with historical rather than live-drawing scope. The terminal distinguishes agent-requested review from Harness acceptance, new calls from reuse, and source comparison from ordinary visual review.

```text
Always use vision review after drawing.
是否使用了视觉验证？
继续
以后按需做视觉检查。
```

The first input persists a session preference without a drawing plan or CAD call. The history inquiry reads recorded evidence without a model or new capture. Continue rechecks the bound task only when its original connection/document and frozen plan remain valid; it never replays drawing and does nothing to an already accepted task. The last input restores complexity-based review while preserving mandatory gates. Policy text cannot disable required acceptance, grant permission or clear barriers.

The shorter MainAgent static prompt retains stable coordination and evidence/permission rules. CAD workflow knowledge is the registered cad-execution Skill; vision uses its own role prompt. New drawings without a reference do not require one. For a local launcher already bound to this repository, run `pnpm build`, restart, and check dev.8 with `cader -v`. One real house/tree task verifies active review and Harness reuse, not arbitrary redraw, DWG delivery or full v0.4 acceptance. See [implementation and tests](../validation/2026-11-23-capability-routing.md).

Recovery sends only the latest eight operation records to the model; full audits remain persisted. A completed unit does not reset the shared token, time, step or execution-round budget.

Scheduler supplies a fresh geometry/text readback at each drawing-unit start. Explicit confirmation quotes are offered from the actual request; source indices and values remain model-selected and program-checked. Terminal recovery counts distinguish the unit allowance from the task cumulative count.

Planning and confirmation allow one compact retry for truncated output, malformed responses or model-response timeout. QUOTA/authentication errors are reported directly. Original failed records remain preserved.

A visual report cannot claim every required condition passed while its overall verdict is uncertain, even with minor advice. The model must identify an affected required condition or submit a consistent report; bounded same-image repair never converts uncertainty into success automatically.

## Long conversations and user clarification: current behavior

Cader does not automatically compact and start a successor conversation at its limits. Over 20000 estimated visible-text tokens (excluding images/tools), or an input over 24000 characters, prompts manual `/compact` or `/clear`. Over 1900 stored messages or 1600000 serialized bytes prompts `/clear`. These are application guards, not the provider's actual context capacity. `/compact` disables tools and preserves the dialogue archive; `/clear` disposes the execution owner and cannot seamlessly inherit drawing authority. Renewable execution-round allowances are separate from chat compaction; task-wide limits do not reset automatically.

A tool-approval y/N is not factual confirmation of a source label or connection. Existing tools can bind actual confirmation text, but a complete structured pending-question, batch clarification and answer-continuation workflow is not implemented. Necessary unresolved conditions still block acceptance. Stable source facts, proactive clarification and safe automatic compaction are proposed work, documented in the [engineering review](../development/2026-11-25-complex-redraw-engineering-review.md).

Internal semantic-unit/recovery/round invocations use new DSH model sessions with structured task state and readback. This is distinct from automatically summarizing or rolling over the user ChatSession; the native CAD binding and total task budgets are preserved.

For explicit large-reference runs, configuration ceilings are 30,000 task tool reservations, 20,000 CAD operations and 500 counted execution rounds. Defaults remain 600/400/12; per-round limits, validation reserves, total time/tokens and approvals still apply. The index reports candidate volume before drawing; limits are not an acceptance criterion.

For indexed line art, independent raster checks release only source-supported centerlines; literal TEXT uses vision reading. Connected source edges may form a native path, with original-edge provenance and no invented bridge. Glyph groups are admitted together. Batch visual evidence binds source IDs to native entities and the attached crop, and must match the source/document/current native state. Compact Agent receipts reference full retained audit data. Final graphical connectivity, residual and visual checks remain mandatory; none certifies a functional netlist.

Large-reference source batches validate submitted primitives first; `partial_verified` is progress, not complete regional acceptance. After every source item exists, Harness compares each paired high-resolution source/CAD window for full fidelity, followed by global and file checks. Low-confidence OCR can retain editable outline geometry; this does not certify an engineering netlist.

Source literal reconciliation ignores repeated whitespace, while preserving case, units and numeric punctuation. Conflicting broad crops require two agreeing target-only rereads. When native source geometry is correct but a primitive is unresolved in a plot, Harness requests bounded real close-ups; it blocks unnecessary geometry moves and retains all conflicting reports. These checks never replace full regional/global acceptance.

The source-ID compiler fills pending/accepted group siblings within the actual Patch capacity, including across worklist pages. Oversized groups continue in bounded primitive batches; remaining IDs stay pending and complete-window/global acceptance is mandatory. A label-only worker receives glyph lookup/readability tasks without whole-drawing planning context. Ink crossing an OCR box boundary stays editable outline geometry, preserving two-dimensional typesetting. Available shows compact evidence identities and defects; full snapshots remain in the private manifest.

During indexed construction, independent source-pixel and exact native checks precede a CAD-only rendering review of the submitted primitives. The full reference is not a primitive completeness target. After every source item exists, complete high-resolution source/CAD comparisons and global/file acceptance remain mandatory; a CAD-only report cannot satisfy full source fidelity.

On Windows, checkpoint replacement retries transient file-sharing denials for under five seconds using the same synced candidate; CAD operations are never replayed. Persistent failure reports CHECKPOINT_PERSIST_FAILED and retains the old checkpoint, candidate and private error details. Resolve the file lock or permissions before /quality resume in the original live session; restarting does not inherit write authority to the old drawing.

A provider interruption does not block the controlled readonly checkpoint. In the original live connection, /quality resume can reconcile a stale source-task checkpoint only against an exact confirmed journal extension, frozen source/request bindings and a complete fresh native read. Unknown outcomes, extra or altered geometry, changed arguments and destructive suffixes still fail. Reconciliation changes neither visual acceptance nor document write authority.

Private quality evidence loads through a shared byte-bounded reader (256MiB), separate from model context and token budgets. /quality, resume, continuation and user review share this path. QUALITY_MANIFEST_TOO_LARGE or QUALITY_MANIFEST_INVALID returns a recoverable error without disposing the session/connection or changing the original record. Resume reuses its parsed object. A new connection still cannot inherit the old drawing's write authority.

Disputed source labels require two independent target-only readings; repeated wide-view agreement is insufficient. Tiny targets can use nearest-neighbor display enlargement with original crop, scale and inverse mapping audited; no new source information is created. Fresh evidence can refine only unexecuted source text. Acknowledged geometry requires controlled repair and revalidation; genuinely unreadable targets remain pending clarification.

/quality resume and natural-language continuation check original connection/document/native ownership before invoking a model. A lost owner returns ORIGINAL_TASK_CONNECTION_LOST with the task's recorded pending artifact, if present, without reconnecting or replaying. Restarting cannot inherit old drawing write authority; cross-process checkpoint restoration is not yet available.
A Harness-only checkpoint-fork integration is available for joint validation; there is no public cross-process restore slash command. An explicitly reviewed baseline and one-use MCP grant create a new controlled copy. Original evidence and unknown outcomes remain unchanged; old visual passes do not certify the new document. Fork/restored entities are journaled explicitly rather than fabricated drawing calls. General availability awaits full joint continuation validation.

The recovered task imports an immutable reference copy into its new workspace, checking the original hash and dimensions without widening file-tool access. Later quality checkpoints preserve recovery provenance and the original execution budget; the new execution budget is recorded separately. Historical visual passes still require fresh verification of the new document.

If restored items have independent Native checks but no regional check yet, Harness first performs fresh readonly readback and visual review, without waiting for repeated model worklist queries. Native mismatches or existing failed checks stop this automatic branch; a recovery marker never bypasses acceptance.

Independent source-text readings may agree despite layout spaces between Han characters or after a numeric list prefix. The comparison key is never used as output text. SI case, numerical punctuation, orientation and Latin word boundaries remain significant; actual layout still requires visual acceptance. New source evidence may update only unexecuted labels, never rewrite confirmed entities or grant CAD acceptance.

Model-facing execution status uses bounded summaries of recent operations and receipt identities. Full-document file query payloads stay in the Harness audit, including after saving. Counts, document binding, freeze state and recovery eligibility remain visible; previews never authorize replay or replace Native evidence.

A reviewed indexed-source restore with a validated fork receipt prioritizes undrawn regions. Restored Native-ready regions remain awaiting_region_review, with source items committed, until NEW complete paired source/CAD windows and fresh Native brackets pass. Historical visual results never certify the new document. New drawing batches still require their normal automatic checks; global fidelity and DWG delivery checks remain mandatory.

### Source typography refinement (2026-11-29)

For indexed redraw tasks, `cader_apply_source_batch` accepts `mode: refine-text-layout` when the connected COM backend advertises the controlled `refit_text` operation. The Agent selects existing source text IDs; Harness derives the fit from hash-bound, isolated source ink, preserving the literal and entity ID. This uses the existing task authorization, serial patch budget, audit and unknown-result barriers. It is not a general text replacement command. Unsupported orientation/alignment, locked layers or ambiguous ink remain unresolved. Newly created source text uses the same ink-fit proof.

Every changed batch requires fresh Native and visual checks; overlapping complete-window reviews become pending. Complete-window review compares paired source/CAD images with a count/hash catalog and fresh Native snapshots, without claiming per-ID pixel observations or exact printer pixel mapping. Local passes never replace full-source/global/file acceptance. The original large-sheet typography repair is implemented and fixture-tested; its real CAD regression is still pending explicit checkpoint/budget review.

### Complete source-window detail evidence (2026-11-29)

Large indexed source windows with Native content automatically include two overlapping source/CAD detail pairs, captured through the same controlled WCS export. These supplement the overview and cover its entire pixel-edge window; they do not reduce acceptance scope. Harness requires both detail images, exact source crops/native windows, matching document and verified capture restoration/cleanup before accepting the window. Small windows avoid these extra captures. Exact printer pixel mapping remains unsupported; detail crops use the declared source-to-WCS transform, not guessed CAD pixels. Whole-sheet HD regression is pending; existing coarse failures are retained.

Complete-window partitions are reviewed independently, with exactly one source/CAD image pair per model invocation. Harness keeps both original reports and checks their conjunction and coverage; it does not synthesize a model verdict or a full-window screenshot. A retained-image reassessment must identify the original capture and hashes, retain the prior failures, charge new model usage, and remain distinct from current-CAD/global acceptance.

Complete-window defects require normalized bounds in the current source crop. Harness obtains corresponding real Native closeups, checks each claim, and reassesses the original full pair once using the retained capture. Initial, local and final reports are preserved. Every local check and the full pair must pass; missing evidence, wrong crops, changed document/Native state, failed or uncertain local results block completion. These bounded read-only observations do not recurse or automatically add geometry based on a model claim. Confirmed repairs still require the controlled Patch and independent acceptance.

Independent background-contrast checks can propose missing pale source strokes as additional pending items, preserving the original index and confirmed entities. MainAgent chooses bounded spatial groups through existing permission, whole-Patch budget, serial drawing and per-entity Native checks, followed by real local source/CAD pattern comparison. This does not claim individual pixel/entity correspondence for antialias dots or replace complete-window, global, connectivity or file acceptance. Resume loads the task's frozen index; history links to sealed files by hash instead of recursively embedding prior history.

Spatial groups also respect exclusive region ownership: overlapping views do not authorize cross-region expansion. Harness can regroup only never-executed gap items in older checkpoints, preserving confirmed/unknown items and evidence. Internal metadata failures return to Scheduler. Each automatically checked batch hands control back before MainAgent selects another batch; fresh Native layer facts avoid redundant queries. The total task cap still pauses execution and preserves progress, including usage from failed calls.
For indexed residual construction, a valid local visual `uncertain` result with no concrete defect can remain `pending_complete_window` when all source, Native and capture checks pass. Other admitted batches may continue; the item and its original report are **not accepted**. Only fresh complete paired source/CAD windows inside a full Native bracket can resolve it, followed by all global and DWG checks. Defects, invalid/missing evidence, changed Native data and unknown writes still block the affected execution. This grants no additional budget or recovery permission.

Progressive resume now restores the previous budget before preflight; a rejected resume must not display a fresh zero allowance. A child evidence interruption can keep safe readonly checkpoints when the task signal is still active. A verified saved artifact does not erase the original visual failure, and no unknown write is replayed.

Available also distinguishes remaining creation, committed items needing batch review, and items awaiting complete-window review. The Scheduler owns later complete-window release; MainAgent is not told to repeat the same local review to clear that state. Autonomous review and all program acceptance gates remain available.

A definitive complete-window failure or invalid evidence returns to correction after its Native bracket instead of paying to sweep unrelated windows. Untested regions remain pending. An unchanged Native/source/owner/request failure is retained within the same Runtime; an explicit new Runtime may re-observe without resetting usage or elapsed time. Pixel-connectivity candidates grant no drawing authority. Complete entity counts do not override distorted glyphs, formula layout or outlines.

After a complex source window fails, MainAgent can propose a local replacement of one confirmed path using dynamically exposed `cader_apply_source_batch` mode `refine-source-path`. Coordinates are original image pixels, top-left origin and y down; at most256 points, within4 pixels of the original target bounds. Harness checks source ink and independent source appearance before controlled creation/deletion, Native readback and visual checks. A known partial creation resumes only the remaining deletion; unknown writes never replay. The original index, retired entity records and reviews remain evidence. Prior complete-window passes are invalidated; full drawing/file acceptance is still required. This is not semantic formula typesetting or block reconstruction. Live-model large-sheet correction remains unvalidated; the32M task is paused and component tests do not establish completion.

### Observation and rejection feedback during repair

Repair turns expose `cader_view_image` and controlled `cader_review_cad_view`. Small crops may use up to8x nearest-neighbor display scaling without inventing source information. Crop coordinates default to original asset pixels. For an actually attached crop, use its `display_view_ref` with `coordinate_space: "display-normalized"` and `left/top/width/height` in that displayed view's0..1 frame. Harness converts crop offsets, rotation and display scaling. In this mode `rotation` adds a clockwise turn to the displayed orientation. Refs bind one Agent invocation, the matching image_ref and source bytes; another Agent/image, out-of-view selection or changed bytes reject without guessing or coordinate fallback. This reuses authorized images, not new captures, entity pixel ownership or quality acceptance. Scoped independent source readers retain their BASE/LOOKUP_n protocol and cannot widen it through this mode.

Existing reports are reusable only while document/source/current Native binding, capture restoration/cleanup and PNG bytes remain valid. A valid fail/uncertain report may inform replanning, never acceptance. Invalid evidence still hands off; automatic post-write verification failures still stop the batch. Path rejection returns concrete `source_feedback` and source crop; unchanged proposals reject before paid review. All original windows/global/DWG still require independent acceptance. Actual reviewed records determine task caps and deadlines; resumption never resets them or erases historical limit failures.

Resume and reviewed checkpoint recovery retain cumulative correction rounds. Invalid round records outside integer0..3 reject before reacquiring authority or calling a model; usage and original failures remain evidence.

Local defect rechecks now enlarge the original source pixels by an integer nearest-neighbor scale (up to8x, targeting a768px long edge). The crop, WCS window and normalized defect coordinates remain unchanged; the scale is included in the scope hash and inverse image mapping. This adds display pixels, not source information or an acceptance exemption. Existing running owners require a reviewed cold continuation to load the change.

Controlled source-path refinements also supply an explicitly labeled numeric candidate preview. It illustrates the proposed coordinates in the original crop, never a source image or a CAD screenshot. Its hash and specification are retained; independent source rejection still prevents any drawing dispatch. Full Native and visual acceptance remain separate.

Source-path refusals are persisted. Repeating the same proposal (including numeric jitter that rounds to the same CAD arguments) returns its earlier feedback before another Native observation or paid source review. A genuinely changed proposal still needs all existing proofs. Refusals survive verified checkpoint forks; unrelated CAD changes do not resolve source ambiguity. Existing task step/cost/time budgets bound these observations; refused proposals are retained without automatic eviction.

Path closeups retain geometric candidates instead of switching to literal-only label requests. Source refinement diagnostics may show other Native-matched numeric paths in gray and the proposed path in red, alongside the actual source image. These illustrations are neither source pixels nor CAD captures. Full specification/PNG hashes and the Native epoch are retained; invalid or uncertain readings remain pending, and complete windows must still pass.

A valid two-vertex source path has no curve-fitting candidate: `cader_fit_source_path` returns `INSUFFICIENT_CURVE_VERTICES` as unavailable rather than a worker failure. This does not dispatch CAD or approve the path. Single-vertex and malformed inputs remain invalid.

When a concrete source-worker failure terminates a quality task, the terminal report prioritizes that cause over an earlier child-reader invocation-step/generic failure. Provider quota failures and unrelated model errors retain their own diagnostics. This changes reporting only; quality acceptance and CAD recovery rules stay enforced.

For complex reference redraws, a valid, localized failure in a newly added residual batch routes to the existing controlled path repair. Ordinary drawing pauses while repair is pending; incomplete or stale evidence still blocks. Independent source approval, permissions, serial Patch execution and renewed verification remain required. Failed evidence is retained, and a batch result never substitutes for whole-sheet acceptance. Saved drafts remain explicitly unaccepted.

Checkpoint recovery retains explicit pending batch checks. A queue for another region cannot hide local checks, and completing one batch removes only its own pending IDs. Recovery never inherits old visual acceptance or replays acknowledged geometry.

When a numeric path candidate reaches atomic batch budget rollover, continuation retains its exact resolved proposal instead of relying on an ephemeral candidate_ref. The next round recompiles through source, Native and known-prefix checks; acknowledged operations remain non-replayable.

Path-replacement receipt reconciliation also merges pending checks, preserving other acknowledged source items that still require review.

For unreadable labels traced as fragmented paths in complex redraws, repair may dynamically expose `cader_source_label_group` and source-batch mode `refine-source-label`. Main chooses one complete label box anchored to a reported source defect. Two independent readers must confirm the exact literal, case, units, orientation and exclusive text membership of every selected path. Bounds are 1–63 acknowledged task-owned paths, at most 4096 vertices and 512 original pixels per side, with rotations 0/90/180/270. Neighboring-owner fragments can join only when the complete box fits every original owner perception view. The tool returns complete ordered IDs and original owners; the first ID retains the current repair region as target owner. Migration provenance preserves original ownership and receipts, without cross-document authority. Diagram geometry, wires and uncertainty cause rejection.

Existing task permissions, atomic budget preflight and serial Patch execution create native TEXT before deleting only that group. Parent index, source states and receipts remain archived; the new index reflects actual Native ownership. Known prefixes continue only unfinished leaves; unknown writes stop deletion. An incomplete group cannot become a checkpoint-fork baseline. Fresh batch, complete-window and DWG gates remain required. This capability is dynamically assembled for repair, not loaded for simple primitives.

A repair pass processes one reported defect worklist, with at most 64 frozen source scopes and stable ID groups. Scheduler slices can continue that list without increasing the repair count; index migration does not renumber or repeat processed groups. An existing unfinished pass may safely finish at the configured pass limit, without opening a new pass or resetting total task budgets. Each new text group must pass automatic batch checks before the next group; fresh complete-window acceptance remains mandatory.
Grouped label revision retains the original component owner anchor while its actual text box remains inside the parent perception window. Its centre falling in an overlapping neighbor does not reassign ownership. Omitted fragments from another owner still refuse the group; MainAgent cannot supply a new anchor. Loading the updated executor is required; this does not clear historic barriers or replace source/visual verification.
A source-label reader may use one additional report-only step after a schema error on its final step. That step cannot invoke other tools or change the original judgment, literal, orientation or exclusive-label decision. Uncertainty, provider failures and global budget stops remain unaccepted.

A complete label box may extend beyond the tight defect crop while staying inside its original parent perception window (at most512 original pixels), intersecting the defect and including at least one reported owned path. Single complete glyph paths are supported. Both independent readers receive actual source context as well as the boxed target, without producer guesses or the other reader’s result. These checks do not replace fresh Native, batch or complete-window acceptance.

When a complete source/CAD window reports omitted content, Scheduler can discover additive source-stroke candidates inside the reported regions, including after the initial three global discovery passes. It checks the retained source-image evidence and a fresh full Native snapshot before and after the readonly helper. Existing TEXT boxes stay excluded. Regions are bounded to512 original pixels per side, at most64 per discovery; unchanged no-progress regions are recorded rather than repeatedly sampled. Candidates stay pending for MainAgent selection through the existing source-batch, permissions, serial execution and source/Native/visual checks. Old operations are not replayed, and full-window/global/DWG acceptance is still required. This adds no CLI command or blanket write permission.
`cader_fit_source_path` can also propose a bounded source-connected stroke and measured width when circular fitting is unsuitable. It retains ordered original vertices (including repeated branch anchors), endpoints and closure, searches actual source ink without crossing whitespace, and refuses oversized/unavailable routes. Main selects the numeric candidate through the same source-batch; independent source, Native, visual and final DWG checks remain mandatory. This is not a whole-symbol reconstruction permission.
Complex redraws use overlapping observation windows and distinct source ownership regions. A defect seen in one window can be routed to the neighboring region that owns its acknowledged paths. Cader retains the original failed evidence and pending acceptance; ownership, document binding and write permissions do not change. No manual region switch is needed, and every changed window still requires fresh independent acceptance.
Checkpoint continuation also routes retained source-region repair hints by actual owner once per report. Existing admitted prefixes and all consumed counters stay intact; retained hints do not count as current visual acceptance.

Controlled label readers may receive a content-bound numeric preview of the selected paths, aligned to the unmodified source crop. This is explicitly neither source pixels nor an AutoCAD screenshot, and grants no approval. Exact source readings, path membership, Native verification and final quality gates remain mandatory; changed preview files cause rejection.

During source-label repair, Main may call the dynamically offered cader_review_source_label with the complete IDs, original-pixel bounds, tentative literal and rotation. It consults independent source readers without creating or deleting CAD, even when Main has no image-view calls left. Source approval can be reused for an identical subsequent refine-source-label proposal; fresh Native, permission and final quality checks remain mandatory. Refusals return errors and source feedback; provider failures hand back to Scheduler.


A refused source-label review may include localization_hypotheses: bounded single-label hypotheses mapped by Harness from each independent reader’s actual CONTEXT crop into original pixels. They grant no approval. Main must query the complete group and obtain independent reads for the new exact proposal before any mutation; missing reliable candidates leave the refusal unresolved.


Source-path repair may attach a source COPY with translucent magenta numeric ink at the exact BASE crop. The unmodified BASE remains the pixel authority. Prior refusals stay recorded; upgrading to this evidence requires two agreeing independent reads, and a new refusal is cached rather than resampled. This grants neither CAD authority nor task acceptance. An exhausted per-path repair limit is checked before paid source review.


Complex redraws retain unfinished repair hints across additive source-index updates. Once new IDs are committed, Scheduler requeues the hints and gives other owners a turn between reported groups. Old reports locate work only; current CAD validation remains mandatory. Confirmed CAD requests are not replayed, active Native prefixes take priority, and unavailable evidence remains unverified.

For MainAgent, image attachments and dynamic `Available.image_catalog` identify the same `image_ref`, purpose, original dimensions and crop coordinate convention. Scoped independent observers retain BASE-normalized catalog coordinates without whole-image dimensions or origins. Main must select the matching source reference; whole-source pixel coordinates do not belong to numeric previews or CAD crops. Scoped independent readers may use normalized crops only on their current BASE reference. Out-of-bounds requests return the selected image dimensions and cause, without silently clipping, translating or switching images. Newly opened workspace images join the next catalog; metadata grants no write or acceptance authority.


Controlled local reviews may attach actual task-owned Native selection imagery when advertised by COM (up to64 entities, WMF rasterized using Windows GDI/Pillow in the optional vision environment). It aids entity identification only: original source, raw CAD PNG and independent acceptance remain required; no exact pixel mapping is claimed. Missing support retains ordinary checks. Unconfirmed ACK/restoration stops execution without replay. One reassessment reuses immutable evidence only within the same scope, Native list and requirements.


For paired local reviews, verified before/after native paper facts may trim padding from the CAD PNG. Support is restricted to pixel-unit, zero-margin, unrotated centered-fit top-view windows, cross-checked against native scale/origin/window and actual PNG dimensions. Pixels are cropped without resampling; raw evidence stays immutable. The nominal window allows up to one CAD raster pixel of rounding and grants no entity ownership or quality pass. Unsupported facts retain ordinary framing. Main image metadata covers its existing authorized CAD references with dimensions, purpose and snapshot-only status; independent source readers remain scoped.

Cader negotiates COM paper-observation support and opts in explicitly (MCP include_plot_paper defaults to false); no manual user switch is needed. Legacy servers/strict clients retain ordinary receipts.


With verified complete Native evidence, historical local path-repair no-progress does not prevent a readonly complete-window review. Old repair hints are archived only after current independent visual acceptance and unchanged fresh full Native snapshots. Unknown writes, active batches, pending path/label transactions and deterministic text-layout errors still block. This handoff does not replay writes, reset budgets or replace global/saved-DWG acceptance.


For a verified checkpoint recovery with every source item confirmed and no unfinished transaction, Scheduler hands off to complete-window verification after one local defect group per region. It retains remaining historical groups and attempt counts. Current image evidence and fresh full Native checks before and after the review remain mandatory; the handoff does not report completion.


Completed path revisions restored through a verified checkpoint may await a new complete-window review when current fork ownership and source/target hashes match. Historical create IDs stay intact; the new mapping binds current entities. Old visual acceptance is never reused. Incomplete, unknown, unmapped or mismatched evidence still blocks.


Damaged traced text can be repaired after program checks of the complete bounded task-owned path group and two independent observations of one complete text-only source label. Old fragments need not already resemble correct glyphs. Wires, symbols, neighboring labels and unclear literals still block. Actual rotated source views aid vertical reading; program converts character-order direction into CAD angle. Post-write and whole-drawing acceptance remain mandatory.


Label-literal readers receive only actual source pixels and their rotated views. Old numeric-path previews remain program audit artifacts, outside reader input. Dedicated readers use the supplied bounded images; contradictory localization remains uncertain and invalid optional spatial hints are discarded with a reason. Complete old-path ownership, fresh Native checks and independent-reader agreement remain mandatory.


Rotated views materialize the original-coordinate crop, rotate that local crop, then apply nearest-neighbor display enlargement. Original pixels and the source file are preserved. Audit records the preparation revision; rejected old measurements remain historical while corrected measurements may be reviewed again, without granting drawing or completion authority.

Modern independent source-label observation exposes only its report submission tool. Source and available rotated views are attached directly; a zero image-view allowance never advertises additional cropping. A clear report cannot include relocation candidates and must be resubmitted consistently within bounded format repair. Judgment, literal and direction stay fixed; genuine rejection or uncertainty is not promoted. The revised report contract binds fresh cache entries while retaining previous failures and cumulative usage.

Scoped traced-label repair may offer read-only cader_locate_source_labels; cader_source_label_group can also return local machine locations. It requires the local vision environment and processes at most512×512 original pixels inside the current parent perception scope. OCR literals, scores and ink isolation are hypotheses. A new box requires a new complete group query and independent source reads. Empty or cut connected source ink now blocks new label migration instead of silently omitting the deterministic failure. Preserve old copies and evidence; whole-drawing and saved-DWG acceptance remain required.


Source label readers report character order in one program-selected image frame (READING_90 for a tall box, otherwise BASE). The Schema rejects other frame names; Harness maps the observed direction back to CAD. The original unrotated context remains the location authority. This does not approve the label or bypass independent reviews.


The readonly fitter may offer `source-ink-chord/1` for a short, nearly straight open path. It keeps endpoints and direction, removes at most 1.25px internal digitization deviations and requires continuous actual source ink along the chord. It never joins whitespace, changes a branch/closed path or approves geometry. Main must choose the candidate; independent source, Native and visual gates remain. Curves and branching components may remain unresolved.


Full-source window checks prioritize windows without an existing report. A refusal for unchanged Native/source/owner evidence remains blocked and is not resampled; other pending windows can still be checked. No failure is promoted to acceptance.


For a reported local graphic whose old path representation is wrong, dynamic Available may expose read-only `cader_source_geometry_group` and `cader_apply_source_batch` mode `refine-source-geometry`. Bounded original-pixel line/rectangle/circle/arc/polyline proposals compile into editable polylines; Native circle types, text, fills and colors are outside this mode. Crossing paths retain exact exterior centerlines/widths, with old indexes and counters preserved. Source pixel coverage, holes/components/boundary-port connectivity, two independent source-only role readings, full Native brackets, whole-Patch capacity, permissions, serial receipts and automatic actual local CAD visual review remain mandatory. Overlapping or related migrations are limited to3; acknowledged prefixes continue only missing operations. Unknown outcomes require reconciliation, and an unfinished migration cannot cold-fork. Local acceptance never substitutes for the original full windows, global review or saved-DWG acceptance.

New candidate width limits do not narrow or reject valid historical paths; protected exterior fragments retain their original widths. A local group query implementation error immediately returns control to the Scheduler and remains pending, preventing repeated paid attempts across groups.

Controlled repair review reuses results only when the source, current document/Native snapshot, crop coverage and saved pixels match. Otherwise it captures a fresh local source/CAD pair; primitive visibility alone cannot replace source comparison. Valid failed reports return to the Agent for correction. Technical failure, invalid evidence or document changes yield to the Scheduler with a safe cause code. Inspection history never completes a window or the task.


Before repair planning, the Scheduler verifies pending acknowledged batches and obtains a current local source/CAD comparison, reusing eligible evidence. A locally clear observation skips edits for that old defect only; complete original windows and final DWG acceptance remain mandatory. A clear reference image does not prove the CAD is correct. An undispatched exact exterior-port proposal refusal returns boundary/port feedback for bounded same-turn correction; unknown writes, Native drift and technical failures retain their existing recovery rules.


Repair planning receives the current paired reference A and CAD B directly. The source uses the observed source window; CAD uses its observed plot-frame pixel crop. The model need not guess raw PNG offsets, and source coordinates are never applied as CAD pixels. Missing frames or changed evidence remain pending.


Conflicting indexed-source label readings produce a visible clarification request with original-pixel bounds and candidate readings. An old orientation-only question is retired when a completed Native label migration has fresh independent agreeing readings bound to the same source, exact raw path membership and matching nearby bounds. This creates no user fact or visual acceptance; literal/value disagreements and the original rejection history remain. That fact remains pending while other regions may proceed. This user-only command records source facts; it is separate from whole-artifact human acceptance:

```text
/quality clarify
/quality clarify {"bounds":[100,100,140,160],"text":"R1","rotation":90,"note":"Checked the original source"}
/quality clarify {"kind":"geometry","bounds":[100,100,140,160],"classification":"nonliteral-graphic"}
/quality resume
```

Bounds use original pixels, top-left origin and downward y. Rotation uses CAD WCS degrees:0 right,90 up,180 left,270 down. Facts bind the same source/request and retain original OCR/failed reviews. Repeated identical facts are idempotent; corrections explicitly reference the prior receipt_id using supersedes. Models cannot invoke this user command or override confirmed values. Reviewed checkpoint continuation reopens only the corresponding label; independent pure-text membership, Native, permission and visual gates remain mandatory.

Use `kind:"geometry"` only after personally confirming that the specified source box contains graphic strokes rather than literal letters/numbers. Its receipt binds source hash, request and original-pixel bounds (maximum512px per side); it is not drawing approval or a visual pass. Only intersecting facts reach Main and two fresh independent source readers. Each reader must still observe the whole proposed ROI clearly, including any area outside the confirmed box. Uncertain/literal readings, failed ink/topology checks, Native drift and permission failures still block writes. Original disagreements remain unchanged. Same facts reopen the corresponding existing source group only once and preserve task usage; conflicting confirmed text is rejected. `/quality clarify` lists both fact types and pending classification questions; the Agent cannot invoke this user command.

Answered graphic groups receive scheduling priority after any unfinished Native prefix and confirmed-label continuation. A group already attempted after that answer does not keep taking priority or reopen itself indefinitely.

Label queries retain the complete contained path group alongside separately read nearby Native TEXT literal/rotation/bounds. A small neighboring TEXT bounding-box overlap cannot hide or classify those paths. Main may choose refine-text-layout only for current-owner text whose center lies in the actual defect, preserving literal and entity ID. Explicitly user-confirmed text paths cannot use graphic reconstruction. Source membership/ink, independent readers, serial Patch and complete drawing acceptance still apply.


A slightly changed label crop reuses a user fact only when the source/current index and complete unique source-path ID set match, every edge moves at most8 original pixels, and the boxes still intersect. Nearby resemblance is insufficient. Current membership is recorded separately from the unchanged original receipt. Answered unfinished labels receive scheduling priority after any Native prefix/reconciliation. Old reading conflicts do not re-ask a fact after its corresponding Native migration; visual and full-drawing acceptance remain independent.

A separately reviewed new saved checkpoint may be assembled by the trusted Host after an explicit local operator decision for one historical capture timeout. It requires the matching original terminal capture receipt with empty entity effects/restoration ACK, explicit Native/layout and saved before/after review, the original manifest hash, user-review receipt hash and new DWG/snapshot hashes. This does not clear/edit the old barrier or make `/quality resume` adopt an old window. Other unknown writes remain forbidden; full fork mapping, Native/source checks and fresh visual acceptance still apply. There is no Agent tool for creating this approval.

### Independent review of traced labels

Paths may represent text in complex redraws. When a local curve fit has no candidate, Harness can reuse bounded localization and independent source-label readers to check one complete, isolated, in-scope hypothesis without CAD writes. Main may select a supported exact proposal for controlled label migration. OCR and source review grant neither write permission nor drawing acceptance. Technical or evidence failures yield to Scheduler; regional, global and saved-DWG verification remain mandatory.

Local geometry-group queries expose `migration_budget` from the same program function used by the compiler. Old path revision history does not consume this separate group-migration quota, and old path count does not determine new shape count. Main uses the actual proposed shapes and returned bound. Available capacity grants neither source approval, permission nor acceptance.

The complete source-label group query can perform the same bounded independent source preflight directly, without a preceding fit request. `agent.tools_active` records actual active tool-set changes so traces can distinguish program assembly from a model claim; it changes no permissions or acceptance.

A label membership capacity refusal can include `membership_diagnostic`: actual contained path/vertex counts, unchanged limits (63/4096), and whether membership is empty or exceeds capacity. When available, `next_readonly_action` points to the existing bounded localizer in the current repair area. Inspect one complete object and query its membership again; counts are neither text readings nor permission to omit paths or bypass owner, source, Native or visual checks.

For current, fully bound pure-source label evidence, two clear readers with the same direction may differ only in the number of consecutive ASCII spaces. This is a layout difference, with original strings retained; case, values, units, signs, missing gaps and other whitespace remain strict. It creates no user confirmation or quality pass. A fully validated historical spacing-only rejection can trigger fresh independent source reads, retaining the old failure; genuine or newer disagreements remain blocked. Native text and visual spacing/layout verification remain mandatory.

### Repair coordinate frames

Complex source-repair group queries default to original source pixels. Explicit `coordinate_space=repair-normalized` selects0..1 in the PRIMARY source crop initially attached to that repair, never CAD or a later lookup. Geometry may use `geometry.coordinate_space=group-normalized` relative to the queried `source_crop`; keep the returned original `bounds/group_ref`. Circle/arc radius uses its shorter side; width stays in source pixels. Conversion precedes all existing scope, ownership, port, permission and verification checks. Unsupported proposals are refused, never clamped into scope. Error feedback separates the actual source display frame from the current defect.

Geometry group queries also distinguish reported members from additional local/crossing members. Propose geometry only inside `bounds`; `effect_bounds` is a validation halo. The program retains exact exterior segments. An incomplete member list returns `expected_ids` before dispatch and may be corrected in the same controlled turn; source, Native, permission and visual checks still apply.

A geometry-group query can return bounded `source_observations`: raw horizontal/vertical ink spans in original source pixels. These may be clipped by the queried crop, merged at intersections, or absent for curves/diagonals. Visible band thickness is a measurement, not an approved CAD line width. The model chooses a complete source-supported proposal; independent source roles, coverage, topology, Native and visual checks remain mandatory. Source-worker resource failures return control to the Scheduler without CAD writes.

Source-window defect boxes are search hints. Before a closeup nominates a repair target, two independent source-only readers select program-numbered regions; the Harness maps IDs to the original crop and records both readings and image hashes. Missing or conflicting locations remain pending and cannot fall back to arbitrary whole-window entities. Localization does not approve CAD edits or completion. Legacy ungrounded repair hints are archived for a fresh review; already admitted known operation prefixes retain their original recovery checks.

Within a task runtime, valid source-only grounding may be reused only for the identical source hash, crop, claim and grid version, after checking the current source hash. Unresolved results are not cached; CAD images and acceptance are not reused through this cache.

Grayscale stroke evidence: binary `thickness` includes faint edges; `effective_ink_width` measures contrast mass per raw span and may be inflated at intersections. Neither approves a width. Compound proposals also receive a grayscale mass anomaly check; source topology, Native and actual visual checks remain mandatory. Local repair review covers mutable `bounds`; its readonly halo remains protected and subject to all original full windows/global checks.

A cut-ink label preflight remains rejected. Optional `completion_hypothesis` is a component-complete source box extending at most8 original pixels, verified by the existing isolation check; it is neither a reading nor CAD approval. The Agent may choose it, requery the complete current group and request two fresh source readings. Owner, permissions, Native and visual checks still apply. Components reaching the bounded search edge receive no such suggestion.

During source repair, Agent tool `cader_locate_source_labels` accepts optional `bounds` and `coordinate_space` for a smaller readonly lookup near the current defect. `source_ink_regions` contains at most128 connected-ink boxes and64 horizontal/vertical row hypotheses, with separate truncation flags. They are neither literals, CAD IDs nor write approval; a frame can also be one large component. Select one complete observable string, requery its full path membership and retain both independent source readings plus all execution/acceptance gates. A truncated local list does not prevent drawing an independently supported small part; unseen content stays pending.
When a bounded source-label query returns no complete OCR hypothesis, `next_readonly_action` may offer the existing independent `cader_review_source_label` probe after the complete current owned group is checked. Main supplies a source-observed literal and direction; an empty locator result grants neither a source rejection nor write approval. Graphic repair primitives publish their kind-specific required fields; a polyline requires explicit `closed`, and invalid fields are refused before source compilation and Native dispatch.

When the MCP service explicitly advertises `query_entity_presence`, a successful Native delete ACK is followed by a complete ModelSpace ID-only enumeration to verify that exact target is absent. This does not refresh the full drawing cache or replace batch, geometry, visual or saved/reopened DWG verification. Older services retain full-query readback. Invalid or failed advertised observations retain the write barrier; a COM lookup error never proves absence.

A geometry query overlapping source-index text remains refused. `query_alternatives` may offer up to4 text-free subqueries inside that same box, each checked by the unchanged complete-group gate (at most12 candidates, explicit omissions/limits). Main must inspect the source and freshly query a relevant box. These suggestions neither mask text nor authorize edits. Existing geometry primitives support `width` in original source pixels (0.25–20); source/gray coverage, roles, topology, exterior, Native, visual and complete drawing acceptance still apply.

An independent source-label reader may repeat the same source-only read once after malformed or length-limited JSON only when no report and no tool execution were accepted. The source hash, cancellation and original task budgets are checked; all usage remains counted. Existing reject/uncertain votes, submitted reports, CAD/file/Shell operations and QUOTA are not retried through this path. `source.label_format_retry` reports technical recovery only, never source or drawing acceptance.


For local geometry repairs, `cader_source_geometry_group` may return `source_boundary_context`: observed source-pixel edge contacts and up to four fresh-query suggestions admitted by the existing complete-group gates. These are neither physical connection judgments nor write approval. The Agent must inspect and requery the source; every source, topology, Native and visual gate remains. Existing running processes are not hot-updated.


For slow full-document observations, optionally set `observation_timeout_ms: 600000` (1000–1800000ms). Omission retains `tool_timeout_ms`. Only legacy `query_entities` and observed `query_entities`/`query_verification_entities` use it. Drawing, save and capture deadlines stay unchanged; checkpoint operations keep `checkpoint_timeout_ms`. This adds no total task budget, retry, reconnect or barrier release. `CAD_OBSERVATION_TIMEOUT` means verification remains pending, not an unknown write or completed save. Existing clients are not hot-reconfigured.

`source_boundary_context.raster_edges` identifies source raster edge pixels (right/bottom equal bounds minus one), not geometric external ports. `rejected_queries` records candidate admission failures. If every candidate is refused, suggestions stay empty and all original guards remain.


Paired window/local visual reviews may receive `native_window_catalog.observed_text`: current queried CAD strings and WCS boxes, capped at 32 records/2048 characters with omission counts and a hash. These help examine reading disagreements; they are neither source expectations, character pixel mappings nor readability approval. Independent source readings, actual images and every complete acceptance condition remain mandatory.

A local text/geometry representation migration still retires old acceptance reports. The same owner retains an identity-bound **scheduling-only** record of windows actually inspected, so unseen windows receive priority. It is not acceptance evidence; recovery or a changed connection, source, request or window invalidates the hint. Every original window, global check and DWG check must still pass independently. Configuration, the actual DSH constructor and execution authorization share the 1–256 correction ceiling; the default remains 3 and existing task approvals and other budgets do not increase automatically. If initialization returns no quality result, use the actual `verification.json` diagnostic; the CLI does not invent a new 0/3 task or quality-manifest path. Existing checkpoints remain pending.
Full-source window defects require `reference_target={description,literal?}`. Describe the original object/semantic landmarks without parent coordinate hints; genuine printed numeric or coordinate labels may be supplied as an unverified literal. Independent numbered-source readers receive only this target, not the parent type/location/guessed box. `source-object-grid/2` rejects old contaminated evidence. Location evidence grants no text fact, CAD-defect verdict or write permission; unresolved targets and every source/Native/window/global/DWG gate remain pending.

Local geometry queries expose `protected_port_references` bound to the current group. A runtime publishing this Schema accepts `{protected_port:index}` for line endpoints/polyline vertices and resolves the exact geometric clip edge, rather than the final raster pixel. This grants no source or write approval. Numeric coordinates are never snapped; wrong groups, invalid references and missing connections remain refused. Every source, Native, permission and visual gate still applies. Active older runtimes are not hot-updated.

Protected ports lie on the finite query boundary. An original exterior endpoint on an edge's extension stays unchanged in the preserved exterior and is not offered as a port. True corner contacts retain both adjacent boundary references; this does not clamp coordinates or relax proposal validation.

Complete source paths confirmed as graphics cannot be replaced as text. Adjacent labels are not blocked merely by overlapping boxes. Legacy derived groups migrate under current Scheduler constraints while retaining original evidence and usage. Planning seeds are not complete geometry membership; actual edits still require full membership and independent verification.

Automatic truncated-response recovery uses one fresh full Native read for both the validated checkpoint and bounded recovery summary, and records task.output_retry. It never stitches partial JSON or replays writes. Readback/identity timeouts still pause. A save marked failed_before_dispatch is not a saved DWG; retain the working drawing and evidence.

A readonly geometry query may return a valid primary group alongside rejected_queries. Optional expansion/subquery refusals do not invalidate that certified group or authorize a rejected box. Use only the returned primary bounds or a fresh successful query; rejected exterior certificates still block writes. Width controls declared stroke coverage, not arbitrary HATCH/SOLID fills. Point-like ink still requires source, topology, Native and rendered-image validation.

Parameterized source-repair circles/arcs use editable polylines with at most 0.15 source-pixel chord error. This can refine coarse traces; it does not promise native CIRCLE/ARC entity types or waive actual source/topology/rendered verification.

The MainAgent profile uses generation.progressive_reasoning_effort: off for Harness progressive stages; ordinary requests retain reasoning_effort: low. This is an existing per-stage setting, not an extra tool permission or a verification bypass. Output limits and task budgets remain separate; actual model.route events show what was used.

A readonly local repair observation does not complete its original window. It preserves unrelated accepted windows only when the existing complete-window validator confirms their binding against the same fresh Native/source/document evidence; stale windows still require fresh review. Unchanged restored readiness avoids transient drawing-state writes; all original Native checks remain.

The first16 paths shown for a local repair are planning hints, not a complete-object allowlist. Within the same localized defect crop, Harness recomputes acknowledged owned membership for both queries and dispatch, so Main may select a complete child omitted from those hints. Complete membership, independent source evidence, Native, permission and visual checks remain mandatory; unrelated, incomplete and unknown writes remain blocked.

Single-path refinement accepts either a fitter candidate_ref or a direct path hypothesis in original source pixels, never both. A rejected fitter candidate does not disable this entry. Direct proposals still require the same source, Native, permission, revision-limit and visual checks.

An out-of-scope local analysis returns SOURCE_LABEL_LOCATION_SCOPE_INVALID with the current source frame/owner view and a readonly default-scope retry, rather than an OCR-service failure. Missing geometric connections return every missing protected_port reference in connection_diagnostic. The proposal stays rejected; Harness does not add or snap lines.

## Retaining unresolved fine detail

A passing overview cannot erase a previously failed, uncertain or interrupted closeup. Harness reuses controlled source/CAD capture and requires an explicit fresh check of the retained claim in its original source crop. Earlier claims are unverified evidence, so current pixels may refute a false alarm; they are not prescribed edits. Cancellation or invalid reports remain pending. Changes to the local full Native records, document, source or outstanding claims invalidate prior resolutions, including geometry changes inside unchanged bounds. Original complete windows, global review and saved/reopened DWG verification remain mandatory. Existing processes do not hot-load this fix.

Controlled checkpoint recovery retains fine-detail obligations before removing old-owner window reports and resolutions. The new drawing needs fresh captures and explicit checks; original drawings, reports and ledgers remain preserved.

A history container may archive another window's report. Detail obligations follow the report's bound source window; conflicting crop/owner declarations remain refused. Archival placement does not enlarge query or write scope.

Nearby pending details may share one controlled closeup: at most256 source pixels on the longest shared edge and24 separate conditions. Larger original windows remain individual. Each condition must pass; insufficient actual rendered density or source/document/Native binding stays pending. Enlarged images or padded PNG dimensions do not prove clarity. Original complete-window/global/DWG checks remain mandatory.

Source text, orientation or graphic classification confirmed through the existing clarification flow is supplied to Main and visual review only for the matching source SHA and visible crop intersection. It resolves source meaning; actual CAD appearance, position and connections still require independent acceptance. Changed facts invalidate related visual caches/detail resolutions without resetting other scopes' usage. Controlled cold recovery retains the bounded repair seed; shared closeups preserve separate conditions and the actual report digest. Existing processes must load these fixes through a controlled saved checkpoint.

In progressive local repair, `cader_review_cad_view` first supplies the current bound source/CAD observation. A new question about an already supplied observation (up to2000 characters) may request one independent reconsideration; it is an untrusted hypothesis, not a new task, scope or requirement. Rephrasing reuses the valid result for the original observation/Native/source-fact epoch. Harness can use the same entry after a completed readonly Main turn that omitted it. Cancellation, invalid reports or Native changes remain pending. A local pass cannot replace retained details, complete windows, global checks or DWG acceptance.

### Location feedback for local geometry coverage refusals

`SOURCE_GEOMETRY_SOURCE_SUPPORT_REQUIRED` may include `source_feedback.coverage_diagnostics`: complete missing/extra pixel counts, the existing allowances and up to16 original-source pixel locations per category (top-left origin, y down). `truncated` means further locations remain. These are neither CAD coordinates, drawing instructions nor acceptance. The adapter checks bounds, counts, capacity, ordering and truncation; legacy reports may omit the field. Individual2px path support and composite1px coverage are distinct checks. Existing tolerances, source roles, topology/ports, Native, vision and complete drawing acceptance remain mandatory.


Capture diagnostics: `CAD_CAPTURE_FAILED_FROZEN` means execution or state restoration remains unconfirmed. Preserve the original request and drawing, inspect `/mcp doctor`, and never replay an export, unlock by reconnecting, or accept an existing PNG as verification. If the original backend cannot be queried, obtain operator review of the isolation scope before controlled recovery. `CAD_CAPTURE_PENDING_VERIFICATION` means a native receipt proves no plot mutation or complete restoration, but no acceptable image is available; the Scheduler must still verify it. The two exact historical internal messages map to these diagnostics without rewriting original audits.


A reviewed checkpoint retains its MCP output root for subsequent programmatic saves. The filename is preserved; results distinguish `original_requested_path`, the managed request path `requested_path`, and the actual exclusive artifact `path`. `/quality` exposes the requested alias and `managed_requested_path`. Permission checks use the actual managed path; consent for an old alias does not grant a different directory. MCP root binding and overwrite protection remain enforced. A terminal `DWG_SAVE_FAILED` or `DWG_DELIVERY_VERIFICATION_FAILED` takes precedence over an earlier incidental truncated/empty response; original model failures and detailed native diagnostics remain in the audit.


Repair observations for candidates shorter than 128 original pixels include 32–64 pixels of context within the same existing parent window. Source/CAD views use the same actual observation frame. Context helps interpret clipped structures; it adds no source resolution, write authority, or final acceptance. Cached observations must cover both the context and their original candidate target; changed user facts visible in that context trigger reassessment.


When the user explicitly requests completion of scanned rectangular frame outlines, record the bounded target intent through the user-only confirmation lane:

```text
/quality clarify {"kind":"geometry","bounds":[100,100,200,180],"classification":"frame-outline-intent","restoration":{"kind":"complete-frames","expected_count":2,"description":"Complete only these frame outlines; do not connect other wires"}}
/quality resume
```

Bounds use original source pixels. Count and description must reflect an actual user confirmation; no Agent tool creates this receipt. This version supports axis-aligned rectangular frames with observed corner anchors, at least three supported sides and measured stroke widths. Intent does not classify enclosed glyphs, grant writes or accept a drawing. The original image and ink remain unchanged; proposal support and final residual checks share a receipt-bound expected frame target. Exterior endpoints, original content, two independent source-role observations, serial writes, Native readback, actual visual conditions and final DWG verification remain required. When a queried group covers the entire confirmed scope, an incomplete closed-frame count is refused before expensive Native/source checks with `SOURCE_FRAME_INTENT_INCOMPLETE`. A smaller independently queried group may make partial progress, but the final acknowledged count remains mandatory. Missing frame counts or visual conditions block completion; other wires and global pixel tolerances receive no exemption.

A bounded repair inspection cannot clear an outstanding frame goal simply by passing a comparison against the raw scan. Harness injects the applicable frame conditions into inspection/reassessment, rejects older cached inspections that omitted them, and keeps `source_frame_goal_state` visible to Main. Pending acknowledged targets keep Main planning active; a visual reconsideration cannot waive that program condition. If Main makes no progress, `SOURCE_FRAME_INTENT_PENDING` identifies the remaining goal. Partial or unrelated scopes still retain their original permissions and acceptance rules.

Duplicate candidate frame outlines are refused before the source worker with `SOURCE_FRAME_TARGET_DUPLICATE`, including the proposed/unique/excess counts and the duplicate bounds and candidate frame indices/IDs. This applies to partial queries too. Equal bounds remain duplicates with different winding, start corners or widths. Main can inspect the source and correct its proposal in the same bounded turn; no candidate is silently removed or deduplicated, and complete membership, final frame count and all write/quality gates remain required.

When resuming older checkpoints that already cleared a still-unmet confirmed frame group, Harness migrates its planning route once. It reuses the original fact and records the prior attempts; it does not clear task usage, Native evidence or geometric migration limits. Unrelated nonliteral facts are not reopened, and a pending Native prefix must settle before this routing migration.

Confirmed frame planning uses the exact confirmed target box. Inspection context is separately labeled; padding is not promoted to a repair target. Confirmation loading and Scheduler use the same canonical evidence key so a local seed cannot silently fall back to a whole window. Older frame routing is upgraded once to frame-goal-clearance/2, with all history/use retained. An image tool that exhausts its allowance stays discoverable and returns IMAGE_VIEW_BUDGET_EXHAUSTED; image_catalog.crop_allowed becomes false. This neither grants more images nor new file/CAD access.


Quality state uses compact JSON. Geometric replacements retain each distinct ancestral path revision, the complete original group audit and the previous conservative revision count, without multiplying identical history into every descendant. This changes storage only; source/Native/visual gates, quotas and the 256MiB reader limit remain. An older oversized record stays preserved and blocked until a trusted, value-equivalent storage migration is verified; do not truncate history, edit counters or replay drawing to work around it.


An optional readonly label hypothesis that fails existing size, membership or confirmed-graphic protection is unavailable, rather than a technical evidence failure. It cannot grant writes; choose another complete, freshly queried child. Resource/provider/source-change/Native failures still pause. A strictly reviewed checkpoint fork can rebind a validated scheduling-only window-visit marker to its new owner, with original manifest provenance. This preserves inspection order only: all old reports, Native/visual acceptance and detail resolutions are retired, and every window/global/DWG condition still needs current verification.

The capability catalog is rebuilt from the current Registry and toolSet for each model request as a current prompt section. Purpose, triggers, input/output contracts and availability remain visible without copying the same long descriptions into every budget snapshot. Available still refreshes active tool names, task phase, budget, images and permissions. Descriptions and old snapshots grant no access: actual schemas, execution guards and quality acceptance remain mandatory.

When a capture, visual call or later readback interrupts review of committed entities, `/quality resume` rechecks the pending entities against actual Native data before continuing the controlled visual review. Missing, empty or previously failed check caches no longer create a circular prerequisite. Native checks persist before visual work; they neither accept the drawing nor replay confirmed writes. Remaining batch review uses `SOURCE_PENDING_BATCH_VERIFICATION_REQUIRED`, while historical errors stay unchanged. Source/owner changes, unknown writes and unfinished prefixes still follow the existing reconciliation rules.

For local geometry repairs, exact historical exterior paths preserved by the compiler use the existing 4096-point reference-index bound, rather than the 256-point bound for new model proposals. Original vertices, width and closure stay intact, without simplification or splitting. New model proposals still allow at most 256 points. Complete membership, exterior equivalence, batch preflight, Native readback and visual review remain mandatory; excess capacity is refused. Existing running processes do not hot-load this change.


Available assembles only the current task, budget and image snapshot for each step; actual tool feedback remains in the conversation. Queued continuation results are explicitly program-observed tool evidence, never user approval. Drawing tasks reserve estimated input plus output allowance before each model request, sharing reservations across readers. `TASK_TOKEN_REQUEST_BUDGET_INSUFFICIENT` or `MODEL_REQUEST_ESTIMATE_INVALID` returns control to the Scheduler to preserve progress before provider dispatch. Estimates are not a guaranteed billing bound: actual provider usage, including overruns, remains recorded, and task caps never increase automatically. Completed or failed requests release reservations; checkpoints with nonzero `model_token_reservations` cannot be restored as settled state. Existing processes require controlled version loading; original permission and acceptance gates still apply.


For a valid uncertain window pair without a concrete defect, the Harness may reuse an already passing current adjacent pair as context for one independent reconsideration of the same original capture. Original requirements remain identical and the reconsidered pair must explicitly pass; failure, cancellation or continued uncertainty stays pending. Original reports, adjacent bindings and reconsideration results remain auditable. Changed Native/source state, missing valid neighbors or circular evidence cannot release acceptance. This adds no capture or renewed retry allowance, and retained details and full-drawing acceptance remain mandatory.


Precisely preserved exterior paths use the existing4096-point contract in both TypeScript and Python source checks; new model proposals remain limited to256 points. Entering another validation layer does not turn historical geometry into a new proposal or simplify/split it. Aggregate resource caps, exterior/interior separation, source coverage, grayscale, topology, Native and visual checks remain mandatory.


### User-confirmed source fidelity criteria

For a source-backed progressive task, explicitly choose its acceptance criteria through the user CLI lane:

```text
/quality clarify {"kind":"fidelity","mode":"engineering","note":"Check engineering content and readability"}
/quality resume
```

`engineering` keeps components, exact text/values/units, connections, relative layout, readability and every explicitly requested condition mandatory, including confirmed closed frames. Only unspecified minor font, spacing and lineweight differences without semantic change, obstruction or overlap are advisory. Missing wires, wrong connections, text errors and collisions remain failures. `source-appearance` requests source appearance fidelity. No criterion is assumed automatically.

The receipt binds the original request/source; this is a user decision, never an Agent tool, source observation, write permission or acceptance. Changing mode requires `supersedes` with the current receipt ID; repeating the same mode is idempotent and cannot renew retries. The original manifest/reviews remain unchanged. Resume preserves Native entities, operations, all counters and the original start, invalidates prior visual acceptance and requires fresh criterion-bound window, detail, global and saved-DWG checks. Unknown/frozen writes or unfinished Native prefixes must be resolved first.

Malformed tagged drawing proposals now report validation errors for the selected shape kind, including the precise port-reference path. Original Schema validation remains authoritative; improved diagnostics cannot authorize an invalid call.

Geometry preflight may include `topology_diagnostics` with missing, unexpected or ambiguous boundary raster contacts and failure reasons. Coordinates use the original image and a half-open crop: right/bottom contact pixels are `right-1`/`bottom-1`. These are observations for further source queries, not CAD entity endpoints or connection instructions. Counts are complete; at most16 samples per category are returned and checked by the host. `protected_ports_match` still means protected contacts were observed in the source; the candidate must separately satisfy all source ports, connectivity and other gates.

Source repair views can overlap while path ownership remains separate. If the current owner cannot query a complete object but a neighboring owner passes the existing complete readonly membership gates for the **same localized crop and claim**, Scheduler records `SOURCE_QUERY_OWNER_HANDOFF`, assembles the recipient view and lets Main plan there. Previous queues, report digests, actual usage and failed conditions remain; this does not draw or accept anything. Repeated handoffs cannot renew the recipient queue. Unknown writes, unfinished prefixes, a different active recipient task or exhausted attempt limits prevent handoff. An unavailable legal owner leaves verification pending; no scope expansion or ownership change is allowed. No new user command is required.


If a source-only geometry reader reports a clear blank ROI while the same original ROI contains strong contrast against the page-corner background, Harness preserves the initial report and permits at most one fresh independent source reread for that reader, emitting `source.geometry_role_recheck`. Pixel counts detect a contradiction; they do not read text, approve a shape or rewrite a verdict. Literal, uncertain and rejected readings are not replaced. Each actual reread consumes the existing model and source-review budgets; at most two readers can each receive one reread. Remaining disagreement, cancellation, exhausted budget or provider failure returns to Scheduler. Both independent source roles, source support, topology, Native and final visual gates remain mandatory. Historical evidence is unchanged; no new user command is needed.
After a reviewed checkpoint restores a new connection, window inspections are ordered by freshness: windows with no valid visit, rebound ordering hints from the previous owner, then windows inspected by the current owner. Rebound hints retain their provenance and never count as a current visual report or acceptance. A representation revision still retires visual acceptance while retaining valid same-owner scheduling history. This changes inspection order only; Native prefixes, source/visual/detail/global checks and final saved-DWG verification remain mandatory. No new command or permission is introduced.
Overlapping repair windows in one live runtime share the single independently checked reconsideration for an unchanged source/CAD evidence epoch. The original reservation, report or refusal remains in its original history; changing windows or rephrasing a question does not obtain another vote. Reuse requires the completed report to remain valid and current. Failed/stale evidence stays blocked, the capture guard remains enforced, and this is not window or whole-task acceptance. No new command or permission is introduced.

Retained-detail review adds real source/CAD context around small targets below128 source pixels: at most64 pixels per side, clamped to the original owner window. Original target boxes, historical claims and every checklist condition remain; context expands neither edits nor detail acceptance, and a historical crop need not contain a complete glyph. Shared pairs still have256-source-pixel/24-condition limits and unchanged actual Native image-density checks. Resolutions bind the complete Native projection and source facts of their actual observation context; changed context reopens verification, and an old clipped pass cannot replace the contextual review. Full windows, details, global checks and saved-DWG reopen remain separately required. No new command or permission is introduced.

Source-only geometry observations always return `geometry_supported=false`, even when preserved stroke envelopes cover the entire target. Measurements and topology remain diagnostic. Proposal support, independent source readings, Native checks and visual acceptance remain separate requirements. No command or permission changes.

Geometry feedback may include `topology_diagnostics.raster_voids`: full enclosed-white-region counts and up to16 smallest samples for each of the actual source/proposal rasters. Samples give white-pixel counts, half-open original-source pixel bounds and an observed white `raster_seed`; `truncated` marks omitted samples. Single-pixel holes remain counted. The adapter validates counts, ranges, ordering and capacity. Locations and size do not classify scan artifacts, authorize edits or waive the original topology/coverage/role/Native/visual checks. The field is optional in older reports; no new command or permission is introduced.

A Native selection export with verified capture restoration and cleanup can retain a failed observation without inventing an unknown write. Frozen, unknown and unrestored operations still block continuation. A strictly validated window/palette-only WMF decoded by Windows GDI to blank pixels may produce `negative_only` evidence. It can only fail visibility/readability, never prove absence or pass quality, and is identified as programmatic rather than a Vision model report.

A bounded repair may re-read one acknowledged machine-generated Native label. Replacement requires two fresh independent original-image readings with new bound orientation context, isolated ink, current Native checks, exact serial create/delete acknowledgments and new visual verification. User-confirmed ancestors, unknown results and unrelated legacy Native text remain protected; the three-migration lineage limit survives recovery. Extra original context for tiny glyphs does not expand targets or edit permissions. Independent readers do not receive current or proposed Native literals.

A source confirmation may follow the same single current Native TEXT member when a candidate changes only crop padding within the existing eight-pixel limit, with a matching current index and complete IDs. This applies when the confirmed box has no complete path members and exactly one fully contained TEXT member. Existing path-group binding is unchanged; ambiguous Native groups and partially outside Native objects gain no binding. The original confirmation box/receipt remains unchanged. This observation grants no legacy Native edit authority and does not waive lineage, ownership, purity, ink, Native, acknowledgment or visual checks.

Source-label evidence revision 3 treats literal/direction uncertainty separately from complete text-only membership. An isolated complete label may be reported as `uncertain` with null text/direction; unclear text alone does not force `pure_text_region=false`. Wires, borders, symbols, adjacent labels, cut glyphs, or uncertain text-versus-graphic classification still require false. Localization candidates are only for actual relocation. An explicit same-source user fact can resolve literal/direction; both fresh membership observations and all ink/Native/permission/ACK/visual checks remain required. Old reports remain historical and require fresh reads for new edits.

A cut-ink refusal can include `cut_ink_diagnostic` (`source-cut-ink-boundary/1`): counts and at most16 original-pixel samples per box side for components crossing the queried box, observed in the existing 3px isolation halo. Counts are retained when samples truncate. These are numeric contacts, not glyphs, a replacement box, source readings or write approval; empty and already isolated boxes gain no such diagnostic. Reinspect the actual source and freshly query one complete text-only group; the isolation, two independent source reads, Native, authorization and visual gates are unchanged.

### Font checks on edited DWG copies

The native edit receipt for `live-smoke --engineering` records the count of reconciled font names in `revision.reexported_font_names`. AutoCAD may change ASCII filename case or omit a TTF filename with explicit family metadata. Family, bold and italic checks still apply. Rollback rejects further filename drift. The receipt does not certify plotted appearance or electrical design intent. See the [benchmark](../../benchmark/README.md) for terminal analysis.

## P3.98 (2026-12-29) · Review via-only components and an unassigned pad

Prepare one registered pair using the [file locations and examples](../../benchmark/README.md#p398-双面轮廓与孤立过孔). Pass two different SHA-256 digests as 64 lowercase hexadecimal digits each. Omit the PDF. Run `node benchmark/eagle_power_agent.mjs --help` for syntax.

```text
node benchmark/eagle_power_agent.mjs p398-20261229 <schematic-sha256> <board-sha256>
```

- For the SparkFun gyro board, open `supply_islands` and start at `next=review_via_only_components`. Three components contain only a via. Five ground pads lack explicit trace endpoints. On a different signal, the two faces of one through pad belong to separate trace trees. Follow `review_tasks` to check actual fill, plating and records for the same revision.
- For Hothouse, open `pad_touch` and start at `next=confirm_unassigned_pad_intent`. Check why a pad with no pin mapping or signal shares a 1 mm edge with another pad. Use `p397-20261229` and that campaign's originals for the earlier four-arm review.
- Exit 0 still means `needs_evidence` and `mapping=refused`. For exit 1 with `unverified`, check paths, revision, digests and authorization. Invalid argument counts, malformed digests and duplicate digests return exit 2. This review grants no electrical, manufacturing or engineering approval. It runs without CAD or paid models.
- The power and repair review agents now check the binding before the run, before returning tool output and after runtime cleanup. Each dispatches once. If the final result is `unverified`, discard preliminary observations.

## P3.100 · Review three four-arm fault trials

Use the registered [OpenEVSE pair and local setup](../../benchmark/README.md#p3100-四臂分项诊断与只读规划). Pass the schematic digest first and the board digest second, each as 64 lowercase hexadecimal digits. Omit the PDF.

```text
node benchmark/eagle_power_agent.mjs p3100-20261229 <schematic-sha256> <board-sha256>
```

The deterministic Agent makes one read-only comparison. `mapping=matched` covers the 305 contacts on the intact pair. `status=needs_evidence` still applies. The three gaps were introduced separately in memory. `branch_diagnosis.transfer` retains the three initial refusals and the single exact inverse found after reveal. No original design files, CAD sessions or model services are changed by this command.

Read `blockers` in priority order. `next=verify_duplicate_marker_identity` starts the six checks in `review_tasks`.

| Trial | Evidence to check |
|---|---|
| 2 | Identify the two coincident markers in the source editor. Both object assignments fit. Check the unrouted stub on a separate segment of this signal. |
| 1 | Verify the remote supply anchors and actual copper fill. The single-wire leaves distinguish two local alternatives. No explicit track establishes a ground path here. |
| 3 | Check the six-terminal projection against records of the same revision. The exact inverse was tested in memory only. |

Exit 0 grants neither repair nor projection. Exit 1 means `unverified`. Discard preliminary observations and check the pair, authorization and file stability. Invalid argument counts, malformed or identical digests exit 2. The run checks both files before starting, before releasing tool output and after cleanup. A replacement observed during a single read is rejected even when the new bytes match. These checks do not provide a continuous file lock.

For trial 3, the [offline four-state comparison](../../benchmark/README.md#p3102-六端树四态复验与属性归属) checks repaired and restored endpoints against separate controls. It runs independently of the command above. Print appearance, native DWG behavior and physical continuity remain unverified.

## P3.103 · Review the six-terminal replay

Prepare the [registered files and corpus dependencies](../../benchmark/README.md#p3103-六端树复验接入只读规划) in the new campaign directory. The command takes the same two digests as P3.100. It revisits **trial 3 only**.

```text
node benchmark/eagle_power_agent.mjs p3103-20261230 <schematic-sha256> <board-sha256>
```

Start with `next=check_secondary_branch_anchors`. Follow the third arm to its two secondary junctions and three terminals. The four arms are numbered from 1 in source wire order. In `arm_review`, `missing_if_omitted` counts disconnected terminal pairs when the other three arms are joined. Omitting arm 3 loses nine pairs. Omitting any other arm loses five. These counts overlap and should never be added together.

- `six_terminal_replay.matched_pairs` lists the damaged, repaired, rolled-back and separately constructed clean states. The expected counts are 1,936, 1,948, 1,936 and 1,948. Only one of the sixteen subsets restores all pairs.
- `review_tasks` also covers endpoint identity, the inverse operation, pin symbols on the same edition, stroke widths, an unrouted stub on another signal, native reopening and whole-sheet print comparisons. The tool issues no edit instructions.
- Exit 0 returns `needs_evidence`. The run checks an in-memory DXF and uses a deterministic Agent. CAD, printed appearance and physical continuity remain unverified. Exit 1 discards the comparison. Check the registered copies, corpus environment and authorization. Exit 2 indicates invalid arguments. Do not pass a PDF.

## P3.104 · Check the raw attribute owners in a repair review

Use the [eight registered receipts](../../benchmark/README.md#p3104-原生属性归属与文字锚点) for the selected case. The arguments and successful output are unchanged. For example, to review case 35, take the run directory name and repaired DWG digest from its fixed-state receipt.

```text
node benchmark/eagle_agent.mjs p396-20261229 35 <fixed-run-id> <fixed-dwg-sha256>
```

The inspection checks two source projections and ten binary DXF reads from the existing runs. It verifies which INSERT owns each attribute and sequence terminator before the drawing reader can change those relationships. Each attribute must match its original identity, text, tag, height and position. The ten reads cover four saves, two edit inputs and four print inputs. They require no additional CAD calls.

If the Agent returns `unverified`, discard its provisional findings. Check the two source files, all original readbacks and their receipts together. Opening and saving a DXF can overwrite the ownership evidence. Keep the original bytes and avoid replaying any operation. A `scoped_match` grants no write authority or engineering sign-off.

## P3.109 · Recheck a saved six-terminal repair

Use the [registered evidence set](../../benchmark/README.md#p3109-六端树回执接入只读-agent) in its original workspace. Supply the externally recorded index and repaired DWG hashes as two distinct 64-character lowercase hex strings. Keep their order. The index hash covers the actual bytes of the registration file.

```powershell
node benchmark/eagle_sheet_agent.mjs p3109-20261230 <index-sha256> <fixed-dwg-sha256>
```

The deterministic DSH and Cordis review checks the original inputs, two independent saves, the actual repair, its undo and four single-page proofs. Two earlier calibration runs support the review. The command invokes one read-only tool and makes no CAD or provider calls.

- Exit 0 returns `needs_evidence`. Read `sheet_cycle.observed_pairs` in the order damaged, pre-repair read, reopened repair, pre-undo read, reopened undo and independent original. The four pixel counts cover two full-page renders followed by two local crops. `isolated_arms` covers only the crops.
- Review the two shared-ground branches, physical continuity and conductor assignments in `review_tasks`. The output grants no editing or sign-off rights.
- Exit 1 means the comparison was unverified. Discard temporary results and check the original registration and dependencies. A late change invalidates the plan even after a tool succeeds. Exit 2 means the arguments were rejected. Use `--help` for syntax. Never replace a missing receipt by recalculating an expected hash from the material under review.

## P3.111 · Review two shared ground branches

In the [registered workspace](../../benchmark/README.md#p3111-共享地网分项复核与原生对照), use the same two independent lowercase SHA-256 digests as in P3.109. Add the flag at the end.

```powershell
node benchmark/eagle_sheet_agent.mjs p3109-20261230 <index-sha256> <fixed-dwg-sha256> --ground
```

The local DSH and Cordis exercise runs one deterministic read-only tool. It checks the original six-terminal cycle, then reads the two post-reveal schematic trials and the paired board. Omitting the flag keeps the original P3.109 review.

- On exit 0, `sheet_cycle` covers trial 3, the only trial with a saved native repair and rollback. Each `ground_cases` entry describes an in-memory schematic trial. Its two pair counts are the damaged and proposed states. `missing_by_role` separates local, single-wire leaf, direct and remaining remote pairs.
- `needs_evidence` returns `review_tasks` after the final snapshot. Check the first net's copper pour, the second net's duplicate marker and unrouted connection, then the missing native cycles, physical continuity and wire-core assignments. A drawn path does not prove a physical connection.
- On exit 1, discard any provisional output. Check the registration, scope, original exports and local dependencies. Exit 2 indicates invalid arguments. No CAD or provider calls, edits, retries or engineering approval.

To compare two previously captured exports of the same DWG, use the offline comparator with the locked corpus environment.

```powershell
uv run --project cader-mcp --locked --group corpus python -B benchmark/native_alternate_read.py <engineering-run> <comparison-run>
```

Use short run names from `.cader/runs/`. The second run can also be a [bound alternate export](../../benchmark/README.md#p3111-共享地网分项复核与原生对照). The restricted AC1032 reader requires a completed native receipt. Exit 0 returns comparison counts only. On exit 1, retain the original records and check their binding. Leave unknown block targets unresolved.

## P3.113 · Review multi-pad pins and remote crossings

Run the offline benchmark from the repository root with the locked Python environment, a built workspace and the authorized [six-file registration](../../benchmark/README.md#p3113-多焊盘逻辑针与分层复核).

```powershell
pnpm build
node benchmark/eagle_contact_study.mjs --help
node benchmark/eagle_contact_study.mjs p3113-20261230 <multi-sha256> <remote-sha256>
```

Supply two **different** lowercase SHA-256 digests from the trusted registration, in order. The agent cannot choose files. One deterministic DSH tool call compares the damaged schematics with the two original versions and their boards. All three snapshots must agree, including the one after shutdown.

- Exit 0 with `needs_evidence` lists six follow-up checks. `multi.logical_missing` counts schematic pin pairs and `multi.terminal_missing` counts pad-key pairs. Never add them. `unwitnessed_board_pairs` counts target pairs without an explicit endpoint path in each study. It cannot establish an open circuit.
- Exit 1 discards the plan. Verify input versions, continued authorization and the local environment. Exit 2 indicates invalid arguments.
- Both cases are post-reveal. The command runs without a provider or CAD. It cannot authorize repairs, verify field continuity or sign off a drawing.

## P3.120 · Review two separate four-arm trials

Run from the repository root with the two distinct lowercase SHA-256 digests supplied by the trusted registration host, in trial order. This local benchmark reads the registered schematic, board and original observations. It accepts no file paths. See [the registration contract](../../benchmark/README.md#p3120-双题四臂只读复核).

```text
uv sync --project cader-mcp --locked --group corpus
pnpm build
node benchmark/eagle_pair_study.mjs --help
node benchmark/eagle_pair_study.mjs p3119-20261230 <first-sha256> <second-sha256>
```

- Exit 0 with `needs_evidence` returns nine review tasks. Start with the octagonal vias. The `first` and `second` entries describe different injected faults on the same design. Each trial recovers six missing pairs independently. Do not add the deficits or merge the edits.
- Exit 1 with `unverified` withholds the task list. Check registration, trial order, local dependencies and authorization. Exit 2 indicates invalid arguments.
- The deterministic DSH turn uses one read-only tool. The registration must match before inspection, after inspection and after shutdown. This post-reveal review does not run CAD or a hosted model. It cannot authorize repairs, confirm the whole board, prove field continuity or assign cable cores.
