"""Independent controls for the known four-proof legibility exception."""

import importlib
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_resistor_contacts")


def fixture():
    # All four groups exist. Two labels cross distinct, unrelated lines.
    groups = {
        ("R9", "R9"): [((x, 0), (x, 2)) for x in range(1, 5)],
        ("R9", "100"): [((1, -4), (3, -3))],
        ("R10", "R10"): [((1, 8), (3, 8))],
        ("R10", "100"): [((x, 4), (x, 6)) for x in range(1, 6)],
    }
    wires = {"503": ((0, 1), (10, 1)), "505": ((0, 5), (10, 5))}
    return groups, wires


def test_exactly_preserved_defect_still_needs_review(api):
    groups, wires = fixture()
    assert api._contacts(groups, wires) == {
        "references": 2,
        "labels": 4,
        "affected_labels": 2,
        "name_crossings": 4,
        "value_crossings": 5,
        "crossing_segment_pairs": 9,
        "touching_segment_pairs": 0,
        "review_required": True,
    }
    assert api._contacts(groups, {k: (q, p) for k, (p, q) in wires.items()})["review_required"]


@pytest.mark.parametrize(
    "change",
    [
        "missing",
        "empty",
        "removed",
        "touch",
        "swapped",
        "ownership",
        "extra",
        "new",
        "four_five",
        "shared",
        "control",
        "reassigned",
    ],
)
def test_reject_incomplete_or_reassigned_evidence(api, change):
    groups, wires = fixture()
    if change == "missing":
        del groups["R10", "R10"]
    elif change == "empty":
        wires.clear()
    elif change == "removed":
        groups["R9", "R9"].pop()
    elif change == "touch":
        groups["R10", "R10"].append(((9, 1), (9, 2)))
    elif change == "swapped":
        wires["503"], wires["505"] = wires["505"], wires["503"]
    elif change == "ownership":
        groups["R9", "R9"], groups["R10", "100"] = groups["R10", "100"], groups["R9", "R9"]
    elif change == "extra":
        wires["other"] = wires["503"]
    elif change == "new":
        groups["R11", "100"] = groups["R9", "100"]
    elif change == "four_five":
        groups["R9", "R9"].append(((8, 0), (8, 2)))
        groups["R10", "100"].pop()
    elif change == "shared":
        groups["R10", "100"].append(((1, 1), (3, 1)))
    elif change == "control":
        groups["R9", "100"].append(groups["R9", "R9"].pop())
    else:
        wires["alternate"] = wires.pop("505")
    with pytest.raises(ValueError):
        api._contacts(groups, wires)


def test_register_never_calibrates_against_inspected_edges(api, monkeypatch):
    wires = [((0.0, 1.0), (10.0, 1.0))]
    monkeypatch.setattr(api.paths, "strokes", lambda _: wires)
    monkeypatch.setattr(api, "TRACES", {api.shield._stamp(wires): 1})
    source = {str(i): ((0, i), (10, i)) for i in range(95)}
    source.update({handle: ((1.0, 2.0), (3.0, 3.0)) for handle in ("52A", "52B", "52C", "52E")})
    source.update(
        {"503": ((105.41, 114.3), (142.24, 114.3)), "505": ((166.37, 111.76), (143.51, 111.76))}
    )

    def point(row):
        return SimpleNamespace(x=row[0], y=row[1], z=0)

    entities = [
        SimpleNamespace(
            dxftype=lambda: "LINE", dxf=SimpleNamespace(handle=k, start=point(a), end=point(b))
        )
        for k, (a, b) in source.items()
    ]
    space = SimpleNamespace(query=lambda _: entities)

    def register(coords, printed, excluded):
        assert coords == source and wires == printed
        assert excluded == {"503", "505", "52A", "52B", "52C", "52E"}
        return "registered", None

    monkeypatch.setattr(api.paths, "register", register)
    assert api._wires(space, None, wires) == "registered"
    with pytest.raises(ValueError, match="trace"):
        api._wires(space, None, [])
    entities[-1].dxf.start.x += 0.01
    with pytest.raises(ValueError, match="neighbourhood"):
        api._wires(space, None, wires)


def test_changed_print_even_with_same_count_is_refused(api, monkeypatch):
    wires = [((0.0, 1.0), (10.0, 1.0))] * 66
    monkeypatch.setattr(api.paths, "strokes", lambda _: wires)
    with pytest.raises(ValueError, match="trace"):
        api._wires(None, None, wires)


@pytest.fixture
def reference(api):
    ezdxf = pytest.importorskip("ezdxf")
    doc = ezdxf.new()
    for layer, colour in (("DEVICE", 7), ("REF", 2), ("NET", 3), ("WIRE", 4)):
        doc.layers.new(layer, dxfattribs={"color": colour})
    model = doc.modelspace()
    model.add_text("P3.87", dxfattribs={"layer": "REF"})
    records = []
    ink = []
    for name, index, x, y in (("R9", 9, 138.43, 111.76), ("R10", 8, 147.32, 114.3)):
        block = doc.blocks.new(f"SYMBOL_{index}")
        t = model.add_blockref(block.name, (x, y), dxfattribs={"layer": "DEVICE"})
        t.add_attrib("REF", name, (x, y), dxfattribs={"flags": 1})
    for _owner, word, (x, y), count, segments in api.LABELS:
        offset = {"R9": 0.984123, "R10": 1.2793599, "100": 1.1809476}[word]
        model.add_text(
            word,
            dxfattribs={
                "layer": "REF",
                "insert": (x - offset, y),
                "align_point": (x, y),
                "halign": 1,
                "height": 1.45796,
                "width": 0.81,
            },
        )
        a, b = api.paths._approx((x - offset, y))
        records.append((word, [a + 12, b - 3.5, a - 3.5, b + 9]))
        for i in range(count):
            length = segments - count + 1 if not i else 1
            ink.append(
                {
                    "x0": a + i,
                    "x1": a + i + 0.5,
                    "y0": b,
                    "y1": b + 1,
                    "linewidth": 0.48,
                    "stroke": True,
                    "fill": False,
                    "dash": None,
                    "stroking_color": (0, 0, 0),
                    "path": [("m", (a + i, 842 - b))]
                    + [("l", (a + i + 0.5, 842 - b - j / length)) for j in range(1, length + 1)],
                }
            )
    return model, records, ink


def test_distinct_duplicate_values_bound_by_anchor(api, reference):
    space, records, ink = reference
    result = api._letters(api._references(space), records, ink)
    assert {key: len(v) for key, v in result.items()} == {
        ("R9", "R9"): 16,
        ("R9", "100"): 19,
        ("R10", "R10"): 18,
        ("R10", "100"): 19,
    }


@pytest.mark.parametrize(
    "event",
    [
        "title",
        "offset",
        "duplicate",
        "reused",
        "layer",
        "wrong-part",
        "xscale",
        "annotation",
        "strokes",
        "segments",
        "weight",
        "invisible",
        "width",
        "shift",
    ],
)
def test_incomplete_native_or_printed_references_fail(api, reference, event):
    space, records, ink = reference
    texts = list(space.query("TEXT"))
    if event == "title":
        texts[0].dxf.text = "P3.86"
    elif event == "offset":
        texts[1].dxf.insert += (0.001, 0, 0)
    elif event == "duplicate":
        space.add_entity(texts[1].copy())
    elif event == "reused":
        texts[2].dxf.align_point = texts[4].dxf.align_point
    elif event == "layer":
        space.doc.layers.get("REF").dxf.plot = 0
    elif event == "wrong-part":
        space.query("INSERT").first.get_attrib("REF").dxf.text = "R10"
    elif event == "xscale":
        space.query("INSERT").first.dxf.xscale = -1
    elif event == "annotation":
        records.pop()
    elif event == "strokes":
        ink.pop()
    elif event == "segments":
        ink[0]["path"].pop()
    elif event == "weight":
        ink[0]["linewidth"] = 0.72
    elif event == "invisible":
        texts[2].dxf.invisible = 1
    elif event == "width":
        texts[3].dxf.width = 0.85
    else:
        texts[4].dxf.align_point += (0.001, 0, 0)
    with pytest.raises(ValueError):
        api._letters(api._references(space), records, ink)
