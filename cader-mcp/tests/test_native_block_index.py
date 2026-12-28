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
@pytest.mark.parametrize("child", ["line", "hatch"])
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
