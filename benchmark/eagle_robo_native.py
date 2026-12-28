"""Check native TXT.SHX placement in the two locked Robo-Badge DC states.

Initial DXF TEXT records use the same insertion and alignment coordinates.
After a DWG reopen the first coordinate is a computed baseline origin. Verify
that computation before comparing the alignment and all source records with
the initial-copy checker. Never change the supplied drawing.
"""

import math
from collections import Counter
from copy import deepcopy

import eagle_robo_labels as labels
from walrus_sheet import require, sha

# Measured on the first native reopen. Widths are in sixths of the scaled
# cap height. These are exact words for this edition, not generic typography.
LEADS = {
    "REF": {f"R{i}" for i in range(1, 13)} | {"100", "1k5", "10k", "0"},
    "NOTES": {f"D{i}" for i in range(8)} | {"Arduino"},
    "NET": {f"PA{i}" for i in range(8)} | {"PB3"},
}
MODES = {
    ("REF", 1, 0, 0): 10,
    ("REF", 1, 0, 90): 14,
    ("NOTES", 2, 0, 0): 9,
    ("NET", 0, 2, 0): 8,
    ("NET", 2, 2, 0): 14,
}


def _advance(layer, word):
    require(layer in LEADS and word in LEADS[layer], "unknown aligned word")
    if word == "Arduino":
        return 36
    # In particular the digit 0 is narrower than 2–9, and 1 is narrower
    # again. Use the two-unit inter-character gap only between characters.
    return sum({"0": 3, "1": 2}.get(c, 4) + 2 for c in word) - 2


def _aligned(item):
    """Check both points independently of source lookup by word or position."""
    d = item.dxf
    mode = d.layer, d.halign, d.valign, d.rotation
    require(mode in MODES and d.hasattr("align_point"), "unknown native alignment")
    advance = _advance(d.layer, d.text)
    height = (1.778 if d.layer == "REF" else labels.SIZE) * 0.82
    require(
        abs(d.height - height) < 1e-8 and abs(d.width - 0.81) < 1e-8,
        "different native text dimensions",
    )
    along = -advance * height * 0.81 * d.halign / 12
    across = -height / 2 if d.valign == 2 else 0
    dx, dy = (-across, along) if d.rotation else (along, across)
    x, y, z = d.align_point
    require(
        z == 0 and d.insert.z == 0 and math.dist(d.insert, (x + dx, y + dy, 0)) < 1e-7,
        "different native text origin",
    )
    return mode


def _positions(doc):
    """Admit only the observed modes and keep every unaligned anchor intact."""
    modes = Counter()
    aligned = []
    for item in doc.modelspace().query("TEXT"):
        d = item.dxf
        if not (d.halign or d.valign):
            require(not d.hasattr("align_point"), "unexpected second baseline point")
            continue
        modes[_aligned(item)] += 1
        aligned.append(d.handle)
    require(
        modes == MODES and len(aligned) == len(set(aligned)),
        "different aligned inventory",
    )
    return aligned


def check_copy(doc, raw, devices, pads, handles):
    """Return the original label report, only after the native checks succeed."""
    require(sha(raw) in {labels.DC, labels.robo.PAIR[0]}, "unknown DC state")
    aligned = _positions(doc)
    # Preserve native handles, layer/style visibility and all other state
    # for the independent XML check, including repeated value text. Only the
    # already verified derived points differ from the source representation.
    view = deepcopy(doc)
    for handle in aligned:
        item = view.entitydb[handle]
        require(item is not doc.entitydb[handle], "shared native entity")
        item.dxf.insert = item.dxf.align_point
    return labels.check_copy(view, raw, devices, pads, handles)
