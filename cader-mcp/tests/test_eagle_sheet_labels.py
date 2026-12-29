"""Independent synthetic registration, layer visibility, ink and annotation controls."""

import importlib
import math
import zlib
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def api(monkeypatch):
    pytest.importorskip("ezdxf")
    pytest.importorskip("pdfplumber")
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_sheet_labels")


def _resources(api):
    from pdfminer.pdftypes import PDFObjRef

    def ref(i, layer):
        def getobj(index):
            assert index == i
            return {"Type": api.PSLiteral("OCG"), "Name": layer.encode()}

        return PDFObjRef(SimpleNamespace(getobj=getobj), i)

    items = {f"L{i}": ref(i, layer) for i, layer in enumerate(api._PENS, 1)}
    layers = list(items.values())
    settings = {"OCGs": layers, "D": {"Order": layers.copy(), "OFF": []}}
    state = {"Type": api.PSLiteral("ExtGState"), "ca": 1, "CA": 1, "BM": api.PSLiteral("Normal")}
    page = {"Properties": items, "ExtGState": {"Black": state}, "ProcSet": [api.PSLiteral("PDF")]}
    return {"OCProperties": settings}, page


def test_six_visible_layers_with_opaque_black_strokes(api):
    key, layers = api._resources(*_resources(api))
    assert key == "Black" and set(layers.values()) == set(api._PENS)


@pytest.mark.parametrize(
    "fault",
    [
        "off",
        "base",
        "duplicate",
        "missing",
        "replacement",
        "other",
        "opacity",
        "blend",
        "mask",
        "form",
    ],
)
def test_hidden_or_replaced_layer_rejected(api, fault):
    catalog, page = _resources(api)
    oc = catalog["OCProperties"]
    props = page["Properties"]
    state = page["ExtGState"]["Black"]
    match fault:
        case "off":
            oc["D"]["OFF"] = [props["L2"]]
        case "base":
            oc["D"]["BaseState"] = api.PSLiteral("OFF")
        case "duplicate":
            oc["OCGs"][0] = props["L3"]
        case "missing":
            oc["D"]["Order"].pop()
        case "replacement":
            props["L2"] = props["L1"]
        case "other":
            props["L2"].doc.getobj = lambda i: {"Type": api.PSLiteral("OCG"), "Name": b"Other"}
        case "opacity":
            state["CA"] = 0
        case "blend":
            state["BM"] = api.PSLiteral("Screen")
        case "mask":
            state["SMask"] = {}
        case "form":
            page["XObject"] = {}
    with pytest.raises(ValueError):
        api._resources(catalog, page)


def _stream(api, payload, tail=b""):
    raw = zlib.compress(payload) + tail
    attrs = {
        "Filter": api.PSLiteral("FlateDecode"),
        "Length": len(raw),
        "DecodeParms": {"Predictor": 1},
    }
    return api.PDFStream(attrs, raw)


def _prefix():
    return (
        b"0.12 0 0 0.12 0 0 cm q 0 63 m 9921 63 l 9921 6952 l 0 6952 l 0 63 l W n "
        b"0 0 0 RG 0 0 0 rg /DeviceGray CS /Black gs 4 w 1 j 1 J "
    )


def _operators():
    # Content only, no PDF file. The path counts are separate from registration.
    counts = {
        "REF": (4, 5288),
        "WIRE": (6, 325),
        "DEVICE": (4, 1133),
        "PINS": (3, 3364),
        "NOTES": (3, 265),
        "NET": (4, 1764),
    }
    body = bytearray(_prefix())
    for layer, (pen, count) in counts.items():
        body.extend(f"/OC /{layer} BDC {pen} w 100 200 m ".encode())
        body.extend(b"110 210 l 100 200 l " * (count // 2))
        if count % 2:
            body.extend(b"110 210 l ")
        body.extend(b"S EMC ")
    body.extend(b"Q\n")
    return bytes(body)


def _read(api, data):
    return api._segments(api._operators(_stream(api, data)), "Black", {k: k for k in api._PENS})


def test_content_layer_scale_and_orientation_survive_decompression(api):
    lines, other = _read(api, _operators())
    assert not other
    assert lines["DEVICE"][0] == ((12, 24), (13.2, 25.2))
    assert len(lines["PINS"]) == 3364


@pytest.mark.parametrize(
    "fault",
    [
        "clip",
        "another_clip",
        "white",
        "hidden",
        "wrong_pen",
        "dashed",
        "paint",
        "close",
        "missing",
        "duplicate",
        "matrix",
        "off_state",
        "extra",
        "text",
        "cut",
        "underflow",
        "overlong",
    ],
)
def test_unregistered_page_commands_do_not_count_as_text(api, fault):
    raw = _operators()
    match fault:
        case "clip":
            raw = raw.replace(b"9921 63", b"8100 63")
        case "another_clip":
            raw = raw.replace(b" W n ", b" W n 0 0 m 1 1 l W n ")
        case "white":
            raw = raw.replace(b"0 0 0 RG", b"1 1 1 RG")
        case "hidden":
            raw = raw.replace(b"/OC /REF BDC", b"/OC /REF BDC /OC /PINS BDC")
        case "wrong_pen":
            raw = raw.replace(b"/PINS BDC 3 w", b"/PINS BDC 4 w")
        case "dashed":
            raw = raw.replace(b"1 J ", b"1 J [2] 1 d ")
        case "paint":
            raw = raw.replace(b"1 J ", b"1 J 1 1 1 rg ")
        case "close":
            raw = raw.replace(b"l S EMC", b"l h S EMC", 1)
        case "missing":
            raw = raw.replace(b"110 210 l ", b"", 1)
        case "duplicate":
            raw = raw.replace(b"110 210 l ", b"110 210 l 105 205 l ", 1)
        case "matrix":
            raw = raw.replace(b"1 J ", b"1 J 2 0 0 2 0 0 cm ")
        case "off_state":
            raw = raw.replace(b"/Black gs", b"/Other gs")
        case "extra":
            raw += b"Q\n"
        case "text":
            raw = raw.replace(b"1 J ", b"1 J BT (PRIVATE) Tj ET ")
        case "cut":
            raw = raw[:-2]
        case "underflow":
            raw = raw.replace(b"1 J ", b"1 J Q ")
        case "overlong":
            raw += b" " * (2**21)
    with pytest.raises((ValueError, StopIteration)):
        _read(api, raw)


def test_reject_embedded_second_stream(api):
    first = _stream(api, b"1 J\n", tail=zlib.compress(b"2 J\n"))
    with pytest.raises(ValueError):
        list(api._operators(first))


def _ann(api):
    return {
        "T": b"AutoCAD SHX Text",
        "F": 64,
        "Contents": b"\xfe\xff\0A\0B",
        "Border": [0, 0, 0],
        "Subtype": api.PSLiteral("Square"),
        "Rect": [50, 17, 9, 65],
    }


@pytest.mark.parametrize(
    "field,value",
    [
        ("T", b"Other"),
        ("F", 2),
        ("Border", [0, 1, 1]),
        ("Rect", [1, 2, 3, 4]),
        ("Rect", [4.0, 2, 1, 3]),
        ("Contents", b"AB"),
        ("Contents", b"\xfe\xff\0A\0\n"),
        ("AP", {}),
    ],
)
def test_reject_missing_or_unrelated_annotation_metadata(api, field, value):
    rec = _ann(api)
    assert api._annotation(rec) == ("AB", (50, 17, 9, 65))
    rec[field] = value
    with pytest.raises(ValueError):
        api._annotation(rec)


def _identity(p):
    return p


def _pixel_frame():
    return [((12.0, 20.04), (47.04, 20.04)), ((47.04, 20.04), (12.0, 62.04))]


def test_ink_box_uses_matched_paths_with_integer_padding_not_character_count(api):
    edges = _pixel_frame()
    label = [(12.0, 20.0), (47.0, 20.0), (12.0, 62.0)]
    reverse = [e[::-1] for e in reversed(edges)]
    index = api._Index({"PINS": reverse})
    rect = api._match(index, "PINS", [label], _identity)
    assert rect == api._annotation(_ann(api))[1]
    assert index.total == len(index.used) == 2
    with pytest.raises(ValueError):
        api._match(index, "PINS", [label], _identity)


@pytest.mark.parametrize(
    "fault", ["omission", "copied", "wrong_layer", "extra", "wrong_point", "split"]
)
def test_even_two_equal_faulty_pages_cannot_replace_the_native_traces(api, fault):
    edges = _pixel_frame()
    label = [(12.0, 20.0), (47.0, 20.0), (12.0, 62.0)]
    layer = "PINS"
    match fault:
        case "omission":
            edges.pop()
        case "copied":
            edges[1] = edges[0]
        case "wrong_layer":
            layer = "NOTES"
        case "extra":
            edges.append(edges[0][::-1])
        case "wrong_point":
            edges[1] = (edges[1][0], (12.0, 62.28))
        case "split":
            # Each endpoint is within 0.12 pt, but a single pen stroke is broken.
            edges[1] = ((46.92, 20.04), edges[1][1])
    for _ in range(2):
        with pytest.raises(ValueError):
            api._match(api._Index({layer: edges}), "PINS", [label], _identity)


def test_four_arm_state_cannot_influence_anchor_fit(api):
    def quantize(point):
        return tuple(round(v / 0.12) * 0.12 for v in api._nominal(point))

    def frame(x, y, dx, dy):
        pts = [(x, y), (x + dx, y), (x + dx, y + dy), (x, y + dy)]
        return list(zip(pts, pts[1:] + pts[:1], strict=True))

    controls = {
        "NOTES": frame(-120, -40, 300, 210) + frame(-110, -30, 55, 45),
        "DEVICE": [((i, 0), (i, 8)) for i in range(-30, 12)],
    }
    raw = {
        layer: [tuple(map(quantize, line)) for line in lines] for layer, lines in controls.items()
    }
    raw["WIRE"] = [((1.0, 1.0), (3.0, 3.0))]
    idx = api._Index(raw)
    transform = api._register(idx, controls)
    assert idx.total == len(idx.used) == 50
    assert all(math.dist(transform(p), q) < 0.12 for p, q in idx.pairs)
    api._common_grid(idx.pairs)


@pytest.mark.parametrize("fault", ["wrong_scale", "short", "flip", "inconsistent", "nonfinite"])
def test_incomplete_or_distorted_calibration_does_not_fit(api, fault):
    rows = [(float(x), x * 3.307 + 10) for x in (0, 20, 40, 60, 80)]
    match fault:
        case "wrong_scale":
            rows = [(x, 4 * x) for x, _ in rows]
        case "short":
            rows = rows[:3]
        case "flip":
            rows = [(x, -y) for x, y in rows]
        case "inconsistent":
            rows.append((20, 100))
        case "nonfinite":
            rows.append((50, math.inf))
    with pytest.raises(ValueError):
        api._axis(rows)


def test_collective_failure_even_when_single_error_is_under_one_grid_step(api):
    samples = [((x, 0), (3.307 * x + 10, 0)) for x in (0, 10, 20, 30, 40, 50)]
    api._common_grid(samples)
    # These offsets could each pass a pointwise threshold, never one plot scale.
    samples[2] = ((20, 0), (3.307 * 20 + 10.09, 0))
    samples[3] = ((30, 0), (3.307 * 30 + 9.91, 0))
    with pytest.raises(ValueError):
        api._common_grid(samples)


@pytest.mark.parametrize(
    "turn,flags,transform,axis",
    [
        (0, 0, ((0, 1), (5, 9)), (1, 0)),
        (90, 0, ((0, 1), (5, 9)), (0, 1)),
        (0, 2, ((0, -1), (5, 9)), (1, 0)),
        (0, 6, ((180, 1), (5, 9)), (1, 0)),
        (0, 0, ((90, 1), (5, 9)), (0, 1)),
    ],
)
def test_glyph_advance_and_native_first_point_with_reflection(api, turn, flags, transform, axis):
    row = {1: "A A", 10: 0.0, 20: 0.0, 11: 99.0, 21: 100.0, 40: 6.0, 41: 0.81, 50: turn, 71: flags}
    base, observed = api._placement(row, transform)
    assert observed == axis and base == (5, 9)
    glyphs = {"A": [((0.0, 0.0), (1.0, 2.0))], " ": []}
    strokes = list(api._strokes(row, base, axis, glyphs, {"A": 6, " ": 3}))
    assert len(strokes) == 2
    assert strokes[0][0] == base
    assert strokes[1][0] == pytest.approx((5 + axis[0] * 7.29, 9 + axis[1] * 7.29))


def test_public_rejection_does_not_echo_payload(api):
    args = {
        "native": b"PRIVATE",
        "native_sha256": "0" * 64,
        "pdf": b"PAYLOAD",
        "pdf_sha256": "1" * 64,
    }
    with pytest.raises(ValueError, match="^unverified sheet registration$") as err:
        api._project(**args)
    assert err.value.__suppress_context__
    with pytest.raises(ValueError, match="^unverified sheet labels$") as err:
        api.inspect(**args, font=b"UNKNOWN", font_sha256="2" * 64)
    assert err.value.__suppress_context__


def test_synthetic_pen_lifts_and_spaces_do_not_create_ink(api, monkeypatch):
    # Synthetic vector opcodes. The second stroke begins after a pen-up step.
    codes = {65: [0x20, 2, 0x24, 1, 0x20, 2, 0x10, 0], 32: [2, 0x20, 0]}
    monkeypatch.setattr(
        api.advance, "shx_load", lambda _: SimpleNamespace(get_codes=codes.__getitem__)
    )
    glyphs = api._glyphs(b"", {"A", " "})
    assert glyphs["A"] == [((0.0, 0.0), (2.0, 0.0)), ((2.0, 2.0), (4.0, 2.0))]
    assert glyphs[" "] == []
    codes[65] = codes[32]
    with pytest.raises(ValueError):
        api._glyphs(b"", {"A"})


@pytest.mark.parametrize("change", ["missing", "wrong_base", "unsupported_mode", "direction"])
def test_shared_unprinted_label_is_not_rescued_by_its_annotation(api, change):
    layer = "REF"
    label = {1: "X", 10: 12.0, 20: 12.0, 40: 6.0, 41: 1.0}
    glyphs = {"X": [((0.0, 0.0), (6.0, 0.0))]}
    steps = {"X": 8}
    lines = [((12.0, 12.0), (18.0, 12.0))]
    match change:
        case "missing":
            lines.clear()
        case "wrong_base":
            label[10] = 12.3
        case "unsupported_mode":
            label[71] = 2
        case "direction":
            label[50] = 90
    with pytest.raises(ValueError):
        origin, axis = api._placement(label, ((0, 1), (0, 0)))
        strokes = list(api._strokes(label, origin, axis, glyphs, steps))
        api._match(api._Index({layer: lines}), layer, strokes, _identity)


def test_each_segment_matches_an_actual_interval_not_just_a_bbox(api):
    # The same extrema and nominal SHX Rect do not imply the same strokes.
    p, q, r, s = (12.0, 12.0), (24.0, 12.0), (24.0, 24.0), (12.0, 24.0)
    expected = [[p, r], [s, q]]
    observed = {"NET": [(p, s), (q, r)]}
    with pytest.raises(ValueError):
        api._match(api._Index(observed), "NET", expected, _identity)
