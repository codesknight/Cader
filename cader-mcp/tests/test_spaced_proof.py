"""Local layout specimens and non-promotable splices, with no CAD or OCR backend."""

import importlib
import json
from copy import deepcopy

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("cv2")
sp = importlib.import_module("cader_mcp.spaced_proof")
paragraph = importlib.import_module("cader_mcp.sheet_paragraph")
freeze = importlib.import_module("cader_mcp.frozen_render")
guard = importlib.import_module("cader_mcp.small_guard")
local = importlib.import_module("cader_mcp.local_patch")
live = importlib.import_module("cader_mcp.sheet_live")


def label():
    return dict(
        type="MTEXT",
        layer="LABELS",
        value="电   流   表",
        height=12.5,
        factor=1,
        at=[10, -25],
        paragraph=dict(spaced=2, head=1, vertical=2, track=1.05, width=1.03),
    )


def sample():
    gray = np.full((50, 120), 255, np.uint8)
    for start in [10, 45, 80]:
        gray[10:26, start : start + 14 : 2] = 0
        gray[17:19, start : start + 14] = 0
    row = dict(
        proposal=label()["value"],
        kind="spaced_han",
        review_only=True,
        box=[10, 10, 94, 26],
        rotation=0,
        fragments=[0, 1, 2],
        grayscale=["电流表", 0.995],
        binary=["电表", 0.63],
        pitch=14.0,
        witnesses=4,
    )
    return gray, row


@pytest.mark.parametrize("family", [1, 2, 3])
def test_caption_is_one_bounded_literal_run(family):
    value = label()
    value["paragraph"]["spaced"] = family
    sp.validate_label(value, [10, 10, 94, 26])
    raw = paragraph.content(value)
    assert paragraph.attachment(value) == 7
    assert raw.endswith(value["value"] + "}") and raw.count("\\W") == 1
    assert raw.count("\\T") == 1 and paragraph.BOLD_FACES[family] in raw
    assert paragraph.content(value, encoded=True) == paragraph.literal_runs(raw)
    assert "(71 . 7)" in live.entity(value)


@pytest.mark.parametrize(
    "patch",
    [
        {"spaced": 0},
        {"spaced": True},
        {"spaced": 4},
        {"track": 0.60},
        {"track": 1.5},
        {"head": 1.2},
        {"vertical": 1},
        {"bottom": True},
        {"runs": []},
        {"tail": 1},
        {"width": float("nan")},
        {"width": 2.1},
        {"width": True},
        {"spaced": 1.0},
    ],
)
def test_invalid_face_spacing_and_nested_formatting_rejected(patch):
    value = label()
    value["paragraph"].update(patch)
    with pytest.raises(ValueError):
        paragraph.content(value)


@pytest.mark.parametrize(
    "patch",
    [
        {"value": "电   流A"},
        {"value": "电1流"},
        {"value": "电流"},
        {"value": "电     流"},
        {"value": "电    "},
        {"value": r"电   \P流"},
        {"value": "电   %<流>"},
        {"value": "电\n流"},
        {"value": "电  流 表"},
        {"value": "电   流   表   电   表   电   流   电"},
        {"at": [10, -29]},
        {"height": float("inf")},
        {"at": [10, float("nan")]},
        {"layer": "LINES"},
        {"factor": 1.1},
        {"type": "TEXT"},
        {"rotation": 90},
        {"align": "MIDDLE"},
    ],
)
def test_unbounded_or_nonliteral_layout_not_allowed(patch):
    with pytest.raises(ValueError):
        sp.validate_label(dict(label(), **patch), [10, 10, 94, 26])


def test_local_refinement_has_a_bound_and_preserves_content():
    row = label()
    old = deepcopy(row)
    box = [10, 10, 94, 26]
    variants = list(sp.refine(row, box))
    assert row == old and row not in variants
    assert 1000 < len(variants) <= 1323
    assert len({json.dumps(v, sort_keys=True) for v in variants}) == len(variants)
    for trial in variants:
        sp.validate_label(trial, box)
        assert trial["value"] == old["value"]
        assert trial["paragraph"]["spaced"] == 2
        assert all(abs(x - y) <= 1 for x, y in zip(row["at"], trial["at"], strict=True))


def test_original_grayscale_required(monkeypatch):
    gray, row = sample()

    def votes(page, boxes):
        assert page is gray and boxes == [(row["box"], 0)]
        return [[["电流表", 0.993], ["电流表", 0.98]]]

    monkeypatch.setattr(sp, "_gray_votes", votes)
    edits = sp._choices(gray, [row], {0: label()})
    assert edits == [dict(label=label(), window=0, box=row["box"], contact=False, witness="spaced")]
    monkeypatch.setattr(sp, "_gray_votes", lambda *a: [[["电流计", 0.999], ["电流表", 0.99]]])
    with pytest.raises(ValueError, match="disagreement"):
        sp._choices(gray, [row], {0: label()})


@pytest.mark.parametrize(
    "patch",
    [
        {"review_only": False},
        {"witnesses": 2},
        {"proposal": "电 流 表"},
        {"rotation": 90},
        {"box": [0, 0, 11, 21]},
        {"pitch": 9},
        {"fragments": []},
        {"grayscale": ["电压表", 1]},
        {"grayscale": ["电流表", 0.93]},
        {"binary": ["电压表", 0.98]},
        {"kind": "tall_ink"},
    ],
)
def test_spaced_rejects_bad_inputs_before_ocr(patch):
    gray, row = sample()
    with pytest.raises(ValueError):
        sp._choices(gray, [dict(row, **patch)], {0: label()})


@pytest.mark.parametrize("indices", [[True], [-1], [1], [], [0, 1]])
def test_windows_must_be_disjoint_and_bound(indices):
    gray, row = sample()
    with pytest.raises(ValueError):
        sp._choices(gray, [row, row] if len(indices) == 2 else [row], {i: label() for i in indices})


def test_content_guard_does_not_accept_isolated_proofs(tmp_path, monkeypatch):
    monkeypatch.setattr(guard, "load_sheet", lambda *a: None)
    (tmp_path / "x.receipt.json").write_text(json.dumps(dict(engine=sp.ENGINE)))
    (tmp_path / "x.json").write_text("{}")
    with pytest.raises(ValueError, match="unverified reconstruction"):
        guard.verify(tmp_path, tmp_path, tmp_path, tmp_path, dict(id="x"))


def test_one_mtext_keeps_raw_spaces_during_dxf_round_trip(tmp_path):
    ezdxf = pytest.importorskip("ezdxf")
    doc = ezdxf.new("R2010")
    doc.layers.add("LABELS")
    doc.styles.add("CADER", font="simhei.ttf")
    model = doc.modelspace()
    model.add_lwpolyline([(10, -10), (17, -10)], dxfattribs=dict(layer="OUTLINES", const_width=1))
    model.add_lwpolyline([(7, 0), (7, -28)], dxfattribs=dict(layer="LINES", const_width=1))
    old = tmp_path / "old.dxf"
    doc.saveas(old)
    sheet = importlib.import_module("cader_mcp.sheet_dxf")
    before = sheet.typed_export(doc, dict(id="x"))
    before["label_targets"] = []
    original = old.read_bytes()
    edits = [dict(window=0, label=label())]
    dest = tmp_path / "new.dxf"
    with old.open("rb") as inp, dest.open("xb") as out:
        journal = local.splice(inp, out, before, edits, {0: 0})
    local.check(old, sp.digest(dest), before, edits, {0: 0}, journal)
    assert old.read_bytes() == original
    after = dict(before, entities=[dict(label(), rotation=0), before["entities"][1]])
    assert guard.vectors(dest, after, (60, 120)).any()
    text, wire = ezdxf.readfile(dest).modelspace()
    assert text.plain_text() == label()["value"] and wire.dxf.layer == "LINES"


def test_frozen_reprint_requires_a_separate_proof_witness():
    gray, row = sample()
    ink = (gray < 224).astype(np.uint8)
    plan = dict(entities=[], label_targets=[])
    before = (ink, None, plan, {})
    edit = dict(label=label(), box=row["box"], index=0, witness="spaced", contact=False)
    with pytest.raises(ValueError, match="unmarked"):
        freeze.pin(plan, before, plan, [edit])
    with pytest.raises(ValueError, match="invalid spacing witness"):
        freeze.pin(plan, before, plan, [dict(edit, arbitration={})], spaced_proof=True)
    with pytest.raises(ValueError, match="unowned"):
        freeze.pin(plan, before, plan, [edit], spaced_proof=True)
