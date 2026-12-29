"""Synthetic all-layout surveys. No AutoCAD process or private drawing."""

import io
from copy import copy
from types import SimpleNamespace

import pytest

from cader_mcp import native_dwg as bridge


def _member(key, owner, kind):
    return SimpleNamespace(
        dxf=SimpleNamespace(handle=key, owner=owner), is_alive=True, dxftype=lambda: kind
    )


class _Layout(list):
    is_alive = True

    def __init__(self, key, *members):
        super().__init__(members)
        self.layout_key = key
        self.block_record = SimpleNamespace(is_any_layout=True)


def _fixture():
    model = _Layout("1", _member("A1", "1", "LINE"), _member("A2", "1", "INSERT"))
    sheet = _Layout("2", _member("A3", "2", "LINE"))
    other = _Layout("3", _member("A4", "3", "ATTDEF"), _member("A5", "3", "HATCH"))
    layouts = [model, sheet, other]
    database = {layout.layout_key: layout.block_record for layout in layouts}
    database.update({e.dxf.handle: e for layout in layouts for e in layout})
    database["A6"] = _member("A6", "4", "LINE")
    database["A7"] = _member("A7", "1", "ATTRIB")
    return SimpleNamespace(layouts=layouts, entitydb=database, modelspace=lambda: model)


def _survey(work, *rows):
    (work / "native.txt").write_text("\n".join(["source.dwg", *rows, "END", ""]), encoding="ascii")


_ROWS = ("A4:ATTDEF", "A3:LINE", "A2:INSERT", "A1:LINE")


def test_all_layouts_unordered_with_non_core_and_linked_entities_excluded(tmp_path):
    doc = _fixture()
    _survey(tmp_path, *_ROWS)
    assert bridge._native_check(tmp_path, doc) == {"ATTDEF": 1, "INSERT": 1, "LINE": 2}
    doc.layouts[0].clear()
    _survey(tmp_path, *_ROWS[:2])
    assert bridge._native_check(tmp_path, doc) == {"ATTDEF": 1, "LINE": 1}
    _survey(tmp_path)
    with pytest.raises(ValueError):
        bridge._native_check(tmp_path, doc)
    doc.layouts[1].clear()
    doc.layouts[2].pop(0)  # Only an out-of-scope HATCH remains.
    assert bridge._native_check(tmp_path, doc) == {}


@pytest.mark.parametrize(
    "rows",
    [
        (),
        _ROWS[:-1],
        _ROWS[1:],
        _ROWS[2:],
        (_ROWS[0], "A6:LINE", *_ROWS[2:]),
        (_ROWS[0], "A3:POINT", *_ROWS[2:]),
        (*_ROWS, "A6:LINE"),
        (*_ROWS, "A7:ATTRIB"),
        (*_ROWS, "A5:HATCH"),
        (*_ROWS, "A1:LINE"),
    ],
)
def test_missing_extra_or_substituted_layout_members(tmp_path, rows):
    _survey(tmp_path, *rows)
    with pytest.raises(ValueError):
        bridge._native_check(tmp_path, _fixture())


@pytest.mark.parametrize(
    "fault",
    [
        "dead",
        "duplicate",
        "other_layout",
        "stale_id",
        "missing_id",
        "wrong_owner",
        "dead_layout",
        "definition",
        "layout_alias",
        "duplicate_layout",
        "promoted_child",
    ],
)
def test_loaded_layout_and_entity_identity_are_checked(tmp_path, fault):
    doc = _fixture()
    model, paper, spare = doc.layouts
    line = paper[0]
    rows = _ROWS
    if fault == "dead":
        line.is_alive = False
    elif fault == "duplicate":
        paper.append(line)
    elif fault == "other_layout":
        model.append(line)
    elif fault == "stale_id":
        doc.entitydb["A3"] = copy(line)
    elif fault == "missing_id":
        del doc.entitydb["A3"]
    elif fault == "wrong_owner":
        line.dxf.owner = model.layout_key
    elif fault == "dead_layout":
        paper.is_alive = False
    elif fault == "definition":
        paper.block_record.is_any_layout = False
    elif fault == "layout_alias":
        doc.entitydb["2"] = copy(paper.block_record)
    elif fault == "duplicate_layout":
        spare.clear()
        doc.layouts.append(spare)
        rows = rows[1:]
    else:
        # A linked attribute can even carry a layout owner in memory.
        model.append(doc.entitydb["A7"])
        rows = (*rows, "A7:ATTRIB")
    _survey(tmp_path, *rows)
    with pytest.raises(ValueError):
        bridge._native_check(tmp_path, doc)


@pytest.mark.parametrize("alias", ["0", "00", "0A3"])
def test_null_or_padded_identity_in_both_views_is_insufficient(tmp_path, alias):
    doc = _fixture()
    paper = doc.layouts[1]
    doc.entitydb[alias] = doc.entitydb.pop("A3")
    paper[0].dxf.handle = alias
    _survey(tmp_path, _ROWS[0], f"{alias}:LINE", *_ROWS[2:])
    with pytest.raises(ValueError):
        bridge._native_check(tmp_path, doc)
    doc = _fixture()
    paper = doc.layouts[1]
    doc.entitydb[alias] = doc.entitydb.pop("2")
    paper.layout_key = paper[0].dxf.owner = alias
    _survey(tmp_path, *_ROWS)
    with pytest.raises(ValueError):
        bridge._native_check(tmp_path, doc)


@pytest.mark.parametrize("version", ["R2000", "R2018"])
def test_binary_layout_membership_and_unobservable_owner_swap(tmp_path, version):
    ezdxf = pytest.importorskip("ezdxf")
    from ezdxf.document import Drawing
    from ezdxf.lldxf.tagger import binary_tags_loader

    source = ezdxf.new(version)
    internal = source.blocks.new("Synthetic").add_line((0, 0), (1, 0))
    model = source.modelspace()
    top = model.add_line((0, 0), (1, 0))
    instance = model.add_blockref("Synthetic", (0, 0))
    child = instance.add_attrib("TAG", "test")
    paper = source.layout().add_line((2, 0), (3, 0))
    extra = source.layouts.new("Second").add_mtext("test")
    rows = [f"{e.dxf.handle}:{e.dxftype()}" for e in (extra, instance, top, paper)]
    stream = io.BytesIO()
    source.write(stream, fmt="bin")
    doc = Drawing.load(binary_tags_loader(stream.getvalue()))
    expected = {"INSERT": 1, "LINE": 2, "MTEXT": 1}
    _survey(tmp_path, *rows)
    assert bridge._native_check(tmp_path, doc) == expected
    for foreign in (internal, child):
        _survey(tmp_path, *rows, f"{foreign.dxf.handle}:{foreign.dxftype()}")
        with pytest.raises(ValueError):
            bridge._native_check(tmp_path, doc)

    # A survey carries no layout IDs. A correctly rebound same-type swap
    # therefore cannot be detected by this cross-check.
    _survey(tmp_path, *rows)
    first, second = (doc.entitydb[e.dxf.handle] for e in (top, paper))
    doc.modelspace().unlink_entity(first)
    doc.layout().unlink_entity(second)
    doc.modelspace().add_entity(second)
    doc.layout().add_entity(first)
    assert bridge._native_check(tmp_path, doc) == expected

    # Moving one direct entity into a definition does change the observed set.
    doc.layout().unlink_entity(first)
    doc.blocks["Synthetic"].add_entity(first)
    with pytest.raises(ValueError):
        bridge._native_check(tmp_path, doc)
