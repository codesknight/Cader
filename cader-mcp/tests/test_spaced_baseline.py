"""Alignment and grid checks using synthetic marks and in-memory text matrices."""

import hashlib
import importlib
from contextlib import nullcontext
from types import SimpleNamespace

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("cv2")
sb = importlib.import_module("cader_mcp.spaced_baseline")
sd = importlib.import_module("cader_mcp.spaced_device")
sp = importlib.import_module("cader_mcp.spaced_proof")
font = importlib.import_module("cader_mcp.text_font_adapt")
paragraph = importlib.import_module("cader_mcp.sheet_paragraph")

BOX = [12, 12, 96, 29]
BEARINGS = sb.Bearings((0.14, 0.08, 0.18), (0.07, 0.04, 0.09))
REG = font.Registration((4200, 2970), (0, 0, 0), (0, 0, 0))


def label():
    return dict(
        type="MTEXT",
        value="电   流   表",
        layer="LABELS",
        at=[12, -30],
        factor=1,
        height=13,
        paragraph=dict(head=1, spaced=1, width=0.8, track=0.92, vertical=2),
    )


def test_alignment_scans_use_synthetic_pairs_and_recover_signed_displacement():
    raster = np.zeros(sb.SIZE[::-1], np.uint8)
    samples = list(sb.specimens())
    assert len(samples) == 1638
    for row in samples:
        x, y = row["at"]
        left = round(x * sb._X)
        p = row["paragraph"]
        top = round(-y * sb._Y) - 18 + (2 - p["vertical"])
        raster[top : top + 17, left : left + 80] = 1
        assert paragraph.content(row).endswith(row["value"] + "}")
    estimate = sb._measure(raster)
    assert estimate.middle == pytest.approx([0.07738] * 3, abs=0.0001)
    assert estimate.lower == pytest.approx([0.15476] * 3, abs=0.0001)
    raster[:75, :190] = 0
    with pytest.raises(ValueError, match="incomplete"):
        sb._measure(raster)


@pytest.mark.parametrize(
    "lower,middle",
    [
        ((1.0, 0.2, 0.2), (0.2, 0.1, 0.1)),
        ((0.1, 0.2, 0.2), (0.2, 0.1, 0.1)),
        ((0.1, 0.2), (0.2, 0.1, 0.1)),
        ((0.1, 0.2, 0.1), (0.1, 0.1, float("nan"))),
    ],
)
def test_bad_alignment_data(lower, middle):
    with pytest.raises(ValueError):
        sb.Bearings(lower, middle)


def test_moves_only_the_insertion_y_and_vertical_style():
    original = label()
    trial = sb.propose(original, BOX, BEARINGS)
    assert original == label() and trial["at"][1] == pytest.approx(-28.18)
    assert trial["paragraph"]["vertical"] == 0
    for item in [trial, *sb.samples(original, BOX, BEARINGS)]:
        assert item == dict(original, at=item["at"], paragraph=item["paragraph"])
        assert item["at"][0] == 12 and abs(item["at"][1] + 28) < 1.75
        assert item["paragraph"] == dict(
            original["paragraph"], body=1, left=7, vertical=item["paragraph"]["vertical"]
        )
        assert paragraph.attachment(item) == 7
        assert paragraph.content(item).endswith(r"\H1x;" + original["value"] + "}")
    with pytest.raises(ValueError, match="initial"):
        sb.propose(trial, BOX, BEARINGS)
    assert sb.propose(dict(original, at=[12, -28]), BOX, BEARINGS) is None


@pytest.mark.parametrize(
    "patch",
    [
        {"body": 1.25},
        {"body": True},
        {"head": 1.1},
        {"left": 4},
        {"vertical": 2},
        {"left": 7.0},
        {"left": 1},
        {"left": True},
    ],
)
def test_alternative_probe_layouts_cannot_enter_a_splice(patch):
    trial = sb.propose(label(), BOX, BEARINGS)
    trial["paragraph"].update(patch)
    with pytest.raises(ValueError):
        sp.validate_label(trial, BOX)


def test_raster_selection_never_equates_a_one_pixel_error():
    mask = np.zeros((21, 88), np.uint8)
    mask[4:11, 7:12] = 1
    diff = mask.copy()
    diff[8, 10] = 0
    opts = list(sb.samples(label(), BOX, BEARINGS))

    def select(images):
        return sb.choose(label(), BOX, BEARINGS, mask, images)

    assert select([mask] + [diff] * len(opts)) is None
    assert select([mask, mask] + [diff] * (len(opts) - 1)) == opts[0]
    with pytest.raises(ValueError, match="control"):
        select([diff] + [mask] * len(opts))
    with pytest.raises(ValueError):
        select([mask, mask])
    with pytest.raises(ValueError):
        select([mask] + [mask] * len(opts) + [diff])


def test_cid_parser_checks_the_pinned_pdf_media_order_and_all_spaces(monkeypatch):
    plumber = pytest.importorskip("pdfplumber")
    raw = b"synthetic"
    expected = hashlib.sha256(raw).hexdigest()
    records = [
        dict(
            text=ch,
            upright=True,
            fontname="synthetic",
            matrix=(0.12, 0, 0, 0.12, i, 2),
            adv=1,
            size=12,
        )
        for i, ch in enumerate(label()["value"])
    ]
    page = SimpleNamespace(width=1191, height=842, rotation=0, chars=records)
    monkeypatch.setattr(plumber, "open", lambda f: nullcontext(SimpleNamespace(pages=[page])))
    assert len(sd.read_glyphs(raw, expected, [label()])[0]) == 9
    with pytest.raises(ValueError, match="unbound"):
        sd.read_glyphs(raw, "", [label()])
    page.rotation = 90
    with pytest.raises(ValueError, match="media"):
        sd.read_glyphs(raw, expected, [label()])
    page.rotation = 0
    page.chars.append(records[0])
    with pytest.raises(ValueError, match="extra"):
        sd.read_glyphs(raw, expected, [label()])
    page.chars.pop(2)
    with pytest.raises(ValueError, match="order"):
        sd.read_glyphs(raw, expected, [label()])


def test_device_selection_requires_equivalence_of_every_glyph_and_a_stable_interval():
    marks = [label(), *sb.samples(label(), BOX, BEARINGS)]
    device = []
    records = []
    units = 600 / 25.4 * 0.1
    for n, mark in enumerate(marks):
        x, y = mark["at"]
        device.append(dict(mark, at=[x + n * 400 / units, y]))
        shift = 0.12 if n else 0
        records.append(
            [("test", 0.12, 0, 0, 0.12, i + 0.12 * n * 400, 3 + shift, 1, 12) for i in range(9)]
        )

    def pick():
        return sd.choose(label(), BOX, BEARINGS, REG, device, records)

    assert pick() is None
    for n in (2, 3, 4):
        records[n] = [("test", 0.12, 0, 0, 0.12, i + 0.12 * n * 400, 3, 1, 12) for i in range(9)]
    assert pick() == marks[3]
    original = records[3][1]
    for field, wrong in [(0, "substitution"), (6, 3.02), (7, 2), (8, 13)]:
        altered = list(original)
        altered[field] = wrong
        records[3][1] = tuple(altered)
        assert pick() is None
    records[3][1] = original
    device[1]["at"][1] += 0.035
    with pytest.raises(ValueError, match="grid"):
        pick()
    device[1]["value"] = "changed"
    with pytest.raises(ValueError, match="style"):
        pick()
