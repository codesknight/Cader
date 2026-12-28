"""Data-independent controls for the vendor PDF and CAD caption checks."""

import importlib
from pathlib import Path

import pytest


@pytest.fixture
def pub(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_published")


def test_fit_requires_unique_segments_and_endpoints(pub):
    original = [((0, 0), (10, 0)), ((10, 0), (10, 10)), ((0, 4), (5, 4))]
    other = [((4, 7), (34.4, 7)), ((34.4, 37.4), (34.4, 7)), ((4, 19.16), (19.2, 19.16))]
    fit, scale, error = pub._fit(original, list(reversed(other)))
    assert scale == pytest.approx(3.04)
    assert error < 1e-9 and fit((0, 0)) == (4, 7)
    for bad in (other[:-1], other[:2] + [other[1]], other[:2] + [((4, 19.16), (18.9, 19.16))]):
        with pytest.raises(ValueError):
            pub._fit(original, bad)
    with pytest.raises(ValueError):
        pub._fit([*original, original[0]], [*other, other[0]])


def glyphs():
    return [
        dict(matrix=(0, 1, -1, 0, 12, i * 3), text=c, y0=3 * i, y1=3 * i + 3, x0=8, x1=14)
        for i, c in enumerate("A/B")
    ]


def test_full_caption_includes_suffix_without_matching_expected_prefix(pub):
    assert pub._word(glyphs(), (0, -10), False, 4) == ("A/B", {0, 1, 2})
    assert pub._word(glyphs(), (9, -10), True, 4) == ("A/B", {0, 1, 2})


@pytest.mark.parametrize(
    "change",
    [
        {"matrix": (0, -1, 1, 0, 12, 3)},
        {"matrix": (0, 1, 1, 0, 12, 3)},
        {"matrix": (0, 1, -1, 0, 11, 3)},
        {"y1": 5},
        {"text": "\n"},
        {"text": "B+"},
    ],
)
def test_direction_or_character_discontinuity(pub, change):
    chars = glyphs()
    chars[1].update(change)
    with pytest.raises(ValueError):
        pub._word(chars, (0, -10), False, 4)


def test_publication_rejects_unpinned_pdf_before_parse(pub, tmp_path, monkeypatch):
    pytest.importorskip("pdfplumber")
    key = pub.cohort.WATT
    monkeypatch.setattr(pub.cohort, "P378", {key: (pub.sha(b"local"), "unused")})
    (tmp_path / "Wattuino").mkdir()
    for ext, raw in [(".sch", b"local"), (".pdf", b"wrong")]:
        (tmp_path / (key + ext)).write_bytes(raw)
    with pytest.raises(ValueError, match="unfrozen publication"):
        pub.inspect(tmp_path, key)


@pytest.mark.parametrize(
    "mutation",
    [
        "turn",
        "mirrored",
        "move",
        "hide",
        "text",
        "style",
        "alignment",
        "layer",
        "duplicate",
        "drop",
    ],
)
def test_aligned_captions_are_checked_on_both_sides(pub, mutation):
    ezdxf = pytest.importorskip("ezdxf")
    from ezdxf.enums import TextEntityAlignment

    doc = ezdxf.new("R2010")
    doc.layers.add("NOTES")
    doc.styles.get("Standard").dxf.font = "txt"
    space = doc.modelspace()
    page = pub.sheet.ET.fromstring("<sheet><plain/></sheet>")
    for n in range(14):
        left = n >= 7
        x, y = (10 if left else 30), n % 7 * 3
        obj = pub.sheet.ET.SubElement(
            page.find("plain"),
            "text",
            dict(
                x=str(x),
                y=str(y),
                layer="97",
                size="1.778",
                align="center-left",
                rot="R180" if left else "R0",
            ),
        )
        obj.text = f"X{n}"
        tag = space.add_text(
            obj.text, dxfattribs={"layer": "NOTES", "height": 1.778 * 0.82, "width": 0.81}
        )
        tag.set_placement(
            (x, y),
            align=TextEntityAlignment.MIDDLE_RIGHT if left else TextEntityAlignment.MIDDLE_LEFT,
        )
    pub._caption_check(space, page)
    if mutation == "layer":
        doc.layers.get("NOTES").off()
    elif mutation == "duplicate":
        space.add_entity(tag.copy())
    elif mutation == "drop":
        space.delete_entity(tag)
    else:
        change = {
            "turn": {"rotation": 180},
            "mirrored": {"text_generation_flag": 2},
            "move": {"align_point": (11, 18, 0)},
            "hide": {"invisible": 1},
            "text": {"text": "X13A"},
            "style": {"width": 0.79},
            "alignment": {"halign": 0},
        }
        tag.update_dxf_attribs(change[mutation])
    with pytest.raises(ValueError):
        pub._caption_check(space, page)


def test_positioned_shx_has_the_right_label_side_and_row(pub):
    labels = [((131.5, 90), True, "A"), ((131.5, 92.54), False, "B")]
    records = [("A", [598, 416, 585, 426]), ("B", [592, 426, 607, 436])]
    pub._check_annotations(labels, records, (1191, 842))
    for bad in (
        records[:1],
        records + records[:1],
        [records[0], ("Z", records[1][1])],
        [records[0], ("B", [588, 426, 599, 436])],
        [records[0], ("B", [592, 429, 607, 439])],
    ):
        with pytest.raises(ValueError):
            pub._check_annotations(labels, bad, (1191, 842))


def test_survey_manifest_is_separate_from_the_caption_set(pub):
    assert len(pub.SHEET_ONE) == len(pub.cohort.P378) - 1 == 27
    assert len(pub.PDF) == 4
    assert {k: v for k, v in pub.SHEET_ONE.items() if k in pub.PDF} == pub.PDF
    assert pub.SHEET_ONE.keys() < pub.cohort.P378.keys()
    assert all(len(bytes.fromhex(sha)) == 32 for sha in pub.SHEET_ONE.values())


def test_registered_dispute_cannot_be_promoted_to_full_agreement(pub, tmp_path, monkeypatch):
    info = {
        "registered_wires": 59,
        "upright_labels": 14,
        "half_turn_inputs": 7,
        "matched_text": 13,
        "disputed_text": 1,
        "disputed_indices": [10],
    }
    monkeypatch.setattr(pub, "inspect", lambda *a: info)
    result = pub.witness(tmp_path)
    assert (
        result["source_text_preserved"]
        and result["review_only"]
        and "disputed_indices" not in result
    )
    for key, value in [
        ("registered_wires", 58),
        ("half_turn_inputs", 6),
        ("matched_text", 14),
        ("disputed_text", 0),
        ("disputed_indices", [11]),
    ]:
        monkeypatch.setattr(pub, "inspect", lambda *a, key=key, value=value: {**info, key: value})
        with pytest.raises(ValueError, match="different publication"):
            pub.witness(tmp_path)
