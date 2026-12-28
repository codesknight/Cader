"""Single-step grouped lead geometry is not a wire or a conductivity claim."""

import json
from math import inf, nextafter

import pytest

ezdxf = pytest.importorskip("ezdxf")

from cader_mcp import engineering, terminal_group_steps  # noqa: E402
from cader_mcp.terminal_review import multi_stem_followup, review  # noqa: E402

SETTINGS = ("回路间距", "元件距离", "等分段数")


def _data(obj, **fields):
    for name, value in fields.items():
        obj.set_xdata(name, [(1000, value)])
    return obj


def _settings(line):
    for i, name in enumerate(SETTINGS, 1):
        line.set_xdata(name, [(1070, i)])
    return line


def _anchor(doc, y, lead_end, name):
    m = doc.modelspace()
    point = _data(m.add_point((0, y)), 元件编号=name, 元件端子号="7", 位置="1")
    port = _data(
        m.add_text("7", dxfattribs={"height": 1, "insert": (0.5, y + 0.4)}),
        元件端子号="7",
        位置="1",
    )
    title = _data(
        m.add_text(name, dxfattribs={"height": 1, "insert": (2, y + 1)}),
        元件编号=name,
        元件编号文字=name,
    )
    stroke = _data(m.add_line((-4, y), (4, y), dxfattribs={"layer": "body"}), 元件编号=name)
    doc.groups.new().set_data([point, port, title, stroke])
    return _settings(m.add_line((0, y), (0, lead_end)))


def _sample():
    doc = ezdxf.new("R2018")
    for name in ("元件编号", "元件编号文字", "元件端子号", "位置", *SETTINGS):
        doc.appids.add(name)
    doc.layers.add("body")
    lead = _anchor(doc, 0, -2, "A1")
    peer = _settings(doc.modelspace().add_line((0, -2), (0, -6)))
    return doc, lead, peer


def _write(tmp_path, doc):
    folder = tmp_path / "sheet-1"
    folder.mkdir()
    path = folder / "drawing.dxf"
    doc.saveas(path)
    return path


def _read(path, doc=None):
    sha = engineering.digest(path)
    report = review(doc or ezdxf.readfile(path), sha, sha, source_path=path)
    assert engineering.digest(path) == sha
    return report


def _without_step(report, count=1):
    entries = report["grouped_terminal_ends"]
    assert len(entries) == count and all("continuation" not in item for item in entries)
    tasks = multi_stem_followup(report)
    assert "check_group_leads" not in tasks["tasks"]
    assert not {"group_line_steps", "group_line_elbows", "adjacent_group_steps"} & tasks.keys()
    assert not tasks["write_authorized"] and not tasks["electrical_verified"]


@pytest.mark.parametrize("binary", [False, True])
@pytest.mark.parametrize("turn", ["straight", "elbow", "adjacent"])
@pytest.mark.parametrize("reverse", [False, True])
def test_one_step_only_preserves_the_original_group_blocker(tmp_path, binary, turn, reverse):
    doc, lead, peer = _sample()
    if turn == "elbow":
        peer.dxf.end = (3, -2)
    elif turn == "adjacent":
        peer.dxf.start = (0, nextafter(-2, -inf))
    # The next joint is deliberately outside the scope of the result.
    _settings(doc.modelspace().add_line(peer.dxf.end, (6, -6)))
    if reverse:
        for obj in (lead, peer):
            obj.dxf.start, obj.dxf.end = obj.dxf.end, obj.dxf.start
    path = tmp_path / "input.dxf"
    doc.saveas(path, fmt="bin" if binary else "asc")
    sha = engineering.digest(path)
    receipt = engineering.build(path, tmp_path, sha, terminal_plan=True)
    sheet = tmp_path / "sheet-1"
    report = json.loads((sheet / "terminal-review.json").read_bytes())
    plan = json.loads((sheet / "terminal-plan.json").read_bytes())
    (entry,) = report["grouped_terminal_ends"]
    assert entry["line"] == lead.dxf.handle and "adjacent_coordinate" not in entry
    assert entry["continuation"] == dict(
        scope="group_line_step",
        line=peer.dxf.handle,
        side="end" if reverse else "start",
        turn="elbow" if turn == "elbow" else "straight",
        **({"adjacent_coordinate": True} if turn == "adjacent" else {}),
        electrical_verified=False,
        wire_number_verified=False,
        write_authorized=False,
    )
    followup = multi_stem_followup(report)
    assert followup == receipt["sheets"][0]["route"]["terminal_followup"]
    assert followup["group_line_steps"] == 1 and followup["group_line_elbows"] == int(
        turn == "elbow"
    )
    if turn == "adjacent":
        assert followup["adjacent_group_steps"] == 1
    else:
        assert "adjacent_group_steps" not in followup
    assert (
        plan["tasks"]
        == followup["tasks"]
        == [
            "check_device_register",
            "check_group_terminals",
            "check_group_leads",
            "verify_endpoints_and_cores",
            "repeat_diagnosis",
        ]
    )
    assert report["unresolved"] == [{"reason": "group_terminal_review", "count": 1}]
    assert plan["blockers"]["group_terminal_review"] == 1 and plan["status"] == "needs_evidence"
    assert not plan["write_authorized"] and not (sheet / "terminal-edits.json").exists()
    assert engineering.digest(path) == sha


@pytest.mark.parametrize(
    "fault",
    [
        "missing",
        "missing_first",
        "mismatch",
        "zero",
        "wrong_code",
        "extra",
        "same_extra",
        "wrong_keys",
        "cross_layer",
        "style",
        "hidden",
        "grouped",
        "multiple",
        "hidden_competitor",
        "other_layer_tap",
        "point",
        "inside_point",
        "cross_first",
        "cross_second",
        "overlap_first",
        "overlap_second",
        "diagonal",
        "interior",
        "backwards",
        "near_gap",
        "near_overlap",
        "two_steps",
        "adjacent_bend",
        "adjacent_lateral",
        "elevated",
        "thickness",
        "budget",
    ],
)
def test_competing_or_unbound_continuation_does_not_erase_the_group(tmp_path, monkeypatch, fault):
    doc, lead, peer = _sample()
    m = doc.modelspace()
    app = SETTINGS[0]
    if fault == "missing":
        peer.discard_xdata(app)
    elif fault == "missing_first":
        lead.discard_xdata(app)
    elif fault == "mismatch":
        peer.set_xdata(app, [(1070, 9)])
    elif fault == "zero":
        for obj in (lead, peer):
            obj.set_xdata(app, [(1070, 0)])
    elif fault == "wrong_code":
        peer.set_xdata(app, [(1000, "1")])
    elif fault in ("extra", "same_extra", "wrong_keys"):
        doc.appids.add("EXTRA")
        for obj in (peer,) if fault == "extra" else (peer, lead):
            if fault == "wrong_keys":
                obj.discard_xdata(app)
            obj.set_xdata("EXTRA", [(1070, 1)])
    elif fault == "cross_layer":
        peer.dxf.layer = "body"
    elif fault == "style":
        peer.dxf.color = 2
    elif fault == "hidden":
        peer.dxf.invisible = 1
    elif fault == "grouped":
        doc.groups.new().set_data([peer])
    elif fault == "multiple":
        _settings(m.add_line((0, -2), (4, -2)))
    elif fault == "hidden_competitor":
        m.add_line((0, -2), (5, -1)).dxf.invisible = 1
    elif fault == "other_layer_tap":
        m.add_line((1e-9, -3), (1, -3)).dxf.layer = "body"
    elif fault == "point":
        m.add_point((0, -2))
    elif fault == "inside_point":
        m.add_point((0, -1))
    elif fault == "cross_first":
        m.add_line((-1, -0.5), (1, -1.5))
    elif fault == "cross_second":
        m.add_line((-1, -5), (1, -3))
    elif fault == "overlap_first":
        m.add_line((0, -0.5), (0, -1))
    elif fault == "overlap_second":
        m.add_line((0, -4), (0, -8))
    elif fault == "diagonal":
        peer.dxf.end = (1, -5)
    elif fault == "interior":
        peer.dxf.start, peer.dxf.end = (-1, -2), (1, -2)
    elif fault == "backwards":
        peer.dxf.end = (0, -1)
    elif fault == "near_gap":
        peer.dxf.start = (0, -2 - 1e-9)
    elif fault == "near_overlap":
        peer.dxf.start = (0, nextafter(-2, 0))
    elif fault == "two_steps":
        peer.dxf.start = (0, nextafter(nextafter(-2, -inf), -inf))
    elif fault == "adjacent_bend":
        y = nextafter(-2, -inf)
        peer.dxf.start, peer.dxf.end = (0, y), (1, y)
    elif fault == "adjacent_lateral":
        for entity in m:
            entity.translate(1, 0, 0)
        x = nextafter(1, inf)
        peer.dxf.start, peer.dxf.end = (x, -2), (x, -6)
    elif fault == "elevated":
        peer.dxf.end = (0, -6, 1)
    elif fault == "thickness":
        peer.dxf.thickness = 1
    elif fault == "budget":
        monkeypatch.setattr(terminal_group_steps, "_MAX_COMPARISONS", 1)
    _without_step(_read(_write(tmp_path, doc)))


@pytest.mark.parametrize("shared", [True, False])
def test_no_reuse_of_a_lead_or_of_the_same_next_segment(tmp_path, shared):
    doc, _, peer = _sample()
    if not shared:
        doc.modelspace().delete_entity(peer)
    _anchor(doc, -8, -6 if shared else -2, "B2")
    _without_step(_read(_write(tmp_path, doc)), 2)


@pytest.mark.parametrize(
    "fault", ["raw_duplicate", "raw_mismatch", "removed_registration", "owner"]
)
def test_step_cannot_be_restored_by_loader_normalization(tmp_path, fault):
    doc, _, peer = _sample()
    path = _write(tmp_path, doc)
    loaded = ezdxf.readfile(path)
    tags = path.read_text(encoding="utf8").splitlines()
    h = peer.dxf.handle
    start = next(i for i in range(0, len(tags), 2) if tags[i].strip() == "5" and tags[i + 1] == h)
    field = next(i for i in range(start, len(tags), 2) if tags[i].strip() == "1001")
    if fault == "raw_duplicate":
        tags[field:field] = [tags[field], tags[field + 1], "1070", "99"]
    elif fault == "raw_mismatch":
        tags[field + 3] = "99"
    elif fault == "removed_registration":
        a = doc.appids.get(SETTINGS[0]).dxf.handle
        index = next(
            i for i in range(0, len(tags), 2) if tags[i].strip() == "5" and tags[i + 1] == a
        )
        name = next(i for i in range(index, len(tags), 2) if tags[i].strip() == "2")
        tags[name + 1] = "OTHER"
    elif fault == "owner":
        assert tags[start + 2].strip() == "330"
        tags[start + 3] = doc.rootdict.dxf.handle
    path.write_text("\n".join(tags) + "\n", encoding="utf8")
    if fault == "owner":
        report = _read(path)
        assert "grouped_terminal_ends" not in report
        assert report["unresolved"] == [{"reason": "group_terminal_unverified"}]
    else:
        _without_step(_read(path, loaded))
