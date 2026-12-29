"""Synthetic panels and sheet; the font has no real character outlines."""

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
        folder = Path(__file__).resolve().parent
        patch.syspath_prepend(str(folder))
        patch.syspath_prepend(str(folder.parents[1] / "benchmark"))
        yield importlib.import_module("eagle_sheet_text")


def _fixture(api, stage):
    import ezdxf

    from cader_mcp.native_truncation import _rows

    sheet = stage == "sheet"
    doc = ezdxf.new("R2018", units=4)
    doc.entitydb.handles.reset({"A": "5000", "B": "9000", "sheet": "D000"}[stage])
    for layer in ("DEVICE", "PINS", "NOTES", "NET", "REF"):
        doc.layers.new(layer, dxfattribs={"lineweight": 25})
    model = doc.modelspace()
    blocks, links, roles, labels = {}, {}, {}, []
    frames = [(0, 1), (0, -1), (90, 1), (180, 1), (270, 1), (270, -1)]
    n = 176 if sheet else 6
    offset = {"A": 0, "B": 1, "sheet": 2}[stage]
    for i in range(n):
        block = doc.blocks.new(f"Example_{i}")
        turn, sign = frames[i % 6]
        blocks.setdefault((turn, sign), block)
        block.add_line((0, 0), (1, 2))
        pos = (400 + 2 * i, 100 + 20 * i + 250 * offset)
        ref = model.add_blockref(
            block.name,
            pos,
            dxfattribs={"layer": "DEVICE", "rotation": turn, "xscale": sign},
        )
        ref.add_attrib(
            "REF", f"Frame{i}", pos, dxfattribs={"layer": "REF", "flags": 1, "height": 1}
        )
        links[block.name] = ref.dxf.handle
    if sheet:
        for i in range(333):
            model.add_line((i, 0), (i, 1))
        for i in range(85):
            model.add_circle((i, 0), 0.2)

    # Many LEFT occurrences per role. Only the first and last are sampled.
    left = [30, 20, 14, 60, 60, 36, 5, 1, 1, 1, 2, 3, 73, 102, 2, 2, 4]
    extra = {17: 4, 18: 2, 19: 2, 20: 2, 21: 1, 39: 1, 40: 1, 41: 1, 42: 2, 43: 2, 44: 5, 45: 7}
    for i in reversed(range(119)) if stage == "B" else range(119):
        count = left[i] if i < 17 else 1 + extra.get(i, 0)
        selected = [count - 1 if stage == "B" else 0]
        for j in range(count) if sheet else selected:
            caption = f"C{i:03}"
            space = model
            layer, role = "REF", "NAME"
            flags, height = 0, 1.0
            angle = 90 if i < 3 or 17 <= i < 39 else 0
            if i < 17:
                align = (0, 0)
                height = 1 + i / 10
                if j:
                    caption = f"E{i:03}" if j == count - 1 else f"R{i:03}"
                if i >= 10:
                    layer = role = "NOTES"
                if i >= 12:
                    space = blocks[0, 1]
            elif i < 92:
                align = (2, 0)
            elif i < 117:
                align = (1, 2)
                if i >= 94:
                    space = blocks[0, -1] if i == 94 else blocks[180, 1]
                    flags = 2 if i == 94 else 6
                    layer, role = "PINS", "pin"
            else:
                align = (1, 0)
                space = blocks[0, 1]
                layer = role = "NOTES"
            x, y = 10 + len(labels) / 4, 4 + offset
            fields = {
                "layer": layer,
                "height": height,
                "width": 0.81,
                "rotation": angle,
                "insert": (x, y),
                "halign": align[0],
                "valign": align[1],
                "text_generation_flag": flags,
            }
            if i < 10 or i >= 17:
                fields["align_point"] = (x, y)
            label = space.add_text(caption, dxfattribs=fields)
            roles[label.dxf.handle] = role
            # Four move-only symbols give 24 units, then the fixed correction.
            along = (1 if flags & 2 else -1) * 1.485 * align[0]
            rise = (1 if flags & 4 else -1) * 0.25 * align[1]
            dx, dy = (-rise, along) if angle else (along, rise)
            labels.append((label, (x + dx, y + dy)))

    source = StringIO()
    doc.write(source)
    before = list(api.chain._text_rows(source.getvalue().encode()))
    for label, moved in labels:
        if label.dxf.halign:
            label.dxf.insert = moved
        else:
            label.dxf.discard("align_point")
    binary = BytesIO()
    doc.write(binary, fmt="bin")
    after = list(_rows(binary.getvalue()))
    for row in after:
        kind = row[0][1]
        if row[:2] == [(0, "TABLE"), (2, "BLOCK_RECORD")]:
            row[5] = (70, n)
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
    return before, after, roles


@pytest.fixture(scope="module")
def records(api):
    return {stage: _fixture(api, stage) for stage in ("A", "B", "sheet")}


def _pack(api, data):
    return importlib.import_module("test_eagle_panel_text")._pack(api.panels, data)


@pytest.fixture(scope="module")
def inputs(api, records):
    font = importlib.import_module("test_eagle_native_text")._font()
    return {
        **vars(_pack(api, records["sheet"])),
        "a": _pack(api, records["A"]),
        "b": _pack(api, records["B"]),
        "font": font,
        "font_sha256": sha256(font).hexdigest(),
    }


def test_all_548_occurrences_checked_against_both_panels_and_font(api, inputs):
    assert api.inspect(**inputs) == {
        "texts": 548,
        "model_texts": 340,
        "block_texts": 208,
        "left": 416,
        "left_omitted_11": 228,
        "left_keys": 17,
        "derived": 132,
        "derived_keys": 102,
        "repeated": 30,
        "font_checks": 132,
        "contexts": 6,
        "host_font_verified": False,
        "glyph_width_verified": False,
        "engineering_verified": False,
        "write_authorized": False,
    }


def _decline(api, options):
    with pytest.raises(ValueError, match="^unverified sheet text$") as error:
        api.inspect(**options)
    assert error.value.__suppress_context__


@pytest.mark.parametrize(
    "fault",
    [
        "source_sha256",
        "native_sha256",
        "font_sha256",
        "a",
        "b",
        "source_type",
        "roles",
        "font_type",
        "wrong_font",
        "extra_eof",
        "short_read",
        "double_a",
        "reversed_control",
        "wrong_pair",
        "single_panel_only",
        "ab_mismatch",
    ],
)
def test_requires_every_bound_byte_source(api, inputs, fault):
    changed = inputs.copy()
    match fault:
        case "source_sha256" | "native_sha256" | "font_sha256":
            changed[fault] = "0" * 64
        case "a" | "b":
            changed[fault] = replace(changed[fault], native_sha256="0" * 64)
        case "source_type":
            changed["source"] = bytearray(inputs["source"])
        case "roles":
            changed["roles"] = {**inputs["roles"], "BAD": "NAME"}
        case "font_type":
            changed["font"] = bytearray(inputs["font"])
        case "wrong_font":
            font = importlib.import_module("test_eagle_native_text")._font(width=5)
            changed.update(font=font, font_sha256=sha256(font).hexdigest())
        case "extra_eof":
            source = inputs["source"] + b"  0\nEOF\n"
            changed.update(source=source, source_sha256=sha256(source).hexdigest())
        case "short_read":
            data = inputs["native"][:-6]
            changed.update(native=data, native_sha256=sha256(data).hexdigest())
        case "double_a":
            changed["b"] = inputs["a"]
        case "reversed_control":
            changed["a"], changed["b"] = inputs["b"], inputs["a"]
        case "wrong_pair":
            changed.update(native=inputs["a"].native, native_sha256=inputs["a"].native_sha256)
        case "single_panel_only":
            changed["b"] = None
        case "ab_mismatch":
            changed["a"] = replace(inputs["a"], roles=inputs["b"].roles)
    _decline(api, changed)


@pytest.fixture(scope="module")
def baseline(api, inputs):
    advances = importlib.import_module("eagle_text_advance")._advances(
        inputs["font"], inputs["font_sha256"]
    )
    controls = api._panels(inputs["a"], inputs["b"], advances)
    source = api.chain._ascii_sections(inputs["source"])
    native = api.chain._binary_sections(inputs["native"], inputs["native_sha256"])
    return source, native, inputs["roles"], controls, advances


@pytest.fixture
def rows(baseline):
    def copy_sections(sections):
        return {name: [row.copy() for row in records] for name, records in sections.items()}

    source, native, roles, controls, advances = baseline
    return (
        copy_sections(source),
        copy_sections(native),
        roles.copy(),
        [c.copy() for c in controls],
        advances.copy(),
    )


def _set(row, k, v):
    i = next(i for i, (code, _) in enumerate(row) if code == k)
    row[i] = (k, v)


def _label(sections, string, number=0):
    return [
        row
        for key in ("ENTITIES", "BLOCKS")
        for row in sections[key]
        if row[0][1] == "TEXT" and (1, string) in row
    ][number]


@pytest.mark.parametrize(
    "fault",
    [
        "nonfirst_literal",
        "nonfirst_offset",
        "nonfirst_role",
        "nonfirst_flags",
        "nonfirst_world_collision",
        "nonfirst_height",
        "nonfirst_direction",
        "same_length",
        "redistributed_repeats",
        "redistributed_left_vertical",
        "missing_key",
        "missing_read",
        "duplicate_11",
        "wrong_11",
        "wrong_31",
        "bad_mask",
        "left_11",
        "wrong_left_point",
        "intermediate_left_word",
        "first_left_word",
        "last_left_word",
        "manual_default",
        "duplicate_handle",
        "role_alias",
        "block_target",
        "base",
        "translate",
        "scale",
        "unregistered_turn",
        "layer_off",
        "font_name",
        "font_size",
        "other_left",
        "paper",
        "extra_member",
        "wrong_330",
        "outside_model",
        "arbitrary_group",
        "unregistered_width",
    ],
)
def test_no_omission_or_generalization_from_counts(api, rows, fault):
    source, native, roles, controls, advances = rows
    # This is the middle of five observations for one complete key.
    repeated = _label(native, "C017", 2)
    before = _label(source, "C017", 2)
    assert len([1 for r in native["ENTITIES"] if (1, "C017") in r]) == 5
    match fault:
        case "nonfirst_literal":
            _set(repeated, 1, "Z017")
        case "nonfirst_offset":
            _set(repeated, 20, dict(repeated)[20] + 0.01)
        case "nonfirst_role":
            roles[dict(before)[5]] = "VALUE"
        case "nonfirst_flags":
            repeated.insert(13, (71, 2))
        case "nonfirst_world_collision":
            for sections, row in ((source, before), (native, repeated)):
                first = dict(_label(sections, "C017"))
                for code in (10, 20, 11, 21):
                    _set(row, code, first[code])
        case "nonfirst_height":
            _set(repeated, 40, 1.00001)
        case "nonfirst_direction":
            _set(repeated, 50, 180.0)
        case "same_length":
            for row in before, repeated:
                _set(row, 1, "D017")
        case "redistributed_repeats":
            # Both remain legal controls, and the same number of observations,
            # unique keys and singletons remain, but sizes 5+3 become 4+4.
            for row in before, repeated:
                _set(row, 1, "C018")
        case "redistributed_left_vertical":
            for part in source, native:
                row = _label(part, "R000", 1)
                items = part["ENTITIES"]
                items.remove(row)
                row.remove(next(tag for tag in row if tag[0] == 50))
                _set(row, 40, "1.3" if part is source else 1.3)
                items.insert(items.index(_label(part, "R003", 1)), row)
        case "missing_key":
            key = next(k for k in controls[1] if k.literal == "C017")
            del controls[1][key]
        case "missing_read":
            native["ENTITIES"].remove(repeated)
        case "duplicate_11":
            repeated.insert(-1, (11, dict(repeated)[11]))
        case "wrong_11":
            _set(repeated, 11, dict(repeated)[11] + 1e-9)
        case "wrong_31":
            _set(repeated, 31, 1e-17)
        case "bad_mask":
            _set(_label(native, "C094"), 71, 6)
        case "left_11":
            left = _label(native, "C000")
            left[-1:-1] = [(11, dict(left)[10]), (21, dict(left)[20]), (31, 0.0)]
        case "wrong_left_point":
            left = _label(source, "C000")
            _set(left, 11, "123.0")
        case "intermediate_left_word":
            _set(_label(native, "R000", 2), 1, "Z000")
        case "first_left_word" | "last_left_word":
            caption = "C000" if fault == "first_left_word" else "E000"
            for part in source, native:
                _set(_label(part, caption), 1, "Z000")
        case "manual_default":
            repeated.append((73, 0))
        case "duplicate_handle":
            _set(repeated, 5, dict(_label(native, "C017"))[5])
        case "role_alias":
            roles[dict(before)[5]] = "pin"
        case "block_target":
            row = _label(native, "C094")
            _set(row, 330, dict(_label(native, "C095"))[330])
        case "base":
            row = next(
                r for r in native["BLOCKS"] if r[0][1] == "BLOCK" and not dict(r)[2].startswith("*")
            )
            _set(row, 10, 0.01)
        case "translate" | "scale" | "unregistered_turn":
            code, value = {
                "translate": (10, 123.0),
                "scale": (41, 1.5),
                "unregistered_turn": (50, 45.0),
            }[fault]
            row = next(r for r in native["ENTITIES"] if r[0][1] == "INSERT" and code in dict(r))
            _set(row, code, value)
        case "layer_off":
            layer = next(r for r in native["TABLES"] if r[0][1] == "LAYER" and (2, "REF") in r)
            _set(layer, 62, -7)
        case "font_name" | "font_size":
            style = next(r for r in native["TABLES"] if r[0][1] == "STYLE")
            if fault == "font_name":
                _set(style, 3, "other")
            else:
                _set(style, 40, 1.0)
        case "other_left":
            for part, new in ((source, "1.2"), (native, 1.2)):
                _set(_label(part, "C001"), 40, new)
        case "paper":
            paper = next(
                r
                for r in native["TABLES"]
                if r[0][1] == "BLOCK_RECORD" and dict(r)[2].upper() == "*PAPER_SPACE"
            )
            _set(repeated, 330, dict(paper)[5])
        case "extra_member":
            native["OBJECTS"].append(repeated)
        case "wrong_330":
            child = next(r for r in native["ENTITIES"] if r[0][1] == "SEQEND")
            _set(child, 330, dict(repeated)[330])
        case "outside_model":
            _set(repeated, 330, dict(_label(native, "C094"))[330])
        case "arbitrary_group":
            repeated.insert(8, (210, 1.0))
        case "unregistered_width":
            advances["C"] += 1
    with pytest.raises(ValueError):
        api._review(*rows)


def test_two_nonfirst_offsets_must_agree_with_each_other(api, rows):
    # Both are individually within tolerance of the first, A, B and the
    # synthetic font, but the two extremes are farther than 1e-12 apart.
    native = rows[1]
    for i, delta in ((1, 7e-13), (2, -7e-13)):
        row = _label(native, "C017", i)
        _set(row, 20, dict(row)[20] + delta)
        if i == 1:
            assert api._review(*rows)["repeated"] == 30
    with pytest.raises(ValueError):
        api._review(*rows)


@pytest.mark.parametrize("label", ["A", "B", "both"])
def test_common_panel_error_rejected_before_sheet_transfer(api, inputs, records, label):
    changed = inputs.copy()
    for stage in "AB" if label == "both" else label:
        data = deepcopy(records[stage])
        target = next(row for row in data[1] if (1, "C017") in row)
        _set(target, 20, dict(target)[20] + (0.01 if label == "both" else 1e-10))
        changed[stage.lower()] = _pack(api, data)
    # These controls pass cross-panel tolerance. Independent font readings
    # reject the changed observations even when the two controls agree.
    assert api.panels.compare(changed["a"], changed["b"])["transferred_keys"] == 102
    _decline(api, changed)
