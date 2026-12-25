"""Synthetic glyph masks and real-plot receipt contracts. No external services."""

import pytest

from cader_mcp.sheet_live import entity, verify_entities
from cader_mcp.sheet_paragraph import content
from cader_mcp.sheet_paragraph_live import send

np = pytest.importorskip("numpy")
pytest.importorskip("cv2")
pytest.importorskip("ezdxf")

fit = pytest.importorskip("cader_mcp.sheet_glyph_fit")
small = pytest.importorskip("cader_mcp.sheet_small_print")
typeset = pytest.importorskip("cader_mcp.sheet_typeset")
joint = pytest.importorskip("cader_mcp.sheet_joint")
audit = pytest.importorskip("cader_mcp.sheet_layout_audit")


def base(value="Q5"):
    return dict(type="TEXT", value=value, at=[20, -31], layer="LABELS", height=20, factor=1)


def formatted(value="Q5", family=1):
    return dict(
        base(value),
        type="MTEXT",
        paragraph=dict(
            head=1, vertical=2, track=1, runs=[[0.8, 1], [0.9, 0.98]], family=family, bottom=True
        ),
    )


@pytest.mark.parametrize("value,family", [("母线", 1), ("78", 0), ("QF", 3)])
def test_inline_runs_preserve_insert_and_spelling(tmp_path, value, family):
    row = formatted(value, family)
    raw = content(row)
    assert typeset.valid(base(value), row)
    assert r"\W0.8;\T1;" in raw and r"\W0.9;\T0.98;" in raw
    assert "(71 . 7)" in entity(row)
    assert not typeset.valid(dict(base(value), align="MIDDLE"), row)
    send(tmp_path, "letters", [dict(index=0, row=row)])
    fields = (tmp_path / "letters.dat").read_text().splitlines()
    assert list(map(float, fields[7:])) == [family + 2, 2, 0.8, 1, 0.9, 0.98]
    path = tmp_path / "readback.txt"
    proof = f"MTEXT\nLABELS\n20\n{raw}\nCADER\n7\n0\n20\n-31\nEND\n"
    path.write_text(proof, encoding="utf8")
    verify_entities(tmp_path, [dict(row, style="CADER")], True)
    for wrong in [proof.replace("\n7\n", "\n5\n"), proof.replace("0.98", "1")]:
        path.write_text(wrong, encoding="utf8")
        with pytest.raises(ValueError):
            verify_entities(tmp_path, [dict(row, style="CADER")], True)


@pytest.mark.parametrize(
    "patch",
    [
        dict(runs=[[1, 1]]),
        dict(runs=[[1, 1], [0.8, float("nan")]]),
        dict(runs=[[1, 1], [0.8, "1;"]]),
        dict(runs=[[1, 1], [3, 1]]),
        dict(family=True),
        dict(family=4),
        dict(family="SimSun"),
        dict(tail=1),
        dict(bottom=1),
        dict(head=1.2),
    ],
)
def test_reject_unbound_formatting(patch):
    row = formatted()
    row["paragraph"].update(patch)
    with pytest.raises(ValueError):
        entity(row)


def test_ascii_face_never_applied_to_chinese():
    with pytest.raises(ValueError):
        content(formatted("电路", 3))


def masks():
    ref = np.zeros((60, 90), np.uint8)
    ref[12:32, 20:31] = 1
    ref[12:32, 36:47] = 1
    printed = np.zeros_like(ref)
    printed[12:32, 21:29] = 1
    printed[12:32, 37:46] = 1
    return ref, printed


def test_invert_advances_about_fixed_anchor(monkeypatch):
    from types import SimpleNamespace

    monkeypatch.setattr(fit, "bounds", lambda *_: SimpleNamespace(cap=20, advance=16))
    ref, raw = masks()
    row = formatted()
    row["paragraph"] = dict(head=1.1, vertical=2, track=1)
    fitted = fit.fit(row, ref, raw, "letters")
    assert fitted["at"] == row["at"]
    a, b = fitted["paragraph"]["runs"]
    assert a[0] > b[0] > 1 and a[1] < 1
    assert fit.evaluate(ref, raw, 2)["gap"] > 0
    raw[16, 27:39] = 1
    assert fit.fit(row, ref, raw, "letters") is None


def test_guard_pixels_and_retained_ink():
    ref, raw = masks()
    row = base()
    boxes = [[20, 12, 47, 32]]
    seen = []
    assert list(small.small_regions(ref, [row], boxes, seen))
    assert not list(small.small_regions(ref, [row], boxes, seen))
    ref[:, 16] = 1
    assert not list(small.small_regions(ref, [row], boxes, []))
    ref[:, 16] = 0
    assert list(small.options(row, ref, raw))
    assert small.supported(ref, ref, raw)
    assert not small.supported(ref, raw, ref)


def test_tight_han_cell_requires_clear_gutter(monkeypatch):
    from cader_mcp import cad_font_metrics

    monkeypatch.setattr(cad_font_metrics, "current", lambda: True)
    monkeypatch.setattr(cad_font_metrics, "available", lambda *_: True)
    monkeypatch.setattr(typeset, "cell", lambda *_: [3, 6, 176, 80])
    image = np.zeros((92, 190), np.uint8)
    image[10:60, 24:144:5] = 1
    targets = [[24, 10, 144, 60]]
    row = dict(base("断路器"), height=40, at=[84, -40], align="MIDDLE")
    assert list(typeset.windows(image, [row], targets)) == [(0, [8, 7, 172, 76])]
    assert not list(typeset.windows(image, [dict(row, value="ABC")], targets))
    image[8, 20:152] = 1
    assert not list(typeset.windows(image, [row], targets))


def test_joint_gate_cannot_trade_a_lost_match_for_another_or_for_better_ink():
    src, proof = masks()

    def delivery(key, mask, value):
        plan = dict(
            source=dict(sha256=key), entities=[base(value)], label_targets=[[20, 12, 47, 32]]
        )
        return src, mask, plan, dict(source=key)

    reference = dict(
        transform=[1, 0, 0], labels=[dict(value=v, anchor=[20, -31]) for v in ["11", "12"]]
    )
    a = delivery("a", proof, "11")
    b = delivery("a", src, "12")
    assert joint.compare("a", a, a, reference)["passed"]
    result = joint.compare("a", a, b, reference)
    assert result["lost"] == result["recovered"] == 1 and not result["passed"]
    assert "lower_exact" in joint.compare("a", b, a, reference)["regressions"]
    with pytest.raises(ValueError):
        joint.compare("b", a, b, reference)
