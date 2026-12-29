"""Read-only P3.87 exception: two source-positioned labels intersect other wires.

Compare the actual SHX strokes to the registered conductors. A consistent
round trip can preserve a source legibility defect. Never infer a junction.
"""

from collections import Counter

import eagle_centered as centered
import eagle_connector_plot as previous
import eagle_halfturn as text
import eagle_halfturn_plot as printed
import eagle_print_paths as paths
import eagle_robo_labels as labels
import eagle_robo_native as native
import eagle_shield as shield
from eagle_symbols import flat
from walrus_sheet import require

# The non-wire/annotation pair is fixed by printed._inventory. Before and
# undo share one conductor trace. Clean and fixed share the other.
TRACES = {
    "bd1ecb9029c6667c142f7c518c8cecde20d706958c6fe2da408938e2a55e3df6": 66,
    "252d0617ca75243c9f16156c6b41df7b59dade648e0cb701c39914d17d573139": 64,
}
OWNERS = {"R9": ("SYMBOL_9", (138.43, 111.76)), "R10": ("SYMBOL_8", (147.32, 114.30))}
# Owner, word, centered baseline, number of paths and straight segments.
LABELS = (
    ("R9", "R9", (138.43, 113.03), 3, 16),
    ("R9", "100", (138.43, 108.712), 4, 19),
    ("R10", "R10", (147.32, 115.57), 5, 18),
    ("R10", "100", (147.32, 111.252), 4, 19),
)
LINES = {
    "503": ((105.41, 114.30), (142.24, 114.30)),
    "505": ((166.37, 111.76), (143.51, 111.76)),
}
INJURY = {"52A", "52B", "52C", "52E"}


def _wires(space, view, wires):
    require(
        wires == paths.strokes(view) and TRACES.get(shield._stamp(wires)) == len(wires),
        "different resistor proof trace",
    )
    conductors = {}
    for item in space.query('*[layer=="WIRE"]'):
        require(item.dxftype() == "LINE", "unexpected conductor primitive")
        d = item.dxf
        conductors[d.handle] = (flat(d.start), flat(d.end))
    require(
        len(conductors) == 101
        and all(conductors.get(k) == v for k, v in LINES.items()),
        "different resistor neighbourhood",
    )
    # Do not use the inspected wires or the four changed DC endpoints to fit.
    assigned, _ = paths.register(conductors, wires, INJURY | LINES.keys())
    return assigned


def _references(space):
    labels.display.check_layers(space.doc)
    layer = space.doc.layers.get("REF")
    require(
        not layer.is_off()
        and not layer.is_frozen()
        and layer.dxf.plot == 1
        and layer.dxf.color == 2
        and layer.transparency == 0
        and not layer.dxf.hasattr("true_color"),
        "hidden resistor reference layer",
    )
    refs = list(space.query("INSERT"))
    for name, (block, point) in OWNERS.items():
        matches = [
            e for e in refs if e.dxf.name == block or e.get_attrib_text("REF") == name
        ]
        require(len(matches) == 1, "ambiguous resistor")
        item = matches[0]
        d = item.dxf
        require(
            d.name == block
            and item.get_attrib_text("REF") == name
            and d.layer == "DEVICE"
            and flat(d.insert) == point
            and d.rotation == 0
            and d.xscale == d.yscale == d.zscale == 1,
            "changed resistor owner",
        )
    items = list(space.query('TEXT[layer=="REF"]'))
    require(sum(e.dxf.text == "P3.87" for e in items) == 1, "different review edition")
    entries = [
        e
        for e in items
        if e.dxf.text in OWNERS or (e.dxf.text == "100" and not e.dxf.rotation)
    ]
    require(len(entries) == 4, "different resistor labels")
    return entries


def _letters(entries, records, ink):
    bound = set()
    claimed = set()
    result = {}
    for owner, word, anchor, count, segments in LABELS:
        hits = [
            e
            for e in entries
            if e.dxf.text == word
            and e.dxf.hasattr("align_point")
            and flat(e.dxf.align_point) == anchor
        ]
        require(len(hits) == 1, "missing centered resistor label")
        item = hits[0]
        d = item.dxf
        text._style(item)
        require(native._aligned(item) == ("REF", 1, 0, 0), "changed resistor alignment")
        previous._claim(records, bound, word, d.insert, 0, connector=True)
        x, y = paths._approx(d.insert)
        center, _ = paths._approx(anchor)
        ids = {
            i
            for i, p in enumerate(ink)
            if p["x0"] >= x - 0.5
            and p["x1"] <= 2 * center - x + 0.5
            and p["y0"] >= y - 0.5
            and p["y1"] <= y + 6.5
        }
        require(
            len(ids) == count and claimed.isdisjoint(ids), "different resistor strokes"
        )
        lines = [pair for i in sorted(ids) for pair in printed._lines(ink[i])]
        require(len(lines) == segments, "different resistor segment count")
        result[owner, word] = lines
        claimed.update(ids)
    require(len(claimed) == 16 and len(bound) == 4, "incomplete resistor label binding")
    return result


def _contacts(groups, wires):
    require(
        groups.keys() == {(owner, word) for owner, word, *_ in LABELS},
        "incomplete resistor controls",
    )
    observed = Counter()
    for key, lines in groups.items():
        for a, b in lines:
            for handle, (c, d) in wires.items():
                kind = centered._interaction(a, b, c, d)
                if kind:
                    observed[key, handle, kind] += 1
    require(
        observed
        == Counter(
            {
                (("R9", "R9"), "503", "cross"): 4,
                (("R10", "100"), "505", "cross"): 5,
            }
        ),
        "different resistor contact evidence",
    )
    counts = Counter()
    for ((owner, word), _, kind), number in observed.items():
        counts[kind] += number
        if kind == "cross":
            counts["name" if owner == word else "value"] += number
    return {
        "references": len({key[0] for key in groups}),
        "labels": len(groups),
        "affected_labels": len({key for key, _, _ in observed}),
        "name_crossings": counts["name"],
        "value_crossings": counts["value"],
        "crossing_segment_pairs": counts["cross"],
        "touching_segment_pairs": counts["touch"],
        "review_required": bool(observed),
    }


def inspect(doc, view, wires):
    """Measure only the two mapped name/value pairs in this four-proof set."""
    records, ink = printed._inventory(view)
    space = doc.modelspace()
    assigned = _wires(space, view, wires)
    groups = _letters(_references(space), records, ink)
    return _contacts(groups, assigned)
