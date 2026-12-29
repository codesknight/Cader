"""Frame strokes crossing local symbol endpoints remain independent, blank evidence."""

import json
from math import nextafter

import pytest

ezdxf = pytest.importorskip("ezdxf")

from test_terminal_group_fills import _disk  # noqa: E402
from test_terminal_group_steps import SETTINGS, _read, _settings  # noqa: E402
from test_terminal_group_symbols import _symbol  # noqa: E402
from test_terminal_group_text import _save  # noqa: E402

from cader_mcp import engineering, terminal_group_frames, terminal_group_symbols, terminal_plan  # noqa: E402
from cader_mcp.terminal_group_frame_source import DIRECTION_APP, FRAME_APP  # noqa: E402
from cader_mcp.terminal_group_source import DEVICE, SYMBOL_SIDE, TITLE  # noqa: E402
from cader_mcp.terminal_review import multi_stem_followup  # noqa: E402


def _field(e, key, value):
    e.set_xdata(key, [(1000, value)])


def _body(doc, name="local"):
    block = doc.blocks.new(name)
    attrs = dict(layer="detail", linetype="BYBLOCK", color=0, lineweight=-2)
    block.add_line((1, 0), (0, 0), dxfattribs=attrs)
    block.add_line((4, 0), (3, 0), dxfattribs=attrs)
    block.add_circle((2, 0), 1, dxfattribs=attrs)
    block.add_line((1, -2), (3, 1), dxfattribs=attrs)
    return block


def _drawing(n=2, *, reverse=False, letter=False, other=False):
    if other:
        doc, _, _ = _symbol()
    else:
        doc = ezdxf.new("R2018")
        doc.layers.add("marks")
        doc.layers.add("body")
        for name in (*SETTINGS, SYMBOL_SIDE):
            doc.appids.add(name)
    for name in (TITLE, DEVICE, DIRECTION_APP, FRAME_APP):
        doc.appids.add(name)
    doc.layers.add("detail")
    doc.layers.add("letters")
    doc.styles.get("Standard").dxf.font = "txt.shx"
    model = doc.modelspace()
    block = _body(doc)
    right = 40 + (n + 1) * 10
    corners = [(40, 100), (right, 100), (right, 70), (40, 70)]
    edges = []
    for i, a in enumerate(corners):
        b = corners[(i + 1) % 4]
        edge = model.add_line(
            b if reverse else a, a if reverse else b, dxfattribs=dict(layer="body")
        )
        _field(edge, DIRECTION_APP, "1")
        _field(edge, DEVICE, " ")
        edges.append(edge)
    title = model.add_text(
        " ",
        dxfattribs=dict(height=1, layer="letters", insert=(35, 88), halign=2, align_point=(35, 88)),
    )
    for key in (DEVICE, TITLE):
        _field(title, key, " ")
    frame = doc.groups.new()
    frame.set_data([title, *reversed(edges)])
    _field(frame, FRAME_APP, "marker")
    rows = []
    components = []
    for i in reversed(range(n)):
        x = 50 + i * 10
        ref = model.add_blockref(
            block.name,
            (x, 100),
            dxfattribs=dict(layer="body", rotation=270, xscale=2, yscale=2, zscale=2),
        )
        tips = []
        wires = []
        ends = []
        for j, (y, far) in enumerate(((100, 104), (92, 88))):
            pt = model.add_point((x, y), dxfattribs=dict(layer="marks"))
            _field(pt, SYMBOL_SIDE, "Right" if j else "Left")
            tips.append(pt)
            lead = model.add_line((x, far), (x, y)) if reverse else model.add_line((x, y), (x, far))
            wires.append(_settings(lead))
            ends.append(
                dict(
                    point=pt.dxf.handle,
                    line=lead.dxf.handle,
                    side="end" if reverse else "start",
                    block_line=block[j].dxf.handle,
                    block_side="start" if j else "end",
                )
            )
        g = doc.groups.new()
        g.set_data([tips[1], ref, tips[0]])
        mark = (
            model.add_text("X", dxfattribs=dict(insert=(x + 0.75, 87.8), height=1, layer="letters"))
            if letter
            else None
        )
        rows.append(dict(group=g.dxf.handle, insert=ref.dxf.handle, ends=ends))
        components.append((g, ref, tips, wires, mark))
    expected = dict(
        scope="group_frame_contact",
        group=frame.dxf.handle,
        title=title.dxf.handle,
        title_state="blank",
        edges=[e.dxf.handle for e in edges],
        circle=block[2].dxf.handle,
        diagonal=block[3].dxf.handle,
        symbols=list(reversed(rows)),
        device_identity_verified=False,
        wire_number_verified=False,
        electrical_verified=False,
        write_authorized=False,
    )
    return doc, (frame, title, edges, block, list(reversed(components))), expected


def _absent(report):
    assert "group_frame_contacts" not in report
    assert "group_symbol_pairs" not in report
    assert report["unresolved"] == [dict(reason="group_symbol_unverified")]
    follow = multi_stem_followup(report)
    assert follow["group_symbol_unverified"]
    assert not {"group_frame_contacts", "group_frame_symbols"} & follow.keys()
    assert "check_group_frame_contacts" not in follow["tasks"]
    assert not follow["write_authorized"] and follow["status"] == "needs_evidence"


@pytest.mark.parametrize("fmt", ["asc", "bin"])
@pytest.mark.parametrize("other", [False, True])
@pytest.mark.parametrize("letter", [False, True])
@pytest.mark.parametrize("n", [2, 4])
@pytest.mark.parametrize("reverse", [False, True])
def test_blank_frame_contacts_are_never_symbol_pairs_or_edits(
    tmp_path, fmt, other, letter, n, reverse
):
    doc, _, want = _drawing(n, reverse=reverse, letter=letter, other=other)
    path = tmp_path / "input.dxf"
    doc.saveas(path, fmt=fmt)
    sha = engineering.digest(path)
    manifest = engineering.build(path, tmp_path, sha, terminal_plan=True)
    folder = tmp_path / "sheet-1"
    report = json.loads((folder / "terminal-review.json").read_bytes())
    plan = json.loads((folder / "terminal-plan.json").read_bytes())
    assert report["group_frame_contacts"] == [want]
    assert report["unresolved"][-1] == dict(reason="group_frame_review", count=1)
    assert len(report.get("group_symbol_pairs", [])) == int(other)
    assert "grouped_terminal_ends" not in report
    assert terminal_plan.review_blockers(dict(report, unresolved=[]), [])["group_frame_review"] == 1
    follow = multi_stem_followup(report)
    assert follow == manifest["sheets"][0]["route"]["terminal_followup"]
    assert follow["group_frame_contacts"] == 1 and follow["group_frame_symbols"] == n
    assert bool(follow.get("group_symbol_unverified")) != other
    start = (
        ["check_device_register", "check_group_symbol_pairs"]
        if other
        else ["check_device_source", "check_device_register"]
    )
    assert (
        follow["tasks"]
        == plan["tasks"]
        == [*start, "check_group_frame_contacts", "verify_endpoints_and_cores", "repeat_diagnosis"]
    )
    assert (
        not follow["write_authorized"]
        and not follow["device_identity_verified"]
        and not follow["electrical_verified"]
    )
    assert plan["status"] == "needs_evidence" and plan["blockers"]["group_frame_review"] == 1
    assert (
        manifest["edits"] == 0
        and not plan["write_authorized"]
        and not (folder / "terminal-edits.json").exists()
    )
    assert engineering.digest(path) == sha


@pytest.mark.parametrize("fmt", ["asc", "bin"])
@pytest.mark.parametrize(
    "fault",
    [
        "label",
        "tabs",
        "title_field",
        "align",
        "title_layer",
        "hidden",
        "frame_tag",
        "direction",
        "axis",
        "missing_app",
        "extra_field",
        "missing_member",
        "stroke_color",
        "one_ulp",
        "off_center",
        "not_closed",
        "below",
        "side",
        "scale",
        "top_layer",
        "mixed",
        "outside",
        "shared",
        "centre",
        "radius",
        "vertical",
        "inside_disk",
        "offset",
        "layer_zero",
        "axis_gap",
        "extra_member",
        "body_style",
        "altered_definition",
        "near_point",
        "extra_point",
        "other_group",
        "overlap",
        "lean",
        "crossing",
        "hidden_crossing",
        "hatch",
        "circle",
        "lower",
        "top_text",
        "nested",
    ],
)
def test_withhold_incomplete_or_competing_frames(tmp_path, fmt, fault):
    doc, (group, title, edges, block, components), _ = _drawing()
    _, ref, (p, q), (upper, lower), _ = components[0]
    model = doc.modelspace()
    if fault == "label":
        title.dxf.text = "A"
    elif fault == "tabs":
        title.dxf.text = "\t"
    elif fault == "title_field":
        _field(title, DEVICE, "A")
    elif fault == "align":
        title.dxf.align_point = (51, 88)
    elif fault == "title_layer":
        title.dxf.layer = "body"
    elif fault == "hidden":
        edges[-1].dxf.invisible = 1
    elif fault == "frame_tag":
        group.discard_xdata(FRAME_APP)
    elif fault == "direction":
        _field(edges[0], DIRECTION_APP, "2")
    elif fault == "axis":
        _field(edges[1], DEVICE, "A")
    elif fault == "missing_app":
        doc.appids.remove(FRAME_APP)
    elif fault == "extra_field":
        _field(edges[1], TITLE, " ")
    elif fault == "missing_member":
        group.set_data([title, *edges[:-1]])
    elif fault == "stroke_color":
        edges[2].dxf.color = 1
    elif fault == "one_ulp":
        upper.dxf.start = (50, nextafter(100, 101))
    elif fault == "off_center":
        q.dxf.location = (nextafter(50, 49), 92)
    elif fault == "not_closed":
        edges[1].dxf.start = (70, 99)
    elif fault == "below":
        lower.dxf.end = (50, 65)
    elif fault == "side":
        _field(p, SYMBOL_SIDE, "Right")
    elif fault == "scale":
        ref.dxf.yscale = 1
    elif fault == "top_layer":
        upper.dxf.layer = "body"
    elif fault == "mixed":
        _field(components[1][3][1], DEVICE, " ")
    elif fault == "outside":
        lower.dxf.end = (50, 93)
    elif fault == "shared":
        model.add_blockref(block.name, (50, 100))
    elif fault == "centre":
        block[2].dxf.center = (2, 0.01)
    elif fault == "radius":
        block[2].dxf.radius = nextafter(1, 2)
    elif fault == "vertical":
        block[3].dxf.end = (1, 1)
    elif fault == "inside_disk":
        block[3].dxf.end = (2, 0.5)
    elif fault == "offset":
        block[3].dxf.end = (-2, 1)
    elif fault == "layer_zero":
        for e in block:
            e.dxf.layer = "0"
    elif fault == "axis_gap":
        block[0].dxf.start = (1.01, 0)
    elif fault == "extra_member":
        block.add_point((5, 0))
    elif fault == "body_style":
        block[0].dxf.color = 1
    elif fault == "altered_definition":
        ref.dxf.name = _body(doc, "other").name
    elif fault == "near_point":
        model.add_point((55, nextafter(100, 101)))
    elif fault == "extra_point":
        model.add_point((50, 100))
    elif fault == "other_group":
        doc.groups.new().set_data([upper, lower])
    elif fault == "overlap":
        model.add_line((51, 100), (52, 100))
    elif fault == "lean":
        upper.dxf.end = (51, 104)
    elif fault == "crossing":
        model.add_line((54, 98), (56, 102))
    elif fault == "hidden_crossing":
        model.add_line((55, 98), (55, 102), dxfattribs=dict(invisible=1))
    elif fault == "hatch":
        doc.layers.add("dots")
        _disk(model, (55, 100))
    elif fault == "circle":
        model.add_circle((55, 101), 2)
    elif fault == "lower":
        model.add_line((49, 89), (51, 89))
    elif fault == "top_text":
        model.add_text("X", dxfattribs=dict(insert=(50.75, 104.2), height=1))
    elif fault == "nested":
        nested = doc.blocks.new("crossing")
        nested.add_line((0, 0), (0, 2))
        model.add_blockref(nested.name, (55, 99))
    else:
        raise AssertionError(fault)
    _absent(_read(_save(tmp_path, doc, fmt)))


@pytest.mark.parametrize("fmt", ["asc", "bin"])
@pytest.mark.parametrize(
    "fault",
    [
        "many",
        "lowercase",
        "rotate",
        "aligned",
        "contested",
        "anchor",
        "axis",
        "left",
        "duplicate",
        "angle",
        "flag",
        "width",
        "group",
        "style",
        "height",
        "bbox",
    ],
)
def test_limited_neighbour_exception_is_not_a_clearance_claim(tmp_path, monkeypatch, fmt, fault):
    doc, (_, _, _, _, components), _ = _drawing(letter=True)
    letter = components[0][-1]
    d = letter.dxf
    if fault == "many":
        d.text = "AB"
    elif fault == "lowercase":
        d.text = "a"
    elif fault == "rotate":
        d.rotation = 1
    elif fault == "aligned":
        d.align_point = (55, 88)
    elif fault == "contested":
        _field(letter, DEVICE, "A")
    elif fault == "anchor":
        d.insert = (50.5, 87.8)
    elif fault == "axis":
        d.insert = (50.75, 88.2)
    elif fault == "left":
        d.insert = (49, 87.8)
    elif fault == "duplicate":
        doc.modelspace().add_text("Y", dxfattribs=dict(insert=(51, 87.8), height=1))
    elif fault == "angle":
        d.oblique = 30
    elif fault == "flag":
        d.text_generation_flag = 2
    elif fault == "width":
        d.width = 2
    elif fault == "group":
        doc.groups.new().set_data([letter])
    elif fault == "style":
        doc.styles.get("Standard").dxf.font = "folder/font.ttf"
    elif fault == "height":
        d.height = 2
    elif fault == "bbox":
        from ezdxf import bbox
        from ezdxf.math import BoundingBox

        monkeypatch.setattr(
            bbox, "extents", lambda *a, **k: BoundingBox([(49, 86, 0), (51, 89, 0)])
        )
    else:
        raise AssertionError(fault)
    _absent(_read(_save(tmp_path, doc, fmt)))


def test_single_contact_is_insufficient(tmp_path):
    doc, _, _ = _drawing(1)
    _absent(_read(_save(tmp_path, doc, "asc")))


@pytest.mark.parametrize("limit", ["_MAX_FRAMES", "_MAX_COMPARISONS", "_MAX_SYMBOLS"])
def test_limits_preserve_prior_independent_evidence(tmp_path, monkeypatch, limit):
    doc, _, _ = _drawing(other=True)
    path = _save(tmp_path, doc, "bin")
    before = _read(path)
    assert before["group_frame_contacts"]
    monkeypatch.setattr(terminal_group_frames, limit, 0)
    after = _read(path)
    assert "group_frame_contacts" not in after
    assert after["group_symbol_pairs"] == before["group_symbol_pairs"]
    assert after["unresolved"] == [dict(reason="group_symbol_review", count=1)]


def test_frame_alone_independently_blocks_simulation(tmp_path, monkeypatch):
    doc, _, _ = _drawing()
    path = _save(tmp_path, doc, "asc")
    report = _read(path)
    report["unresolved"] = []
    report["summary"].update(status="review", unresolved=0, candidates=1)
    assert terminal_plan.review_blockers(report, [])["group_frame_review"] == 1
    monkeypatch.setattr(terminal_plan, "simulate", lambda *a, **k: pytest.fail("no simulation"))
    plan = terminal_plan.plan(path, report, "0" * 64, warnings=[])
    assert plan["status"] == "needs_evidence" and "edits_file" not in plan
    assert not path.with_name("terminal-edits.json").exists()


def test_any_prior_scalar_role_forbids_frame_reuse(tmp_path):
    doc, (group, title, edges, block, components), _ = _drawing(letter=True)
    path = _save(tmp_path, doc, "asc")
    sha = engineering.digest(path)
    original = ezdxf.readfile(path)
    g, ref, tips, wires, letter = components[0]
    for used in (group, title, *edges, g, ref, *tips, *wires, letter, *block):
        frames = []
        pairs, rejected = terminal_group_symbols.group_symbol_pairs(
            original, path, sha, [dict(prior=used.dxf.handle)], frames=frames
        )
        assert not pairs and rejected and not frames


@pytest.mark.parametrize(
    "fault",
    [
        "frame_member",
        "frame_app",
        "registry",
        "reactor",
        "title",
        "title_tag",
        "edge_role",
        "edge_position",
        "edge_style",
        "circle_radius",
        "circle_owner",
        "diagonal_endpoint",
        "point_role",
        "font",
        "letter",
        "mark_location",
        "end_location",
    ],
)
def test_raw_tags_must_match_even_if_loaded_data_looks_valid(tmp_path, fault):
    doc, (group, title, edges, block, components), _ = _drawing(letter=True)
    _, _, tips, wires, letter = components[0]
    path = _save(tmp_path, doc, "asc")
    loaded = ezdxf.readfile(path)
    assert _read(path, loaded)["group_frame_contacts"]
    raw = path.read_text(encoding="utf8")
    entity, code, new_value = {
        "frame_member": (group, 340, "BAD"),
        "frame_app": (group, 1001, "OTHER"),
        "registry": (doc.appids.get(FRAME_APP), 2, "OTHER"),
        "reactor": (edges[0], 330, "BAD"),
        "title": (title, 1, "X"),
        "title_tag": (title, 1000, "X"),
        "edge_role": (edges[1], 1000, "4"),
        "edge_position": (edges[0], 20, "99.0"),
        "edge_style": (edges[0], 8, "letters"),
        "circle_radius": (block[2], 40, "2.0"),
        "circle_owner": (block[2], 330, "BAD"),
        "diagonal_endpoint": (block[3], 11, "2.0"),
        "point_role": (tips[1], 1000, "Left"),
        "font": (doc.styles.get("Standard"), 3, "other.shx"),
        "letter": (letter, 1, "Y"),
        "mark_location": (letter, 10, "50.1"),
        "end_location": (wires[0], 20, "99.0"),
    }[fault]
    offset = raw.index(f"  5\n{entity.dxf.handle}\n")
    stop = raw.index("\n  0\n", offset)
    fields = raw[offset:stop].split("\n")
    pos = next(i + 1 for i in range(0, len(fields), 2) if int(fields[i]) == code)
    assert fields[pos] != new_value
    fields[pos] = new_value
    path.write_text(raw[:offset] + "\n".join(fields) + raw[stop:], encoding="utf8")
    _absent(_read(path, loaded))


@pytest.mark.parametrize("failure", ["no_path", "stale_digest", "truncated"])
def test_no_unbound_frame_report(tmp_path, failure):
    doc, _, _ = _drawing()
    path = _save(tmp_path, doc, "asc")
    loaded = ezdxf.readfile(path)
    if failure == "truncated":
        path.write_bytes(path.read_bytes()[:-128])
    sha = engineering.digest(path)
    pairs = []
    result = terminal_group_symbols.group_symbol_pairs(
        loaded,
        None if failure == "no_path" else path,
        "0" * 64 if failure == "stale_digest" else sha,
        [],
        frames=pairs,
    )
    assert result == ([], True) and not pairs
