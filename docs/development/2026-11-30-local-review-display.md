# Bounded source display for local rechecks

Issue20 / Milestone3; original large-sheet acceptance, 2026-11-30.

Actual attempt35 recorded17 source image.request events below200px, including78×45, while paired Native exports exceed2K. Private compact evidence: bug158-original-small-inputs35.json. Input asymmetry is confirmed; attribution of particular visual failures is still a hypothesis. No source/CAD quality pass is inferred.

sourceDefectScope now targets a768px long edge with an integer scale capped at8, using existing nearest-neighbor prepareImageView. Original crop edges, WCS and normalized source_bounds stay fixed. Returned view and hashed binding share the scaled specification. Existing original/view/attachment hashes and inverse transforms remain authoritative. Large crops stay1x; there are no additional model calls, invented pixels or exemptions.

Tests check exact crops/WCS,8x cap, binding/view equality, deterministic actual DSH attachments838×224 and inverse mapping[0.5,0,200,0,0.5,100], and unchanged conjunction of local/full reports. Initial assertions against image.request failed because deterministic llm interception bypasses provider image reads; retained output records this test error. Corrected attachment assertions pass21/21 with typecheck. Full test/smoke results recorded separately. These are component fixtures, not real visual correctness.

Attempt36 runs6c307c7 without this fix. Do not hot-load it or reuse an old report under the changed scope. Real revised inputs and fidelity require a fresh controlled owner and independent source/Native/visual checks.
