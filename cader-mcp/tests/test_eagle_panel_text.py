"""Synthetic two-panel records only. No font, project or CAD invocation."""

import importlib
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
from io import BytesIO, StringIO
from pathlib import Path

import pytest


@pytest.fixture(scope="module")
def api():
    pytest.importorskip("ezdxf")
    with pytest.MonkeyPatch.context() as patch:
        patch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
        yield importlib.import_module("eagle_panel_text")


def _synthetic(api, holdout):
    import ezdxf

    from cader_mcp.native_truncation import _rows

    doc = ezdxf.new("R2018", units=4)
    doc.entitydb.handles.reset("9000" if holdout else "5000")
    for layer in ("REF", "NET", "PINS", "NOTES", "DEVICE"):
        doc.layers.new(layer, dxfattribs={"lineweight": 25})
    space = doc.modelspace()
    links, blocks, roles, labels = {}, {}, {}, []
    contexts = [(0, 1), (0, -1), (90, 1), (180, 1), (270, 1), (270, -1)]
    delta = 4000 if holdout else 0
    if holdout:
        contexts.reverse()
    for i, (turn, sign) in enumerate(contexts):
        block = doc.blocks.new(f"Example_{i}")
        blocks[turn, sign] = block
        block.add_line((0, 0), (1, 2))
        location = (200 + i * 50 + delta, 600 + i * 20)
        ref = space.add_blockref(
            block.name,
            location,
            dxfattribs={"layer": "DEVICE", "rotation": turn, "xscale": sign},
        )
        ref.add_attrib(
            "REF",
            f"Frame_{i}",
            location,
            dxfattribs={"layer": "REF", "flags": 1, "height": 1},
        )
        links[block.name] = ref.dxf.handle

    def label(index):
        first = (50 + 4 * index + delta, 3.0 * index + 5.0)
        caption = f"L{index:03}"
        member = space
        layer, role = "REF", "NAME"
        flags, height = 0, 1.0
        x, y = first
        if index < 17:
            height = 1 + index / 10
            if index < 14 and holdout:
                caption = f"R{index:03}"
            if index >= 10:
                member = blocks[0, 1]
                layer = role = "NOTES"
            mode = (0, 0)
        elif index < 92:
            mode = (2, 0)
            x -= 2 + index / 100
        elif index < 96:
            mode = (1, 2)
            x -= 1
            y -= 0.5
        elif index < 98:
            mode = (1, 0)
            member = blocks[0, 1]
            layer = role = "NOTES"
            x -= 1
        else:
            mode = (1, 2)
            member = blocks[0, -1] if index == 98 else blocks[180, 1]
            layer, role = "PINS", "pin"
            flags = 2 if index == 98 else 6
            x += 1
            y += -0.5 if index == 98 else 0.5
        vertical = 17 <= index < 39
        if vertical:
            x, y = first[0], first[1] - (first[0] - x)
        fields = {
            "layer": layer,
            "height": height,
            "width": 0.81,
            "rotation": 90 if vertical else 0,
            "insert": first,
            "halign": mode[0],
            "valign": mode[1],
            "text_generation_flag": flags,
        }
        if index < 10 or index >= 17:
            fields["align_point"] = first
        item = member.add_text(caption, dxfattribs=fields)
        roles[item.dxf.handle] = role
        labels.append((item, (x, y)))

    for i in reversed(range(119)) if holdout else range(119):
        label(i)
    stream = StringIO()
    doc.write(stream)
    source = list(api.chain._text_rows(stream.getvalue().encode()))
    for item, moved in labels:
        if item.dxf.halign == 0:
            item.dxf.discard("align_point")
        else:
            item.dxf.insert = moved
    output = BytesIO()
    doc.write(output, fmt="bin")
    after = list(_rows(output.getvalue()))
    # Recreate only the known native record conventions for these controls.
    for row in after:
        kind = row[0][1]
        if row[:2] == [(0, "TABLE"), (2, "BLOCK_RECORD")]:
            row[5] = (70, 6)
        elif row[:2] == [(0, "TABLE"), (2, "DIMSTYLE")]:
            row[7:] = [(71, 0)]
        elif kind == "BLOCK_RECORD" and dict(row)[2] in links:
            row[7:7] = [(102, "{BLKREFS"), (331, links[dict(row)[2]]), (102, "}")]
        elif kind == "INSERT":
            parent = dict(row)[5]
        elif kind in ("ATTRIB", "SEQEND"):
            row[2] = (330, parent)
            if kind == "ATTRIB":
                row[12:] = [(280, 0), row[12], row[13], (280, 0)]
    after[-1:-1] = [[(0, "SECTION"), (2, "ACDSDATA"), (70, 2), (71, 8)], [(0, "ENDSEC")]]
    return source, after, roles


def _pack(api, data):
    from ezdxf.lldxf import types

    from cader_mcp.native_snapshot_bytes import _encoded

    before, after, roles = data
    a = "".join(f"{k:3d}\n{v}\n" for r in before for k, v in r).encode()
    b = b"AutoCAD Binary DXF\r\n\x1a\0" + b"".join(_encoded(r, types) for r in after)
    return api.Panel(a, b, sha256(a).hexdigest(), sha256(b).hexdigest(), roles.copy())


@pytest.fixture(scope="module")
def originals(api):
    return _synthetic(api, False), _synthetic(api, True)


@pytest.fixture
def samples(originals):
    return deepcopy(originals)


def _row(data, caption, index=1):
    return next(r for r in data[index] if r[0][1] == "TEXT" and (1, caption) in r)


def _set(row, code, value):
    row[next(i for i, (k, _) in enumerate(row) if k == code)] = (code, value)


def _reject(api, a, b=None):
    with pytest.raises(ValueError, match="^unverified panel text$") as caught:
        if b is None:
            api.inspect(**vars(a))
        else:
            api.compare(a, b)
    assert caught.value.__suppress_context__


def test_measure_then_transfer_without_disclosing_text_or_positions(api, samples):
    a, b = (_pack(api, r) for r in samples)
    expected = {
        "texts": 119,
        "left_keys": 17,
        "left_omitted_11": 10,
        "derived_keys": 102,
        "contexts": 6,
        "glyph_width_verified": False,
        "shared_bias_excluded": False,
        "write_authorized": False,
        "engineering_verified": False,
    }
    assert api.inspect(**vars(a)) == api.inspect(**vars(b)) == expected
    assert (
        api.compare(a, b)
        == api.compare(b, a)
        == {
            **expected,
            "transferred_keys": 102,
            "left_alternate_texts": 14,
        }
    )
    assert "L017" not in repr(a)
    _reject(api, a, a)
    _reject(api, replace(a, native=b.native, native_sha256=b.native_sha256))


@pytest.mark.parametrize("side", [0, 1])
@pytest.mark.parametrize(
    "fault",
    [
        "missing",
        "reorder",
        "duplicate_id",
        "duplicate_code",
        "owner",
        "angle",
        "text",
        "style",
        "font",
        "width",
        "height",
        "off_layer",
        "hidden_axis",
        "layer",
        "alignment",
        "mask",
        "wrong_class",
        "hidden",
        "z",
        "lost_11",
        "partial_11",
        "extra_11",
        "anchor",
        "left_anchor",
        "axis",
        "block_origin",
        "turn",
        "scale",
        "metadata",
        "child",
        "nonorthogonal",
        "world_shift",
    ],
)
def test_raw_record_tampering_with_refreshed_digest(api, samples, side, fault):
    pair = samples[0]
    rows = pair[side]
    row = _row(pair, "L017", side)

    def get(kind, predicate=lambda _: True):
        return next(r for r in rows if r[0][1] == kind and predicate(dict(r)))

    match fault:
        case "missing":
            rows.remove(row)
        case "reorder":
            i, j = rows.index(row), rows.index(_row(pair, "L018", side))
            rows[i], rows[j] = rows[j], rows[i]
        case "duplicate_id":
            _set(row, 5, dict(_row(pair, "L018", side))[5])
        case "duplicate_code":
            row.insert(8, row[6])
        case "owner":
            _set(row, 330, dict(_row(pair, "L098", side))[330])
        case "angle":
            _set(row, 50, 180.0)
        case "text":
            _set(row, 1, "X017")
        case "style":
            row.insert(11, (7, "Standard"))
        case "font":
            _set(get("STYLE"), 3, "alternate")
        case "width":
            _set(row, 41, 0.8)
        case "height":
            _set(row, 40, 1.0000001)
        case "off_layer":
            _set(get("LAYER", lambda d: d[2] == "PINS"), 62, -7)
        case "hidden_axis":
            _set(get("LAYER", lambda d: d[2] == "0"), 70, 1)
        case "layer":
            _set(row, 8, "NOTES")
        case "alignment":
            _set(row, 72, 1)
        case "mask":
            _set(_row(pair, "L098", side), 71, 6)
        case "wrong_class":
            row[-1] = 100, "AcDbAttribute"
        case "hidden":
            row.insert(4, (60, 1))
        case "z":
            _set(row, 31, 1e-12)
        case "lost_11":
            del row[-4:-1]
        case "partial_11":
            del row[-2]
        case "extra_11":
            _row(pair, "L011", side)[-1:-1] = [(11, 94.0), (21, 38.0), (31, 0.0)]
        case "anchor":
            _set(row, 11, 140.0)
        case "left_anchor":
            _set(_row(pair, "L011", side), 20, 1.0)
        case "axis":
            _set(get("LINE"), 21, 1.0)
        case "block_origin":
            _set(get("BLOCK", lambda d: not d[2].startswith("*")), 10, 1.0)
        case "turn":
            _set(get("INSERT", lambda d: 50 in d), 50, 45.0)
        case "scale":
            _set(get("INSERT", lambda d: 41 in d), 41, 1.0)
        case "metadata":
            _set(get("ATTRIB"), 70, 0)
        case "child":
            _set(get("SEQEND"), 330, "AABB")
        case "nonorthogonal":
            _set(row, 10, 75.0)
        case "world_shift":
            _set(get("INSERT"), 10, 501.0)
    _reject(api, _pack(api, pair))


@pytest.mark.parametrize(
    "fault",
    ["digest", "truncated", "appended", "wrong_type", "empty_roles", "misbound_role", "extra_role"],
)
def test_source_contract_fails_closed(api, samples, fault):
    panel = _pack(api, samples[0])
    match fault:
        case "digest":
            panel = replace(panel, source_sha256=panel.native_sha256)
        case "truncated":
            raw = panel.native[:-6]
            panel = replace(panel, native=raw, native_sha256=sha256(raw).hexdigest())
        case "appended":
            raw = panel.source + b"  0\nEOF\n"
            panel = replace(panel, source=raw, source_sha256=sha256(raw).hexdigest())
        case "wrong_type":
            panel = replace(panel, source=bytearray(panel.source))
        case "empty_roles":
            panel = replace(panel, roles={})
        case "misbound_role":
            panel.roles[dict(_row(samples[0], "L017"))[5]] = "pin"
        case "extra_role":
            panel.roles["AAFFFF"] = "NAME"
    _reject(api, panel)


@pytest.mark.parametrize(
    "fault",
    [
        "changed_word",
        "changed_role",
        "height",
        "left_word",
        "same_length_swap",
        "coincident",
        "wrong_step",
        "vertical_step",
        "shared_id",
    ],
)
def test_individually_consistent_panels_can_disagree(api, samples, fault):
    a, b = samples
    match fault:
        case "changed_word":
            for i in (0, 1):
                _set(_row(b, "L017", i), 1, "Z017")
        case "changed_role":
            b[2][dict(_row(b, "L017"))[5]] = "VALUE"
        case "height":
            for i in (0, 1):
                _set(_row(b, "L017", i), 40, 1.1)
        case "left_word":
            for i in (0, 1):
                _set(_row(b, "R001", i), 1, "L001")
        case "same_length_swap":
            for i in (0, 1):
                one, two = _row(b, "L017", i), _row(b, "L018", i)
                _set(one, 1, "L018")
                _set(two, 1, "L017")
        case "coincident":
            for i in (0, 1):
                row = _row(b, "L017", i)
                other = dict(_row(a, "L017", i))
                for tag in (10, 20, 11, 21):
                    _set(row, tag, other[tag])
        case "wrong_step" | "vertical_step":
            word, tag = ("L017", 20) if fault == "vertical_step" else ("L042", 10)
            row = _row(b, word)
            _set(row, tag, dict(row)[tag] - 0.000001)
        case "shared_id":
            handle = dict(_row(a, "L017"))[5]
            b[2][handle] = b[2].pop(dict(_row(b, "L017"))[5])
            for i in (0, 1):
                _set(_row(b, "L017", i), 5, handle)
    first, second = _pack(api, a), _pack(api, b)
    assert api.inspect(**vars(first)) == api.inspect(**vars(second))
    _reject(api, first, second)


@pytest.mark.parametrize(
    "fault",
    [
        "nonredundant_source",
        "left_retained",
        "first_point_unchanged",
        "duplicate_complete_key",
        "duplicate_left_role",
        "duplicate_position",
        "flipped_in_both",
        "out_of_scope_role",
        "different_chain_stage",
    ],
)
def test_unsupported_or_ambiguous_observations(api, samples, fault):
    data = samples[0]
    source, native, _ = data
    match fault:
        case "nonredundant_source":
            _set(_row(data, "L002", 0), 11, "58.00000000000001")
        case "left_retained":
            _row(data, "L002")[-1:-1] = [(11, 58.0), (21, 11.0), (31, 0.0)]
        case "first_point_unchanged":
            row = _row(data, "L017")
            _set(row, 20, dict(row)[21])
        case "duplicate_complete_key":
            for i in (0, 1):
                _set(_row(data, "L018", i), 1, "L017")
        case "duplicate_left_role":
            for i in (0, 1):
                _set(_row(data, "L002", i), 40, 1.0)
        case "duplicate_position":
            for i in (0, 1):
                target = _row(data, "L018", i)
                origin = dict(_row(data, "L017", i))
                for k in (10, 20, 11, 21):
                    _set(target, k, origin[k])
        case "flipped_in_both":
            for i in (0, 1):
                _set(_row(data, "L098", i), 71, 6)
        case "out_of_scope_role":
            for i in (0, 1):
                _set(_row(data, "L017", i), 50, 270.0)
        case "different_chain_stage":
            for rows in (source, native):
                item = next(r for r in rows if r[0][1] == "INSERT")
                attr = next(r for r in rows if r[0][1] == "ATTRIB")
                end = next(r for r in rows if r[0][1] == "SEQEND")
                _set(attr, 330, dict(item)[5])
                _set(end, 330, dict(item)[330])
    _reject(api, _pack(api, data))


def test_consistent_bias_is_not_verified_font_width(api, samples):
    for sample in samples:
        caption = _row(sample, "L042")
        _set(caption, 10, dict(caption)[10] - 0.125)
    report = api.compare(*(_pack(api, x) for x in samples))
    assert report["transferred_keys"] == 102
    assert report["glyph_width_verified"] is report["shared_bias_excluded"] is False


def test_two_equal_offsets_can_both_disagree_with_the_font(api, samples, monkeypatch):
    advance = importlib.import_module("eagle_text_advance")
    # Move-only 6-unit symbols. The legacy suite separately tests SHX parsing.
    monkeypatch.setattr(advance, "_advances", lambda *_: dict.fromkeys("L0123456789", 6))

    def measure(panel):
        return advance.inspect(**vars(panel), font=b"fixture", font_sha256="fixture")

    for sample in samples:
        for row in sample[1]:
            if row[0] != (0, "TEXT"):
                continue
            d = dict(row)
            if not d.get(72):
                continue
            # Each four-character string has 24 units of advance, less the
            # fixed end correction. Height is 1, width factor 0.81.
            delta = 2.97 if d[72] == 2 else 1.485
            axis = 20 if d.get(50) == 90 else 10
            sign = 1 if d.get(71, 0) & 2 else -1
            _set(row, axis, d[axis + 1] + sign * delta)
    a, b = (_pack(api, r) for r in samples)
    original = api.compare(a, b)
    assert measure(a)["checked_displacements"] == measure(b)["checked_displacements"] == 102
    for sample in samples:
        target = _row(sample, "L017")
        _set(target, 20, dict(target)[20] + 0.01)
    changed = [_pack(api, r) for r in samples]
    assert api.compare(*changed) == original
    for panel in changed:
        with pytest.raises(ValueError, match="^unverified TEXT advance$"):
            measure(panel)
