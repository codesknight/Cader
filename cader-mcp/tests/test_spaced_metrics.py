"""Geometric pilot fixtures only. No CAD, OCR, benchmark text or network."""

import importlib
import json
from dataclasses import replace

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("cv2")
sm = importlib.import_module("cader_mcp.spaced_metrics")
font = importlib.import_module("cader_mcp.text_font_adapt")
live = importlib.import_module("cader_mcp.sheet_live")


def plate():
    image = np.zeros(sm.SIZE[::-1], np.uint8)
    for row in sm.specimens():
        h = row["height"]
        wide = row["paragraph"]["width"]
        x, y = row["at"]
        size = round(1.3 * h)
        width = round(h * wide * 1.3)
        step = round(h * wide * (1.4 + 0.45 * (len(row["value"]) - 2)))
        for origin in (x, x + step):
            image[-y - size : -y, origin : origin + width : 2] = 1
            image[-y - 2 : -y, origin : origin + width] = 1
    return image


@pytest.fixture(scope="module")
def metrics():
    return sm._measure(plate())


def caption():
    gray = np.full((16, 84), 255, np.uint8)
    for x in (0, 35, 70):
        gray[:, x : x + 14 : 2] = 0
        gray[7:9, x : x + 14] = 0
    return gray


WORD = "电   流   表"
BOX = [100, 220, 184, 236]
REG = font.Registration(sm.SIZE, (0, 0, 0), (0, 0, 0))


def test_pilot_is_deterministic_and_distinguishes_space_advances(metrics):
    assert len(list(sm.specimens())) == 1944 and len(metrics) == 36
    assert [q.advance for q in metrics[:4]] == pytest.approx([1.85, 2.3, 2.75, 3.2], abs=0.05)
    assert all(sm.content(s).endswith(s["value"] + "}") for s in sm.specimens())


@pytest.mark.parametrize("bad", ["missing", "rim", "type", "size", "range", "broken"])
def test_corrupt_pilot_fails_closed(bad):
    page = plate()
    if bad == "missing":
        page[:66, :184] = 0
    if bad == "rim":
        page[0, 10] = 1
    if bad == "type":
        page = page.view(np.int8)
    if bad == "size":
        page = page[1:]
    if bad == "range":
        page[12, 10] = 2
    if bad == "broken":
        page[:66, 33:184] = 0
    with pytest.raises(ValueError):
        sm._measure(page)


def test_binding_needs_the_exact_pdf_and_dwg(tmp_path, monkeypatch):
    digest = importlib.import_module("cader_mcp.corpus_audit").digest
    batch = tmp_path / "pilot.json"
    batch.write_text(json.dumps({"entities": list(sm.specimens())}))
    model = tmp_path / "result.dwg"
    model.write_bytes(b"fixture")
    proof = tmp_path / "proof.pdf"
    proof.write_bytes(b"fixture pdf")
    report = dict(
        ok=True,
        verified_entities=1944,
        counts=dict(MTEXT=1944),
        correction_passes=0,
        redraw_passes=1,
        dwg_sha256=digest(model),
        batch_sha256=digest(batch),
    )
    (tmp_path / "report.json").write_text(json.dumps(report))
    checks = []
    monkeypatch.setattr(
        live,
        "verify_entities",
        lambda folder, rows, layout: checks.append((folder, len(rows), layout)),
    )
    feedback = importlib.import_module("cader_mcp.sheet_feedback")
    monkeypatch.setattr(feedback, "raster", lambda folder, name, size: plate())
    assert len(sm.calibrate(batch, tmp_path, digest(proof))) == 36
    assert checks == [(tmp_path, 1944, True)]
    with pytest.raises(ValueError, match="PDF"):
        sm.calibrate(batch, tmp_path, "f" * 64)
    model.write_bytes(b"changed")
    with pytest.raises(ValueError, match="batch"):
        sm.calibrate(batch, tmp_path, digest(proof))


def test_placement_uses_only_the_applied_window_and_preserves_value(metrics):
    gray = caption()
    options = sm.predict(gray, WORD, 14, metrics)
    assert len(options) == 9 and options == sorted(options, key=lambda q: q.cost)
    best = options[0]
    row = best.specimen(100, 220)
    assert row == best.place(REG, BOX)
    assert row["value"] == WORD and row["type"] == "MTEXT"
    assert row == best.place(replace(REG, measured=(1, 1, 0.001)), BOX)
    moved = best.place(replace(REG, applied=(0.5, 0.25, 0)), BOX)
    assert moved["at"] == pytest.approx([row["at"][0] + 0.5, row["at"][1] - 0.25])
    with pytest.raises(ValueError):
        best.place(REG, [101, 220, 184, 236])
    with pytest.raises(ValueError):
        best.place(replace(REG, size=(1000, 1000)), BOX)
    for point in [(0, 100), (100, 4199), (True, 222), (5939, 500)]:
        with pytest.raises(ValueError):
            best.specimen(*point)
    assert np.array_equal(gray, caption())


@pytest.mark.parametrize(
    "word", ["", "电流表", "电 流  表", "电   流   1", "电 流 表", "电   气", "电   \\P   表"]
)
def test_deny_other_spacing_or_formatting(metrics, word):
    with pytest.raises(ValueError):
        sm.predict(caption(), word, 14, metrics)


@pytest.mark.parametrize(
    "field,value",
    [
        ("width", float("nan")),
        ("advance", 0),
        ("track", 1.07),
        ("density", 0),
        ("height", 2),
        ("spaces", True),
        ("face", 4),
    ],
)
def test_deny_bad_metrics(metrics, field, value):
    with pytest.raises(ValueError):
        replace(metrics[0], **{field: value})


def test_no_partial_pilot(metrics):
    for bad in (metrics[1:], metrics[:-1] + metrics[:1], (), None):
        with pytest.raises(ValueError):
            sm.predict(caption(), WORD, 14, bad)


def test_recenter_frozen_print_preserves_word_and_respects_the_measured_shift(metrics):
    opts = sm.predict(caption(), WORD, 14, metrics)
    old = np.pad((caption() < 224).astype(np.uint8), 2)
    proof = np.roll(old, (-1, 1), axis=(0, 1))
    variants = list(sm.refine(opts, REG, BOX, old, proof))
    x, y = opts[0].place(REG, BOX)["at"]
    assert variants and variants[0]["at"] == pytest.approx([x, y - 1])
    assert all(q["value"] == WORD for q in variants)
    assert any(q["at"][0] < x for q in variants)
    for wrong in (old[:2], np.zeros_like(old), old * 255):
        with pytest.raises(ValueError):
            list(sm.refine(opts, REG, BOX, old, wrong))
    with pytest.raises(ValueError, match="margin"):
        list(sm.refine(opts, REG, BOX, proof, old))
    with pytest.raises(ValueError, match="text"):
        list(sm.refine([opts[0], replace(opts[1], value="调   试   台")], REG, BOX, old, proof))
