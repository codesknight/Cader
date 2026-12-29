"""Synthetic text records. No AutoCAD, rendering, files or project credentials."""

import importlib
from copy import deepcopy
from hashlib import sha256
from io import BytesIO, StringIO
from math import inf, nextafter
from pathlib import Path
from struct import pack

import pytest


@pytest.fixture(scope="module")
def api():
    pytest.importorskip("ezdxf")
    with pytest.MonkeyPatch.context() as patch:
        patch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
        yield importlib.import_module("eagle_native_text")


@pytest.fixture(scope="module")
def baseline(api):
    import ezdxf

    from cader_mcp.native_truncation import _rows

    doc = ezdxf.new("R2018", units=4)
    for layer in ("PINS", "REF", "NET", "NOTES"):
        doc.layers.add(layer)
    ms = doc.modelspace()
    block = doc.blocks.new("Example")

    def add(space, layer, caption, **fields):
        return space.add_text(
            caption,
            dxfattribs=dict(layer=layer, height=1.0, width=0.81, insert=(10.0, 20.0), **fields),
        )

    add(ms, "REF", "Implicit")
    p = (10.0, 20.0)
    note = add(ms, "NOTES", "Label", align_point=p)
    net = add(ms, "NET", "Net", align_point=p)
    flat = add(ms, "REF", "AB", align_point=p, halign=1)
    up = add(ms, "REF", "CD", align_point=p, halign=1, rotation=90.0)
    pin = add(block, "PINS", "K", align_point=p, halign=1, valign=2, text_generation_flag=6)
    source = StringIO()
    doc.write(source)
    before = list(api.chain._text_rows(source.getvalue().encode()))

    # Independently set nominal native points, never call a placement helper.
    for item in (net, note):
        item.dxf.discard("align_point")
    flat.dxf.insert = (9.325, 20.0)
    up.dxf.insert = (10.0, 19.325)
    pin.dxf.insert = (10.135, 20.5)
    binary = BytesIO()
    doc.write(binary, fmt="bin")
    after = list(_rows(binary.getvalue()))
    # The CAD table counts and ACDSDATA framing differ from the ezdxf writer.
    for row in after:
        if row[:2] == [(0, "TABLE"), (2, "BLOCK_RECORD")]:
            row[5] = (70, 1)
        if row[:2] == [(0, "TABLE"), (2, "DIMSTYLE")]:
            row[7:] = [(71, 0)]
    after[-1:-1] = [[(0, "SECTION"), (2, "ACDSDATA"), (70, 2), (71, 8)], [(0, "ENDSEC")]]
    return before, after


@pytest.fixture
def pair(baseline):
    return deepcopy(baseline)


def _bytes(source, native):
    from ezdxf.lldxf import types

    from cader_mcp.native_snapshot_bytes import _encoded

    a = "".join(f"{k:3d}\n{v}\n" for row in source for k, v in row).encode()
    b = b"AutoCAD Binary DXF\r\n\x1a\0" + b"".join(_encoded(r, types) for r in native)
    return a, b


def _text(rows, caption):
    return next(row for row in rows if row[0] == (0, "TEXT") and (1, caption) in row)


def _set(row, code, value):
    pos = next(i for i, (k, _) in enumerate(row) if k == code)
    row[pos] = code, value


def _decline(api, source, native):
    with pytest.raises(ValueError, match="^unverified native TEXT anchors$") as err:
        api.inspect(source, native)
    assert err.value.__suppress_context__


def test_raw_observations_are_anonymous_and_only_one_role_omits_11(api, pair):
    report = api.inspect(*_bytes(*pair))
    assert report == {
        "text_records": 6,
        "left_without_11": 1,
        "left_omitted_11": 2,
        "center_recomputed_10": 2,
        "other_alignments": 1,
        "effective_anchors": 6,
        "multiple_steps": 3,
        "glyph_width_verified": False,
        "write_authorized": False,
        "engineering_verified": False,
    }


def test_a_second_observed_step_cannot_authenticate_character_width(api, pair):
    original = api.inspect(*_bytes(*pair))
    _set(_text(pair[1], "AB"), 10, 9.46)  # 8 instead of 10 steps for 2 characters
    changed = api.inspect(*_bytes(*pair))
    assert changed == original and changed["glyph_width_verified"] is False


def test_identical_literal_across_turns_needs_one_consistent_step(api, pair):
    for rows in pair:
        _set(_text(rows, "CD"), 1, "AB")
    assert api.inspect(*_bytes(*pair))["center_recomputed_10"] == 2
    _set(_text(pair[1], "AB"), 10, 9.46)
    _decline(api, *_bytes(*pair))
    # A consistently different step is still not sufficient evidence.
    rotated = next(row for row in pair[1] if (1, "AB") in row and (50, 90.0) in row)
    _set(rotated, 20, 19.46)
    assert api.inspect(*_bytes(*pair))["glyph_width_verified"] is False


def test_one_representable_step_cannot_override_absolute_anchor_limit(api, pair):
    _set(_text(pair[0], "Implicit"), 10, "1e+20")
    _set(_text(pair[1], "Implicit"), 10, nextafter(1e20, inf))
    _decline(api, *_bytes(*pair))


def test_middle_left_zero_horizontal_shift_does_not_cover_an_unseen_length(api, pair):
    for rows in pair:
        row = _text(rows, "AB")
        _set(row, 8, "NET")
        row.remove(next(tag for tag in row if tag[0] == 72))
        row.append((73, 2))
    after = _text(pair[1], "AB")
    _set(after, 10, 10.0)
    _set(after, 20, 19.5)
    assert api.inspect(*_bytes(*pair))["other_alignments"] == 2
    for rows in pair:
        _set(_text(rows, "AB"), 1, "ABCDE")
    _decline(api, *_bytes(*pair))


@pytest.mark.parametrize("code", [10, 20, 40])
def test_one_adjacent_float_only(api, pair, code):
    row = _text(pair[1], "Label")
    adjacent = nextafter(dict(row)[code], inf)
    _set(row, code, adjacent)
    assert api.inspect(*_bytes(*pair))["effective_anchors"] == 6
    _set(row, code, nextafter(adjacent, inf))
    _decline(api, *_bytes(*pair))


@pytest.mark.parametrize(
    "caption,code,value",
    [
        ("AB", 10, 10.0),  # failed to recalculate
        ("AB", 10, 9.3925),  # integer grid step never observed at this length
        ("AB", 10, 9.3249999),
        ("AB", 20, 20.000001),
        ("AB", 11, 10.000001),
        ("AB", 21, 20.000001),
        ("AB", 31, 1e-16),
        ("AB", 1, "EF"),
        ("AB", 72, 2),
        ("AB", 5, "ABCDEF"),
        ("AB", 8, "NET"),
        ("AB", 330, "BEEF"),
        ("CD", 50, 180.0),
        ("CD", 20, 19.999),
        ("CD", 10, 9.325),
        ("Label", 10, 10.00000001),
        ("Label", 30, 1e-16),
        ("Label", 40, 1.00000001),
        ("Label", 41, nextafter(0.81, inf)),
        ("Implicit", 10, 10.000001),
        ("K", 71, 2),
        ("K", 73, 1),
        ("K", 20, 19.5),
    ],
)
def test_changed_native_field(api, pair, caption, code, value):
    _set(_text(pair[1], caption), code, value)
    _decline(api, *_bytes(*pair))


@pytest.mark.parametrize("side", [0, 1])
@pytest.mark.parametrize(
    "fault",
    [
        "drop",
        "reorder",
        "wrong_parent",
        "font",
        "width",
        "second_style",
        "hidden",
        "wrong_subclass",
        "duplicate",
        "partial",
        "swap",
        "unexpected_default",
        "extrusion",
        "unit",
    ],
)
def test_raw_integrity_before_loader_defaults(api, pair, side, fault):
    rows = pair[side]
    row = _text(rows, "AB")
    style = next(r for r in rows if r[0][1] == "STYLE")
    match fault:
        case "drop":
            rows.remove(row)
        case "reorder":
            i, j = rows.index(row), rows.index(_text(rows, "CD"))
            rows[i], rows[j] = rows[j], rows[i]
        case "wrong_parent":
            _set(row, 330, dict(_text(rows, "K"))[330])
        case "font":
            _set(style, 3, "other.shx")
        case "width":
            _set(style, 41, 1.1)
        case "second_style":
            row.insert(11, (7, "Standard"))
        case "hidden":
            row.insert(5, (60, 1))
        case "wrong_subclass":
            row[-1] = 100, "AcDbEntity"
        case "duplicate":
            row.insert(5, row[1])
        case "partial":
            del row[-2]
        case "swap":
            row[-4], row[-3] = row[-3], row[-4]
        case "unexpected_default":
            row.append((73, 0))
        case "extrusion":
            row.extend(((210, 0.0), (220, 0.0), (230, 1.0)))
        case "unit":
            rows[0][rows[0].index((9, "$INSUNITS")) + 1] = (70, 1)
    _decline(api, *_bytes(*pair))


@pytest.mark.parametrize(
    "fault",
    [
        "lost_center_source",
        "lost_center_reopen",
        "left_retained",
        "implicit_acquired",
        "nonredundant",
        "left_vertical",
        "left_reference",
        "center_layer",
        "mirrored_center",
        "unknown_length",
        "frozen_layer",
        "inactive_layer",
        "unsupported_font",
        "no_text",
    ],
)
def test_no_relaxation_for_symmetric_damage_or_unsupported_roles(api, pair, fault):
    before, after = pair
    match fault:
        case "lost_center_source" | "lost_center_reopen":
            del _text(before if fault == "lost_center_source" else after, "AB")[-4:-1]
        case "left_retained" | "implicit_acquired":
            caption = "Label" if fault == "left_retained" else "Implicit"
            _text(after, caption)[-1:-1] = [(11, 10.0), (21, 20.0), (31, 0.0)]
        case "nonredundant":
            _set(_text(before, "Label"), 11, "10.000000000000002")
        case "left_vertical":
            for rows in pair:
                _text(rows, "Label").insert(11, (50, 90.0))
        case "left_reference" | "center_layer":
            for rows in pair:
                if fault == "left_reference":
                    _set(_text(rows, "Label"), 8, "REF")
                else:
                    _set(_text(rows, "AB"), 8, "NET")
        case "mirrored_center":
            for rows in pair:
                _text(rows, "AB").insert(12, (71, 2))
        case "unknown_length":
            for rows in pair:
                _set(_text(rows, "AB"), 1, "ZZZZ")
        case "frozen_layer" | "inactive_layer":
            for rows in pair:
                layer = next(r for r in rows if r[0][1] == "LAYER" and (2, "REF") in r)
                if fault == "frozen_layer":
                    _set(layer, 70, 1)
                else:
                    _set(layer, 62, -7)
        case "unsupported_font":
            for rows in pair:
                _set(next(r for r in rows if r[0][1] == "STYLE"), 3, "other.shx")
        case "no_text":
            for rows in pair:
                rows[:] = [r for r in rows if r[0] != (0, "TEXT")]
    _decline(api, *_bytes(*pair))


def test_reject_incomplete_streams_and_nonfinite_values(api, pair):
    a, b = _bytes(*pair)
    for source, native in (
        (b, a),
        (a, b + b"\0"),
        (a[:-5], b),
        (a, b[:-6]),
        (a + b"  0\nEOF\n", b),
        (a, b.replace(pack("<Hd", 10, 9.325), pack("<Hd", 10, inf), 1)),
        (a.replace(b"\n10.0\n", b"\nnan\n"), b),
        (a, bytearray(b)),
    ):
        _decline(api, source, native)


@pytest.fixture(scope="module")
def advance(api):
    # api supplies the optional dependency guard and the benchmark search path.
    return importlib.import_module("eagle_text_advance")


def _font(*, width=6, omit=0, repeat=0, y=0, cap=6, fail_subshape=False):
    # Synthetic move-only unifont. It contains no copied font or glyph outlines.
    body = b"Fixture\0" + bytes((cap, 2, 2, 0, 0, 0))
    records = []
    for code in range(32, 127):
        if code == omit:
            continue
        step = 4 if code == ord("K") else width
        # Lift the pen, make a relative move and stop.
        data = bytes((0, 2, 8, step, y, 0))
        if code == 65 and fail_subshape:
            data = bytes((0, 7, 250, 0, 0))
        records.append(pack("<HH", 32 if code == repeat else code, len(data)) + data)
    return (
        b"AutoCAD-86 unifont 1.0\r\n\x1a"
        + pack("<HHH", 1 + len(records), 0, len(body))
        + body
        + b"".join(records)
    )


def _measure(advance, pair, font, **updates):
    source, native = _bytes(*pair)
    options = {
        "source_sha256": sha256(source).hexdigest(),
        "native_sha256": sha256(native).hexdigest(),
        "font": font,
        "font_sha256": sha256(font).hexdigest(),
    }
    return advance.inspect(source, native, **(options | updates))


def test_font_advance_adds_independent_horizontal_check(advance, pair):
    assert _measure(advance, pair, _font()) == {
        "text_records": 6,
        "checked_displacements": 3,
        "without_horizontal_shift": 3,
        "host_font_verified": False,
        "glyph_width_verified": False,
        "write_authorized": False,
        "engineering_verified": False,
    }


@pytest.mark.parametrize(
    "caption,code,point", [("AB", 10, 9.46), ("CD", 20, 19.46), ("K", 10, 10.27)]
)
def test_registered_step_for_different_literal_is_rejected(
    advance, api, pair, caption, code, point
):
    original = api.inspect(*_bytes(*pair))
    _set(_text(pair[1], caption), code, point)
    assert api.inspect(*_bytes(*pair)) == original
    with pytest.raises(ValueError, match="^unverified TEXT advance$"):
        _measure(advance, pair, _font())


@pytest.mark.parametrize(
    "change",
    [
        {"omit": 65},
        {"repeat": 126},
        {"cap": 7},
        {"width": 5},
        {"width": 0},
        {"y": 1},
        {"fail_subshape": True},
    ],
)
def test_no_substitute_or_font_fit(advance, pair, change):
    with pytest.raises(ValueError, match="^unverified TEXT advance$") as caught:
        _measure(advance, pair, _font(**change))
    assert caught.value.__suppress_context__


@pytest.mark.parametrize("name", ["font_sha256", "native_sha256", "source_sha256"])
def test_all_three_inputs_are_bound(advance, pair, name):
    with pytest.raises(ValueError, match="^unverified TEXT advance$"):
        _measure(advance, pair, _font(), **{name: "0" * 64})


def test_invalid_font_framing_and_wrong_role_scope(advance, pair):
    font = _font()
    for data in (font + b"\0", font[:-1], b"", b"X" + font[1:], bytearray(font)):
        with pytest.raises(ValueError, match="^unverified TEXT advance$"):
            _measure(advance, pair, data)
    with pytest.raises(ValueError, match="^unverified TEXT advance$"):
        _measure(advance, pair, font, roles={})
