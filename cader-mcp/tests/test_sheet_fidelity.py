"""Deterministic geometry, joint score and isolated native script contracts."""

import json

import pytest

from cader_mcp.sheet_live import correction_script, entity, verify_entities

np = pytest.importorskip("numpy")
pytest.importorskip("cv2")
ezdxf = pytest.importorskip("ezdxf")
alignment = pytest.importorskip("cader_mcp.sheet_alignment")
decimal = pytest.importorskip("cader_mcp.sheet_decimal")
mod = pytest.importorskip("cader_mcp.sheet_fidelity")


def row(**fields):
    out = dict(type="TEXT", layer="LABELS", value="12.3", height=20, at=[20, -40], factor=1)
    out.update(fields)
    return out


def test_right_is_a_real_text_justification(tmp_path):
    t = row(align="RIGHT", at=[110, -40])
    assert "(72 . 2)(11 " in entity(t) and "(73 . 0)" in entity(t)
    assert alignment.origin(t, 40, 20) == (71, 21)
    obj = ezdxf.new().modelspace().add_text(t["value"])
    obj.set_placement(t["at"], align=ezdxf.enums.TextEntityAlignment.RIGHT)
    assert alignment.placement(obj) == (t["at"], {"align": "RIGHT"})
    with pytest.raises(ValueError):
        entity(dict(t, rotation=90))
    path = tmp_path / "readback.txt"
    data = "TEXT\nLABELS\n20\n12.3\n0\n1\n2\n0\n110\n-40\nEND\n"
    path.write_text(data)
    verify_entities(tmp_path, [t], layout=True)
    path.write_text(data.replace("\n2\n0\n", "\n1\n0\n"))
    with pytest.raises(ValueError):
        verify_entities(tmp_path, [t], layout=True)


def grid(widths=(36, 50, 41, 50), left=False):
    rows, boxes = [], []
    for x in (150, 250):
        for i, w in enumerate(widths):
            y = 50 + i * 40
            start = x if left else x - w
            rows.append(row(at=[start, 1 - y], value="12.3" if w < 45 else "123.4"))
            boxes.append([start, y - 20, start + w, y])
    return rows, boxes


def test_ragged_left_decimal_grid(monkeypatch):
    from cader_mcp import sheet_metrics

    monkeypatch.setattr(sheet_metrics, "bounds", lambda *a: None)
    rows, boxes = grid()
    assert len(decimal.justify(rows, boxes)) == 8
    assert all(
        r["at"] == [b[2], 1 - b[3]] and r["align"] == "RIGHT"
        for r, b in zip(rows, boxes, strict=True)
    )
    assert not decimal.justify(rows, boxes)
    assert not decimal.justify(*grid((40, 40, 40, 40)))
    assert not decimal.justify(*grid(left=True))
    rows, boxes = grid()
    rows[0].update(rotation=90)
    rows[1].update(align="CENTER")
    rows[2].update(value="A.2")
    assert not decimal.justify(rows, boxes)


def cell():
    ref = np.zeros((151, 221), np.uint8)
    ref[10:141, [10, 210]] = 1
    ref[[10, 140], 10:211] = 1
    ref[45:106, 70:151:10] = 1
    ref[45:48, 70:151] = 1
    t = row(align="MIDDLE", at=[110, -75], height=61)
    return ref, t, [70, 45, 151, 106]


def test_closed_single_cell_and_calibration_required(monkeypatch):
    ref, t, box = cell()
    monkeypatch.setattr(mod, "predict", lambda _: None)
    assert not list(mod.windows(ref, [t], [box]))
    monkeypatch.setattr(mod, "predict", lambda _: dict(w=81, h=61, dx=0, dy=0))
    assert list(mod.windows(ref, [t, t], [box, box])) == [(0, [15, 15, 206, 136])]
    assert not list(mod.windows(ref, [dict(t, align="CENTER")], [box]))
    assert not list(mod.windows(ref, [dict(t, rotation=270)], [box]))
    ref[34, 32] = 1
    assert not list(mod.windows(ref, [t], [box]))


def test_proposal_can_only_resize(monkeypatch):
    ref, t, _ = cell()
    ref = ref[15:136, 15:206]
    raw = mod.cv2.warpAffine(ref, np.array([[0.9, 0, 9.5], [0, 1.0, 0]]), ref.shape[::-1], flags=0)
    region = [15, 15, 206, 136]
    monkeypatch.setattr(mod, "predict", lambda _: dict(w=73, h=61, dx=0, dy=0))
    result = mod.propose(ref, raw, t, region)
    assert result["at"] == t["at"] and result["factor"] > 1
    assert {"value", "style", "rotation", "align"}.isdisjoint(result)
    assert not mod.propose(ref, ref, t, region)
    assert not mod.observed(t, np.roll(raw, 10, 0), region)
    raw[1, 1] = 1
    assert not mod.observed(t, raw, region)


def test_heavy_substitution_loses_whole_page_precision():
    a = np.zeros((40, 40), np.uint8)
    a[10:20, 10:20] = 1
    old = np.roll(a, 14, 0)
    heavy = old.copy()
    heavy[5:21, 5:21] = 1
    totals = mod.page_counts(a, old) + 10000
    assert mod.similarity(a, heavy)[0] > mod.similarity(a, old)[0]
    assert mod.page_gain(totals, a, old, heavy) < 0
    assert mod.page_gain(totals, a, old, a) > 0


def test_real_print_veto_and_rollback(tmp_path, monkeypatch):
    ref, t, _ = cell()
    old = ref.copy()
    old[15:136, 15:206] = np.roll(old[15:136, 15:206], 4, axis=0)
    candidate = dict(
        index=0,
        box=[15, 15, 206, 136],
        height=62,
        factor=1,
        at=t["at"],
        previous=dict(height=61, factor=1),
    )
    assert not mod.confirm(ref, old, ref, old, [candidate])
    assert len(mod.confirm(ref, old, old, ref, [candidate])) == 1
    (tmp_path / "changes.json").write_text(json.dumps(dict(accepted=[], proposed=[])))
    (tmp_path / "calibration.json").write_text('{"accepted":false}')
    monkeypatch.setattr(mod, "raster", lambda *_: old)
    monkeypatch.setattr(
        mod, "propose", lambda *_: {k: v for k, v in candidate.items() if k != "index"}
    )
    steps = []
    mod.refine(tmp_path, ref, [t], [(0, candidate["box"])], steps.append)
    assert steps == ["prior", "tuned"]
    assert (
        t["height"] == 61 and (tmp_path / "reject.dat").read_text().splitlines()[3] == "61.0000000"
    )
    assert not json.loads((tmp_path / "changes.json").read_bytes())["accepted"]


def test_no_accumulated_displacement_on_right_aligned_numbers():
    from cader_mcp.sheet_competition import plans

    ref = np.zeros((70, 98), np.uint8)
    ref[20:42, 20:52:5] = 1
    box = [20, 20, 52, 42]
    shifted = np.roll(ref, 2, axis=1)
    assert plans(ref, shifted, [row()], [box])[0]
    assert plans(ref, shifted, [row(align="RIGHT")], [box]) == ([], [])


def test_native_size_gate():
    lines = correction_script((96, 64), compete=True, fidelity=True)
    guard = next(line for line in lines if line.startswith("(defun locked"))
    assert "created.ids" in guard and "(equal (cdr p)" in guard and "(assoc 72 d)) 4" in guard
    assert all(line.count("(") == line.count(")") for line in lines)
    code = "\n".join(lines)
    assert (
        code.index("winners.dat")
        < code.index("prior.pdf")
        < code.index("refit.dat")
        < code.index("tuned.pdf")
        < code.index("reject.dat")
    )
    assert "refit.dat" not in "\n".join(correction_script((96, 64), compete=True))
