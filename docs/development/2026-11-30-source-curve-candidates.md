# Source-pixel curve candidates and bounded continuation

Issue [#20](https://github.com/codesknight/Cader/issues/20), Milestone3; BUG155–156. Source: actual original-sheet attempt34 and the user's128M continuation. No new paid allowance or deadline extension is introduced. The default correction limit remains3.

## Confirmed failure and saved evidence

Actual MainAgent viewed local source crops but manually supplied unsupported path coordinates. One proposal exceeded its target; the next had133 unsupported centerline pixels out of254 and was rejected before Native dispatch. This proves that proposal failed, not that the original image is necessarily unreadable. At33567813 cumulative reported tokens, round3 ended with no additional geometry edits/unknown. One region remains blocked; the other34 complete windows are not accepted. The overall task is NOT accepted.

The pending859213-byte DWG was saved and independently reopened readonly. A separate197797ms strict Native read of BOTH source and reopened document matched4087 supported-field rows by Handle, excluding per-process ObjectID; all current source IDs matched and all4087 prior fields remained unchanged. File hashes, Saved and active binding stayed stable; no Open/SaveAs/Close/Activate/model calls were made by this check. This is saved-draft equivalence, not source fidelity acceptance. Private evidence is `attempt-34/independent-pending-draft-proof/`; original images, DWGs, barriers and unrelated CAD windows remain.

## Implementation

The existing controlled source-helper route offers bounded readonly curve fitting. It checks source hash/dimensions and at most8 paths with3..256 points. A local ROI is at most512 pixels per side. Hough circle seeds guide short existing bends; quadratic interpolation retains original ordered vertices/endpoints, closure and width. It never replaces a path with an invented symbol, removes a vertex, merges source IDs or infers a missing connection. Unsupported, oversized or unavailable proposals return no candidate. The existing source-raster support check must still pass. These are geometric hypotheses, never semantic proof.

Harness dynamically exposes `cader_fit_source_path` only during a scoped repair turn. Input is one offered source ID, not an arbitrary file or CAD request. Full numeric proposals stay in hash-bound helper records and a task-local host cache. Main chooses a compact `candidate_ref` through `refine-source-path`; it does not copy long point arrays. References bind source/index, current source geometry and entity IDs. Unknown/stale references and conflicting arguments reject. The ordinary independent source-model review, fresh Native preconditions, whole-Patch reservation, serial create/delete, readback, visual and full-sheet gates remain mandatory. A reference grants no write authority.

An admitted known create prefix receives a fresh scoped reference to its existing target. Fresh Native verification permits only the remaining old-entity deletion; no confirmed creation is replayed. Source-helper failures retain their actual diagnostics and hand back to Scheduler before another model/write step. The registered progressive-drawing repair resource explains this existing tool and its limits.

`max_correction_rounds` is now an explicit host setting (default3,1..12). Runtime freezes it; approval, audit, persisted task state and CLI display the configured value. Main cannot set it through tool arguments. Raising it preserves consumed rounds, tokens, time and all barriers. The development regression will use6 under the existing128M/unchanged deadline, retaining round3; the normal repository default remains3. Per-path revision bounds and all evidence gates remain enforced. No additional user reply is fabricated for this operator resource choice.

## Actual tests and limits

Python tests cover endpoint/order/input preservation, an actual synthetic raster circle fit, empty raster rejection, hash changes and malformed/big/outside paths. DSH fixtures select a candidate reference through the actual Tool Registry and original serial Patch route, still invoke independent source approval, reject foreign IDs/unknown references, and resume only a known deletion. A resource-failure fixture initially exposed that throwing after concludeTurn alone did not stop another model step; the existing explicit Scheduler handoff now covers host helper tools and the counterexample passes. Configured round4 follows accumulated round3; defaults and approval disclosure/audit are tested.

On the ACTUAL failed original path, the production Python-helper/DSH-adapter route produces202 points from82, passes the existing independent raster support with400 checked centerline pixels and0 unsupported pixels, and passes the existing bounded path compiler validation. This component made0model/CAD calls and retained round3 and33567813 tokens. Its first prototype exceeded256 points and is retained; the bounded version is separate. Final-source-model approval and actual Native rendering of this new candidate remain untested until the next reviewed cold continuation. No fit result or proxy correlation upgrades the task to passed.

Actual commands/totals and retained failures are in testing.md. Original raw helper inputs/results, visible model responses, snapshots and operation journals stay private under `.cader/runs/whole-sheet-20261127/`.
