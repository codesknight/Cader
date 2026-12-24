"""Component fixtures only. Full AutoCAD plots require live-smoke."""

import json

import pytest

from cader_mcp.sheet_live import correction_script, entity, verify_entities

np = pytest.importorskip("numpy")
pytest.importorskip("cv2")
mod = pytest.importorskip("cader_mcp.sheet_competition")
feedback = pytest.importorskip("cader_mcp.sheet_feedback")


def row(value="QF8"):
    return dict(type="TEXT", layer="TEXT", height=17, at=[30, -26], factor=1, value=value)


def samples():
    image = np.zeros((64, 96), dtype=np.uint8)
    image[16:33, 20:51:6] = 1
    image[18, 20:51] = 1
    return image, np.roll(image, 2, axis=1)


def test_middle_native_anchor(tmp_path):
    r = dict(row(), align="MIDDLE", rotation=90)
    assert "(72 . 4)(11 " in entity(r) and "(73 . 0)" in entity(r)
    data = "TEXT\nTEXT\n17\nQF8\n1.57079633\n1\n4\n0\n30\n-26\nEND\n"
    f = tmp_path / "readback.txt"
    f.write_text(data)
    verify_entities(tmp_path, [r], layout=True)
    f.write_text(data.replace("4\n0\n", "1\n2\n"))
    with pytest.raises(ValueError):
        verify_entities(tmp_path, [r], layout=True)


def test_trials_bound_to_created_ids_and_restored():
    baseline = "\n".join(correction_script((96, 64)))
    assert "offsets.dat" not in baseline and "rollback.dat" in baseline
    text = "\n".join(correction_script((96, 64), compete=True))
    assert "created.ids" in text and "review (setq d (alternate" in text
    assert '(rival "faces.dat" T)' in text and '(rival "winners.dat" nil)' in text
    assert text.index("trial.pdf") < text.index("offsets.pdf") < text.index("faces.pdf")
    assert text.rindex("(restoretrial)") < text.index("adopt.dat") < text.rindex("winners.dat")
    for line in text.splitlines():
        assert line.count("(") == line.count(")")


def test_blank_gutter_and_no_multiple_substitutions():
    a, d = samples()
    plan = mod.plans(a, d, [row(), row("QFB")], [[20, 16, 51, 33], [0, 1, 9, 11]])
    assert plan[0][0]["at"] == [28, -26] and plan[1][0]["substitution"] == (3, 66)
    assert mod.spelling("QF8", mod.readings([row("QFB"), row("QF3")])) is None
    a[:, 34] = 1
    assert mod.plans(a, d, [row()], [[20, 16, 51, 33]]) == ([], [])


def test_no_replacement_by_spelling_even_on_perfect_trial():
    a, d = samples()
    off, sp = mod.plans(a, d, [row(), row("QFB")], [[20, 16, 51, 33], [0, 1, 9, 11]])
    winners, records = mod.select(a, d, d, [], [(d, off), (a, sp)])
    assert not winners and records[-1]["needs_review"]
    assert records[-1]["observed"]["exact"] == 1
    assert records[-1]["meets_ink_test"]


def test_winner_isolated_and_preserves_anchor_type(tmp_path, monkeypatch):
    a, d = samples()
    rows = [dict(row(), align="MIDDLE"), dict(row("K2"), style="CADER_SONG")]
    names = []
    monkeypatch.setattr(feedback, "raster", lambda *args: d)
    monkeypatch.setattr(mod, "raster", lambda _, name, size: a if name == "faces" else d)
    feedback.feedback(
        tmp_path, a, rows, [[20, 16, 51, 33], [0, 1, 9, 11]], names.append, compete=True
    )
    assert names == ["draft", "trial", "offsets", "faces"]
    assert rows[0] == dict(row(), align="MIDDLE", at=[28, -26], style="CADER_SONG")
    assert (tmp_path / "winners.dat").read_text().splitlines() == [
        "0",
        "28.0000000",
        "-26.0000000",
        "2",
        "0",
        "0",
    ]
    assert len(json.loads((tmp_path / "changes.json").read_text())["accepted"]) == 1
    assert json.loads((tmp_path / "competition.json").read_text())["extra_prints"] == 2


def test_prefer_scale_on_tie_and_reject_clipping():
    a, d = samples()
    off, _ = mod.plans(a, d, [row()], [[20, 16, 51, 33]])
    c = dict(off[0])
    del c["variant"]
    assert mod.select(a, d, a, [c], [(a, off)])[0] == [c]
    a2 = a.copy()
    a2[10, 24] = 1
    assert not mod.select(a, d, d, [], [(a2, off)])[0]
    assert mod.select(a, d, d, [], [(a, off)])[0][0]["variant"] == "offset"


def test_no_extra_plots_without_suitable_regions(tmp_path, monkeypatch):
    a, _ = samples()
    monkeypatch.setattr(mod, "raster", pytest.fail)
    names = []
    assert mod.compete(tmp_path, a, a, a, [row()], [[20, 16, 51, 33]], [], [], names.append) == (
        [],
        [],
    )
    assert names == ["offsets", "faces"]
    assert (tmp_path / "winners.dat").read_bytes() == b""


def test_middle_expands_only_inside_verified_cells():
    a = np.zeros((121, 201), dtype=np.uint8)
    a[10:111, [15, 185]] = 1
    a[[10, 110], 15:186] = 1
    a[34:75, 66:129:8] = 1
    a[37:42, 66:123] = 1
    d = a.copy()
    d[20:100, 30:170] = np.roll(a[20:100, 30:170], (9, -2), axis=(0, 1))
    item = dict(row(), align="MIDDLE", at=[100, -60])
    box = [66, 34, 123, 75]
    assert mod.isolated(a, d, box) is None
    off, faces = mod.plans(a, d, [item], [box])
    assert not faces and len(off) == 1
    assert off[0]["box"] == [20, 15, 181, 106] and off[0]["at"] == [100, -58]
    assert mod.plans(a, d, [dict(item, align="MIDDLE_CENTER")], [box]) == ([], [])
    a[42, 155] = 1
    assert not mod.middle_cell(a, d, box)
    a[42, 155] = 0
    a[10] = 0
    assert not mod.middle_cell(a, d, box)


@pytest.mark.parametrize(
    "name,kwargs",
    [
        ("winners", dict(substitution=(1, 65))),
        ("faces", dict(substitution=(1, 37))),
        ("faces", dict(style="CADER_HZ")),
        ("faces", dict(index=1.0)),
        ("faces", dict(at=[0, float("nan")])),
    ],
)
def test_numeric_slot_limits(name, kwargs, tmp_path):
    with pytest.raises(ValueError):
        mod.send(tmp_path, name, [{**row(), "index": 1, **kwargs}])
    assert not (tmp_path / (name + ".dat")).exists()
