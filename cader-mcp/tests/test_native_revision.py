"""A reversible per-handle transaction, exercised through the local drawing entry point."""

import json

import pytest

from cader_mcp import engineering, native_revision
from cader_mcp.native_dxf import describe, native_copy

ezdxf = pytest.importorskip("ezdxf")


@pytest.fixture
def drawing(tmp_path):
    doc = ezdxf.new("R2018")
    doc.layers.add("WIRE")
    doc.blocks.new("T").add_circle((0, 0), 0.2)
    space = doc.modelspace()
    first = space.add_blockref("T", (0, 0))
    second = space.add_blockref("T", (8, 0))
    second.add_attrib("REF", "T2", (8, 1))
    second.add_attrib("TYPE", "X", (8, 2))
    label = space.add_text("QF1")
    wire = space.add_line((0, 0), (8, 0), dxfattribs={"layer": "WIRE", "lineweight": 35})
    doc.appids.add("TEST")
    wire.set_xdata("TEST", [(1000, "wire")])
    path = space.add_lwpolyline(
        [(2, 2, 0.2, 0.3), (4, 2, 0.4, 0.5), (4, 6, 0.1, 0.2)],
        dxfattribs={"elevation": 3},
    )
    source = tmp_path / "source.dxf"
    doc.saveas(source)
    edits = [
        dict(handle=label.dxf.handle, expected="QF1", text="开关2"),
        dict(handle=second.dxf.handle, expected=[8, 0], move=[2, 0]),
        dict(handle=wire.dxf.handle, expected=[[0, 0], [8, 0]], endpoint={"end": [10, 0]}),
        dict(
            handle=path.dxf.handle, expected=[[2, 2, 3], [4, 6, 3]], endpoint={"start": [1, 2, 3]}
        ),
    ]
    network = dict(
        wire_layers=["WIRE"],
        block_ports={"T": {"p": [0, 0]}},
        expected_nets=[[f"{first.dxf.handle}:p", f"{second.dxf.handle}:p"]],
        junctions=[],
    )
    return source, edits, network


def run(source, folder, changes, network):
    folder.mkdir()
    digest = engineering.digest(source)
    nets = folder / "nets.json"
    engineering.write(nets, dict(sha256=digest, **network))
    report = engineering.build(source, folder, digest, edits=changes, network=nets)
    assert report["sheets"][0]["network_passed"]
    return folder / "sheet-1"


def test_move_symbol_reconnect_and_rollback_in_new_copy(drawing, tmp_path):
    source, edits, network = drawing
    original = source.read_bytes()
    plan = tmp_path / "edits.json"
    engineering.write(plan, dict(sha256=engineering.digest(source), edits=edits))
    output = run(source, tmp_path / "edit", plan, network)
    altered = output / "drawing.dxf"
    saved = altered.read_bytes()
    model = json.loads((output / "model.json").read_bytes())
    receipt = model["verification"]["revision"]
    assert receipt["inverse_checked"] and not receipt["rollback_verified"]
    assert receipt["scoped_entities"] == 6
    assert receipt["unchanged_entities"] == 2
    assert receipt["before"] != receipt["after"]
    index = {e["handle"]: e for e in model["drawing"]["entities"]}
    label, insert, line, path = (index[cmd["handle"]] for cmd in edits)
    assert label["text"] == "开关2"
    assert insert["anchor"] == [10, 0, 0]
    assert [index[k]["anchor"] for k in insert["geometry"]["attributes"]] == [
        [10, 1, 0],
        [10, 2, 0],
    ]
    assert line["endpoints"] == [[0, 0, 0], [10, 0, 0]]
    assert line["geometry"]["lineweight"] == 35
    wire = ezdxf.readfile(altered).entitydb[line["handle"]]
    assert wire.get_xdata("TEST")[0].value == "wire"
    assert "endpoint" in path["editable"]
    assert path["endpoints"] == [[1, 2, 3], [4, 6, 3]]
    assert path["geometry"]["vertices"] == [
        [1, 2, 0.2, 0.3, 0],
        [4, 2, 0.4, 0.5, 0],
        [4, 6, 0.1, 0.2, 0],
    ]
    inverse = output / "rollback.json"
    assert engineering.digest(inverse) == receipt["rollback"]["sha256"]
    restored = run(altered, tmp_path / "undo", inverse, network)
    restored_receipt = json.loads((restored / "model.json").read_bytes())["verification"][
        "revision"
    ]
    assert restored_receipt["rollback_verified"]
    assert restored_receipt["after"] == receipt["before"]
    assert restored_receipt["unchanged_sha256"] == receipt["unchanged_sha256"]
    assert describe(ezdxf.readfile(restored / "drawing.dxf")) == describe(ezdxf.readfile(source))
    assert original == source.read_bytes() and saved == altered.read_bytes()
    with pytest.raises(ValueError, match="bind"):
        run(source, tmp_path / "wrong-source", inverse, network)
    corrupted = json.loads(inverse.read_bytes())
    corrupted["edits"][0]["text"] = "unrelated"
    engineering.write(tmp_path / "corrupt.json", corrupted)
    with pytest.raises(ValueError, match="fingerprint"):
        run(altered, tmp_path / "wrong-goal", tmp_path / "corrupt.json", network)
    assert not (tmp_path / "wrong-goal/sheet-1/drawing.dxf").exists()


def test_endpoint_change_cannot_bypass_netlist(drawing, tmp_path):
    source, edits, network = drawing
    plan = tmp_path / "disconnect.json"
    engineering.write(plan, dict(sha256=engineering.digest(source), edits=[edits[1]]))
    with pytest.raises(ValueError, match="network mismatch"):
        run(source, tmp_path / "cut", plan, network)
    assert not (tmp_path / "cut/manifest.json").exists()


@pytest.mark.parametrize("failure", ["sibling", "parent", "none"])
def test_attribute_scope_keeps_parent_and_siblings(drawing, tmp_path, failure, monkeypatch):
    source, edits, _ = drawing
    target = ezdxf.readfile(source).entitydb[edits[1]["handle"]].attribs[0].dxf.handle
    cmd = [dict(handle=target, expected="T2", text="T3")]
    out = tmp_path / "edited.dxf"
    if failure == "none":
        result = native_copy(source, out, cmd)
        assert result["revision"]["scoped_entities"] == 1
        assert result["revision"]["unchanged_entities"] == 7
        return
    original = native_revision.apply

    def damage(targets, operations):
        result = original(targets, operations)
        attribute, parent = targets[target]
        insert = attribute.doc.entitydb[parent]
        if failure == "parent":
            insert.dxf.rotation = 17
        else:
            insert.attribs[1].dxf.text = "Y"
        return result

    monkeypatch.setattr(native_revision, "apply", damage)
    with pytest.raises(ValueError, match="unselected"):
        native_copy(source, out, cmd)
    assert not out.exists()


@pytest.mark.parametrize(
    "patch",
    [
        {"expected": [[2, 2, 3], [4, 5, 3]]},
        {"endpoint": {"start": [1, 1]}},
        {"endpoint": {"start": [4, 2, 3]}},
        {"endpoint": {"end": [2, 2, 3]}},
        {"endpoint": {"end": [4, 6, 3]}},
        {"endpoint": {"start": [True, 2, 3]}},
        {"endpoint": {"start": [float("nan"), 2, 3]}},
        {"endpoint": {"start": [1, 2, 3], "end": [6, 2, 3]}},
    ],
)
def test_refuse_bad_endpoints(drawing, tmp_path, patch):
    source, edits, _ = drawing
    dest = tmp_path / "out.dxf"
    with pytest.raises(ValueError):
        native_copy(source, dest, [edits[-1] | patch])
    assert not dest.exists()


@pytest.mark.parametrize("kind", ["locked", "closed", "bulge", "tilted", "definition"])
def test_noneditable_paths(tmp_path, kind):
    doc = ezdxf.new()
    space = doc.blocks.new("hidden") if kind == "definition" else doc.modelspace()
    p = space.add_lwpolyline([(1, 2), (2, 3), (3, 2)])
    if kind == "locked":
        doc.layers.get("0").lock()
    elif kind == "closed":
        p.closed = True
    elif kind == "bulge":
        p[0] = [1, 2, 0, 0, 1]
    elif kind == "tilted":
        p.dxf.extrusion = (0, 1, 0)
    assert "endpoint" not in describe(doc)["entities"][0]["editable"]
    doc.saveas(tmp_path / "in.dxf")
    cmd = dict(handle=p.dxf.handle, expected=[[1, 2], [3, 2]], endpoint={"end": [4, 2]})
    with pytest.raises(ValueError, match="unsupported wire"):
        native_copy(tmp_path / "in.dxf", tmp_path / "out.dxf", [cmd])


def test_do_not_replace_existing_rollback(drawing, tmp_path):
    source, edits, _ = drawing
    rollback = tmp_path / "rollback.json"
    out = tmp_path / "out.dxf"
    rollback.write_bytes(b"preserved")
    with pytest.raises(FileExistsError):
        native_copy(source, out, edits, rollback=rollback)
    assert not out.exists()
    assert rollback.read_bytes() == b"preserved"


def test_no_publication_if_inverse_rounds_an_anchor(tmp_path):
    doc = ezdxf.new()
    handle = doc.modelspace().add_line((0.1, 0), (2, 0)).dxf.handle
    doc.saveas(tmp_path / "original.dxf")
    command = dict(handle=handle, expected=[0.1, 0], move=[1, 0])
    out = tmp_path / "moved.dxf"
    rollback = tmp_path / "rollback.json"
    with pytest.raises(ValueError, match="reversed exactly"):
        native_copy(tmp_path / "original.dxf", out, [command], rollback=rollback)
    assert not out.exists() and not rollback.exists()
