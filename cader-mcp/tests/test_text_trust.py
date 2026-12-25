"""Reference-free text evidence, print gates and editable layout round-trips."""

import importlib

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("cv2")
pytest.importorskip("ezdxf")
trust = importlib.import_module("cader_mcp.text_trust")
atlas = importlib.import_module("cader_mcp.text_atlas")
benchmark = importlib.import_module("cader_mcp.local_benchmark")
ocr = importlib.import_module("cader_mcp.sheet_glyph_verify")


def example(monkeypatch):
    ink = np.zeros((60, 90), np.uint8)
    ink[20:34, 20:38:5] = 1
    box = [20, 20, 38, 34]
    label = dict(type="TEXT", height=14, factor=1, value="K1", layer="LABELS", at=[20, -33])
    g = dict(label=label, box=box, witness="dual", window=0)
    row = dict(
        binary=["K1", 0.994],
        grayscale=["K1", 0.997],
        box=box,
        hits=2,
        rotation=0,
        ambiguity=False,
        characters=[1, 2],
        weak_cuts=False,
    )
    monkeypatch.setattr(trust, "isolate_rules", lambda image: image)
    monkeypatch.setattr(trust.cad_ocr, "read_line", lambda line: None)
    monkeypatch.setattr(trust, "glyph_support", lambda *args: False)
    return ink, g, row


def test_same_truncated_word_does_not_outvote_context(monkeypatch):
    ink, g, row = example(monkeypatch)
    ink[26, 46] = 1
    plan = dict(entities=[dict(value="K123456")], label_targets=[g["box"]])
    monkeypatch.setattr(trust, "corroborate", lambda *args: pytest.fail("fragment bypass"))
    assert trust.filter_content(ink, plan, [row], [g], ["trial"]) == ([], ["content_fragment"])
    row["hits"] = 4
    assert trust.assess(ink, {"K123456"}, row, g) == "fragment"
    ink[26, 40] = 1
    monkeypatch.setattr(trust.cad_ocr, "read_line", lambda line: dict(text="K1"))
    assert trust.assess(ink, set(), row, g) == "fragment"
    assert trust.clearance(ink.T, [20, 20, 34, 38], 270) == pytest.approx(2 / 14)


def test_conflicting_evidence_blocks_write(monkeypatch):
    ink, g, row = example(monkeypatch)
    assert trust.assess(ink, set(), dict(row, ambiguity=True), g) == "disagreement"
    assert trust.assess(ink, set(), dict(row, grayscale=["K2", 0.99]), g) == "disagreement"
    monkeypatch.setattr(trust.cad_ocr, "read_line", lambda line: dict(text="K2"))
    monkeypatch.setattr(trust.cad_ocr, "accepted", lambda vote: True)
    assert trust.assess(ink, set(), row, g) == "conflict"
    monkeypatch.setattr(trust.cad_ocr, "read_line", lambda line: dict(text="K1"))
    assert trust.assess(ink, set(), row, g) == "character"
    row["binary"][0] = row["grayscale"][0] = g["label"]["value"] = "1"
    monkeypatch.setattr(trust.cad_ocr, "read_line", lambda line: None)
    assert trust.assess(ink, set(), row, g) == "uncertain"
    assert trust.assess(ink, set(), row, dict(g, witness="single")) == "single"


def test_second_recognizer_can_veto(monkeypatch):
    ink, g, row = example(monkeypatch)
    for model in (trust.cad_sequence, trust.cad_print):
        monkeypatch.setattr(model, "read_line", lambda line: dict(text="K1", score=0.99))
        monkeypatch.setattr(model, "accepted", lambda vote: True)
    assert trust.corroborate(ink, row, {}) == "sequence"
    monkeypatch.setattr(trust.cad_sequence, "read_line", lambda line: dict(text="K2", score=0.999))
    assert trust.corroborate(ink, row, {}) == "conflict"


@pytest.mark.parametrize(
    ("votes", "result"),
    [
        ([("K1", 0.982), ("K1", 0.99)], "supported"),
        ([("K1", 0.99), ("KI", 0.93)], "conflict"),
        ([("KI", 0.99), ("KI", 0.99)], "conflict"),
        ([("K1", 0.981), ("K1", 0.99)], "uncertain"),
        ([], "uncertain"),
    ],
)
def test_reopen_review(monkeypatch, votes, result):
    ink, g, row = example(monkeypatch)
    monkeypatch.setattr(ocr, "read_images", lambda images: votes)
    summary, out = trust.inspect(ink, ink, [g["label"]], [g["box"]])
    assert out == [result] and summary[result] == summary["total"] == 1
    assert trust.classify_pair("K1", ("K1", 1), ("K1", 1), False) == "fragment"
    with pytest.raises(ValueError, match="unbound"):
        trust.inspect(ink, ink, [g["label"]], [])


@pytest.mark.parametrize(
    "audit", [[], ["different_text_close"], ["strict", "same_text_shifted"], ["no_reference"]]
)
def test_good_plot_cannot_accept_bad_content(audit):
    result = benchmark.acceptance([], audit)
    assert result["print_verdict"] == "relative_pass"
    assert result["verdict"] == "hold" and not result["delivery"]
    assert benchmark.acceptance(["local"], ["strict"])["verdict"] == "hold"
    assert benchmark.acceptance([], ["strict"])["verdict"] == "relative_pass"


def test_atlas_preserves_text_and_bounds(monkeypatch):
    ink, g, row = example(monkeypatch)
    label = g["label"]
    new = atlas.layout(label, 1.03, 0.98, 0.25, -0.5)
    assert new["value"] == label["value"] and new["at"] == [20.25, -32.5]
    assert label["at"] == [20, -33]
    assert len(list(atlas.specimen([g]))) == 196
    with pytest.raises(ValueError):
        atlas.layout(label, 1, 1, 4, 0)
    with pytest.raises(ValueError):
        atlas.paragraph(dict(label, value="{}"), 14, 1, 0.8, 1, 0, 0)
    with pytest.raises(ValueError):
        atlas.paragraph(label, 14, 1, 1, 1.5, 0, 0)
    with pytest.raises(ValueError):
        atlas.paragraph(label, 14, 1, 1, 1, 0, 0, 2)
    song = dict(label, style="CADER_SONG", height=18, factor=1.20202)
    assert atlas.paragraph(song, 18, 1, 1, 1, 0, 0, 2)["paragraph"]["family"] == 2
    samples = list(atlas.specimen([dict(g, label=song)], pairs=True))
    assert len(samples) == 5600
    assert all(s["value"] == song["value"] for s, _ in samples)
    base = atlas.paragraph(song, 18, 1, 1, 1, 0, 0, 2)
    centered = atlas.middle(base, [20, 15, 48, 33], 14.125)
    assert centered["at"] == [34.125, -24]
    assert "bottom" not in centered["paragraph"] and base["paragraph"]["bottom"]
    assert centered["value"] == song["value"]
    with pytest.raises(ValueError):
        atlas.middle(base, [20, 15, 48, 33], 7.25)
    with pytest.raises(ValueError):
        atlas.middle(centered, [20, 15, 48, 33], 14)
    with pytest.raises(ValueError):
        next(atlas.specimen([g, g], pairs=True))


def test_measured_advance_uses_reopened_pair_pixels(monkeypatch):
    _, g, _ = example(monkeypatch)
    row = atlas.paragraph(g["label"], 14, 1, 0.9, 1, 0, 0)
    samples = atlas.attachment_specimen(row)
    left, centered = next(samples), next(samples)
    assert left["paragraph"]["bottom"] and "bottom" not in centered["paragraph"]
    monkeypatch.setattr(atlas, "attachment_specimen", lambda _: iter((left, centered)))
    sheet = np.zeros((128, 4550), dtype=np.uint8)
    sheet[66:80, 80:104] = 1
    sheet[73:87, 4468:4492] = 1
    monkeypatch.setattr(atlas, "_verified", lambda *args: sheet)
    assert atlas.measured_advance(row, None, None) == 12
    sheet[:] = 0
    with pytest.raises(ValueError, match="clipped"):
        atlas.measured_advance(row, None, None)
