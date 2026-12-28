"""Device tags, hidden locators and explicit wire pointers remain observations."""

import json

import pytest

ezdxf = pytest.importorskip("ezdxf")

from cader_mcp import engineering, terminal_device_wires  # noqa: E402
from cader_mcp.terminal_plan import review_blockers  # noqa: E402
from cader_mcp.terminal_review import multi_stem_followup, review  # noqa: E402

APP = "VIA_WD_WNPTR"


def _attribute(block, ref, tag, x, text, *, hidden=False):
    flags = {"flags": int(hidden)}
    definition = block.add_attdef(tag, (x, 0), dxfattribs=flags)
    where = ref.matrix44().transform(definition.dxf.insert)
    attr = ref.add_attrib(tag, text, where, dxfattribs=flags)
    attr.dxf.owner = ref.dxf.handle
    return attr


def _example():
    doc = ezdxf.new("R2018")
    doc.appids.add(APP)
    m = doc.modelspace()
    symbol = doc.blocks.new("DEVICE", base_point=(2, 0))
    symbol.add_line((0, 0), (4, 0))
    ref = m.add_blockref("DEVICE", (1, 0), dxfattribs={"xscale": 0.5, "yscale": 0.5})
    attrs = {}
    for name, x, val in [
        ("TAG1", 2, "-Q1"),
        ("TERM01", 1, "12"),
        ("TERM02", 3, "13"),
        ("X4TERM01", 0, "900"),
        ("X1TERM02", 4, "901"),
    ]:
        attrs[name] = _attribute(symbol, ref, name, x, val, hidden=name.startswith("X"))
    label = doc.blocks.new("LABEL")
    wire = m.add_blockref("LABEL", (5, 3))
    attrs["WIRENO"] = _attribute(label, wire, "WIRENO", 0, "72")
    lines = [m.add_line((0, 0), (-10, 0)), m.add_line((12, 0), (2, 0))]
    for line in lines:
        line.set_xdata(APP, [(1002, "{"), (1005, wire.dxf.handle), (1002, "}")])
    return doc, ref, attrs, wire, lines


def _read(doc):
    return review(doc, "a" * 64, "b" * 64)


@pytest.mark.parametrize("binary", [False, True])
def test_exact_snapshot_attributes_and_pointer_are_read_only(tmp_path, binary):
    doc, ref, attrs, wire, lines = _example()
    source = tmp_path / "input.dxf"
    doc.saveas(source, fmt="bin" if binary else "asc")
    sha = engineering.digest(source)
    engineering.build(source, tmp_path, sha, terminal_plan=True)
    out = tmp_path / "sheet-1"
    report = json.loads((out / "terminal-review.json").read_bytes())
    plan = json.loads((out / "terminal-plan.json").read_bytes())
    assert report["unresolved"] == [{"reason": "device_wire_review", "count": 2}]
    assert not report["candidates"] and not report["multi_stem_paths"]
    for i, item in enumerate(report["device_wire_links"]):
        tag = ("X4TERM01", "X1TERM02")[i]
        assert item == dict(
            scope="attribute_wire_pointer",
            insert=ref.dxf.handle,
            tag_attribute=attrs["TAG1"].dxf.handle,
            locator=attrs[tag].dxf.handle,
            locator_tag=tag,
            terminal_attribute=attrs[tag[2:]].dxf.handle,
            line=lines[i].dxf.handle,
            side=("start", "end")[i],
            wire_insert=wire.dxf.handle,
            wire_attribute=attrs["WIRENO"].dxf.handle,
            wire_occurrences=1,
            device_identity_verified=False,
            electrical_verified=False,
            write_authorized=False,
        )
    tasks = multi_stem_followup(report)
    assert tasks["device_wire_links"] == 2 and tasks["repeated_wire_labels"] == 0
    assert tasks["shared_wire_targets"] == 1 and tasks["shared_wire_links"] == 2
    assert tasks["markers"] == tasks["paths"] == 0
    assert (
        tasks["tasks"]
        == plan["tasks"]
        == [
            "check_device_register",
            "trace_shared_wire_references",
            "verify_endpoints_and_cores",
            "repeat_diagnosis",
        ]
    )
    assert plan["status"] == "needs_evidence" and plan["blockers"]["device_wire_review"] == 1
    assert not plan["write_authorized"] and not (out / "terminal-edits.json").exists()
    assert engineering.digest(source) == sha == engineering.digest(out / "drawing.dxf")
    assert review_blockers({**report, "unresolved": []}, [])["device_wire_review"] == 1


@pytest.mark.parametrize("same_pointer", [True, False])
@pytest.mark.parametrize("same_text", [True, False])
def test_shared_pointer_and_repeated_text_require_independent_checks(same_pointer, same_text):
    doc, _, _, _, lines = _example()
    second = doc.modelspace().add_blockref("LABEL", (20, 0))
    attr = second.add_attrib("WIRENO", "72" if same_text else "73", (20, 0))
    attr.dxf.owner = second.dxf.handle
    if not same_pointer:
        lines[1].set_xdata(APP, [(1002, "{"), (1005, second.dxf.handle), (1002, "}")])
    followup = multi_stem_followup(_read(doc))
    assert followup["device_wire_links"] == 2
    assert followup["shared_wire_targets"] == int(same_pointer)
    assert followup["shared_wire_links"] == (2 if same_pointer else 0)
    assert followup["repeated_wire_labels"] == (2 if same_text else 0)
    assert ("trace_shared_wire_references" in followup["tasks"]) is same_pointer
    assert ("compare_wire_labels" in followup["tasks"]) is same_text
    assert not followup["write_authorized"] and not followup["electrical_verified"]


def test_repeated_label_is_counted_without_following_a_nearer_unlinked_copy():
    doc, _, _, wire, _ = _example()
    second = doc.modelspace().add_blockref("LABEL", (0, 0))
    attr = second.add_attrib("WIRENO", "72", (0, 0))
    attr.dxf.owner = second.dxf.handle
    report = _read(doc)
    assert multi_stem_followup(report)["repeated_wire_labels"] == 2
    assert {v["wire_insert"] for v in report["device_wire_links"]} == {wire.dxf.handle}


@pytest.mark.parametrize("fault", ["attr_owner", "seqend_owner", "digest", "unbound_path"])
def test_raw_owners_cannot_be_repaired_by_loader_normalization(tmp_path, fault):
    doc, ref, attrs, wire, _ = _example()
    folder = tmp_path / "sheet-1"
    folder.mkdir()
    p = folder / "drawing.dxf"
    doc.saveas(p)
    if fault.endswith("_owner"):
        h = attrs["X4TERM01"].dxf.handle if fault == "attr_owner" else ref.seqend.dxf.handle
        raw = p.read_text(encoding="ascii")
        target = f"  5\n{h}\n330\n{ref.dxf.handle}\n"
        assert raw.count(target) == 1
        p.write_text(raw.replace(target, f"  5\n{h}\n330\n{wire.dxf.handle}\n"), encoding="ascii")
    loaded = ezdxf.readfile(p)
    expected = "f" * 64 if fault == "digest" else engineering.digest(p)
    path = folder / "another.dxf" if fault == "unbound_path" else p
    if path != p:
        path.write_bytes(p.read_bytes())
    result = review(loaded, expected, expected, source_path=path)
    assert "device_wire_links" not in result and multi_stem_followup(result) is None


def test_valid_device_evidence_blocks_an_independent_geometric_candidate():
    doc, _, _, _, _ = _example()
    model = doc.modelspace()
    for i in range(6):
        x = 50 + i * 5
        model.add_circle((x, 0), 1)
        model.add_text(str(i + 1), dxfattribs={"height": 1, "insert": (x, 0)})
        model.add_line((x, 3 if i == 0 else 1), (x, 8))
    report = _read(doc)
    assert len(report["candidates"]) == 1
    assert review_blockers(report, []) == {"device_wire_review": 1}
    assert not report["write_authorized"]


@pytest.mark.parametrize(
    "change",
    [
        "duplicate_tag",
        "duplicate_device",
        "duplicate_definition",
        "missing_terminal",
        "empty_terminal",
        "equal_terminals",
        "hidden_label",
        "visible_locator",
        "unicode_label",
        "wrong_locator_owner",
        "wrong_definition_owner",
        "wrong_wire_owner",
        "wrong_tag_position",
        "wrong_definition_position",
        "missing_wire_number",
        "wire_target_paper",
        "moved_device",
        "array",
        "rotation",
        "reflection",
        "missing_app",
        "budget",
    ],
)
def test_unproven_device_or_wire_is_not_reported(change, monkeypatch):
    doc, ref, attrs, wire, lines = _example()
    if change == "duplicate_tag":
        ref.add_attrib("TAG1", "-Q2", (1, 0))
    if change == "duplicate_device":
        doc.modelspace().add_blockref("DEVICE", (40, 0)).add_attrib("TAG1", "-Q1", (40, 0))
    if change == "duplicate_definition":
        ref.block().add_attdef("TAG1", (1, 0))
    if change == "missing_terminal":
        ref.delete_attrib("TERM02")
    if change == "empty_terminal":
        attrs["TERM02"].dxf.text = ""
    if change == "equal_terminals":
        attrs["TERM02"].dxf.text = attrs["TERM01"].dxf.text
    if change == "hidden_label":
        attrs["TAG1"].dxf.flags = 1
    if change == "visible_locator":
        attrs["X1TERM02"].dxf.flags = 0
    if change == "unicode_label":
        attrs["TERM01"].dxf.text = "１２"
    if change == "wrong_locator_owner":
        attrs["X4TERM01"].dxf.owner = wire.dxf.handle
    if change == "wrong_definition_owner":
        ref.block().query("ATTDEF")[0].dxf.owner = wire.block().block_record_handle
    if change == "wrong_wire_owner":
        attrs["WIRENO"].dxf.owner = ref.dxf.handle
    if change == "wrong_tag_position":
        attrs["TAG1"].dxf.insert = (19, 0, 0)
    if change == "wrong_definition_position":
        ref.block().query("ATTDEF")[0].dxf.insert = (0.1, 0)
    if change == "missing_wire_number":
        attrs["WIRENO"].dxf.text = ""
    if change == "wire_target_paper":
        doc.modelspace().move_to_layout(wire, doc.layout())
    if change == "moved_device":
        ref.dxf.insert = (1, 0, 1)
    if change == "array":
        ref.dxf.column_count = 2
    if change == "rotation":
        ref.dxf.rotation = 90
    if change == "reflection":
        ref.dxf.xscale = -0.5
    if change == "missing_app":
        doc.appids.remove(APP)
    if change == "budget":
        monkeypatch.setattr(terminal_device_wires, "_MAX_COMPARISONS", 1)
    report = _read(doc)
    assert not report.get("device_wire_links") and multi_stem_followup(report) is None
    assert report["unresolved"] == [{"reason": "no_supported_terminal_evidence"}]


@pytest.mark.parametrize(
    "change",
    [
        "missing",
        "wrong_handle",
        "wrong_code",
        "multiple_pointers",
        "wrong_side",
        "interior",
        "ambiguous",
        "crosses",
        "hidden",
        "paper",
        "thick",
        "wrong_owner",
    ],
)
def test_one_bad_line_does_not_fabricate_a_second_chain(change):
    doc, ref, _, wire, (line, other) = _example()
    model = doc.modelspace()
    if change == "missing":
        line.discard_xdata(APP)
    if change == "wrong_handle":
        line.set_xdata(APP, [(1002, "{"), (1005, ref.dxf.handle), (1002, "}")])
    if change == "wrong_code":
        line.set_xdata(APP, [(1002, "{"), (1000, wire.dxf.handle), (1002, "}")])
    if change == "multiple_pointers":
        ptr = (1005, wire.dxf.handle)
        line.set_xdata(APP, [(1002, "{"), ptr, ptr, (1002, "}")])
    if change == "wrong_side":
        line.dxf.end = (1, 0)
    if change == "interior":
        line.dxf.start = (1, 0)
    if change == "ambiguous":
        model.add_line((0, 0), (0, 10))
    if change == "crosses":
        model.add_line((0, -5), (0, 5))
    if change == "hidden":
        line.dxf.invisible = 1
    if change == "paper":
        model.move_to_layout(line, doc.layout())
    if change == "thick":
        line.dxf.thickness = 1
    if change == "wrong_owner":
        line.dxf.owner = ref.dxf.handle
    report = _read(doc)
    (only,) = report["device_wire_links"]
    assert only["line"] == other.dxf.handle and not only["write_authorized"]
