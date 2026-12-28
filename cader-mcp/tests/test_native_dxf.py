"""Native DXF data with pure in-memory geometry. No live CAD or model."""

import hashlib
import io
import json

import pytest

from cader_mcp.native_dxf import describe, native_copy, write_verified

ezdxf = pytest.importorskip("ezdxf")


def plan():
    from ezdxf.enums import TextEntityAlignment

    d = ezdxf.new("R2018")
    d.layers.new("wire", dxfattribs={"color": 3})
    d.styles.new("cjk", dxfattribs={"font": "txt.shx", "bigfont": "hztxt.shx", "width": 0.8})
    d.appids.add("EXAMPLE")
    b = d.blocks.new("K", base_point=(5, 0))
    b.add_line((5, 0), (7, 0))
    b.add_attdef("REF", (5, 1), text="DEFAULT")
    sub = d.blocks.new("pair")
    sub.add_blockref("K", (20, 20))
    m = d.modelspace()
    i = m.add_blockref("K", (12.25, 14), dxfattribs={"rotation": 90, "xscale": 2, "yscale": 3})
    i.add_attrib("REF", "K1", (12.25, 15))
    t = m.add_text("走线", dxfattribs={"height": 1.2, "rotation": 90, "style": "cjk"})
    t.set_placement((20, 30), align=TextEntityAlignment.MIDDLE_CENTER)
    m.add_mtext(r"{\W0.7;R3}\P测试").set_location((10, 2))
    m.add_mtext("plain")
    line = m.add_line((1.25, 3.75, 9), (5, 6, 10), dxfattribs={"layer": "wire"})
    line.set_xdata("EXAMPLE", [(1000, "meta")])
    m.add_lwpolyline([(2, 2, 0.5, 0.3, 1), (3, 3, 0, 0, 0)])
    m.add_polyline2d([(0, 0), (1, 1)])
    m.add_spline([(1, 1), (2, 3), (3, 2), (4, 0)])
    m.add_arc((8, 9), 4, 10, 20)
    m.add_circle((2, 3, 4), 5, dxfattribs={"extrusion": (0, 0, -1)})
    m.add_hatch().paths.add_polyline_path([(1, 1), (5, 1), (5, 6)], is_closed=True)
    d.layouts.new("Sheet").add_text("cad")
    return d


def row(data, kind):
    return next(t for t in data["entities"] if t["type"] == kind and t["layout"] == "Model")


def test_describe_symbols_layouts_coordinates_and_linked_text():
    from ezdxf.math import Matrix44

    data = describe(plan())
    json.dumps(data, allow_nan=False)
    assert len(data["entities"]) == sum(data["counts"].values())
    assert len({r["handle"] for r in data["entities"]}) == len(data["entities"])
    assert any(t["name"] == "wire" and t["color"] == 3 for t in data["layers"])
    assert any(t["font"] == "txt.shx" and t["bigfont"] == "hztxt.shx" for t in data["styles"])
    assert {t["name"] for t in data["layouts"]} == {"Model", "Layout1", "Sheet"}
    assert any(t.get("text") == "cad" and t["layout"] == "Sheet" for t in data["entities"])
    t = row(data, "TEXT")
    assert t["anchor"] == [20, 30, 0]
    assert t["geometry"]["rotation"] == 90 and t["geometry"]["alignment"] == "MIDDLE_CENTER"
    rich = row(data, "MTEXT")
    assert rich["plain_text"] == "R3\n测试" and rich["text"] == r"{\W0.7;R3}\P测试"
    assert "text" not in rich["editable"]
    a = row(data, "ATTRIB")
    i = row(data, "INSERT")
    assert a["parent"] == i["handle"] and a["handle"] in i["geometry"]["attributes"]
    assert a["tag"] == "REF" and a["text"] == "K1"
    matrix = Matrix44(v for r in i["geometry"]["matrix"] for v in r)
    assert list(matrix.transform((7, 0, 0))) == pytest.approx([12.25, 18, 0])
    assert i["definition"] == next(t["handle"] for t in data["blocks"] if t["name"] == "K")
    assert not any(t["editable"] for t in data["entities"] if t["layout"] is None)
    assert row(data, "LWPOLYLINE")["geometry"]["vertices"][0] == [2, 2, 0.5, 0.3, 1]
    assert row(data, "CIRCLE")["anchor"] == [-2, 3, -4]
    assert row(data, "HATCH")["geometry"]["tags"]
    assert len(row(data, "SPLINE")["geometry"]["fit_points"]) == 4


def test_roundtrip_edit_existing_and_verify_reopened(tmp_path):
    src = tmp_path / "in.dxf"
    dst = tmp_path / "out.dxf"
    plan().saveas(src)
    original = src.read_bytes()
    before = describe(ezdxf.readfile(src))
    cmds = []
    for typ, value in (("TEXT", "配电"), ("ATTRIB", "K2")):
        t = row(before, typ)
        cmds.append(dict(handle=t["handle"], expected=t["text"], text=value))
    for typ in ("LINE", "CIRCLE", "LWPOLYLINE"):
        t = row(before, typ)
        cmds.append(dict(handle=t["handle"], expected=t["anchor"], move=[1, 2, 3]))
    result = native_copy(src, dst, cmds)
    assert result["verified"] and result["edits"] == 5
    assert result["sha256"] == hashlib.sha256(dst.read_bytes()).hexdigest()
    assert result["count"] == len(before["entities"])
    assert src.read_bytes() == original
    d = ezdxf.readfile(dst)
    after = describe(d)
    assert before["counts"] == after["counts"]
    assert row(after, "TEXT")["text"] == "配电"
    assert row(after, "ATTRIB")["text"] == "K2"
    assert row(after, "CIRCLE")["anchor"] == [-1, 5, -1]
    assert row(after, "LWPOLYLINE")["anchor"] == [3, 4, 3]
    assert row(after, "MTEXT") == row(before, "MTEXT")
    assert row(after, "LINE")["geometry"]["end"] == [6, 8, 13]
    assert d.entitydb[row(after, "LINE")["handle"]].get_xdata("EXAMPLE")[0].value == "meta"


def test_insert_moves_linked_attribute_without_exploding(tmp_path):
    src = tmp_path / "in.dxf"
    dst = tmp_path / "new.dxf"
    plan().saveas(src)
    t = row(describe(ezdxf.readfile(src)), "INSERT")
    native_copy(src, dst, [dict(handle=t["handle"], expected=t["anchor"], move=[1, 2])])
    out = describe(ezdxf.readfile(dst))
    assert row(out, "ATTRIB")["anchor"] == [13.25, 17, 0]
    assert row(out, "INSERT")["anchor"] == [13.25, 16, 0]


@pytest.mark.parametrize("version", ["R12", "R2000", "R2018"])
def test_legacy_and_current(tmp_path, version):
    d = ezdxf.new(version)
    m = d.modelspace()
    m.add_text("R4")
    m.add_line((0, 0), (1, 0))
    assert write_verified(d, tmp_path / "new.dxf")["count"] == 2


@pytest.mark.parametrize(
    "patch",
    [
        {"text": "R\\P4"},
        {"text": "%<123>%"},
        {"text": "PART\nX"},
        {"text": " "},
        {"text": "X" * 256},
        {"expected": "stale"},
        {"handle": "FFFEEEDD"},
        {"move": [0, 0]},
        {"unknown": 1},
        {"text": None},
        {"text": "{x}"},
    ],
)
def test_invalid_edit_never_published(tmp_path, patch):
    d = ezdxf.new()
    e = d.modelspace().add_text("x")
    src = tmp_path / "input.dxf"
    dest = tmp_path / "candidate.dxf"
    d.saveas(src)
    cmd = dict(handle=e.dxf.handle, expected="x", text="two")
    cmd.update(patch)
    with pytest.raises(ValueError):
        native_copy(src, dest, [cmd])
    assert not dest.exists()


def test_refuse_stale_duplicate_locked_and_overwrite(tmp_path):
    d = plan()
    d.layers.get("wire").lock()
    src = tmp_path / "in.dxf"
    dst = tmp_path / "new.dxf"
    d.saveas(src)
    before = describe(ezdxf.readfile(src))
    t = row(before, "LINE")
    assert not t["editable"]
    i = row(before, "INSERT")
    a = row(before, "ATTRIB")
    change = dict(handle=a["handle"], expected=a["text"], text="ok")
    for edits in [
        [dict(handle=t["handle"], expected=t["anchor"], move=[1, 1])],
        [dict(handle=i["handle"], expected=[0, 0], move=[1, 2])],
        [dict(handle=i["handle"], expected=i["anchor"], move=[1, float("nan")])],
        [change, change],
        [change, dict(handle=i["handle"], expected=i["anchor"], move=[1, 2])],
    ]:
        with pytest.raises(ValueError):
            native_copy(src, dst, edits)
        assert not dst.exists()
    dst.write_bytes(b"keep")
    with pytest.raises(FileExistsError):
        native_copy(src, dst)
    assert dst.read_bytes() == b"keep"


def test_readback_difference_is_not_published(tmp_path, monkeypatch):
    d = ezdxf.new()
    d.modelspace().add_line((1, 1), (2, 2))
    original = ezdxf.readfile

    def mismatch(path):
        check = original(path)
        list(check.modelspace())[0].dxf.end = (2, 2.001)
        return check

    monkeypatch.setattr(ezdxf, "readfile", mismatch)
    with pytest.raises(ValueError, match="readback"):
        write_verified(d, tmp_path / "new.dxf")
    assert not (tmp_path / "new.dxf").exists()


def test_opaque_extension_preserves_layer_and_tags_but_is_not_editable(tmp_path):
    doc = ezdxf.new()
    doc.layers.new("extra")
    doc.modelspace().add_line((1, 2), (3, 4), dxfattribs={"layer": "extra"})
    buf = io.StringIO()
    doc.write(buf)
    source = buf.getvalue().replace("\nLINE\n", "\nAPP_OPAQUE\n")
    opaque = ezdxf.read(io.StringIO(source))
    data = describe(opaque)
    assert data["unsupported"] == {"APP_OPAQUE": 1}
    item = row(data, "APP_OPAQUE")
    assert item["layer"] == "extra" and item["editable"] == []
    assert [8, "extra"] in item["geometry"]["tags"]
    out = tmp_path / "opaque.dxf"
    assert write_verified(opaque, out)["verified"]
    assert row(describe(ezdxf.readfile(out)), "APP_OPAQUE") == item


def legacy_source(path, *, newline="\r\n", broken=True):
    doc = ezdxf.new("R2000")
    doc.encoding = "gbk"
    doc.blocks.new("_LEGACY")
    doc.blocks.new("K")
    model = doc.modelspace()
    first = model.add_text("旧值")
    model.set_redraw_order([(first.dxf.handle, first.dxf.handle)])
    model.add_text("旧值")  # identical text on a different handle
    ref = model.add_blockref("K", (10, 0))
    label = ref.add_attrib("TAG", "旧值", (12, 0))
    other = model.add_mtext("plain")
    buf = io.StringIO()
    doc.write(buf)
    data = buf.getvalue()
    if broken:
        marker = "AcDbDimStyleTableRecord\n"
        data = data.replace(marker, marker + "  5\nLEGACY\n", 1)
    path.write_bytes(data.replace("\n", newline).encode("gbk"))
    return first.dxf.handle, label.dxf.handle, other.dxf.handle


@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_missing_arrow_patch_preserves_all_other_bytes(tmp_path, newline):
    src, dst = tmp_path / "in.dxf", tmp_path / "out.dxf"
    first, label, _ = legacy_source(src, newline=newline)
    before = src.read_bytes()
    with pytest.raises(ezdxf.DXFValueError, match="LEGACY"):
        native_copy(src, dst)
    assert not dst.exists()
    result = native_copy(
        src,
        dst,
        [
            dict(handle=first, expected="旧值", text="新编号1"),
            dict(handle=label, expected="旧值", text="属性2"),
        ],
    )
    assert result["verified"] and result["edits"] == 2 and result["method"] == "legacy-text-patch"
    assert src.read_bytes() == before
    parts = before.decode("gbk").split("旧值")
    assert len(parts) == 4
    expected = parts[0] + "新编号1" + parts[1] + "旧值" + parts[2] + "属性2" + parts[3]
    assert dst.read_bytes() == expected.encode("gbk")
    reopened = ezdxf.readfile(dst)
    assert reopened.entitydb[first].dxf.text == "新编号1"
    assert reopened.entitydb[label].dxf.text == "属性2"


def test_working_ac1015_prefers_full_writer(tmp_path):
    src, dst = tmp_path / "in.dxf", tmp_path / "out.dxf"
    first, _, _ = legacy_source(src, broken=False)
    result = native_copy(src, dst, [dict(handle=first, expected="旧值", text="新编号")])
    assert result["verified"] and "method" not in result


@pytest.mark.parametrize(
    "failure", ["unencodable", "stale", "mtext", "move", "duplicate", "multi-value"]
)
def test_legacy_partial_or_ambiguous_write_is_never_published(tmp_path, failure):
    src, dst = tmp_path / "in.dxf", tmp_path / "out.dxf"
    first, label, other = legacy_source(src)
    edits = [dict(handle=first, expected="旧值", text="新编号")]
    if failure == "unencodable":
        edits.append(dict(handle=label, expected="旧值", text="\U0001f603"))
    elif failure == "stale":
        edits[0]["expected"] = "旧值X"
    elif failure == "mtext":
        # One logical text split across two DXF groups is not a literal patch.
        field = b"  1\r\nplain\r\n"
        src.write_bytes(src.read_bytes().replace(field, b"  3\r\npl\r\n  1\r\nain\r\n", 1))
        edits.append(dict(handle=other, expected="plain", text="another"))
    elif failure == "move":
        edits = [dict(handle=first, expected=[0, 0], move=[1, 0])]
    elif failure == "duplicate":
        edits *= 2
    elif failure == "multi-value":
        field = "  1\r\n旧值\r\n".encode("gbk")
        src.write_bytes(src.read_bytes().replace(field, field * 2, 1))
    before = src.read_bytes()
    with pytest.raises(ValueError):
        native_copy(src, dst, edits)
    assert src.read_bytes() == before and not dst.exists()


@pytest.mark.parametrize("change_target", [False, True])
def test_legacy_reopen_checks_target_and_entire_fingerprint(tmp_path, monkeypatch, change_target):
    src, dst = tmp_path / "in.dxf", tmp_path / "out.dxf"
    first, _, other = legacy_source(src)
    readfile = ezdxf.readfile

    def altered(path):
        doc = readfile(path)
        if path != src:
            doc.entitydb[first if change_target else other].dxf.text = "unexpected"
        return doc

    monkeypatch.setattr(ezdxf, "readfile", altered)
    with pytest.raises(
        ValueError, match="legacy text readback" if change_target else "DXF readback"
    ):
        native_copy(src, dst, [dict(handle=first, expected="旧值", text="新编号")])
    assert not dst.exists()


def test_legacy_single_literal_mtext_patches_one_group(tmp_path):
    src, dst = tmp_path / "in.dxf", tmp_path / "out.dxf"
    _, _, handle = legacy_source(src)
    result = native_copy(src, dst, [dict(handle=handle, expected="plain", text="新标注")])
    assert result["method"] == "legacy-text-patch"
    assert dst.read_bytes() == src.read_bytes().replace(b"plain", "新标注".encode("gbk"), 1)


@pytest.mark.parametrize("text", ["%%d", "^I", "%<FIELD>%", r"\P2", "{label}", "新" * 125])
def test_legacy_mtext_refuses_fields_long_lines_and_formatting(tmp_path, text):
    src, dst = tmp_path / "in.dxf", tmp_path / "out.dxf"
    _, _, handle = legacy_source(src)
    with pytest.raises(ValueError):
        native_copy(src, dst, [dict(handle=handle, expected="plain", text=text)])
    assert not dst.exists()


@pytest.mark.parametrize("wrong_flag", [False, True])
def test_keep_source_attdef_hint_without_masking_other_flag_changes(
    tmp_path, monkeypatch, wrong_flag
):
    from cader_mcp import native_dxf
    from cader_mcp.native_legacy import _records

    doc = ezdxf.new("R2018")
    symbol = doc.blocks.new("EMPTY")
    handle = symbol.block.dxf.handle.encode()
    line = doc.modelspace().add_line((0, 0), (1, 0))
    src = tmp_path / "source.dxf"
    dest = tmp_path / "copy.dxf"
    doc.saveas(src)

    def patch(path, value):
        data = bytearray()
        with path.open("rb") as stream:
            for record in _records(stream):
                target = record[0][2].strip() == b"BLOCK" and any(
                    c == 5 and v.strip() == handle for c, _, v in record
                )
                for c, p, v in record:
                    data.extend(p)
                    data.extend(value if target and c == 70 else v)
        path.write_bytes(data)

    patch(src, b"2\n")
    source = src.read_bytes()
    edits = [
        dict(handle=line.dxf.handle, expected=[[0, 0, 0], [1, 0, 0]], endpoint={"end": [2, 0, 0]})
    ]
    if wrong_flag:
        retain = native_dxf._retain_block_flags

        def tamper(file, previous, doc):
            retain(file, previous, doc)
            patch(file, b"3\n")

        monkeypatch.setattr(native_dxf, "_retain_block_flags", tamper)
        with pytest.raises(ValueError, match="readback mismatch"):
            native_copy(src, dest, edits)
        assert not dest.exists()
    else:
        result = native_copy(src, dest, edits)
        assert result["verified"] and result["revision"]["inverse_checked"]
        assert ezdxf.readfile(dest).blocks.get("EMPTY").block.dxf.flags == 2
    assert src.read_bytes() == source
