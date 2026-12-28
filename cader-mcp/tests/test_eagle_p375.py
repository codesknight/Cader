"""Distinguish two controlled faults on the same source pair. No native calls."""

import importlib
import json
from pathlib import Path

import pytest


@pytest.fixture
def branches(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_branches")


@pytest.fixture
def acceptance(branches):
    for dependency in ("ezdxf", "numpy", "pdfplumber", "pypdfium2"):
        pytest.importorskip(dependency)
    return importlib.import_module("eagle_acceptance")


def example(branches, folder, case, monkeypatch):
    sample = importlib.import_module("test_eagle_branches")
    key = f"p375-{case}"
    name = branches.EXAMPLES[key]
    source, board = sample.sample(double=case == 17)
    damaged, _ = sample.damaged(branches, double=case == 17)

    def displayed(data):
        title = b'<text x="207.17" y="5.24" size="2.032" layer="94">&gt;DRAWING_NAME</text>'
        data = data.replace(b"<pin name=", b'<pin length="short" visible="off" name=')
        return data.replace(b'<symbol name="D">', b'<symbol name="D">' + title)

    source, damaged = displayed(source), displayed(damaged)
    path = folder / name
    path.parent.mkdir(parents=True)
    path.with_suffix(".sch").write_bytes(source)
    path.with_suffix(".brd").write_bytes(board)
    monkeypatch.setitem(branches.previous.P372, name, (branches.sha(source), branches.sha(board)))
    monkeypatch.setitem(branches.DAMAGE, name, branches.sha(damaged))
    return key, name, source, damaged


@pytest.mark.parametrize("case", [17, 18])
def test_same_original_pair_but_distinct_frozen_junction(branches, tmp_path, monkeypatch, case):
    old = branches.previous
    name = branches.EXAMPLES[f"p375-{case}"]
    assert old.EXAMPLES[f"p372-{case - 2}"] == name
    assert branches.DAMAGE[name] != old.DAMAGE[name]
    key, name, clean, damaged = example(branches, tmp_path, case, monkeypatch)
    before, after, _, _, edits, proof, restored = branches.replay(tmp_path, key)
    assert before == damaged and after == clean and len(edits) == 4
    assert len(proof["missing"]) == (12 if case == 17 else 9)
    assert not restored["missing"] and not restored["unexpected"]
    monkeypatch.setitem(branches.DAMAGE, name, old.DAMAGE[name])
    with pytest.raises(ValueError, match="different trial"):
        branches.replay(tmp_path, key)
    (tmp_path / (name + ".brd")).write_bytes(b"wrong pair")
    with pytest.raises(ValueError, match="unfrozen input"):
        branches.replay(tmp_path, key)


@pytest.mark.parametrize("case", [17, 18])
def test_both_mic_drawing_titles_remain_bound_through_save_and_acceptance(
    branches, acceptance, tmp_path, monkeypatch, case
):
    projection = acceptance.eagle_projection
    root = tmp_path / "campaign" / "holdout"
    public = root / "public"
    key, name, clean, damaged = example(branches, public, case, monkeypatch)
    folder = root / "new" / str(case)
    projection.run(public, key, folder)
    assert acceptance._runs(folder) == tmp_path
    source, bad, devices, pads, handles, plans = acceptance._reference(root, folder)
    assert (source, bad) == (clean, damaged) and len(plans) == 4
    assert projection.mic_title(key) == "P3.75"
    assert projection.mic_title(f"p372-{case - 2}") == "P3.72"
    path = folder / "clean.dxf"
    doc = projection.ezdxf.readfile(path)
    (title,) = [e for e in doc.modelspace().query("TEXT") if e.dxf.text == "P3.75"]
    title.dxf.text = "P3.72"
    projection.verify_geometry(
        doc, source, devices, pads, handles, supply_review=True, title="P3.72"
    )
    monkeypatch.setattr(projection, "read_copy", lambda _: (doc, "a" * 64))
    with pytest.raises(ValueError, match="Mic drawing title"):
        projection.run(public, key, folder, check=tmp_path, version="fixed")
    doc.saveas(path)
    with pytest.raises(ValueError, match="Mic drawing title"):
        acceptance._reference(root, folder)
    with pytest.raises(ValueError, match="Mic drawing title"):
        projection.run(public, key, folder, bind=tmp_path)
    assert not (folder / "dwg-edits.json").exists()
    assert branches.DAMAGE[name] == json.loads((folder / "summary.json").read_bytes())["damaged"]


@pytest.mark.parametrize("mode", ["different-lead", "wrong-side", "stale-coordinate"])
def test_prior_plan_cannot_be_relabelled_as_a_branch_repair(
    branches, acceptance, tmp_path, monkeypatch, mode
):
    projection = acceptance.eagle_projection
    root = tmp_path / "campaign/holdout"
    key, *_ = example(branches, root / "public", 17, monkeypatch)
    folder = root / "new/17"
    projection.run(root / "public", key, folder)
    *_, handles, plans = acceptance._reference(root, folder)
    doc = projection.ezdxf.readfile(folder / "before.dxf")
    request = projection.bind_endpoints(doc, plans)
    if mode == "different-lead":
        request[0]["handle"] = handles[-1]
    elif mode == "wrong-side":
        side, point = next(iter(request[0]["endpoint"].items()))
        request[0]["endpoint"] = {"start" if side == "end" else "end": point}
    else:
        request[0]["expected"][0][0] += 0.1
    (folder / "dwg-edits.json").write_text(json.dumps({"edits": request}))

    def before_only(directory, tag, *_args, **_kwargs):
        assert tag == "before" and directory == folder
        return folder, doc

    monkeypatch.setattr(acceptance, "_saved", before_only)
    with pytest.raises(ValueError, match="unexpected native edits"):
        acceptance.assess(root, 17)


@pytest.mark.parametrize(
    "change",
    [
        "removed",
        "duplicate",
        "extra_old",
        "hidden",
        "height",
        "mirrored",
        "rotation",
        "translated",
        "right_justified",
        "wrong_layer",
        "frozen",
        "nonprinting",
        "missing_font",
        "tilted",
    ],
)
def test_mic_title_cannot_be_hidden_substituted_or_repositioned(acceptance, change):
    ep = acceptance.eagle_projection
    doc = ep.ezdxf.new()
    layer = doc.layers.add("REF")
    doc.styles.get("Standard").dxf.font = "txt"
    space = doc.modelspace()
    attr = {"height": 1.66624, "width": 0.81, "insert": (217.17, 15.24), "layer": "REF"}
    title = space.add_text("P3.75", dxfattribs=attr)
    ep._verify_mic_title(space, "P3.75")
    with pytest.raises(ValueError, match="Mic drawing title"):
        ep._verify_mic_title(space, "P3.72")
    if change == "removed":
        space.delete_entity(title)
    elif change == "duplicate":
        space.add_text("P3.75", dxfattribs=attr)
    elif change == "extra_old":
        space.add_text("P3.72")
    elif change == "hidden":
        title.dxf.invisible = 1
    elif change == "height":
        title.dxf.height = 0.1
    elif change == "mirrored":
        title.dxf.text_generation_flag = 2
    elif change == "rotation":
        title.dxf.rotation = 180
    elif change == "translated":
        title.dxf.insert = (0, 0)
    elif change == "right_justified":
        title.dxf.halign = 2
        title.dxf.align_point = (0, 0)
    elif change == "wrong_layer":
        title.dxf.layer = "0"
    elif change == "frozen":
        layer.freeze()
    elif change == "nonprinting":
        layer.dxf.plot = 0
    elif change == "missing_font":
        title.dxf.style = "missing"
    elif change == "tilted":
        title.dxf.extrusion = (0, 1, 0)
    with pytest.raises(ValueError, match="Mic drawing title"):
        ep._verify_mic_title(space, "P3.75")


@pytest.mark.parametrize("case", [15, 16, 17, 18])
def test_recheck_rejects_other_fault_and_plan_before_assessment(
    branches, acceptance, tmp_path, monkeypatch, case
):
    api = importlib.import_module("eagle_recheck")
    monkeypatch.chdir(tmp_path)
    root = tmp_path / ".cader/runs/p375-20261229/holdout"
    base = root / "new" / str(case)
    base.mkdir(parents=True)
    old = case if case < 17 else case - 2
    new = old + 2
    name, pins = api._reference(case)
    assert api._reference(old) == api._reference(new) == (name, pins)
    assert api._reference(18 if new == 17 else 17)[0] != name
    previous = branches.previous.DAMAGE[name]
    branch = branches.DAMAGE[name]
    correct, wrong = (branch, previous) if case == new else (previous, branch)
    ref = root / "public" / name
    ref.parent.mkdir(parents=True)
    for suffix in (".sch", ".brd"):
        ref.with_suffix(suffix).write_bytes(suffix.encode())
    schematic, board = api.sha(b".sch"), api.sha(b".brd")
    monkeypatch.setitem(branches.previous.P372, name, (schematic, board))
    for tag in ["before", "clean"]:
        (base / (tag + ".dxf")).write_bytes(tag.encode())
    summary = {"damaged": correct, "source": api.sha(b"before"), "fixed": schematic}
    (base / "wire-order.json").write_text("[]")
    before = api.sha(b"native-before")
    (base / "dwg-edits.json").write_text(json.dumps({"sha256": before}))
    bound = "engineering-aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
    current = api.sha(b"native-fixed")

    def run(inv, log, source, *, plot=False, edit=False):
        return bound, api.sha(("native-" + log.stem).encode())

    monkeypatch.setattr(api.Inventory, "run", run)

    def snapshot():
        (base / "summary.json").write_text(json.dumps(summary))
        return api.snapshot(root, case, bound, current)

    assert snapshot()["drawing_sha256"] == current
    for key, bad in (("damaged", wrong), ("source", current), ("fixed", board)):
        saved = summary[key]
        summary[key] = bad
        with pytest.raises(ValueError, match="wrong Mic fault"):
            snapshot()
        summary[key] = saved
    (base / "dwg-edits.json").write_text(json.dumps({"sha256": current}))
    with pytest.raises(ValueError, match="wrong Mic repair source"):
        snapshot()
