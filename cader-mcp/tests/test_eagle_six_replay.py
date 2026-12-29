"""Four independent LINE ends, state transitions and display support in memory."""

import importlib
import math
from dataclasses import replace
from decimal import Decimal as D
from pathlib import Path

import pytest

ezdxf = pytest.importorskip("ezdxf")


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_six_replay")


def _inputs():
    old = [
        ((D(1), D(0)), (D(1), D("1.746"))),
        ((D(1), D("2.254")), (D(1), D(4))),
        ((D("0.6"), D(2)), (D(-2), D(2))),
        ((D(3), D(2)), (D("1.4"), D(2))),
        ((D(3), D(2)), (D(3), D(5))),
    ]
    center = (D(1), D(2))
    new = [
        (old[0][0], center),
        (center, old[1][1]),
        (center, old[2][1]),
        (old[3][0], center),
        old[4],
    ]
    edits = {
        0: ("y2", "1.746", "2"),
        1: ("y1", "2.254", "2"),
        2: ("x1", "0.6", "1"),
        3: ("x2", "1.4", "1"),
    }
    return old, new, edits


def _xml(edges):
    wires = "\n".join(
        f'<wire x1="{a}" y1="{b}" x2="{c}" y2="{d}" layer="91"/>' for (a, b), (c, d) in edges
    )
    return (
        "<eagle><drawing><schematic><sheets><sheet><nets><net><segment>\n"
        + wires
        + "\n</segment></net></nets></sheet></sheets></schematic></drawing></eagle>"
    ).encode()


def _drawing(wires):
    doc = ezdxf.new("R2018", units=4)
    doc.layers.new("WIRE")
    ms = doc.modelspace()
    handles = [
        ms.add_line(
            tuple(map(float, a)), tuple(map(float, b)), dxfattribs={"layer": "WIRE"}
        ).dxf.handle
        for a, b in wires
    ]
    block = doc.blocks.new("A")
    block.add_line((0, 0), (1, 1))
    for i in range(2):
        ref = ms.add_blockref("A", (i, 4))
        ref.add_attrib("REF", "A", (0, 0))
    return doc, handles


@pytest.fixture
def frame(api):
    old, new, edits = _inputs()
    doc, handles = _drawing(old)
    moves = api.delta.movements(handles, old, new, edits)
    return api._reopen(doc, initial=True), handles, moves


def test_four_memory_states(api, frame):
    doc, handles, moves = frame
    delta = api.delta
    control, ids = _drawing(_inputs()[1])
    assert ids == handles
    reference = api._reopen(control, initial=True)
    before = delta.capture(doc)
    inverse = delta.apply(doc, moves)
    doc = api._reopen(doc)
    repaired = delta.capture(doc)
    assert delta.compare(before, repaired, moves) == 4
    assert delta.compare(repaired, delta.capture(reference), ()) == 0
    assert delta.apply(doc, inverse) == moves
    undo = delta.capture(api._reopen(doc))
    assert delta.compare(repaired, undo, inverse) == 4
    assert delta.compare(before, undo, ()) == 0


@pytest.mark.parametrize("fault", ["ok", "last"])
def test_each_subset_is_reopened_and_bound_to_its_xml(api, frame, monkeypatch, fault):
    doc, handles, moves = frame
    start = api.delta.capture(doc)
    old, new, edits = _inputs()
    seen = []

    def observe(raw, devices, pads, current, hs, mask):
        assert current is not doc and hs == handles
        assert raw == _xml(
            [b if (1 << i) & mask else a for i, (a, b) in enumerate(zip(old, new, strict=True))]
        )
        chosen = [m for i, m in enumerate(moves) if (1 << i) & mask]
        assert api.delta.compare(start, api.delta.capture(current), chosen) == mask.bit_count()
        seen.append(mask)
        return 1 if mask == 15 and fault == "last" else api._GAPS[mask]

    monkeypatch.setattr(api.topology, "check", observe)
    args = (_xml(old), {}, {}, doc, handles, edits, moves, start)
    if fault == "last":
        with pytest.raises(ValueError, match="subset profile"):
            api._subsets(*args)
    else:
        assert api._subsets(*args).count(0) == 1
    assert seen == list(range(16))
    assert api.delta.compare(start, api.delta.capture(doc), ()) == 0


@pytest.mark.parametrize(
    "fault",
    [
        "duplicate",
        "wrong",
        "count",
        "order",
        "axis",
        "goal",
        "other",
        "hidden",
        "same_direction",
        "non_integer",
        "sub_float",
    ],
)
def test_moves_come_from_two_ordered_xml_inventories(api, fault):
    old, new, edits = _inputs()
    handles = list("ABCDE")
    match fault:
        case "duplicate":
            handles[-1] = "A"
        case "wrong":
            edits[0] = ("z2", "1.746", "2")
        case "count":
            edits.pop(0)
        case "order":
            edits = dict(reversed(list(edits.items())))
        case "axis":
            edits[0] = ("x2", "1.746", "2")
        case "goal":
            edits[2] = ("x1", "0.6", "1.00001")
        case "other":
            new[0] = ((D(1), D(-1)), new[0][1])
        case "hidden":
            new[4] = old[3]
        case "same_direction":
            old[1] = (old[0][1], old[0][0])
            new[1] = (new[0][1], new[0][0])
            edits[1] = ("y1", "1.746", "2")
        case "non_integer":
            edits = {False: edits[0], **dict(list(edits.items())[1:])}
        case "sub_float":
            new[1] = (new[1][0], (D("1.00000000000000001"), D(4)))
    with pytest.raises(ValueError):
        api.delta.movements(handles, old, new, edits)


@pytest.mark.parametrize(
    "fault",
    [
        "ok",
        "reversed",
        "omit",
        "key",
        "label",
        "handle",
        "side",
        "both",
        "tiny",
        "start",
        "nan",
        "inf",
        "bool",
        "signed_zero",
        "z",
        "string",
        "extra",
    ],
)
def test_binder_does_not_repair_bad_plans(api, frame, fault):
    doc, handles, moves = frame
    plans = [
        {
            "handle": m.handle,
            "expected": [list(p) for p in m.before],
            "endpoint": {("start", "end")[m.side]: list(m.after[m.side])},
        }
        for m in moves
    ]
    item = plans[0]
    goal = item["endpoint"]["end"]
    match fault:
        case "ok":
            api.delta.check_plan(moves, plans)
            api.delta.check_plan(moves, api.projection.bind_endpoints(doc, plans))
            return
        case "reversed":
            plans.reverse()
        case "omit":
            plans.pop()
        case "key":
            item["extra"] = False
        case "label":
            item["handle"] = 1
        case "handle":
            item["handle"] = handles[1]
        case "side":
            item["endpoint"] = {"start": goal}
        case "both":
            item["endpoint"]["start"] = goal
        case "tiny":
            goal[1] = math.nextafter(goal[1], math.inf)
        case "start":
            item["expected"][0][0] += 1e-10
        case "nan":
            goal[0] = math.nan
        case "inf":
            goal[0] = math.inf
        case "bool":
            goal[0] = True
        case "signed_zero":
            goal[2] = -0.0
        case "z":
            goal[2] = 1
        case "string":
            goal[0] = "1"
        case "extra":
            goal.append(0)
    with pytest.raises(ValueError):
        api.delta.check_plan(moves, plans)


@pytest.mark.parametrize("fault", ["absent", "other", "layer", "stale", "repeated"])
def test_invalid_last_move_cannot_apply_the_first_three(api, frame, fault):
    doc, handles, moves = frame
    line = doc.entitydb[handles[3]]
    match fault:
        case "absent":
            moves = (*moves[:-1], replace(moves[-1], handle="DEADBEEF"))
        case "other":
            moves = (*moves[:-1], replace(moves[-1], handle=handles[4]))
        case "layer":
            line.dxf.layer = "0"
        case "stale":
            line.dxf.start = (3.0000000001, 2)
        case "repeated":
            moves = (*moves[:-1], moves[0])
    before = api.delta.capture(doc)
    with pytest.raises(ValueError):
        api.delta.apply(doc, moves)
    assert api.delta.compare(before, api.delta.capture(doc), ()) == 0


@pytest.mark.parametrize(
    "fault",
    [
        "unexpected",
        "other_end",
        "line_style",
        "same_count",
        "block",
        "reorder",
        "redraw",
        "insert",
        "layer",
        "header",
        "typeface",
        "anchor",
        "seqend",
        "owner",
        "exchange",
        "extra",
    ],
)
def test_an_extra_change_on_any_of_the_four_states_refuses(api, frame, fault):
    doc, handles, moves = frame
    before = api.delta.capture(doc)
    api.delta.apply(doc, moves)
    line = doc.entitydb[handles[0]]
    ms = doc.modelspace()
    a, b = ms.query("INSERT")
    match fault:
        case "unexpected":
            doc.entitydb[handles[-1]].dxf.end = (3, 5.00000000001)
        case "other_end":
            line.dxf.start = (1, math.nextafter(0, 1))
        case "line_style":
            line.dxf.lineweight = 25
        case "same_count":
            line.dxf.end = (1, math.nextafter(2, 1))
        case "block":
            doc.blocks["A"][0].dxf.end = (1, 2)
        case "reorder":
            ms.unlink_entity(line)
            ms.add_entity(line)
        case "redraw":
            ms.delete_entity(doc.entitydb[handles[-1]])
            ms.add_line((3, 2), (3, 5), dxfattribs={"layer": "WIRE"})
        case "insert":
            a.dxf.rotation = 180
        case "layer":
            doc.layers.get("WIRE").off()
        case "header":
            doc.header["$ATTMODE"] = 0
        case "typeface":
            doc.styles.get("Standard").dxf.font = "other.shx"
        case "anchor":
            a.attribs[0].dxf.insert = (1, 0)
        case "seqend":
            a.seqend.dxf.owner = a.dxf.handle
        case "owner":
            a.attribs[0].dxf.owner = a.dxf.owner
        case "exchange":
            a.attribs[0], b.attribs[0] = b.attribs[0], a.attribs[0]
            for ref in (a, b):
                ref.attribs[0].dxf.owner = ref.dxf.handle
        case "extra":
            ms.add_text("UNEXPECTED")
    with pytest.raises(ValueError):
        api.delta.compare(before, api.delta.capture(doc), moves)


@pytest.mark.parametrize("fault", ["first", "second", "third", "source", "board", "type", "none"])
def test_replay_refuses_other_inputs_before_reconstruction(api, monkeypatch, fault):
    data = [b"sheet", b"board"]
    monkeypatch.setattr(api.trial, "SOURCE_SHA256", api.sheet.sha(data[0]))
    monkeypatch.setattr(api.trial, "BOARD_SHA256", api.sheet.sha(data[1]))
    monkeypatch.setattr(api.review, "_rebuild", lambda *_: pytest.fail("unexpected reconstruction"))
    monkeypatch.setattr(api.inventory, "_inventory", lambda *_: pytest.fail("unexpected parse"))
    if fault in ("first", "second", "third"):
        data[0] = fault.encode()
    elif fault == "source":
        data[0] += b" "
    elif fault == "board":
        data[1] += b" "
    elif fault == "type":
        data[1] = bytearray(data[1])
    else:
        data[0] = None
    with pytest.raises(ValueError, match="unverified six-terminal memory replay"):
        api.inspect(*data)


def test_existing_file_projection_delegates_and_saves_once(api, monkeypatch):
    calls = []

    class Doc:
        def saveas(self, path):
            calls.append(path)

    def build(*args, **kwargs):
        calls.append((args, kwargs))
        return Doc(), ["A"]

    monkeypatch.setattr(api.cad, "_build_drawing", build)
    opts = {
        "drawing_name": "fixture",
        "supply_review": True,
        "flag_drawer": build,
        "center_names": True,
        "upright_captions": True,
    }
    args = (b"s", {}, {})
    assert api.cad.project(*args, "target", **opts) == ["A"]
    assert calls == [(args, opts), "target"]


@pytest.mark.parametrize("initial", [True, False])
@pytest.mark.parametrize(
    "fault", ["ok", "owner", "end_owner", "terminator", "flag", "reorder", "duplicate", "child"]
)
def test_stream_is_checked_before_owner_normalization(api, initial, fault):
    from io import StringIO

    links = (("A", "B", "C"), ("D", "E", "F"))

    def chain(parent, child, end):
        owner, tail = ("8", parent) if initial else (parent, "8")
        return [
            (0, "INSERT"),
            (5, parent),
            (330, "8"),
            (66, "     1"),
            (0, "ATTRIB"),
            (5, child),
            (330, owner),
            (0, "SEQEND"),
            (5, end),
            (330, tail),
        ]

    rows = chain(*links[0]) + chain(*links[1])
    match fault:
        case "owner":
            rows[6] = (330, "A" if initial else "8")
        case "end_owner":
            rows[9] = (330, "8" if initial else "A")
        case "terminator":
            del rows[7:10]
        case "flag":
            rows[3] = (66, "0")
        case "reorder":
            rows = rows[10:] + rows[:10]
        case "duplicate":
            rows.insert(6, rows[6])
        case "child":
            rows[5], rows[15] = rows[15], rows[5]
    stream = StringIO("".join(f"{k}\n{v}\n" for k, v in rows + [(0, "EOF")]))
    if fault == "ok":
        api.delta.check_stream(stream, links, "8", initial=initial)
        return
    with pytest.raises(ValueError):
        api.delta.check_stream(stream, links, "8", initial=initial)


@pytest.mark.parametrize(
    "fault",
    [
        "empty",
        "duplicate",
        "other",
        "handle",
        "shape",
        "label",
        "both",
        "empty_end",
        "z",
        "bool",
        "nan",
        "inf",
        "large",
        "no_op",
        "collapsed",
        "layer",
        "owner",
    ],
)
def test_native_binding_rejects_ambiguous_or_invalid_plans(api, frame, fault):
    doc, handles, _ = frame
    line = doc.entitydb[handles[0]]
    goal = [1, 2, 0]
    item = {"handle": handles[0], "expected": [[1, 0, 0], [1, 1.746, 0]], "endpoint": {"end": goal}}
    plans = [item]
    match fault:
        case "empty":
            plans.clear()
        case "duplicate":
            plans *= 2
        case "other":
            item["other"] = True
        case "handle":
            item["handle"] = "BAD000"
        case "shape":
            item["expected"][0].append(1)
        case "label":
            item["endpoint"] = {"unknown": goal}
        case "both":
            item["endpoint"]["start"] = goal
        case "empty_end":
            item["endpoint"] = {}
        case "z":
            goal[2] = 0.001
        case "bool":
            item["expected"][0][0] = True
        case "nan":
            goal[1] = math.nan
        case "inf":
            goal[1] = math.inf
        case "large":
            goal[1] = 10**500
        case "no_op":
            goal[1] = line.dxf.end.y
            item["expected"][1][1] += 1e-10
        case "collapsed":
            goal[1] = 0
        case "layer":
            line.dxf.layer = "0"
        case "owner":
            line.dxf.owner = doc.blocks["A"].layout_key
    before = list(line.dxf.end)
    with pytest.raises(ValueError):
        api.projection.bind_endpoints(doc, plans)
    assert list(line.dxf.end) == before
