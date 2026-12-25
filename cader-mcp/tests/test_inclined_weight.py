"""Offline fixtures for oblique MTEXT serialization, readback, and device calibration."""

import importlib
import math
from copy import deepcopy

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("cv2")
wt = importlib.import_module("cader_mcp.inclined_weight")
ip = importlib.import_module("cader_mcp.inclined_proof")
plain = importlib.import_module("cader_mcp.inclined_plate")
live = importlib.import_module("cader_mcp.sheet_live")
para = importlib.import_module("cader_mcp.sheet_paragraph")
guard = importlib.import_module("cader_mcp.small_guard")
patch = importlib.import_module("cader_mcp.local_patch")
audit = importlib.import_module("cader_mcp.corpus_audit")

SIZE = (5940, 4200)
OPTIONS = dict(window=[0, 0, 0], points=(1191, 842), dpi=600)


def example(angle=358.75):
    p = dict(
        inclined=True,
        bottom=True,
        bold=2,
        vertical=2,
        family=1,
        head=1,
        track=1,
        runs=[[0.75, 1] for _ in range(3)],
    )
    label = dict(
        type="MTEXT",
        layer="LABELS",
        value="电压：",
        at=[2943, -2106],
        rotation=angle,
        factor=1,
        height=12.6,
        paragraph=p,
    )
    return dict(
        window=3,
        box=[2940, 2088, 2972, 2106],
        deskew=(360 - angle if angle > 180 else -angle),
        corroborated_by=3,
        witness="inclined",
        contact=False,
        label=label,
    )


@pytest.mark.parametrize("angle", [0.66, 1.25, 2.2, 356, 358.875])
def test_bottom_attachment_is_verified_on_both_components(tmp_path, angle):
    edit = example(angle)
    ip.validate_edit(edit)
    row = edit["label"]
    dx = math.cos(math.radians(angle))
    dy = math.sin(math.radians(angle))
    spec = live.entity(row)
    assert "(71 . 7)" in spec and f"(11 {dx:.7f} {dy:.7f} 0.0)" in spec
    assert para.BOLD_FACES[2] in para.content(row)
    for x, y, ok in ((dx, dy, True), (dx, -dy, False), (0, dy, False)):
        stream = [
            "MTEXT",
            "LABELS",
            str(row["height"]),
            para.content(row),
            "7",
            "0",
            str(x),
            str(y),
            "0",
            str(row["at"][0]),
            str(row["at"][1]),
            "END",
        ]
        (tmp_path / "readback.txt").write_text("\n".join(stream) + "\n", encoding="utf-8")
        if ok:
            live.verify_entities(tmp_path, [row], layout=True)
        else:
            with pytest.raises(ValueError, match="changed native geometry"):
                live.verify_entities(tmp_path, [row], layout=True)


@pytest.mark.parametrize(
    "values",
    [
        {"inclined": 1},
        {"inclined": False},
        {"head": 1.2},
        {"family": 0},
        {"bold": 4},
        {"bold": True},
        {"runs": [[1, 1]]},
        {"runs": [[1.0, 0.74]] * 3},
        {"vertical": 0},
        {"bottom": False},
        {"left": 4},
        {"unknown": 0},
        {"track": 1.01},
    ],
)
def test_only_marked_and_constrained_bottom_runs(values):
    edit = example()
    edit["label"]["paragraph"].update(values)
    with pytest.raises(ValueError):
        ip.validate_edit(edit)
    with pytest.raises(ValueError):
        live.entity(edit["label"])


@pytest.mark.parametrize(
    "values",
    [
        {"value": "电压A"},
        {"value": "电\\P压"},
        {"value": "电%<压>"},
        {"value": "电：压"},
        {"rotation": 0},
        {"rotation": 270},
        {"rotation": 4.1},
        {"rotation": 359.5},
        {"rotation": True},
        {"rotation": float("nan")},
        {"style": "CADER"},
        {"factor": 0.8},
        {"align": "RIGHT"},
        {"layer": "LINES"},
    ],
)
def test_no_inline_content_or_other_paragraph_types(values):
    edit = example()
    edit["label"].update(values)
    with pytest.raises(ValueError):
        ip.validate_edit(edit)
    with pytest.raises(ValueError):
        live.entity(edit["label"])


def test_tilt_requires_marker_and_its_own_width_grid():
    edit = example()
    with pytest.raises(ValueError, match="requires TEXT"):
        plain.specimens(edit, SIZE, **OPTIONS)
    edit["label"]["paragraph"].pop("inclined")
    with pytest.raises(ValueError, match="unmarked"):
        ip.validate_edit(edit)
    with pytest.raises(ValueError):
        live.entity(edit["label"])


def test_native_mtext_splice_preserves_raw_unicode_and_rotation(tmp_path):
    ezdxf = pytest.importorskip("ezdxf")
    case = example()
    row = case["label"]
    row["at"] = [21, -31]
    doc = ezdxf.new("R2010")
    doc.layers.add("LABELS")
    doc.styles.add("CADER", font="simhei.ttf")
    model = doc.modelspace()
    attr = dict(layer="OUTLINES", const_width=1)
    model.add_lwpolyline([(20, -21), (27, -21)], dxfattribs=attr)
    model.add_lwpolyline([(71, -5), (71, -50)], dxfattribs=dict(layer="LINES", const_width=1))
    old, new = tmp_path / "old.dxf", tmp_path / "new.dxf"
    doc.saveas(old)
    saved = old.read_bytes()
    before = guard.typed_export(doc, dict(id="x"))
    before["label_targets"] = []
    edits = [case]
    with old.open("rb") as source, new.open("xb") as out:
        journal = patch.splice(source, out, before, edits, {0: 3})
    patch.check(old, audit.digest(new), before, edits, {0: 3}, journal)
    after = dict(before, entities=[row, before["entities"][1]])
    assert old.read_bytes() == saved
    assert guard.vectors(new, after, (60, 120)).any()
    label, wire = ezdxf.readfile(new).modelspace()
    assert label.plain_text() == row["value"] and wire.dxf.layer == "LINES"
    assert label.get_rotation() == row["rotation"] and label.dxf.attachment_point == 7
    row["rotation"] = 358
    with pytest.raises(ValueError, match="changed editable"):
        guard.vectors(new, after, (60, 120))


@pytest.mark.parametrize("local,n", [(False, 1820), (True, 668)])
def test_fixed_specimen_count_and_preservation_of_seed(local, n):
    edit = example()
    source = deepcopy(edit)
    rows = wt.specimens(edit, SIZE, local=local, **OPTIONS)
    assert edit == source and len(rows) == n and rows[0] == source["label"]
    assert len({tuple(q["at"]) for q in rows}) == n
    for row in rows:
        assert row["value"] == source["label"]["value"] and row["rotation"] == 358.75
        if local:
            x, y = row["at"]
            assert abs(x - 2943) < 0.18 * SIZE[0] + 1 and abs(y + 2106) < 0.45 * SIZE[1] + 1
    rows[0]["paragraph"]["runs"][0][0] = 0
    assert source == edit


@pytest.mark.parametrize("change", [{"window": [0, 0, 0.002]}, {"dpi": 300}, {"local": 1}])
def test_unsupported_grids(change):
    with pytest.raises(ValueError):
        wt.specimens(example(), SIZE, **{**OPTIONS, **change})


def test_nonuniform_seed_is_not_a_control():
    edit = example()
    edit["label"]["paragraph"]["runs"][0][0] = 0.8
    with pytest.raises(ValueError, match="nonuniform"):
        wt.specimens(edit, SIZE, **OPTIONS)


def test_page_gain_uses_unchanged_neighboring_ink_and_rejects_unsteady_controls(monkeypatch):
    edit = dict(example(), box=[10, 10, 42, 28])
    parent = edit["label"]
    result = dict(parent, height=12.8)
    ink = np.zeros((182, 220), np.uint8)
    ink[12:26:2, 12:40:2] = 1
    target = ink.copy()
    ink[30:32, 12:42] = 1
    before = ink.copy()
    before[16:21, 12:40] = 0
    board = np.zeros_like(before)
    cells = []
    for j in range(13):
        control = j < 12
        label = parent if control else result
        x = 10 + j % 4 * 50
        y = 10 + j // 4 * 40
        sample = dict(label, at=[x, -y])
        cells.append(wt._Sample(label, sample, (x, y), control))
        board[y : y + 18, x : x + 32] = target[10:28, 10:42]
    monkeypatch.setattr(wt, "_layout", lambda *args: cells)
    base = (ink, before, {}, dict(batch="frozen"))
    rows = [c.sample for c in cells]
    report = wt.predict(base, edit, rows, board, **OPTIONS)
    metrics = wt._score(wt._counts(ink, before))
    assert report["controls"] == 12 and report["eligible"] == 1
    assert report["proposal"]["gain"] == pytest.approx([1 - m for m in metrics])
    assert report["proposal"]["label"] == result
    assert not report["delivery"] and report["reprint_required"]
    with pytest.raises(ValueError, match="unverified"):
        wt.predict(base, edit, rows[::-1], board, **OPTIONS)
    board[10:28, 60:77] = 0
    with pytest.raises(ValueError, match="controls"):
        wt.predict(base, edit, rows, board, **OPTIONS)
