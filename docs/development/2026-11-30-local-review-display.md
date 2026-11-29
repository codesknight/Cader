# Bounded source display for local rechecks

Issue20 / Milestone3; original large-sheet acceptance, 2026-11-30.

Actual attempt35 recorded17 source image.request events below200px, including78×45, while paired Native exports exceed2K. Private compact evidence: bug158-original-small-inputs35.json. Input asymmetry is confirmed; attribution of particular visual failures is still a hypothesis. No source/CAD quality pass is inferred.

sourceDefectScope now targets a768px long edge with an integer scale capped at8, using existing nearest-neighbor prepareImageView. Original crop edges, WCS and normalized source_bounds stay fixed. Returned view and hashed binding share the scaled specification. Existing original/view/attachment hashes and inverse transforms remain authoritative. Large crops stay1x; there are no additional model calls, invented pixels or exemptions.

Tests check exact crops/WCS,8x cap, binding/view equality, deterministic actual DSH attachments838×224 and inverse mapping[0.5,0,200,0,0.5,100], and unchanged conjunction of local/full reports. Initial assertions against image.request failed because deterministic llm interception bypasses provider image reads; retained output records this test error. Corrected attachment assertions pass21/21 with typecheck. Full test/smoke results recorded separately. These are component fixtures, not real visual correctness.

Attempt36 runs6c307c7 without this fix. Do not hot-load it or reuse an old report under the changed scope. Real revised inputs and fidelity require a fresh controlled owner and independent source/Native/visual checks.

## Numeric candidate illustration (BUG159)

Actual attempt36 Main selected source-pixel fitted candidates, but independent SourceModel rejected the first two without Native dispatch. A later separately checked proposal passed and completed the existing create/delete Patch,0unknown. These counterexamples show the gate is active; they do not establish that the earlier rejections were erroneous.

Code audit confirmed a presentation gap: SourceModel received the original crop plus potentially hundreds of numeric vertices but no direct illustration of the one proposed path. Controlled refinement now optionally supplies a content-addressed numeric preview, with original crop edges, source hash, complete proposal and preview byte hash. It is explicitly labeled NOT original pixels, NOT CAD and NOT acceptance. Other source strokes are intentionally absent from this single-path diagnostic, and closed denotes path traversal rather than a complete component. Original pixels remain separately supplied, independent rejection still prevents dispatch, and actual Native/visual/whole-sheet checks remain mandatory. No inferred topology or symbol templates are used.

The preview uses existing sharp to render only finite numeric geometry, at most256points,1024px long edge, legal width/crop; duplicate content must match existing bytes. Main never receives drawing authority from this helper. Enabled only in source-path refinement; ordinary source/text observation is unchanged. Component tests explicitly retain both clear and reject outcomes, verify preview bytes/binding and original immutability. Actual attempt36 still uses6c307c7; this new diagnostic has not yet been exercised by its real owner.
