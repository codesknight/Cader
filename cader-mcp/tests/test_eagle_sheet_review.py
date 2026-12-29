"""Synthetic custody checks only. No drawings, external paths or CAD."""

from importlib import import_module
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return import_module("eagle_sheet_review")


@pytest.fixture
def ledger(tmp_path, monkeypatch, api):
    monkeypatch.chdir(tmp_path)
    mod = api.archive
    runs = tmp_path / ".cader" / "runs"

    class Seed(mod.Archive):
        def _take(self, key, limit=2 << 20):
            target = self.runs / key
            target.parent.mkdir(parents=True, exist_ok=True)
            raw = key.encode()
            if key.endswith("/observed.json"):
                name = f"engineering-00000000-0000-0000-0000-{len(self.folders):012d}"
                (runs / name / "sheet-1").mkdir(parents=True)
                raw = mod._canonical({"run": name})
            target.write_bytes(raw)
            return super()._take(key, limit)

    a = Seed(runs, None).capture()
    index = runs / mod.CAMPAIGN / "holdout/index.json"
    index.write_bytes(mod._canonical(a.index()))

    def args():
        return (mod.CAMPAIGN, mod._sha(index.read_bytes()), a.index()["fixed_dwg_sha256"])

    return SimpleNamespace(a=a, index=index, args=args, runs=runs)


def test_snapshot_captures_inputs_without_running_inspection(api, ledger, monkeypatch):
    monkeypatch.setattr(api, "_inspect", lambda *a: pytest.fail("parsed drawing during binding"))
    binding = api.review("snapshot", *ledger.args())
    assert len(ledger.a.content) == 204
    assert set(binding) == {"index_sha256", "fixed_dwg_sha256", "evidence_sha256"}
    assert binding["index_sha256"] == ledger.args()[1]
    assert binding["fixed_dwg_sha256"] == ledger.args()[2]
    assert len(set(binding.values())) == 3


@pytest.mark.parametrize(
    "change",
    [
        "campaign",
        "index",
        "target",
        "more",
        "omit",
        "replace",
        "failure",
        "print_save",
        "print_edit",
        "extra_plot",
        "wrong_origin",
        "extra_record",
        "alias",
        "foreign",
    ],
)
def test_snapshot_is_bound_to_exact_roles(api, ledger, change):
    a = ledger.a
    args = list(ledger.args())
    origin, run = a.folders[108, "fixed"]
    root = ledger.runs / run

    def rebind(index):
        ledger.index.write_bytes(api.archive._canonical(index))
        args[1] = ledger.args()[1]

    if change == "campaign":
        args[0] = "p3108-20261230"
    elif change in ("index", "target"):
        args[1 if change == "index" else 2] = "0" * 64
    elif change == "replace":
        (root / "dwg-proof/proof.pdf").write_bytes(b"changed")
    elif change in ("failure", "print_edit", "print_save"):
        filename = {
            "failure": "failure.json",
            "print_edit": "edits.json",
            "print_save": "sheet-1/dwg-save",
        }[change]
        (root / filename).write_bytes(b"")
    elif change == "extra_plot":
        (ledger.runs / a.folders[106, "clean"][1] / "dwg-proof").mkdir()
    else:
        index = a.index()
        index["files"] = a.digests.copy()
        if change == "more":
            index["files"]["../unregistered"] = "0" * 64
        elif change == "omit":
            del index["files"][origin + "/cli.out"]
        elif change == "extra_record":
            index["approved"] = True
        elif change == "wrong_origin":
            index["fixed_dwg_sha256"] = index["files"][run + "/dwg-read/database.dxf"]
            args[2] = index["fixed_dwg_sha256"]
        else:
            path = origin + "/observed.json"
            value = a.folders[108, "clean"][1] if change == "alias" else "../outside"
            raw = api.archive._canonical({"run": value})
            (ledger.runs / path).write_bytes(raw)
            index["files"][path] = api.archive._sha(raw)
        rebind(index)
    with pytest.raises(ValueError, match="^unverified sheet review$"):
        api.review("snapshot", *args)


@pytest.mark.parametrize(
    "path", [".", "..", "a/../b", "a//b", "C:/file", "/root", "x:stream", "test.", "a\\b"]
)
def test_invalid_relative_paths(api, path, tmp_path):
    with pytest.raises(ValueError):
        api.archive._read(tmp_path, path, 100)


@pytest.mark.parametrize(
    "value",
    ["NaN", "Infinity", "-Infinity", "1e999", '{"a":0,"a":1}', r'{"a":{"key":1,"k\u0065y":1}}'],
)
def test_ambiguous_json(api, value):
    with pytest.raises(ValueError):
        api.archive.decode(value.encode())


def test_changed_file_handle_or_size(api, monkeypatch, tmp_path):
    file = tmp_path / "small"
    file.write_bytes(b"xyz")
    assert api.archive._read(tmp_path, "small", 3) == b"xyz"
    with pytest.raises(ValueError):
        api.archive._read(tmp_path, "small", 2)
    other = tmp_path / "other"
    other.write_bytes(b"xyz")
    monkeypatch.setattr(api.archive.os, "fstat", lambda fd: other.stat())
    with pytest.raises(ValueError):
        api.archive._read(tmp_path, "small", 3)


def test_reader_rejects_indirect_inputs(api, monkeypatch, tmp_path):
    mod = api.archive
    file = tmp_path / "data"
    file.write_bytes(b"xyz")
    info = file.stat()
    original = Path.lstat

    def fake(p):
        if p != file:
            return original(p)
        return SimpleNamespace(st_nlink=2, st_mode=info.st_mode)

    monkeypatch.setattr(Path, "lstat", fake)
    with pytest.raises(ValueError):
        mod._read(tmp_path, "data", 3)


@pytest.mark.parametrize("bad", [True, 1, 0.5, 0.0, 1e16, "2", None])
def test_only_window_accepts_integral_float_conversion(api, bad):
    plot = {"window": [-4.0, -8.0, 2.0, 7.0], "monochrome": True}
    assert api._cli_plot(plot) == {"window": [-4, -8, 2, 7], "monochrome": True}
    plot["window"][2] = bad
    with pytest.raises(ValueError):
        api._cli_plot(plot)
    with pytest.raises(ValueError):
        api._same({"a": [True]}, {"a": [1]})


def test_public_api_discards_raw_failure(api, monkeypatch):
    monkeypatch.setattr(api.archive, "open_registered", lambda *a: ({}, None))

    def bad(*args):
        raise RuntimeError("private drawing and hidden identifiers")

    monkeypatch.setattr(api, "_inspect", bad)
    for action in ("write", "inspect"):
        with pytest.raises(ValueError, match="^unverified sheet review$"):
            api.review(action, "a", "b", "c")


def test_manifest_and_print_roles(api, tmp_path):
    m = api.archive
    a = m.Archive(tmp_path, None)
    run = "run"
    origin = "origin"
    a.folders[108, "fixed"] = (origin, run)
    src = {"format": "dwg", "sha256": "source"}
    route = {"strategy": "native", "warnings": [], "insunits": 4}
    item = {
        "entities": 2541,
        "text_entities": 724,
        "model_sha256": "model",
        "dxf_sha256": "dxf",
        "network_passed": None,
        "directory": "sheet-1",
        "route": route,
    }
    doc = {
        "schema": "cader.engineering.v1",
        "original_unchanged": True,
        "engineering_verified": False,
        "edits": 0,
        "source": src,
        "sheets": [item],
        "plot": {"window": [-1.0, -2.0, 10.0, 12.0]},
    }
    cli = {
        **doc,
        "ok": True,
        "runDirectory": str(tmp_path / run),
        "plot": {"window": [-1, -2, 10, 12]},
    }
    a.digests = {
        "origin/input.dwg": "source",
        "run/source.dwg": "source",
        "run/sheet-1/drawing.dxf": "dxf",
        "run/sheet-1/model.json": "model",
    }
    a.content = {
        key: m._canonical(value)
        for key, value in {
            "run/manifest.json": doc,
            "origin/cli.out": cli,
            "origin/result.log": cli,
            "origin/dispatch.json": {"sha256": "source"},
            "run/sheet-1/model.json": {"verification": {"sha256": "dxf", "edits": 0}},
        }.items()
    }
    assert api._manifest(a, 108, "fixed")[0] == "source"
    for k, v in (
        ("edits", False),
        ("original_unchanged", 1),
        ("ok", 1),
        ("runDirectory", "elsewhere"),
    ):
        a.content["origin/cli.out"] = m._canonical({**cli, k: v})
        with pytest.raises(ValueError):
            api._manifest(a, 108, "fixed")


def test_native_and_staged_rollbacks_use_distinct_targets(api, tmp_path):
    m = api.archive
    a = m.Archive(tmp_path, None)
    origin = "sample/sheet-1/"
    first = origin + "rollback.json"
    latter = origin + "dwg-save/rollback.json"
    inv = {"sha256": "saved", "restore": "old", "edits": [{"sample": 1}]}
    a.content = {first: m._canonical({**inv, "sha256": "staged"}), latter: m._canonical(inv)}
    a.digests = {k: m._sha(b) for k, b in a.content.items()}
    revision = {"rollback_verified": True}
    verification = {
        "sha256": "staged",
        "dwg_revision": revision,
        "revision": {
            "rollback_verified": False,
            "rollback": {"file": "rollback.json", "sha256": a.digests[first]},
        },
    }
    receipt = {"dwg": "saved", "revision": revision}
    api._rollback(a, "sample", verification, receipt)
    for value in (
        {**inv, "sha256": "staged"},
        {**inv, "restore": "different"},
        {**inv, "edits": [{"sample": True}]},
    ):
        a.content[latter] = m._canonical(value)
        with pytest.raises(ValueError):
            api._rollback(a, "sample", verification, receipt)
