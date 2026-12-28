"""Synthetic native text measurements. No CAD or public drawing is required."""

import importlib
from collections import namedtuple
from pathlib import Path
from types import SimpleNamespace

import pytest

Point = namedtuple("Point", "x y z")


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_robo_native")


class Attributes(SimpleNamespace):
    def hasattr(self, name):
        return hasattr(self, name)


class Document:
    def __init__(self, texts):
        self.texts = texts
        self.entitydb = {t.dxf.handle: t for t in texts}

    def modelspace(self):
        return self

    def query(self, query):
        assert query == "TEXT"
        return self.texts


def text(layer, word, horizontal, vertical, degrees, advance, ordinal=1):
    # Use observations from the frozen before-copy in units of cap height,
    # including a narrow 0, rather than deriving widths with the implementation.
    height = 1.45796 if layer == "REF" else 1.0414
    unit = height * 0.135
    along = advance * unit
    across = 0.5207 if vertical else 0
    x, y = 2 * ordinal, 9
    insert = (x, y - along) if degrees else (x - along, y - across)
    d = Attributes(
        handle=str(ordinal),
        text=word,
        layer=layer,
        halign=horizontal,
        valign=vertical,
        rotation=degrees,
        width=0.81,
        height=height,
        insert=Point(*insert, 0),
        style="Standard",
        invisible=0,
        color=256,
        extrusion=(0, 0, 1),
        oblique=0,
        thickness=0,
        text_generation_flag=0,
    )
    if horizontal or vertical:
        d.align_point = Point(x, y, 0)
    return SimpleNamespace(dxf=d)


@pytest.mark.parametrize(
    "layer,word,h,v,angle,units",
    [
        ("REF", "R1", 1, 0, 90, 4),
        ("REF", "R8", 1, 0, 0, 5),
        ("REF", "R10", 1, 0, 0, 6.5),
        ("REF", "R11", 1, 0, 90, 6),
        ("REF", "R12", 1, 0, 90, 7),
        ("REF", "100", 1, 0, 0, 6),
        ("REF", "1k5", 1, 0, 90, 7),
        ("REF", "10k", 1, 0, 90, 6.5),
        ("REF", "0", 1, 0, 0, 1.5),
        ("NOTES", "Arduino", 2, 0, 0, 36),
        ("NOTES", "D0", 2, 0, 0, 9),
        ("NOTES", "D1", 2, 0, 0, 8),
        ("NOTES", "D7", 2, 0, 0, 10),
        ("NET", "PA0", 0, 2, 0, 0),
        ("NET", "PA0", 2, 2, 0, 15),
        ("NET", "PA1", 2, 2, 0, 14),
        ("NET", "PA2", 2, 2, 0, 16),
        ("NET", "PB3", 2, 2, 0, 16),
    ],
)
def test_resolved_baseline_offsets(api, layer, word, h, v, angle, units):
    item = text(layer, word, h, v, angle, units)
    assert api._aligned(item) == (layer, h, v, angle)
    item.dxf.insert = item.dxf.align_point
    with pytest.raises(ValueError, match="origin"):
        api._aligned(item)


@pytest.mark.parametrize(
    ("attribute", "value"),
    [
        ("layer", "REF"),
        ("text", "PA9"),
        ("text", "PB1"),
        ("text", "pa2"),
        ("valign", 0),
        ("halign", 3),
        ("rotation", 180),
        ("height", 1.04),
        ("width", 0.8),
        ("align_point", Point(2, 9, 0.00001)),
        ("align_point", Point(2.00001, 9, 0)),
        ("insert", Point(2, 9, 0.00001)),
        ("insert", Point(float("nan"), 9, 0)),
    ],
)
def test_different_native_mode_or_dimensions(api, attribute, value):
    item = text("NET", "PA2", 2, 2, 0, 16)
    setattr(item.dxf, attribute, value)
    with pytest.raises(ValueError):
        api._aligned(item)


def native_document():
    entries = []
    for count, row in [
        (10, ("REF", "100", 1, 0, 0, 6)),
        (14, ("REF", "1k5", 1, 0, 90, 7)),
        (9, ("NOTES", "D0", 2, 0, 0, 9)),
        (8, ("NET", "PA0", 0, 2, 0, 0)),
        (14, ("NET", "PA1", 2, 2, 0, 14)),
        (4, ("NET", "PB2", 0, 0, 0, 0)),
        (25, ("NOTES", "note", 0, 0, 0, 0)),
    ]:
        for _ in range(count):
            entries.append(text(*row, ordinal=len(entries) + 1))
    return Document(entries)


@pytest.mark.parametrize("defect", ["lost", "extra", "same_handle", "absent", "inline", "note"])
def test_aligned_inventory_and_unused_points(api, defect):
    doc = native_document()
    assert len(api._positions(doc)) == 55
    if defect == "lost":
        doc.texts.pop(0)
    elif defect == "extra":
        doc.texts.append(text("NET", "PA0", 2, 2, 0, 15, ordinal=150))
    elif defect == "same_handle":
        doc.texts[1].dxf.handle = doc.texts[0].dxf.handle
    elif defect == "absent":
        del doc.texts[0].dxf.align_point
    else:
        doc.texts[55 if defect == "inline" else -1].dxf.align_point = Point(999, 999, 0)
    with pytest.raises(ValueError):
        api._positions(doc)


def test_old_or_unregistered_state_fails_before_inspection(api):
    with pytest.raises(ValueError, match="DC state"):
        api.check_copy(None, b"an unrelated diagram", None, None, None)


@pytest.mark.parametrize("defect", ["none", "both_moved", "oblique", "extrusion", "hide", "style"])
def test_only_derived_offsets_are_normalized_and_input_remains_unchanged(api, monkeypatch, defect):
    raw = b"synthetic"
    doc = native_document()
    monkeypatch.setattr(api.labels, "DC", api.sha(raw))
    d = doc.texts[0].dxf
    if defect == "both_moved":
        d.align_point = Point(d.align_point.x + 1, d.align_point.y, 0)
        d.insert = Point(d.insert.x + 1, d.insert.y, 0)
    elif defect == "oblique":
        d.oblique = 4
    elif defect == "extrusion":
        d.extrusion = (0, 0, -1)
    elif defect == "hide":
        d.invisible = 1
    elif defect == "style":
        d.style = "Other"
    before = [vars(t.dxf).copy() for t in doc.texts]

    def initial_copy(view, data, devices, pads, handles):
        assert data == raw and (devices, pads, handles) == (1, 2, 3)
        assert view is not doc
        for i, t in enumerate(view.texts, 1):
            record = api.labels._read_text(t)
            api.require(record[1] == (2 * i, 9), "source anchor differs")
        return {"matched_pairs": 6}

    monkeypatch.setattr(api.labels, "check_copy", initial_copy)
    if defect == "none":
        assert api.check_copy(doc, raw, 1, 2, 3) == {"matched_pairs": 6}
    else:
        with pytest.raises(ValueError):
            api.check_copy(doc, raw, 1, 2, 3)
    assert [vars(t.dxf) for t in doc.texts] == before
