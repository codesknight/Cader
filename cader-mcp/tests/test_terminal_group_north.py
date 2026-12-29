"""No device claim follows from a coincident pair and matching display strings."""

import json
from math import inf, nextafter

import pytest

ezdxf = pytest.importorskip("ezdxf")

from test_terminal_group_frames import _field  # noqa: E402
from test_terminal_group_outer import _routes  # noqa: E402
from test_terminal_group_steps import _read, _settings  # noqa: E402
from test_terminal_group_text import _save  # noqa: E402

from cader_mcp import engineering  # noqa: E402
from cader_mcp.terminal_group_source import DEVICE, SYMBOL_SIDE, TITLE  # noqa: E402
from cader_mcp.terminal_review import multi_stem_followup  # noqa: E402

_LABEL = "TEST23"


def _named(reverse=False):
    doc, rows, _ = _routes(reverse=reverse)
    block = doc.blocks.new("indicator")
    body = block.add_line((4, 0), (0, 0))
    block.add_line((1, 0), (2, 1))
    block.add_line((2, 1), (3, 0))
    block.add_arc((2, 0), 0.5, 0, 180)
    block.add_arc((2, 0), 0.5, 180, 360)
    m = doc.modelspace()

    def stroke(a, b):
        e = _settings(m.add_line(b, a) if reverse else m.add_line(a, b))
        e.dxf.color = 3
        return e

    def pair(x):
        ref = m.add_blockref(
            block.name,
            (x, 132),
            dxfattribs=dict(layer="body", rotation=270, xscale=2, yscale=2, zscale=2),
        )
        a = m.add_point((x, 132), dxfattribs=dict(layer="marks"))
        b = m.add_point((x, 124), dxfattribs=dict(layer="marks"))
        _field(a, SYMBOL_SIDE, "Left")
        _field(b, SYMBOL_SIDE, "Right")
        return ref, a, b

    known = pair(80)
    doc.groups.new().set_data(known)
    stroke((80, 124), (80, 120))
    stroke((80, 132), (80, 136))
    ref, top, low = pair(50)
    title = m.add_text(
        _LABEL,
        dxfattribs=dict(
            layer="letters", height=2, insert=(42, 127), align_point=(44, 127), halign=1
        ),
    )
    _field(title, TITLE, _LABEL)
    group = doc.groups.new()
    group.set_data([top, title, ref, low])
    for obj in group:
        _field(obj, DEVICE, _LABEL)
    upper = stroke((50, 132), (50, 136))
    for q in ((50, 140), (48, 136), (52, 136)):
        stroke((50, 136), q)
    want = dict(
        scope="frame_north_label",
        group=group.dxf.handle,
        insert=ref.dxf.handle,
        title=title.dxf.handle,
        block_line=body.dxf.handle,
        upper=dict(
            point=top.dxf.handle,
            line=upper.dxf.handle,
            side="end" if reverse else "start",
            block_side="end",
        ),
        lower=dict(point=low.dxf.handle, block_side="start"),
        device_identity_verified=False,
        wire_number_verified=False,
        electrical_verified=False,
        write_authorized=False,
    )
    return doc, (ref, top, low, title, group, body, upper, rows[0][1], known), want


def _north(report):
    return report["group_frame_contacts"][0]["symbols"][0]["outer_junction"]["north"]


@pytest.mark.parametrize("fmt", ["asc", "bin"])
@pytest.mark.parametrize("reverse", [False, True])
def test_label_is_local_to_a_distinct_new_placement(tmp_path, fmt, reverse):
    doc, (_, _, _, _, _, _, _, prior, _), want = _named(reverse)
    path = tmp_path / "input.dxf"
    doc.saveas(path, fmt=fmt)
    sha = engineering.digest(path)
    manifest = engineering.build(path, tmp_path, sha, terminal_plan=True)
    folder = tmp_path / "sheet-1"
    data = (folder / "terminal-review.json").read_bytes()
    report = json.loads(data)
    plan = json.loads((folder / "terminal-plan.json").read_bytes())
    north = _north(report)
    assert north["label_group"] == want and north["line"] == prior.dxf.handle
    assert "symbol_point" not in north
    old = report["group_symbol_pairs"][0]
    assert old["insert"] != want["insert"]
    assert all(e["block_line"] == want["block_line"] for e in old["ends"])
    follow = multi_stem_followup(report)
    assert follow["group_frame_north_labels"] == 1 and follow["group_frame_outer_reused"] == 0
    assert follow["tasks"][-4:] == [
        "check_frame_outer_junctions",
        "check_frame_north_labels",
        "verify_endpoints_and_cores",
        "repeat_diagnosis",
    ]
    assert plan["tasks"] == follow["tasks"] and plan["status"] == "needs_evidence"
    assert plan["blockers"]["group_frame_review"] == 1 and not plan["write_authorized"]
    assert _LABEL.encode() not in data and _LABEL not in json.dumps([plan, follow])
    assert manifest["edits"] == 0 and engineering.digest(path) == sha


def _absent(report):
    follow = multi_stem_followup(report)
    assert "check_frame_north_labels" not in follow["tasks"]
    assert "group_frame_north_labels" not in follow
    assert not follow["write_authorized"] and follow["status"] == "needs_evidence"
    for frame in report.get("group_frame_contacts", []):
        for symbol in frame["symbols"]:
            assert "label_group" not in symbol.get("outer_junction", {}).get("north", {})


@pytest.mark.parametrize("fmt", ["asc", "bin"])
@pytest.mark.parametrize(
    "fault",
    [
        "device",
        "title",
        "caption",
        "duplicate",
        "other",
        "swap",
        "group",
        "extra",
        "empty",
        "markup",
        "concealed",
        "no_plot",
        "invisible",
        "right",
        "baseline",
        "outside",
        "rotated",
        "occluded",
        "point",
        "circle",
        "crossing",
        "lower",
        "shift",
        "tilted",
        "skew",
        "profile",
        "no_fork",
        "unknown",
        "crowded",
        "filled",
        "upper_owner",
    ],
)
def test_competition_or_incomplete_label_withdraws_claim(tmp_path, fmt, fault):
    doc, (ref, top, low, title, group, _, upper, _, _), _ = _named()
    m = doc.modelspace()
    match fault:
        case "device":
            _field(top, DEVICE, "OTHER")
        case "title":
            _field(title, TITLE, "OTHER")
        case "caption":
            title.dxf.text = "OTHER"
        case "duplicate":
            m.add_text(_LABEL.lower(), dxfattribs=dict(insert=(150, 155)))
        case "other":
            _field(m.add_point((150, 155)), DEVICE, _LABEL.lower())
        case "swap":
            _field(low, SYMBOL_SIDE, "Left")
            _field(top, SYMBOL_SIDE, "Right")
        case "group":
            group.set_data([ref, title, top])
        case "extra":
            ref.set_xdata(DEVICE, [(1000, _LABEL), (1000, _LABEL)])
        case "empty" | "markup":
            s = " " if fault == "empty" else "%%uTAG"
            title.dxf.text = s
            _field(title, TITLE, s)
            for obj in group:
                _field(obj, DEVICE, s)
        case "concealed":
            title.dxf.invisible = 1
        case "no_plot":
            doc.layers.get("letters").dxf.plot = 0
        case "invisible":
            ref.dxf.invisible = 1
        case "right":
            title.dxf.insert = (52, 127)
            title.dxf.align_point = (54, 127)
        case "baseline":
            title.dxf.align_point = (44, nextafter(127.0, inf))
        case "outside":
            title.dxf.insert = (42, 134)
            title.dxf.align_point = (44, 134)
        case "rotated":
            title.dxf.rotation = 180
        case "occluded":
            m.add_line((43, 126), (43, 128))
        case "point":
            m.add_point((44, 127))
        case "circle":
            m.add_circle((44, 127), 0.3)
        case "crossing":
            m.add_line((49, 134), (51, 134))
        case "lower":
            m.add_line((49, 122), (51, 122))
        case "shift":
            upper.dxf.start = (nextafter(50.0, inf), 132)
        case "tilted":
            ref.dxf.rotation = nextafter(270.0, inf)
        case "skew":
            ref.dxf.xscale = nextafter(2.0, inf)
        case "profile":
            upper.dxf.color = 1
        case "no_fork":
            upper.dxf.end = (50, 135)
        case "unknown":
            upper.dxf.invisible = 1
        case "crowded":
            m.add_point((50, 132))
        case "filled":
            m.add_circle((50, 134), 0.2)
        case "upper_owner":
            doc.groups.new().set_data([upper])
    _absent(_read(_save(tmp_path, doc, fmt)))


@pytest.mark.parametrize(
    "fault",
    [
        "ref",
        "body",
        "title",
        "top",
        "owner",
        "display",
        "field",
        "upper",
        "anchor",
        "duplicate",
        "app",
    ],
)
def test_raw_evidence_must_match_loaded_document(tmp_path, fault):
    doc, (ref, top, _, title, _, body, upper, _, _), _ = _named()
    path = _save(tmp_path, doc, "asc")
    loaded = ezdxf.readfile(path)
    entity, code, new = {
        "ref": (ref, 50, "270.0000000000000001"),
        "body": (body, 10, "4.00000000000000001"),
        "top": (top, 20, "132.0000000000000001"),
        "title": (title, 1000, "bad"),
        "owner": (top, 330, "BAD"),
        "display": (title, 1, "BAD"),
        "field": (ref, 1000, "BAD"),
        "upper": (upper, 1070, "20"),
        "anchor": (title, 11, "44.00000000000000001"),
        "duplicate": (ref, 1000, None),
        "app": (doc.appids.get(DEVICE), 2, "BROKEN"),
    }[fault]
    data = path.read_text(encoding="utf8")
    offset = data.index(f"  5\n{entity.dxf.handle}\n")
    end = data.index("\n  0\n", offset)
    fields = data[offset:end].split("\n")
    index = next(i for i in range(0, len(fields), 2) if int(fields[i]) == code)
    if new:
        assert fields[index + 1] != new
        fields[index + 1] = new
    else:
        fields.extend(fields[index : index + 2])
    path.write_text(data[:offset] + "\n".join(fields) + data[end:], encoding="utf8")
    _absent(_read(path, loaded))


def test_budget_loses_only_the_optional_observation(tmp_path, monkeypatch):
    from cader_mcp import terminal_group_north as mod

    doc, _, _ = _named()
    monkeypatch.setattr(mod, "_MAX_COMPARISONS", 1)
    report = _read(_save(tmp_path, doc, "asc"))
    assert _north(report)["line"]
    _absent(report)


def test_round_trip_cannot_admit_single_coordinate_neighbours():
    from cader_mcp.terminal_group_north_source import _reciprocal

    pos = [20.0, 18.953846153846154, 1.02, 1.0256410256410255]
    assert _reciprocal(*pos)
    for i, value in enumerate(pos):
        for bound in (-inf, inf):
            other = pos.copy()
            other[i] = nextafter(value, bound)
            assert not _reciprocal(*other)


@pytest.mark.parametrize("index", [0, 1, 2, 3, 6])
def test_conflicting_role_does_not_gain_new_meaning(tmp_path, index):
    from cader_mcp.terminal_group_symbols import group_symbol_pairs

    doc, objects, _ = _named()
    path = _save(tmp_path, doc, "asc")
    frames = []
    pairs, failed = group_symbol_pairs(
        ezdxf.readfile(path),
        path,
        engineering.digest(path),
        [{"line": objects[index].dxf.handle}],
        frames=frames,
    )
    assert pairs and not failed
    arm = frames[0]["symbols"][0]["outer_junction"]["north"]
    assert "label_group" not in arm
