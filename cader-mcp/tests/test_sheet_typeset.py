"""Native MTEXT layout and verification fixture contracts. No CAD or network."""

import hashlib
import json

import pytest

from cader_mcp.sheet_live import correction_script, entity, verify_entities
from cader_mcp.sheet_paragraph import content
from cader_mcp.sheet_paragraph_live import send

np = pytest.importorskip("numpy")
pytest.importorskip("cv2")
pytest.importorskip("ezdxf")
code = pytest.importorskip("cader_mcp.sheet_typeset")
audit = pytest.importorskip("cader_mcp.sheet_layout_audit")


def example(value="QF8"):
    return dict(
        type="MTEXT",
        layer="LABELS",
        value=value,
        style="CADER",
        at=[50, -45],
        height=60,
        paragraph=dict(head=1.2, vertical=2, track=1),
        factor=0.8,
    )


def old(value="QF8"):
    return dict(
        type="TEXT",
        layer="LABELS",
        value=value,
        at=[50, -45],
        align="MIDDLE",
        height=60,
        factor=0.8,
    )


@pytest.mark.parametrize("value", ["35", "A", "开关", "32#母线", "3-6"])
def test_no_space_or_spelling_change(value):
    row = example(value)
    assert content(row) == r"{\H1.2x;}\A2;{\W0.8;\T1;" + value + "}"
    assert code.valid(old(value), row)
    assert "(71 . 5)" in entity(row)
    assert not code.valid(old(value), dict(row, at=[50, -44]))
    if value.isascii():
        row["paragraph"]["tail"] = 1.15
        assert code.valid(old(value), row)
        assert r"\T1.15;" in content(row)


@pytest.mark.parametrize(
    "key,bad",
    [
        ("head", float("nan")),
        ("head", 0),
        ("head", 2),
        ("vertical", True),
        ("vertical", "2"),
        ("track", 1.8),
        ("tail", "1\\Pabc"),
        ("tail", float("inf")),
    ],
)
def test_numeric_only(key, bad):
    row = example()
    row["paragraph"][key] = bad
    with pytest.raises(ValueError):
        entity(row)


@pytest.mark.parametrize("s", ["A\\P", "%%U", "{x}", 'A"', "\n", "B" * 25])
def test_reject_control_content(s):
    with pytest.raises(ValueError):
        entity(example(s))


def test_native_reopen_format_and_attachment(tmp_path):
    r = example()
    expected = "MTEXT\nLABELS\n60\n" + content(r) + "\nCADER\n5\n0\n50\n-45\nEND\n"
    path = tmp_path / "readback.txt"
    path.write_text(expected)
    verify_entities(tmp_path, [r], True)
    for v in [
        expected.replace("\n5\n", "\n1\n"),
        expected.replace("1.2x", "1x"),
        expected.replace("QF8", "QF0"),
    ]:
        path.write_text(v)
        with pytest.raises(ValueError):
            verify_entities(tmp_path, [r], True)


def test_temporary_native_swaps_and_numeric_file(tmp_path):
    script = correction_script((600, 400), compete=True, fidelity=True, typeset=True)
    assert all(line.count("(") == line.count(")") for line in script)
    body = "\n".join(script)
    assert "created.ids" in body and "layout.ids" in body and "(cons 10 (cdr (assoc 11 d)))" in body
    assert body.index("reject.dat") < body.index("body.pdf") < body.index("weight.pdf")
    assert body.rindex("(unswap)") < body.index('(swaplabels "choose.dat" T)')
    assert "swaplabels" not in "\n".join(correction_script((600, 400)))
    candidate = dict(index=4, row=example("K35"))
    send(tmp_path, "choose", [candidate])
    values = (tmp_path / "choose.dat").read_text().splitlines()
    assert len(values) == 8 and list(map(float, values)) == [4, 60, 0, 1.2, 2, 0.8, 1, 0]
    with pytest.raises(ValueError):
        send(tmp_path, "bad", [candidate, candidate])
    assert not (tmp_path / "bad.dat").exists()


def test_position_is_a_separate_gate():
    src = np.zeros((88, 98), np.uint8)
    src[23:55, 20:55:7] = 1
    src[30:36, 20:55] = 1
    bad = np.roll(src, 6, axis=0)
    totals = code.page_counts(src, bad)
    assert code.local(src, bad, src, totals)["distance"] == 0
    assert not code.local(src, src, bad, totals)
    assert not code.local(src, src, src, totals)
    assert not code.local(src, bad, np.zeros_like(src), totals)
    trial = code.sidebearing(dict(row=example()), src, np.roll(src, 2, axis=1), old(), False)
    assert trial["row"]["paragraph"]["tail"] > 1
    assert trial["row"]["at"] == old()["at"]


def test_reopen_proof_detects_unrelated_ink(tmp_path, monkeypatch):
    target = np.zeros((60, 60), np.uint8)
    target[20:40, 25:35] = 1
    monkeypatch.setattr(code, "raster", lambda *_: target)
    layout = dict(
        accepted=[dict(mode="fitted", box=[10, 10, 50, 50])],
        before=dict(f1=0.6),
        windows=1,
        trials=[],
    )
    (tmp_path / "typeset.json").write_text(json.dumps(layout))
    (tmp_path / "changes.json").write_text("{}")
    result = code.verify(tmp_path, target, target, dict(f1=0.8))
    assert result["verified"] and result["outside_pixels"] == 0
    final = target.copy()
    final[5, 5] = 1
    assert not code.verify(tmp_path, target, final, dict(f1=0.8))["verified"]
    final[5, 5] = 0
    final[24, 25] = 0
    assert not code.verify(tmp_path, target, final, dict(f1=0.8))["verified"]


def test_bind_both_receipts(tmp_path):
    def bind(file, obj):
        raw = json.dumps(obj).encode()
        (tmp_path / file).write_bytes(raw)
        return hashlib.sha256(raw).hexdigest()

    c = bind("changes.json", {})
    t = bind("typeset.json", dict(accepted=[dict(index=0, row=example())]))
    meta = dict(
        verified=True, retained=1, accepted=1, outside_pixels=0, typeset_sha256=t, changes_sha256=c
    )
    data = dict(entities=[old()], text_trials=1, label_targets=[[1, 2, 100, 60]])
    audit.apply_layout(tmp_path, data, dict(typeset=meta))
    assert data["entities"][0] == example()
    for k, v in [
        ("changes_sha256", "bad"),
        ("typeset_sha256", "bad"),
        ("retained", 2),
        ("outside_pixels", 1),
    ]:
        with pytest.raises(ValueError):
            audit.apply_layout(tmp_path, dict(data, entities=[old()]), dict(typeset={**meta, k: v}))
