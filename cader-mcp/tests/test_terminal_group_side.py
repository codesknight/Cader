"""A three-sided geometric observation never establishes a circuit or a wire number."""

import json
from math import inf, nextafter

import pytest

ezdxf = pytest.importorskip("ezdxf")

from test_terminal_group_north import _LABEL, _named  # noqa: E402
from test_terminal_group_outer import _OTHER  # noqa: E402
from test_terminal_group_steps import _read, _settings  # noqa: E402
from test_terminal_group_text import _save  # noqa: E402

from cader_mcp import engineering  # noqa: E402
from cader_mcp.terminal_review import multi_stem_followup  # noqa: E402


def _layout(reverse=False):
    doc, (ref, top, low, title, _, _, upper, _, _), _ = _named(reverse)
    model = doc.modelspace()

    def at(a, b):
        ends = {a, b}
        return next(
            e for e in model.query("LINE") if {tuple(e.dxf.start)[:2], tuple(e.dxf.end)[:2]} == ends
        )

    north = at((50, 136), (50, 140))
    west = at((50, 136), (48, 136))
    east = at((50, 136), (52, 136))
    for e in (ref, top, low, title, upper, north, west, east):
        e.translate(10, 0, 0)
    if reverse:
        east.dxf.start = (63, 136)
    else:
        east.dxf.end = (63, 136)
    last = at((60, 120), (63, 120))

    def stroke(a, b, alt=False):
        e = model.add_line(b, a) if reverse else model.add_line(a, b)
        e.dxf.color = 5 if alt else 3
        if alt:
            e.set_xdata(_OTHER, [(1070, 7)])
        else:
            _settings(e)
        return e

    steps = [
        east,
        stroke((63, 136), (73, 136), True),
        stroke((73, 136), (76, 136)),
        stroke((76, 136), (76, 133)),
        stroke((76, 133), (76, 123), True),
        stroke((76, 123), (76, 120)),
        stroke((76, 120), (73, 120)),
        stroke((73, 120), (63, 120), True),
        last,
    ]
    spokes = [
        north,
        west,
        stroke((76, 136), (76, 139)),
        stroke((76, 136), (78, 136)),
        stroke((76, 120), (78, 120)),
        stroke((76, 120), (76, 117)),
    ]

    def node(e):
        return dict(line=e.dxf.handle, side="end" if reverse != (e is last) else "start")

    legs = []
    for i, (d, a, b) in enumerate(
        (("east", "north", "west"), ("south", "north", "east"), ("west", "east", "south"))
    ):
        row = dict(
            direction=d,
            steps=[
                dict(**node(e), profile="alternate" if j == 1 else "base")
                for j, e in enumerate(steps[3 * i : 3 * i + 3])
            ],
        )
        row[a] = node(spokes[2 * i])
        row[b] = node(spokes[2 * i + 1])
        legs.append(row)
    want = dict(
        scope="frame_side_path",
        legs=legs,
        device_identity_verified=False,
        wire_number_verified=False,
        electrical_verified=False,
        write_authorized=False,
    )
    return doc, steps, spokes, want


def _outer(report):
    return report["group_frame_contacts"][0]["symbols"][1]["outer_junction"]


@pytest.mark.parametrize("fmt", ["asc", "bin"])
@pytest.mark.parametrize("reverse", [False, True])
def test_nine_steps_reference_one_previously_reported_east_arm(tmp_path, fmt, reverse):
    doc, steps, spokes, want = _layout(reverse)
    path = tmp_path / "input.dxf"
    doc.saveas(path, fmt=fmt)
    digest = engineering.digest(path)
    result = engineering.build(path, tmp_path, digest, terminal_plan=True)
    folder = tmp_path / "sheet-1"
    report = json.loads((folder / "terminal-review.json").read_bytes())
    plan = json.loads((folder / "terminal-plan.json").read_bytes())
    junction = _outer(report)
    side = junction["north"]["label_group"]["upper"]["side_path"]
    assert side == want
    end = side["legs"][-1]["steps"][-1]
    assert end["line"] == junction["east"]["line"] and end["side"] != junction["east"]["side"]
    assert len({e.dxf.handle for e in steps + spokes} - {end["line"]}) == 14
    follow = multi_stem_followup(report)
    assert follow["group_frame_side_paths"] == 1
    assert follow["group_frame_side_steps"] == 9
    assert follow["group_frame_side_arms"] == 6
    assert plan["tasks"] == follow["tasks"]
    assert follow["tasks"][-4:] == [
        "check_frame_north_labels",
        "check_frame_side_paths",
        "verify_endpoints_and_cores",
        "repeat_diagnosis",
    ]
    assert _LABEL not in json.dumps([side, follow, plan])
    assert plan["blockers"]["group_frame_review"] == 1 and plan["status"] == "needs_evidence"
    assert (
        not plan["write_authorized"] and not result["edits"] and engineering.digest(path) == digest
    )


def _absent(report, *, label=True):
    if label:
        assert "side_path" not in _outer(report)["north"]["label_group"]["upper"]
    follow = multi_stem_followup(report)
    assert "check_frame_side_paths" not in follow["tasks"]
    assert not any(k.startswith("group_frame_side") for k in follow)
    assert not follow["write_authorized"] and follow["status"] == "needs_evidence"


@pytest.mark.parametrize("fmt", ["asc", "bin"])
@pytest.mark.parametrize(
    "fault",
    [
        "near",
        "next",
        "skew",
        "length",
        "extra",
        "shared",
        "hidden",
        "rise",
        "width",
        "style",
        "field",
        "changed",
        "duplicate",
        "nongroup",
        "branch",
        "fifth",
        "interior",
        "crossing",
        "slanted",
        "short",
        "overlap",
        "point",
        "text",
        "circle",
        "arc",
        "poly",
        "insert",
        "edge",
        "missing_arm",
        "near_arm",
        "tilted_arm",
        "hidden_arm",
        "style_arm",
        "registered_arm",
        "other_role",
        "loop",
    ],
)
def test_ambiguous_or_unbound_side_marks_are_not_traced(tmp_path, fmt, fault):
    doc, steps, arms, _ = _layout()
    m = doc.modelspace()
    alt = steps[4]
    match fault:
        case "near":
            alt.dxf.start = (76, nextafter(133.0, inf))
        case "next":
            steps[2].dxf.start = (nextafter(73.0, inf), 136)
        case "skew":
            alt.dxf.end = (nextafter(76.0, inf), 123)
        case "length":
            steps[3].dxf.end = alt.dxf.start = (76, nextafter(133.0, inf))
        case "extra":
            alt.set_xdata(_OTHER, [(1070, 7), (1070, 7)])
        case "shared":
            doc.groups.new().set_data([alt])
        case "hidden":
            alt.dxf.invisible = 1
        case "rise":
            alt.dxf.start = (76, 133, 1)
        case "width":
            alt.dxf.thickness = 1
        case "style":
            alt.dxf.color = 1
        case "field":
            alt.set_xdata(_OTHER, [(1070, 9)])
        case "changed":
            for e in steps[1::3]:
                e.set_xdata(_OTHER, [(1070, 9)])
        case "duplicate":
            m.add_line((76, 133), (76, 123))
        case "nongroup":
            alt.dxf.layer = "body"
        case "branch":
            m.add_line((76, 133), (79, 133))
        case "fifth":
            m.add_line((76, 120), (78, 122))
        case "interior":
            m.add_line((76, 126), (79, 126))
        case "crossing":
            m.add_line((72, 126), (79, 126))
        case "slanted":
            m.add_line((72, 125), (79, 129))
        case "short":
            steps[7].dxf.end = (64, 120)
        case "overlap":
            m.add_line((76, 122), (76, 128))
        case "point":
            m.add_point((76, 125))
        case "text":
            m.add_text("X", dxfattribs=dict(insert=(76, 125), height=0.5))
        case "circle":
            m.add_circle((76, 125), 0.3)
        case "arc":
            m.add_arc((76, 125), 1, 0, 180)
        case "poly":
            m.add_lwpolyline([(74, 125), (77, 125)])
        case "insert":
            doc.blocks.new("obstacle").add_line((-1, 0), (1, 0))
            m.add_blockref("obstacle", (76, 125))
        case "edge":
            m.add_point((76, 120))
        case "missing_arm":
            m.delete_entity(arms[3])
        case "near_arm":
            arms[3].dxf.start = (nextafter(76.0, inf), 136)
        case "tilted_arm":
            arms[3].dxf.end = (78, nextafter(136.0, inf))
        case "hidden_arm":
            arms[4].dxf.invisible = 1
        case "style_arm":
            arms[2].dxf.color = 2
        case "registered_arm":
            arms[4].set_xdata(_OTHER, [(1070, 7)])
        case "other_role":
            doc.groups.new().set_data([arms[4]])
        case "loop":
            steps[6].dxf.end = (76, 136)
    _absent(_read(_save(tmp_path, doc, fmt)))


@pytest.mark.parametrize("fmt", ["asc", "bin"])
def test_spoke_observation_stops_at_the_corner(tmp_path, fmt):
    doc, _, _, want = _layout()
    # A near end with a tiny skew, beyond the west arm, is not a continuation.
    _settings(doc.modelspace().add_line((nextafter(58.0, inf), 136), (58, 132)))
    report = _read(_save(tmp_path, doc, fmt))
    assert _outer(report)["north"]["label_group"]["upper"]["side_path"] == want


@pytest.mark.parametrize(
    "fault",
    [
        "owner",
        "paper",
        "arm",
        "changed",
        "first",
        "last",
        "style",
        "field",
        "reference",
        "duplicate",
        "extra",
        "display",
        "id",
        "thickness",
    ],
)
def test_source_record_remains_authoritative_even_with_earlier_reader(tmp_path, fault):
    doc, steps, arms, _ = _layout()
    alt = steps[4]
    path = _save(tmp_path, doc, "asc")
    loaded = ezdxf.readfile(path)
    entity, code, new = {
        "owner": (alt, 330, "FFFF"),
        "paper": (alt, 67, "1"),
        "arm": (arms[5], 20, "120.00000000000000001"),
        "changed": (alt, 20, "133.00000000000003"),
        "first": (steps[0], 11, "63.0000000000000001"),
        "last": (steps[-1], 11, "63.0000000000000001"),
        "style": (alt, 48, "1.00000000000000001"),
        "field": (alt, 1070, "12"),
        "reference": (alt, 1001, "DIFFERENT"),
        "duplicate": (alt, 1070, None),
        "extra": (alt, 420, "40"),
        "display": (alt, 60, "1"),
        "id": (doc.appids.get(_OTHER), 2, "OTHER"),
        "thickness": (alt, 39, "1e-500"),
    }[fault]
    data = path.read_text(encoding="utf8")
    offset = data.index(f"  5\n{entity.dxf.handle}\n")
    end = data.index("\n  0\n", offset)
    fields = data[offset:end].split("\n")
    index = next((i for i in range(0, len(fields), 2) if int(fields[i]) == code), None)
    if index is None:
        index = next(i for i in range(0, len(fields), 2) if int(fields[i]) == 1001)
        fields[index:index] = [f"{code:3}", new]
    elif new:
        assert fields[index + 1] != new
        fields[index + 1] = new
    else:
        fields.extend(fields[index : index + 2])
    path.write_text(data[:offset] + "\n".join(fields) + data[end:], encoding="utf8")
    _absent(_read(path, loaded), label=False)


@pytest.mark.parametrize("i", range(14))
def test_no_new_role_may_collide_with_an_earlier_mark(tmp_path, i):
    from cader_mcp.terminal_group_symbols import group_symbol_pairs

    doc, steps, arms, _ = _layout()
    path = _save(tmp_path, doc, "asc")
    h = (steps[:-1] + arms)[i].dxf.handle
    frames = []
    pairs, failed = group_symbol_pairs(
        ezdxf.readfile(path), path, engineering.digest(path), [dict(line=h.lower())], frames=frames
    )
    assert pairs and not failed and frames
    north = frames[0]["symbols"][1]["outer_junction"]["north"]
    assert "side_path" not in north.get("label_group", {}).get("upper", {})


def test_optional_cost_limit_preserves_north_label(tmp_path, monkeypatch):
    from cader_mcp import terminal_group_side as mod

    doc, _, _, _ = _layout()
    monkeypatch.setattr(mod, "_MAX_COMPARISONS", 1)
    report = _read(_save(tmp_path, doc, "bin"))
    _absent(report)
    assert multi_stem_followup(report)["group_frame_north_labels"] == 1


def test_changed_source_invalidates_every_tier(tmp_path, monkeypatch):
    from cader_mcp import terminal_group_side as mod
    from cader_mcp.terminal_group_symbols import group_symbol_pairs

    doc, _, _, _ = _layout()
    path = _save(tmp_path, doc, "bin")
    original = mod._verify

    def changed(file, wanted):
        original(file, wanted)
        with file.open("ab") as f:
            f.write(b" ")

    monkeypatch.setattr(mod, "_verify", changed)
    frames = []
    old = engineering.digest(path)
    pairs, failed = group_symbol_pairs(ezdxf.readfile(path), path, old, [], frames=frames)
    assert failed and not pairs and not frames and old != engineering.digest(path)
