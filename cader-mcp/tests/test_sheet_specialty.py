import hashlib
import json
from collections import Counter

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("cv2")
pytest.importorskip("ezdxf")


def reading(text, offset=0, score=0.95):
    x = 10 + offset
    return dict(
        text=text, angle=0, quad=[[x, 10], [x + 23, 10], [x + 23, 24], [x, 24]], score=score
    )


def test_bounded_categories_and_adjudication(tmp_path):
    from cader_mcp.sheet_retry import reconcile, retry_plan

    source = dict(sha256="a" * 64)
    lines = [reading("开关"), reading("端子", 30), reading("KM3", 60), reading("44", 90)]
    plan = retry_plan(source, lines, [], (140, 70), joint=True)
    assert [t["kind"] for t in plan["lines"]] == ["chinese", "identifier"]
    windows = [t["window"] for t in plan["lines"]]
    binding = dict(source=source["sha256"], window=windows[0], png="b" * 64)
    digest = hashlib.sha256(json.dumps(binding, separators=(",", ":")).encode()).hexdigest()
    evidence = dict(binding, id=digest, local="开关", other="升关")
    cached = tmp_path / (digest + ".json")
    cached.write_text(json.dumps(dict(binding, text="升关")))
    for text, outcome in [
        ("开关", "local"),
        ("升关", "ocr"),
        (None, "unresolved"),
        ("另字", "unresolved"),
        ("%%", "unresolved"),
    ]:
        fused = dict(
            source=source,
            labels=lines,
            local=[],
            second=[reading("升关")],
            specialist=dict(counts={}),
        )
        reconcile(fused, dict(evidence, text=text), windows, tmp_path)
        assert fused["second"][0]["visual"] == outcome
        assert fused["second"][0]["text"] == ("开关" if outcome == "local" else "升关")
        assert fused["specialist"]["counts"] == {"visual_" + outcome: 1}
    for key, val in [
        ("window", windows[1]),
        ("source", "xx"),
        ("id", ""),
        ("local", "AB"),
        ("other", "CD"),
    ]:
        with pytest.raises(ValueError):
            reconcile(fused, dict(evidence, **{key: val}), windows, tmp_path)
    cached.write_text(json.dumps(dict(binding, text="CD")))
    with pytest.raises(ValueError, match="changed OCR"):
        reconcile(fused, evidence, windows, tmp_path)


def test_independent_agreement_is_required(monkeypatch):
    from cader_mcp import sheet_specialty as s

    ink = np.zeros((50, 75), np.uint8)
    ink[11:24, 12:16] = ink[11:24, 25:29] = 1
    ink[11:14, 12:20] = ink[11:14, 25:32] = 1

    class Model:
        value = "Q1"

        def classify(self, parts):
            return [dict(text=c, score=0.99, margin=0.22) for c in self.value] if parts else []

        def accepts(self, result):
            return result["text"] != "Q3"

    model = Model()
    monkeypatch.setattr(s.cad_ocr, "current", lambda: model)
    monkeypatch.setattr(
        s, "fitted", lambda *args: dict(height=12, factor=1, style="CADER", score=0.83, ink_ratio=1)
    )
    for model.value, second, leads, output in [
        ("Q2", [], [], 0),
        ("Q3", [], [], 0),
        ("Q1", [reading("Q1")], [], 0),
        ("Q1", [], [[12, 11, 14, 13]], 0),
        ("Q1", [], [], 1),
    ]:
        audit = Counter()
        used = np.zeros_like(ink)
        targets = []
        rows = s.supplement(ink, used, leads, [reading("Q1")] * 2, targets, second, audit)
        assert (
            len(rows)
            == len(targets)
            == audit["cad_recovered"]
            == audit["local_recovered"]
            == output
        )
        assert bool(used.any()) == bool(output)
    assert rows[0]["value"] == "Q1"
    assert np.array_equal(used, ink)
    assert not s.supplement(
        ink, np.zeros_like(ink), [], [reading("Q1"), reading("K2")], [], [], Counter()
    )
    monkeypatch.setattr(s.cad_ocr, "current", lambda: None)
    assert not s.supplement(ink, np.zeros_like(ink), [], [reading("Q1")], [], [], Counter())


def test_native_width_trial_keeps_anchor_and_rejects_heavy_strokes():
    from cader_mcp.sheet_feedback import accepted, fit_text

    a = np.zeros((70, 180), np.uint8)
    b = a.copy()
    for i in range(10):
        a[20:40, 20 + 10 * i : 22 + 10 * i] = 1
        b[20:40, 20 + 11 * i : 22 + 11 * i] = 1
    row = dict(at=[20, -39], height=20, factor=1)
    box = [20, 20, 112, 40]
    # The final bar lies outside even the padded window. A fit to nine
    # bars would increase the width and make the overhang worse.
    assert not fit_text(a, b, row, box)
    a[:, 80:] = 0
    b[:, 80:] = 0
    box = [20, 20, 72, 40]
    edit = fit_text(a, b, row, box)
    assert edit and edit["at"] == row["at"] and edit["factor"] < 1
    assert accepted(a, b, a, [edit])
    heavy = a | np.roll(a, 1, axis=1)
    assert not accepted(a, b, heavy, [edit])
    assert not accepted(a, b, b, [edit])
