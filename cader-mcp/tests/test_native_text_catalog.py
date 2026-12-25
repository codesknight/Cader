"""Synthetic native text, source attestation and cross-project isolation."""

import importlib

import pytest

ezdxf = pytest.importorskip("ezdxf")
catalog = importlib.import_module("cader_mcp.native_text_catalog")
audit = importlib.import_module("cader_mcp.native_text_catalog_audit")
split = importlib.import_module("cader_mcp.native_text_catalog_split")


def _drawing():
    doc = ezdxf.new("R2013")
    doc.styles.add("engineering", font="simple.shx", dxfattribs={"bigfont": "hz.shx", "width": 0.8})
    doc.layers.add("off").off()
    model = doc.modelspace()
    text = model.add_text(
        "设备%%d",
        dxfattribs={"rotation": 90, "height": 2.5, "width": 0.7, "style": "engineering"},
    )
    text.set_placement((11.1234567891, 12), align=ezdxf.enums.TextEntityAlignment.MIDDLE_CENTER)
    model.add_text("suppressed", dxfattribs={"layer": "off"})
    model.add_mtext("A\\PB", dxfattribs={"width": 12.5, "char_height": 3.5})
    block = doc.blocks.new("Relay")
    block.add_text("fixed")
    block.add_attdef("ID", (0, 1), text="QF")
    model.add_blockref("Relay", (2, 3)).add_attrib("ID", "QF1", (2, 4))
    model.add_blockref("Relay", (7, 8)).add_attrib("ID", "QF2", (7, 9))
    doc.layouts.new("Sheet").add_text("paper")
    return doc


def _item():
    return {"id": "b" * 64, "split": "train", "read_only": False, "text_count": 8}


def test_native_fields_definition_and_occurrences():
    entries = list(catalog.text_rows(_drawing(), _item()))
    assert len(entries) == len({t["handle"] for t in entries}) == 8
    data = {t["raw"]: t for t in entries}
    text = data["设备%%d"]
    assert text["plain"] == "设备°"
    assert text["anchor"] == [11.1234567891, 12, 0]
    assert text["alignment"] == "MIDDLE_CENTER"
    assert (text["width"], text["width_mode"], text["height"]) == (0.7, "factor", 2.5)
    assert (text["font"], text["bigfont"], text["style_width"]) == ("simple.shx", "hz.shx", 0.8)
    assert text["rotation"] == 90 and text["eligible"]
    assert data["QF"]["type"] == "ATTDEF" and "template" in data["QF"]["reasons"]
    assert data["QF1"]["parent"] != data["QF2"]["parent"]
    assert data["QF1"]["block"] == "Relay" and data["QF1"]["anchor"] == [2, 4, 0]
    assert data["fixed"]["scope"] == "block" and not data["fixed"]["eligible"]
    assert data["paper"]["scope"] == "paper" and data["paper"]["space"] == "Sheet"
    assert "hidden" in data["suppressed"]["reasons"]
    assert data["A\\PB"]["width_mode"] == "box" and data["A\\PB"]["plain"] == "A\nB"
    assert not data["A\\PB"]["eligible"]


@pytest.mark.parametrize(
    "guard", [{"split": "project_holdout"}, {"split": "holdout"}, {"read_only": True}]
)
def test_guarded_sheets_are_indexed_without_training(guard):
    entries = list(catalog.text_rows(_drawing(), _item() | guard))
    assert len(entries) == 8
    assert not any(t["eligible"] for t in entries)


def test_missing_position_is_not_replaced_by_origin(monkeypatch):
    monkeypatch.setattr(catalog, "anchor", lambda e: None)
    entries = list(catalog.text_rows(_drawing(), _item()))
    assert all(not r["eligible"] and "unlocated" in r["reasons"] for r in entries)


def _job(tmp_path):
    source, image = tmp_path / "s.dxf", tmp_path / "s.png"
    _drawing().saveas(source)
    image.write_bytes(b"paired image digest fixture")
    item = _item() | dict(id=catalog.digest(source), png_sha256=catalog.digest(image))
    (tmp_path / "sheets").mkdir()
    return source, image, tmp_path, item


def test_shard_reopens_and_audit_detects_tampering(tmp_path):
    job = _job(tmp_path)
    result = catalog._extract(job)
    assert result["ok"] and result["eligible"] == 3
    assert len(list(catalog.records(tmp_path, result["id"]))) == 8
    group, metrics = audit._check((tmp_path, result))
    assert group == "train" and metrics["stats"]["attached_attributes"] == 2
    assert catalog._extract(job)["error"] == "FileExistsError"
    archive = catalog._shard(tmp_path, result["id"])
    archive.write_bytes(archive.read_bytes()[:-4])
    with pytest.raises(ValueError, match="invalid shard"):
        audit._check((tmp_path, result))


def test_source_or_count_mismatch_blocks_publication(tmp_path):
    source, image, folder, item = _job(tmp_path)
    assert catalog._extract((source, image, folder, item | {"text_count": 9}))["stage"] == "verify"
    image.write_bytes(b"substituted")
    assert catalog._extract((source, image, folder, item))["stage"] == "digest"
    assert not list((tmp_path / "sheets").iterdir())
    with pytest.raises(ValueError, match="invalid digest"):
        list(catalog.records(folder, "../outside"))


def _row(key, family):
    return dict(
        key=key,
        group=key,
        dxf_sha256=key,
        png_sha256=key + "-image",
        pixels=[250, 100],
        originals=[f"source/region/vendor/{family}/{key}.dwg"],
    )


def test_duplicate_alias_rejects_whole_p2_family():
    drawings = [_row("H", "held"), _row("A", "new"), _row("B", "another"), _row("C", "distinct")]
    alias = _row("alias", "held") | {"group": "A"}
    inventory = [
        dict(key=k, id=k, family=f, status="ok") for k, f in (("A", 1), ("B", 1), ("C", 2))
    ]
    groups = list(split.partition(drawings, [alias], [drawings[0]], inventory))
    assert [g["split"] for g in groups] == [
        "holdout",
        "project_holdout",
        "project_holdout",
        "train",
    ]
    assert "project" in groups[2]["exclusions"]
    with pytest.raises(ValueError, match="membership"):
        list(split.partition(drawings, [], drawings[:2], inventory))


@pytest.mark.parametrize("bad", ["stem", "series", "digest", "short"])
def test_series_stem_hash_and_shallow_paths_excluded(bad):
    test = _row("control19", "held")
    example = _row("B", "new")
    if bad == "digest":
        example["png_sha256"] = test["png_sha256"]
    elif bad == "short":
        example["originals"] = ["s/new/B.dwg"]
    else:
        number = "19" if bad == "stem" else "20"
        example["originals"] = [f"source/region/vendor/new/Control{number}.DWG"]
    training = [dict(key="B", id="B", family=3, status="ok")]
    groups = list(split.partition([test, example], [], [test], training))
    assert groups[1]["split"] == "project_holdout"
    assert ("uncertain" if bad == "short" else bad) in groups[1]["exclusions"]


def test_auditor_rejects_project_leak_and_duplicate_rows():
    entries = [
        dict(id="one", split="holdout", projects=["same"], png_sha256="a"),
        dict(id="two", split="train", projects=["same"], png_sha256="b"),
    ]
    index = [dict(t, ok=True) for t in entries]
    with pytest.raises(ValueError, match="leakage"):
        audit.validate(entries, index)
    with pytest.raises(ValueError, match="duplicate"):
        audit.validate(entries, index + [index[0]])
