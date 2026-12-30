"""Synthetic complete binary mirrors and direct plot-style ownership, no CAD or source files."""

from copy import deepcopy
from hashlib import sha256
from pathlib import Path

import pytest
from test_eagle_sheet_support import _example, _pack, _pick

from cader_mcp import native_layer_objects as objects
from cader_mcp import native_layer_roles as roles
from cader_mcp import native_member_order as members
from cader_mcp import native_snapshot_coverage as coverage


@pytest.mark.parametrize(
    "kind,tags",
    [
        ("ACDBPLACEHOLDER", []),
        ("ACDBPLACEHOLDER", [(330, "B")]),
        ("ACDBPLACEHOLDER", [(102, "{ACAD_REACTORS"), (330, "B"), (102, "}")]),
        ("MATERIAL", [(102, "{ACAD_XDICTIONARY"), (360, "C"), (102, "}"), (330, "B")]),
        ("DICTIONARY", [(102, "{ACAD_REACTORS"), (330, "B"), (102, "}"), (330, "C")]),
    ],
)
def test_reactor_reader_rejects_short_or_conflicting_headers(kind, tags):
    with pytest.raises(ValueError):
        objects._owned({"A": [(0, kind), (5, "A"), *tags]}, "A", kind)


def _object(rows, key):
    return next(r for r in rows if r[1:2] == [(5, key)])


def _folders(rows):
    head = _pick(rows, "DICTIONARY")
    top = objects._pairs(head[5:], 350)
    return [_object(rows, top[k]) for k in ("ACAD_LAYOUT", "ACAD_MATERIAL", "ACAD_PLOTSTYLENAME")]


@pytest.fixture(scope="module")
def direct():
    pytest.importorskip("ezdxf")
    with pytest.MonkeyPatch.context() as patch:
        patch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
        import eagle_sheet_support
        import native_attribute_chains as chains

        _, rows = _example(eagle_sheet_support, 2)
        # The synthetic writer supplies defaults twice. Construct the explicit
        # native text style reference required by the existing style profile.
        _pick(rows, "DIMSTYLE")[7:] = [(340, _pick(rows, "STYLE")[1][1])]
        layout = dict(_pick(rows, "BLOCK_RECORD", "*Model_Space"))[340]
        rows[-2:-2] = [
            *chains._schemas(),
            [
                (0, "ACDSRECORD"),
                (90, 0),
                (2, "AcDbDs::ID"),
                (280, 10),
                (320, layout),
                (2, "Thumbnail_Data"),
                (280, 15),
                (94, 2),
                (310, b"xy"),
            ],
        ]
        # Five extra keyed root entries in the observed physical header order.
        head = _pick(rows, "DICTIONARY")
        root = head[1][1]
        entries = objects._pairs(head[5:], 350)
        for i, name in enumerate(("A", "D", "SHEET", "X", "Y")):
            key = f"E0{i}"
            kind, marker = (
                ("XRECORD", "AcDbXrecord") if i in (0, 3) else ("DICTIONARY", "AcDbDictionary")
            )
            entries["ACAD_" + name] = key
            keys = sorted(entries)
            j = keys.index("ACAD_" + name)
            previous = _object(rows, entries[keys[j - 1]]) if j else head
            rows.insert(
                rows.index(previous) + 1,
                [
                    (0, kind),
                    (5, key),
                    (102, "{ACAD_REACTORS"),
                    (330, root),
                    (102, "}"),
                    (330, root),
                    (100, marker),
                    (280 if i in (0, 3) else 281, 1),
                ],
            )
        head[5:] = [tag for name in sorted(entries) for tag in ((3, name), (350, entries[name]))]
        marker = _pick(rows, "ACDBPLACEHOLDER")
        rows.remove(marker)
        rows.insert(rows.index(_object(rows, _folders(rows)[1][-1][1])) + 1, marker)
        _pick(rows, "INSERT").append((41, -1.0))
        return rows


def _bytes(rows):
    return _pack(([], rows))[1]


def _check(rows):
    data = _bytes(rows)
    pin = sha256(data).hexdigest()
    return roles.inspect(data, sha256=pin), coverage.inspect(data, sha256=pin)


@pytest.mark.parametrize("angle", [None, 0, 90, 180, 270])
def test_complete_model_only_mirror_without_source_claim(direct, angle):
    rows = deepcopy(direct)
    if angle is not None:
        _pick(rows, "INSERT").append((50, float(angle)))
    data = _bytes(rows)
    pin = sha256(data).hexdigest()
    assert roles._count(data, False)["status"] == "counted"
    assert coverage._summarize(data, False)["status"] == "counted"
    layer, summary = _check(rows)
    pair = coverage.compare(data, data, left_sha256=pin, right_sha256=pin)
    assert layer["owner_layer_groups"] == layer["owner_layer_ambiguous"] == 1
    assert summary["received_bytes_verified"] and summary["unresolved"] == 0
    assert pair["status"] == "compared" and pair["byte_identical"]
    for result in (layer, summary, pair):
        assert result["review_only"] is True
        assert all(
            result[k] is False
            for k in (
                "source_authenticated",
                "source_btr_state_verified",
                "target_block_verified",
                "engineering_verified",
                "write_authorized",
                "retry",
                "complete_database",
            )
        )
    # No attribute declarations. Coverage does not invent them.
    assert members.inspect(data, sha256=pin)["status"] == "refused"
    assert roles.inspect(data, sha256="0" * 64)["status"] == "refused"


def test_independent_old_expectations_and_no_mixed_ownership():
    pytest.importorskip("ezdxf")
    from test_native_witness_fields import _compare, _fixture, _packed

    rows = _fixture()
    assert _compare(rows)["status"] == "compared"
    plot = _pick(rows, "ACDBPLACEHOLDER")
    del plot[2:5]
    data = _packed(rows)
    pin = sha256(data).hexdigest()
    with pytest.raises(ValueError):
        coverage._summarize(data, False)
    for result in (
        roles.inspect(data, sha256=pin),
        coverage.inspect(data, sha256=pin),
        coverage.compare(data, data, left_sha256=pin, right_sha256=pin),
        members.inspect(data, sha256=pin),
        _compare(rows),
    ):
        assert result["status"] == "refused"
        assert not result["target_block_verified"] and not result["write_authorized"]


def test_identical_roles_cannot_substitute_a_mirrored_instance(direct):
    ordinary = deepcopy(direct)
    _pick(ordinary, "INSERT").remove((41, -1.0))
    assert _check(ordinary)[0] == _check(direct)[0]
    a, b = _bytes(ordinary), _bytes(direct)
    result = coverage.compare(
        a, b, left_sha256=sha256(a).hexdigest(), right_sha256=sha256(b).hexdigest()
    )
    assert result["status"] == "refused" and not result["write_authorized"]


@pytest.mark.parametrize("interrupted", [True, False])
def test_original_reactor_or_prefix_cannot_enable_mirror(interrupted):
    pytest.importorskip("ezdxf")
    from test_native_layer_roles import _fixture, _read

    rows = _fixture(interrupted=interrupted)
    assert _read(rows)["status"] == "counted"
    _pick(rows, "INSERT").append((41, -1.0))
    assert _read(rows)["status"] == "refused"


@pytest.mark.parametrize(
    "change",
    [
        "root_order",
        "root_physical_order",
        "root_alias",
        "root_reactor",
        "root_unkeyed",
        "foreign_child",
        "style_owner",
        "style_extra_owner",
        "style_reactor",
        "wrong_default",
        "plot_owner",
        "plot_extra",
        "plot_wrapped",
        "layout_order",
        "layout_direction",
        "layout_alias",
        "material_order",
        "material_name",
        "material_no_reactor",
        "material_reactor",
        "material_physical_order",
        "group_open",
        "child_type",
        "header_child_reactor",
        "bad_thumbnail",
        "foreign_layout_thumbnail",
        "thumbnail_short",
        "no_thumbnail",
        "wrong_units",
        "foreign_binding",
        "orphan_attribute",
        "missing_end",
        "wrong_device",
        "attribute_flags",
        "attribute_tag",
        "attribute_slot",
        "wrong_marker",
        "off_plane",
    ],
)
def test_rehashing_does_not_admit_malformed_ownership_or_profile(direct, change):
    rows = deepcopy(direct)
    top = _pick(rows, "DICTIONARY")
    layout, materials, style = _folders(rows)
    plot = _pick(rows, "ACDBPLACEHOLDER")
    material = _pick(rows, "MATERIAL")
    insert = _pick(rows, "INSERT")
    attr = _pick(rows, "ATTRIB")
    if change == "root_order":
        top[5:9] = top[7:9] + top[5:7]
    elif change in ("root_physical_order", "material_physical_order"):
        a, b = (
            (layout, materials)
            if change == "root_physical_order"
            else (material, _object(rows, materials[-1][1]))
        )
        i, j = rows.index(a), rows.index(b)
        rows[i], rows[j] = rows[j], rows[i]
    elif change == "root_alias":
        top[6] = top[8]
    elif change == "root_reactor":
        del _object(rows, top[6][1])[2:5]
    elif change == "root_unkeyed":
        del top[5:7]
    elif change == "foreign_child":
        _object(rows, top[8][1]).extend([(3, "Extra"), (350, layout[-1][1])])
    elif change == "style_owner":
        style[2] = (330, layout[1][1])
    elif change == "style_extra_owner":
        style.append(style[2])
    elif change in ("style_reactor", "plot_wrapped"):
        row = style if change == "style_reactor" else plot
        row[2:2] = [(102, "{ACAD_REACTORS"), row[2], (102, "}")]
    elif change == "wrong_default":
        style[-1] = (340, materials[-1][1])
    elif change == "plot_owner":
        plot[2] = (330, materials[1][1])
    elif change == "plot_extra":
        plot.append(plot[2])
    elif change in ("layout_order", "material_order"):
        row = layout if change == "layout_order" else materials
        row[5:9] = row[7:9] + row[5:7]
    elif change == "layout_direction":
        _object(rows, layout[-1][1])[2] = (330, materials[1][1])
    elif change == "layout_alias":
        _object(rows, layout[-1][1]).append((1, "Other"))
    elif change == "material_name":
        material[7] = (1, "Elsewhere")
    elif change == "material_no_reactor":
        del material[2:5]
    elif change == "material_reactor":
        material[3] = (330, style[1][1])
    elif change == "group_open":
        material[4] = (102, "{")
    elif change == "child_type":
        material[0] = (0, "XRECORD")
    elif change == "header_child_reactor":
        del _object(rows, "F0002")[2:5]
    elif change == "bad_thumbnail":
        _pick(rows, "ACDSSCHEMA")[1] = (90, 9)
    elif change == "foreign_layout_thumbnail":
        _pick(rows, "ACDSRECORD")[4] = (320, layout[6][1])
    elif change == "thumbnail_short":
        _pick(rows, "ACDSRECORD")[-1] = (310, b"a")
    elif change == "no_thumbnail":
        del rows[rows.index(_pick(rows, "SECTION", "ACDSDATA")) : -1]
    elif change == "wrong_units":
        rows[0][rows[0].index((9, "$INSUNITS")) + 1] = (70, 1)
    elif change == "foreign_binding":
        attr[2] = (330, insert[2][1])
    elif change == "orphan_attribute":
        rows.remove(attr)
    elif change == "missing_end":
        rows.remove(_pick(rows, "SEQEND"))
    elif change == "wrong_device":
        insert[4] = (8, "WIRE")
    elif change == "attribute_flags":
        attr[-2] = (70, 0)
    elif change == "attribute_tag":
        attr[13] = (2, "No Tag")
    elif change == "attribute_slot":
        attr[-1] = (280, 1)
    elif change == "wrong_marker":
        insert[6] = (66, 0)
    else:
        assert change == "off_plane"
        insert[10] = (30, 1.0)
    assert rows != direct
    assert all(item["status"] == "refused" for item in _check(rows))


@pytest.mark.parametrize(
    "tail",
    [
        [(41, 0.0)],
        [(41, 1.0)],
        [(41, -2.0)],
        [(41, -1.0), (50, 45.0)],
        [(41, -1.0), (50, 360.0)],
        [(41, -1.0), (42, 1.0)],
        [(41, -1.0), (41, -1.0)],
        [(50, 90.0), (41, -1.0)],
        [(41, -1.0), (50, 90.0), (50, 90.0)],
        [(41, -1.0), (210, 0.0)],
        [(41, -1.0), (70, 2)],
    ],
)
def test_unknown_scale_rotation_or_array_refused(direct, tail):
    rows = deepcopy(direct)
    _pick(rows, "INSERT")[11:] = tail
    assert all(item["status"] == "refused" for item in _check(rows))
