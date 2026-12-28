"""Bridge readback evidence to the existing native edit and proof protocols.

The caller controls the trusted working directory and separately authorizes
native execution. These functions neither modify DWG files nor approve a job.
"""

import json

from cader_mcp.terminal_plan import bank_state as _bank_state
from terminal_acceptance import (
    _covers_model,
    _digest,
    _geometry,
    _load,
    _proof_files,
    _render,
)
from terminal_blind import diagnose
from terminal_contact_repair import editable_line


def _bound(dwg, dxf):
    receipt = json.loads(dxf.with_name("receipt.json").read_bytes())
    if (
        receipt["original_unchanged"] is not True
        or receipt["source"] != _digest(dwg)
        or receipt["dxf"] != _digest(dxf)
        or dwg.suffix.lower() != ".dwg"
        or dxf.suffix.lower() != ".dxf"
    ):
        raise ValueError("inconsistent native readback")
    return receipt["source"], receipt["dxf"]


def prepare(dwg, dxf, *, scratch):
    """Dry run a damage-only candidate using native_copy and its inverse checks."""
    from cader_mcp.terminal_plan import simulate

    source, view = _bound(dwg, dxf)
    result = simulate(dxf, source, scratch=scratch)
    if _bound(dwg, dxf) != (source, view):
        raise ValueError("source changed")
    return dict(readback=view, **result)


def check_proofs(before, after):
    """Compare full-model A3 proofs and readbacks, without asserting electrical intent."""
    import numpy as np
    from cader_mcp.native_dwg import _verify

    portrait = before[1]["plot"]["paper_mm"] == [297, 420]
    left, pdf1, h1 = _load(*before, portrait=portrait)
    right, pdf2, h2 = _load(*after, portrait=portrait)
    window = before[1]["plot"]["window"]
    if window != after[1]["plot"]["window"] or not all(
        _covers_model(d, window) for d in (left, right)
    ):
        raise ValueError("window differs or clips the drawing")
    _verify(left, right)
    geometry, drift = _geometry(left, right)
    original = _bank_state(left)
    current = _bank_state(right)
    same = bool(original) and original == current
    stems = {
        h
        for row in current
        for p in row["contacts"]
        for group in p["stems"]
        for h in group
    }
    editable = bool(stems) and all(editable_line(right, h) for h in stems)
    review = diagnose(right)
    clear = review["status"] == "no_proposal" and not review["excluded"]
    pixels = {}
    for scale in (1, 2):
        a, b = (_render(pdf, scale, portrait=portrait) for pdf in (pdf1, pdf2))
        if a.shape != b.shape:
            raise ValueError("incompatible plot resolution")
        pixels[str(scale)] = int(np.count_nonzero(a != b))
    for args, h in ((before, h1), (after, h2)):
        if _proof_files(*args, portrait=portrait)[2] != h:
            raise ValueError("readback changed")
    return dict(
        geometry=geometry,
        drift=drift,
        same_banks=same,
        editable_leads=editable,
        residual_clear=clear,
        changed_pixels=pixels,
        scoped_match=geometry
        and same
        and editable
        and clear
        and not any(pixels.values()),
        electrical_verified=False,
        engineering_verified=False,
        signoff_verified=False,
        write_authorized=False,
    )
