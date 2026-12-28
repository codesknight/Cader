"""An ordinary layout count cannot prove that an unnamed definition was loaded."""

import json
import shutil
from pathlib import Path

import pytest

from cader_mcp import engineering, native_block_index, native_dwg, native_dxf, native_index

ezdxf = pytest.importorskip("ezdxf")


def sample(folder, *, binary=False, referenced=False, child="line"):
    doc = ezdxf.new("R2018")
    line = doc.modelspace().add_line((1, 2), (3, 4))
    doc.modelspace().set_redraw_order({line.dxf.handle: "0"})
    doc.blocks.new("real").add_circle((5, 6), 1)
    block = doc.blocks.new("UNNAMED_TEST_BLOCK", base_point=(5, 6))
    members = [
        block.add_line((7, 8), (9, 10)),
        block.add_text("PRIVATE"),
        block.add_blockref("real", (1, 1)),
    ]
    if child == "nested":
        members[-1].add_attrib("VALUE", "PRIVATE")
    if child == "linked":
        real = doc.blocks.get("real")
        real.add_attdef("TAG1", (0, 0))
        real.add_attdef("TAG2", (2, 1))
        members.append(block.add_point((1, 2, 3)))
        members.append(block.add_blockref("real", (2, 3)))
        for insert in (members[2], members[-1]):
            for tag in ("TAG1", "TAG2"):
                attr = insert.add_attrib(tag, "PRIVATE")
                # The supported raw group owns its children by INSERT. An
                # ordinary ezdxf-created ATTRIB instead names the block record.
                attr.dxf.owner = insert.dxf.handle
    if child == "hatch":
        members.append(block.add_hatch())
        members.append(block.add_lwpolyline([(10, 10), (5, 9)]))
    if referenced:
        doc.modelspace().add_blockref(block.name, (0, 0))
    p = folder / "source.dxf"
    doc.saveas(p, fmt="bin" if binary else "asc")
    raw = p.read_bytes()
    assert raw.count(b"UNNAMED_TEST_BLOCK") == 3 + int(referenced)
    p.write_bytes(raw.replace(b"UNNAMED_TEST_BLOCK", b""))
    return p, block, [e.dxf.handle for e in members]


@pytest.mark.parametrize("binary", [False, True])
@pytest.mark.parametrize("child", ["line", "hatch", "linked"])
def test_recover_raw_boundaries_and_members_only_for_index(tmp_path, binary, child):
    p, old, handles = sample(tmp_path, binary=binary, child=child)
    sha = engineering.digest(p)
    before = ezdxf.readfile(p)
    empty = before.blocks.get("")
    assert not len(empty) and len(before.blocks) == len(old.doc.blocks)
    assert all(before.entitydb.get(h) is not None for h in handles)
    doc, limited = native_index.load_for_index(p)
    index = doc.blocks.get("")
    assert limited and index.block_record_handle == old.block_record_handle
    assert index.block.dxf.handle == old.block.dxf.handle
    assert index.endblk.dxf.handle == old.endblk.dxf.handle
    assert index.block.dxf.base_point == (5, 6, 0)
    assert [e.dxf.handle for e in index] == handles
    assert all(e is doc.entitydb[h] for e, h in zip(index, handles, strict=True))
    assert native_block_index.summary(doc)["members"] == len(handles)
    assert native_dwg._inventory(native_dwg._database(p))["block_index"]["members"] == len(handles)
    with pytest.raises(ValueError, match="index-only"):
        native_dxf.write_verified(doc, tmp_path / "saved.dxf")
    with pytest.raises(ValueError, match="index-only"):
        native_dxf.native_copy(p, tmp_path / "converted.dxf", [{"bogus": "edit"}])
    with pytest.raises(ValueError, match="index-only"):
        native_dwg._verify(doc, doc)
    assert not (tmp_path / "saved.dxf").exists() and not (tmp_path / "converted.dxf").exists()
    assert engineering.digest(p) == sha


@pytest.mark.parametrize("binary", [False, True])
def test_linked_members_have_distinct_counts_and_visible_seqend_normalization(tmp_path, binary):
    p, old, handles = sample(tmp_path, child="linked", binary=binary)
    sha = engineering.digest(p)
    owner = old.block_record_handle
    doc = ezdxf.readfile(p)
    rows = list(native_block_index._rows(p))
    raw = {dict(row)[5]: dict(row) for row in rows if row[0][1] in {"ATTRIB", "SEQEND"}}
    inserts = [doc.entitydb[h] for h in (handles[2], handles[4])]
    objects = [obj for insert in inserts for obj in (*insert.attribs, insert.seqend)]
    before = [(obj, obj.dxf.handle, obj.dxf.owner) for obj in objects]
    for insert in inserts:
        for obj in (*insert.attribs, insert.seqend):
            assert raw[obj.dxf.handle][330] == insert.dxf.handle
        assert all(a.dxf.owner == insert.dxf.handle for a in insert.attribs)
        assert insert.seqend.dxf.owner == owner
    assert native_block_index.include_members(doc, p)
    assert all(doc.entitydb[h] is obj and obj.dxf.owner == parent for obj, h, parent in before)
    assert list(doc.blocks.get("")) == [doc.entitydb[h] for h in handles]
    expected = dict(
        scope="unnamed_definition",
        members=5,
        types=dict(INSERT=2, LINE=1, POINT=1, TEXT=1),
        linked=dict(
            inserts=2,
            attributes=4,
            seqends=2,
            seqend_owner="insert_in_source_block_record_on_load",
        ),
        review_only=True,
        write_authorized=False,
        complete_database=False,
    )
    assert native_block_index.summary(doc) == native_dwg._inventory(doc)["block_index"] == expected
    engineering.build(p, tmp_path, sha, terminal_plan=True)
    dest = tmp_path / "sheet-1"
    model = json.loads((dest / "model.json").read_bytes())
    assert model["route"]["block_index"] == expected
    assert model["route"]["terminal_plan"]["status"] == "needs_evidence"
    assert not (dest / "terminal-edits.json").exists()
    assert (dest / "drawing.dxf").read_bytes() == p.read_bytes()
    entities = model["drawing"]["entities"]
    assert all(not e["editable"] and e["type"] != "SEQEND" for e in entities)
    assert len(entities) == native_dwg._inventory(doc)["entities"]
    for insert in inserts:
        i = next(i for i, e in enumerate(entities) if e["handle"] == insert.dxf.handle)
        children = entities[i + 1 : i + 3]
        assert entities[i]["geometry"]["attributes"] == [a["handle"] for a in children]
        assert all(a["parent"] == a["owner"] == insert.dxf.handle for a in children)
        assert all(a["type"] == "ATTRIB" and a["layout"] is None for a in children)
    point = next(e for e in entities if e["handle"] == handles[3])
    assert point["anchor"] == point["geometry"]["location"] == [1, 2, 3]
    assert engineering.digest(p) == sha


@pytest.mark.parametrize("mode", ["read", "review", "plan"])
def test_pipeline_exposes_bound_readonly_members(tmp_path, mode):
    p, old, handles = sample(tmp_path)
    sha = engineering.digest(p)
    engineering.build(
        p, tmp_path, sha, terminal_plan=mode == "plan", terminal_review=mode == "review"
    )
    dest = tmp_path / "sheet-1"
    model = json.loads((dest / "model.json").read_bytes())
    route = model["route"]
    assert route["review"] and "unnamed_block_index_only" in route["warnings"]
    assert route["block_index"] == dict(
        scope="unnamed_definition",
        members=3,
        types=dict(INSERT=1, LINE=1, TEXT=1),
        review_only=True,
        write_authorized=False,
        complete_database=False,
    )
    rows = model["drawing"]["entities"]
    assert not any(r["editable"] for r in rows)
    assert [r["handle"] for r in rows if r["owner"] == old.block_record_handle] == handles
    if mode == "plan":
        assert route["terminal_plan"]["status"] == "needs_evidence"
        assert not route["terminal_plan"]["write_authorized"]
    assert not (dest / "terminal-edits.json").exists()
    assert (dest / "drawing.dxf").read_bytes() == p.read_bytes()
    assert engineering.digest(p) == sha


def test_block_save_rejected_before_dispatch(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    folder = Path(".cader/runs/test")
    folder.mkdir(parents=True)
    path, _, _ = sample(folder, binary=True)
    monkeypatch.setattr(native_dwg, "_command", lambda *_: pytest.fail("unexpected dispatch"))
    with pytest.raises(ValueError, match="index-only"):
        native_dwg.save_copy(path, folder)
    assert not (folder / "dwg-save/dispatch.json").exists()


def test_dwg_index_stays_read_only_on_repeated_loading(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    folder = Path(".cader/runs/test")
    folder.mkdir(parents=True)
    path, _, _ = sample(folder, binary=True)
    dwg = folder / "source.dwg"
    dwg.write_bytes(b"AC1032" + b"x" * 100)
    monkeypatch.setattr(native_dwg, "console_path", lambda: "fake")

    def fake(_, work, staged, lines):
        assert staged.name == "source.dwg" and "_.DXFOUT" in lines
        shutil.copyfile(path, work / "database.dxf")
        h = next(iter(ezdxf.readfile(path).modelspace())).dxf.handle
        (work / "native.txt").write_text(f"source.dwg\n{h}:LINE\nEND\n")

    monkeypatch.setattr(native_dwg, "_command", fake)
    engineering.build(dwg, folder, engineering.digest(dwg), autocad=True, terminal_plan=True)
    receipt = json.loads((folder / "dwg-read/receipt.json").read_bytes())
    model = json.loads((folder / "sheet-1/model.json").read_bytes())
    assert receipt["database"]["block_index"] == model["route"]["block_index"]
    assert receipt["database"]["entities"] == len(model["drawing"]["entities"]) == 5
    assert model["route"]["terminal_plan"]["status"] == "needs_evidence"
    assert not (folder / "dwg-save").exists()


@pytest.mark.parametrize("kwargs", [{"referenced": True}, {"child": "nested"}])
def test_unsupported_attachments_and_blank_insert_names_rejected(tmp_path, kwargs):
    p, _, _ = sample(tmp_path, **kwargs)
    with pytest.raises(ValueError, match="unnamed block"):
        native_index.load_for_index(p)


def test_real_empty_definition_stays_rejected(tmp_path):
    doc = ezdxf.new("R2018")
    doc.blocks.new("UNNAMED_TEST_BLOCK")
    p = tmp_path / "empty.dxf"
    doc.saveas(p)
    p.write_bytes(p.read_bytes().replace(b"UNNAMED_TEST_BLOCK", b""))
    with pytest.raises(ValueError, match="unnamed block without members"):
        native_index.load_for_index(p)


def test_member_budget_includes_attributes_and_terminators(tmp_path, monkeypatch):
    p, block, _ = sample(tmp_path, child="linked")
    rows = list(native_block_index._rows(p))
    pos = next(i for i, row in enumerate(rows) if dict(row).get(5) == block.endblk.dxf.handle)

    def filler(i):
        return [(0, "LINE"), (5, f"FFFF{i:X}"), (330, block.block_record_handle)]

    # Five direct members plus four ATTRIBs and two SEQENDs already consume 11.
    rows[pos:pos] = [filler(i) for i in range(9989)]
    monkeypatch.setattr(native_block_index, "_rows", lambda _: iter(rows))
    assert len(native_block_index._scan(p)) == 10003
    rows.insert(pos, filler(9989))
    with pytest.raises(ValueError, match="unnamed block"):
        native_block_index._scan(p)


@pytest.mark.parametrize(
    "change",
    [
        "no_flag",
        "duplicate_flag",
        "non_boolean_flag",
        "wrong_attr_owner",
        "wrong_terminator_owner",
        "duplicate_terminator_owner",
        "wrong_loaded_attr_owner",
        "wrong_loaded_terminator_owner",
        "wrong_attr_handle",
        "unindexed_attr",
        "unindexed_terminator",
        "reordered",
        "interrupted",
        "unterminated",
        "unexpected_terminator",
        "crossed_terminators",
        "missing_tag",
        "missing_insert_target",
        "extra_child",
        "array",
        "point_missing_xy",
        "point_nonfinite",
        "point_mismatch",
        "point_duplicate_z",
        "point_wrong_owner",
    ],
)
def test_boundaries_refuse_ambiguous_children_without_partial_recovery(
    tmp_path, monkeypatch, change
):
    p, old, ids = sample(tmp_path, child="linked")
    doc = ezdxf.readfile(p)
    block = doc.blocks.get("")
    original = (block.block, block.endblk)
    rows = list(native_block_index._rows(p))
    first, other = doc.entitydb[ids[2]], doc.entitydb[ids[4]]
    a, b = first.attribs

    def row(obj):
        return next(r for r in rows if dict(r).get(5) == obj.dxf.handle)

    def replace(obj, code, value):
        tags = row(obj)
        i = next(i for i, t in enumerate(tags) if t[0] == code)
        tags[i] = (code, value)

    def drop(obj, code):
        tags = row(obj)
        tags[:] = [tag for tag in tags if tag[0] != code]

    def swap(left, right):
        i, j = rows.index(row(left)), rows.index(row(right))
        rows[i], rows[j] = rows[j], rows[i]

    point = doc.entitydb[ids[3]]
    seq = first.seqend
    if change == "no_flag":
        drop(first, 66)
    if change == "duplicate_flag":
        row(first).append((66, 1))
    if change == "non_boolean_flag":
        replace(first, 66, 2)
    if change == "wrong_attr_owner":
        replace(a, 330, other.dxf.handle)
    if change == "wrong_terminator_owner":
        replace(seq, 330, old.block_record_handle)
    if change == "duplicate_terminator_owner":
        row(seq).append((330, first.dxf.handle))
    if change == "wrong_loaded_attr_owner":
        a.dxf.owner = old.block_record_handle
    if change == "wrong_loaded_terminator_owner":
        seq.dxf.owner = other.dxf.handle
    if change == "wrong_attr_handle":
        replace(a, 5, other.attribs[0].dxf.handle)
    if change == "unindexed_attr":
        rows.remove(row(a))
    if change == "unindexed_terminator":
        first.seqend = None
    if change == "reordered":
        swap(a, b)
    if change == "interrupted":
        swap(b, point)
    if change == "unterminated":
        rows.remove(row(seq))
    if change == "unexpected_terminator":
        rows.insert(rows.index(row(other)), [(0, "SEQEND"), (5, "CAFE"), (330, first.dxf.handle)])
    if change == "crossed_terminators":
        swap(seq, other.seqend)
    if change == "missing_tag":
        drop(b, 2)
    if change == "missing_insert_target":
        first.dxf.name = "MISSING"
    if change == "extra_child":
        doc.modelspace().add_point((2, 3)).dxf.owner = first.dxf.handle
    if change == "array":
        first.dxf.row_count = 2
    if change == "point_missing_xy":
        drop(point, 10)
    if change == "point_nonfinite":
        replace(point, 20, "NaN")
    if change == "point_mismatch":
        replace(point, 30, 4.0)
    if change == "point_duplicate_z":
        row(point).append((30, 3.0))
    if change == "point_wrong_owner":
        replace(point, 330, first.dxf.handle)
    monkeypatch.setattr(native_block_index, "_rows", lambda _: iter(rows))
    with pytest.raises(ValueError, match="unnamed block"):
        native_block_index.include_members(doc, p)
    assert not len(block) and (block.block, block.endblk) == original
    with pytest.raises(ValueError, match="index-only"):
        native_block_index.require_writable(doc)


@pytest.mark.parametrize(
    "change",
    [
        "duplicate_id",
        "member_owner",
        "duplicate_owner",
        "begin_owner",
        "end_owner",
        "layout",
        "xref",
        "absent",
        "empty",
        "late_eof",
        "broken_end",
        "wrong_kind",
        "detached",
    ],
)
def test_cross_validate_physical_order_and_database(tmp_path, change, monkeypatch):
    p, block, ids = sample(tmp_path)
    doc = ezdxf.readfile(p)
    rows = list(native_block_index._rows(p))

    def by_id(h):
        return next(r for r in rows if dict(r).get(5) == h)

    def replace(row, code, val):
        pos = next(i for i, t in enumerate(row) if t[0] == code)
        row[pos] = (code, val)

    begin = by_id(block.block.dxf.handle)
    end = by_id(block.endblk.dxf.handle)
    member = by_id(ids[0])
    if change == "duplicate_id":
        replace(member, 5, ids[1])
    if change == "member_owner":
        replace(member, 330, "FFFF")
    if change == "duplicate_owner":
        member.append((330, block.block_record_handle))
    if change == "begin_owner":
        replace(begin, 330, "FFFF")
    if change == "end_owner":
        replace(end, 330, "FFFF")
    if change == "layout":
        replace(by_id(block.block_record_handle), 340, "1")
    if change == "xref":
        replace(begin, 70, 4)
    if change == "absent":
        rows.remove(member)
    if change == "empty":
        del rows[rows.index(begin) + 1 : rows.index(end)]
    if change == "late_eof":
        rows.append([(0, "EOF")])
    if change == "broken_end":
        rows.remove(end)
    if change == "wrong_kind":
        replace(member, 0, "ARC")
    if change == "detached":
        doc.entitydb[ids[1]].dxf.owner = "FFFF"
    monkeypatch.setattr(native_block_index, "_rows", lambda _: iter(rows))
    with pytest.raises(ValueError, match="unnamed block"):
        native_block_index.include_members(doc, p)
    assert not len(doc.blocks.get(""))


def test_sort_keys_never_count_as_additional_entity_ids():
    first = [(0, "SORTENTSTABLE"), (5, "F1"), (100, "AcDbSortentsTable"), (330, "B1")]
    pair = [(331, "A1"), (5, "F1")]
    assert native_block_index._object_id(first + pair + [(331, "A2"), (5, "0")], 5) == "F1"
    for row in (
        first + pair[:1],
        first + pair[::-1],
        first + [(331, "A1"), (5, "broken")],
        first[:2] + [(5, "FF")] + first[2:] + pair,
        first[:2] + first[3:] + pair,
        [(0, "LINE"), (5, "A"), (5, "B")],
    ):
        with pytest.raises(ValueError):
            native_block_index._object_id(row, 5)
