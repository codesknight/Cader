"""Only synthetic local material. No CAD, EAGLE files, runtime or network."""

import errno
import importlib
import json
import stat
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def api(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    monkeypatch.chdir(tmp_path)
    return importlib.import_module("eagle_recheck")


@pytest.fixture
def runs(tmp_path):
    root = tmp_path / ".cader/runs"
    root.mkdir(parents=True)
    return root


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(value, dict):
        value = json.dumps(value)
    path.write_text(value, encoding="utf8")
    return path


def folder(root, i):
    return root / f"engineering-aaaaaaaa-aaaa-aaaa-aaaa-{i:012}"


def test_snapshot_contains_names_and_bytes(api, runs):
    a = write(runs / "a", "a")
    b = write(runs / "b", "b")

    def review(*files):
        inv = api.Inventory(runs)
        for file in files:
            inv.add(file)
        return inv.fingerprint()

    original = review(a, b)
    assert review(b, a) == original
    with pytest.raises(ValueError):
        review(a, a)
    write(a, "b")
    assert review(a, b) != original
    a.rename(runs / "c")
    assert review(runs / "c", b) != review(b)


def test_reject_parent_escape_empty_duplicate_keys_and_oversized_file(api, runs):
    inv = api.Inventory(runs)
    f = write(runs / "record", '{"source":"a","source":"b"}')
    with pytest.raises(ValueError, match="ambiguous"):
        inv.record(f)
    with pytest.raises(ValueError, match="unexpected size"):
        api_limit = api.Inventory(runs)
        api_limit.add(f, 10)
    with pytest.raises(ValueError, match="unexpected size"):
        inv.add(write(runs / "empty", ""))
    with pytest.raises(ValueError):
        inv.add(runs / "../outside")
    with pytest.raises(ValueError):
        inv.add(runs.parent / "outside")


@pytest.mark.parametrize("link_type", ["hard", "symbolic", "directory"])
def test_no_indirect_nested_evidence(api, runs, link_type):
    external = write(runs.parent / "other/file", "private")
    try:
        if link_type == "directory":
            (runs / "nested").symlink_to(external.parent, target_is_directory=True)
            path = runs / "nested/file"
        elif link_type == "symbolic":
            path = runs / "ptr"
            path.symlink_to(external)
        else:
            path = runs / "ptr"
            path.hardlink_to(external)
    except OSError as exc:
        if exc.errno not in (errno.EACCES, errno.EPERM) and getattr(exc, "winerror", 0) != 1314:
            raise
        pytest.skip(f"host does not allow {link_type} link")
    with pytest.raises(ValueError, match="indirect"):
        api.Inventory(runs).add(path)


@pytest.mark.parametrize("directory", [True, False])
def test_reject_windows_reparse_points_without_opening_them(api, directory):
    info = SimpleNamespace(st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT)
    path = SimpleNamespace(lstat=lambda: info)
    with pytest.raises(ValueError, match="indirect"):
        api._direct(path, directory)


def test_validate_run_before_access_to_any_children(api, runs):
    for path in (folder(runs.parent, 1), runs / "other", runs / "engineering-short"):
        log = write(runs / "input.log", {"runDirectory": str(path)})
        with pytest.raises(ValueError, match="invalid run"):
            api.Inventory(runs).run(log, "1" * 64)
    run = folder(runs, 1)
    write(run / "failure.json", {})
    log = write(runs / "input.log", {"runDirectory": str(run)})
    with pytest.raises(ValueError, match="failed dispatch"):
        api.Inventory(runs).run(log, "1" * 64)


@pytest.mark.parametrize(
    "fault", ["none", "native.txt", "database.dxf", "source.dwg", "dispatch.json"]
)
def test_export_requires_all_bindings(api, runs, fault):
    parent = folder(runs, 1)
    p = parent / "dwg-read"
    files = {"native.txt": "survey", "database.dxf": "export", "source.dwg": "drawing"}
    for name, text in files.items():
        write(p / name, text)
    source = api.sha(b"drawing")
    write(p / "dispatch.json", dict(source=source, operation="DXFOUT", target="database.dxf"))
    write(
        p / "receipt.json",
        dict(
            source=source,
            dxf=api.sha(b"export"),
            survey=api.sha(b"survey"),
            original_unchanged=True,
        ),
    )
    if fault == "none":
        api.Inventory(runs).export(parent, source)
    else:
        write(p / fault, "{}")
        with pytest.raises(ValueError):
            api.Inventory(runs).export(parent, source)


def test_snapshot_requires_fixed_copy_and_paired_source(api, runs, monkeypatch):
    root = runs / "p370-20261228/holdout"
    base = root / "new/11"
    for name in ("wire-order.json", "summary.json", "dwg-edits.json"):
        write(base / name, {})
    for name in ("before", "clean"):
        write(base / (name + ".dxf"), name)
    for ext in (".sch", ".brd"):
        write(root / "public/pair" / ("sample" + ext), ext)
    pins = (api.sha(b".sch"), api.sha(b".brd"))
    monkeypatch.setattr(api, "_reference", lambda case: ("pair/sample", pins))
    bound = folder(runs, 1).name

    def run(inv, log, source, *, plot=False, edit=False):
        if not plot:
            return bound, api.sha(log.stem.encode())

    monkeypatch.setattr(api.Inventory, "run", run)
    current = api.sha(b"fixed")
    assert api.snapshot(root, 11, bound, current)["drawing_sha256"] == current
    for wrong, digest in [(bound, api.sha(b"before")), (folder(runs, 2).name, current)]:
        with pytest.raises(ValueError, match="wrong repaired copy"):
            api.snapshot(root, 11, wrong, digest)
    write(root / "public/pair/sample.brd", "substitute")
    with pytest.raises(ValueError, match="wrong reference"):
        api.snapshot(root, 11, bound, current)


def test_mutation_during_independent_assessment(api, runs, monkeypatch):
    pytest.importorskip("ezdxf")
    acceptance = importlib.import_module("eagle_acceptance")
    monkeypatch.setattr(acceptance, "assess", lambda root, case: {"scoped_match": True})
    stamps = iter([{"digest": "before"}, {"digest": "after"}])
    monkeypatch.setattr(api, "snapshot", lambda *args: next(stamps))
    with pytest.raises(ValueError, match="changed during"):
        api.inspect(runs, 11, "unused", "unused")


def test_revision_scope_inverse_and_model_cannot_disagree(api):
    from copy import deepcopy

    revision = dict(
        before="b",
        after="a",
        scoped_entities=4,
        unchanged_entities=12,
        rollback=dict(file="rollback.json", sha256="h"),
        rollback_verified=False,
        inverse_checked=True,
    )
    receipt = dict(source="s", dwg="d", revision=revision, checked=16)
    plan = dict(sha256="s", edits=[dict(handle=str(i)) for i in range(1, 5)])
    reverse = dict(sha256="d", restore="b")
    audit = dict(dwg_revision=deepcopy(revision), verified=True, count=16)
    args = [audit, receipt, plan, reverse, "h", False]
    api._revision(*args)
    for index, change in (
        (0, dict(count=17)),
        (1, dict(revision=dict(revision, scoped_entities=5))),
        (1, dict(checked=17)),
        (2, dict(restore="a")),
        (2, dict(edits=plan["edits"][:1] * 4)),
        (3, dict(restore="a")),
        (3, dict(sha256="s")),
    ):
        copy = deepcopy(args)
        copy[index].update(change)
        with pytest.raises(ValueError, match="inconsistent revision"):
            api._revision(*copy)
    with pytest.raises(ValueError, match="inconsistent revision"):
        api._revision(*args[:4], "wrong", False)
    for record in [receipt["revision"], audit["dwg_revision"]]:
        record["scoped_entities"] = 5
        record["unchanged_entities"] = 11
    with pytest.raises(ValueError, match="inconsistent revision"):
        api._revision(*args)


@pytest.mark.parametrize("edit_count", [4, 6])
def test_recompute_actions_and_reject_rehashed_blank_dispatch(
    api, tmp_path, monkeypatch, edit_count
):
    ezdxf = pytest.importorskip("ezdxf")
    from cader_mcp import native_dwg_edit, native_revision

    def build(width):
        doc = ezdxf.new()
        for i in range(edit_count):
            doc.modelspace().add_line((0, i), (width, i))
        return doc

    initial = build(2)
    target = build(3)
    ops = [
        dict(
            handle=e.dxf.handle,
            expected=[list(e.dxf.start), list(e.dxf.end)],
            endpoint=dict(end=[3, i, 0]),
        )
        for i, e in enumerate(initial.modelspace())
    ]
    targets, handles = native_revision.targets_for(initial, ops)
    count, data = native_dwg_edit._commands(target, ops)
    assert count == len(handles) == edit_count
    before, unchanged = native_dwg_edit._seal(initial, handles)
    after, _ = native_dwg_edit._seal(target, handles)
    revision = dict(
        before=before[1],
        after=after[1],
        unchanged_entities=unchanged[0],
        unchanged_sha256=unchanged[1],
        synthetic_defpoints=False,
        reexported_font_names=0,
    )
    inverse = dict(edits=native_revision.apply(targets, ops))
    monkeypatch.setattr(
        ezdxf,
        "readfile",
        lambda path: build(2 if path == tmp_path / "dwg-read/database.dxf" else 3),
    )
    args = [tmp_path, dict(edits=ops), revision, inverse]
    api._replay(*args, api.sha(data.encode()), edit_count=edit_count)
    with pytest.raises(ValueError, match="command payload differs"):
        api._replay(*args, api.sha(data.encode()), edit_count=10 - edit_count)
    with pytest.raises(ValueError, match="command payload differs"):
        api._replay(*args, api.sha(b" " * len(data)), edit_count=edit_count)
    inverse["edits"].pop()
    with pytest.raises(ValueError, match="edit or inverse differs"):
        api._replay(*args, api.sha(data.encode()), edit_count=edit_count)


def test_new_edition_does_not_expand_other_revision_scopes(api, runs, monkeypatch):
    # The registration check also runs in CI without the optional CAD stack.
    monkeypatch.setitem(sys.modules, "eagle_projection", None)
    import eagle_backpack

    assert api._reference(33) == (eagle_backpack.NAME, eagle_backpack.INPUTS)
    assert api.Inventory(runs, case=33).edit_count == 6
    for n in range(9, 33):
        assert api.Inventory(runs, case=n).edit_count == 4
    with pytest.raises(ValueError, match="different double-tee campaign"):
        api.snapshot(runs / "p387-20261229" / "holdout", 33, folder(runs, 1).name, "b" * 64)


def test_opened_evidence_must_be_the_named_file_even_when_bytes_match(api, runs, monkeypatch):
    path = write(runs / "receipt", "bound")
    other = write(runs / "other", "bound")
    original = Path.open

    def swapped(p, *args, **kwargs):
        return original(other if p == path else p, *args, **kwargs)

    inv = api.Inventory(runs)
    monkeypatch.setattr(Path, "open", swapped)
    with pytest.raises(ValueError, match="file changed"):
        inv.add(path)
    assert not inv.files


def test_only_full_inspection_checks_raw_projection_and_export_bytes(api, runs, monkeypatch):
    selected = []
    chain = importlib.import_module("eagle_native_chain")

    def check(self, data, digest, *, native):
        assert digest == api.sha(data)
        selected.append((data, native))

    monkeypatch.setattr(chain.ChainReview, "check", check)
    parent = folder(runs, 4)
    source = write(parent / "before.dxf", "ASCII")
    reader = parent / "dwg-read"
    for key, value in {
        "source.dwg": "drawing",
        "database.dxf": "BINARY",
        "native.txt": "survey",
    }.items():
        write(reader / key, value)
    dwg = api.sha(b"drawing")
    write(reader / "dispatch.json", dict(source=dwg, target="database.dxf", operation="DXFOUT"))
    write(
        reader / "receipt.json",
        dict(
            source=dwg, dxf=api.sha(b"BINARY"), survey=api.sha(b"survey"), original_unchanged=True
        ),
    )
    digests = []
    for full in (False, True):
        inv = api.Inventory(runs, replay=full, case=35)
        inv.add(source, native=False)
        inv.export(parent, dwg)
        digests.append(inv.fingerprint())
        assert selected == ([(b"ASCII", False), (b"BINARY", True)] if full else [])
    assert digests[0] == digests[1]
