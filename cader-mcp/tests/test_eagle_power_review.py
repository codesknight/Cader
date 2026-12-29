"""Check file identity, isolation and same-revision binding without real CAD files."""

import errno
import hashlib
import importlib
import os
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_power_review")


@pytest.fixture
def pair(tmp_path, api, monkeypatch):
    campaign = "p383-20261229"
    folder = tmp_path / ".cader" / "runs" / campaign / "holdout" / "public" / "family"
    folder.mkdir(parents=True)
    sch, brd = folder / "test.sch", folder / "test.brd"
    sch.write_bytes(b"schematic")
    brd.write_bytes(b"board")
    hashes = tuple(hashlib.sha256(p.read_bytes()).hexdigest() for p in (sch, brd))
    monkeypatch.setattr(api, "_registered", lambda _: {"family/test": hashes})
    return (campaign, *hashes), sch, brd


def test_pinned_pair_snapshot_and_inspection(tmp_path, api, pair, monkeypatch):
    args, _, _ = pair
    expected = {"schematic_sha256": args[1], "board_sha256": args[2]}
    calls = []
    monkeypatch.setattr(api, "inspect", lambda *data: calls.append(data) or {"review_only": True})
    assert api.review(tmp_path, "snapshot", *args) == expected and not calls
    assert api.review(tmp_path, "inspect", *args) == {
        "binding": expected,
        "observations": {"review_only": True},
    }
    assert calls == [(b"schematic", b"board")]
    with pytest.raises(ValueError):
        api.review(tmp_path, "repair", *args)


@pytest.mark.parametrize("index", [0, 1])
def test_changed_file_rejected(tmp_path, api, pair, index):
    args, *files = pair
    api.review(tmp_path, "snapshot", *args)
    files[index].write_bytes(b"other revision")
    with pytest.raises(ValueError):
        api.review(tmp_path, "inspect", *args)


def test_changed_binding_or_duplicate_rejected(tmp_path, api, pair, monkeypatch):
    args, _, _ = pair
    for change in ((args[2], args[1]), (args[1], "a" * 64), (args[1], "../other")):
        with pytest.raises(ValueError):
            api.review(tmp_path, "snapshot", args[0], *change)
    for bad in ({"a/b": args[1:], "c/d": args[1:]}, {"../test": args[1:]}):
        monkeypatch.setattr(api, "_registered", lambda _, bad=bad: bad)
        with pytest.raises(ValueError):
            api.review(tmp_path, "inspect", *args)


def test_hard_link_rejected(tmp_path, api, pair, monkeypatch):
    args, _, board = pair
    try:
        os.link(board, tmp_path / "alias")
    except PermissionError as exc:
        if exc.errno not in (errno.EACCES, errno.EPERM):
            raise
        # Where link creation is forbidden, exercise the file metadata check.
        original = Path.lstat

        def metadata(path):
            info = original(path)
            if path == board:
                return SimpleNamespace(st_mode=info.st_mode, st_nlink=2)
            return info

        monkeypatch.setattr(Path, "lstat", metadata)
    with pytest.raises(ValueError, match="indirect evidence"):
        api.review(tmp_path, "snapshot", *args)


def test_unknown_campaign_cannot_select_a_directory(api):
    with pytest.raises(ValueError):
        api._registered("../other")


def test_historic_pairs_preserve_campaign_and_family_boundaries(api, tmp_path):
    from eagle_p369 import P369
    from eagle_p372 import EXCLUDED, P372

    first, second = "p369-20261228", "p372-20261228"
    assert api._registered(first) == P369 and len(P369) == 46
    allowed = api._registered(second)
    held = {k for k in P372 if k.split("/")[0] in EXCLUDED}
    assert len(held) == 2 and len(allowed) == 33
    assert allowed == {k: v for k, v in P372.items() if k not in held}
    for k in held:
        with pytest.raises(ValueError, match="unregistered pair"):
            api.review(tmp_path, "snapshot", second, *P372[k])
    a, b = next(iter(P369.values())), next(iter(allowed.values()))
    for campaign, pair in ((first, b), (second, a), (first, (a[0], b[1]))):
        with pytest.raises(ValueError, match="unregistered pair"):
            api.review(tmp_path, "inspect", campaign, *pair)
    for wrong_date in ("p369-20261229", "p372-20261229", "p383-20261228"):
        with pytest.raises(ValueError, match="unknown campaign"):
            api._registered(wrong_date)


@pytest.fixture
def published(tmp_path, api, monkeypatch):
    import sys

    folder = tmp_path / ".cader" / "runs" / api.PUBLISHED / "holdout" / "public" / "family"
    folder.mkdir(parents=True)
    files = [folder / ("test." + ext) for ext in ("sch", "brd", "pdf")]
    for path in files:
        path.write_bytes(path.suffix.encode())
    hashes = tuple(hashlib.sha256(p.read_bytes()).hexdigest() for p in files)
    seen = []
    module = SimpleNamespace(
        SOURCE_SHA256=hashes[0],
        BOARD_SHA256=hashes[1],
        PDF_SHA256=hashes[2],
        inspect=lambda *data: seen.append(data) or {"whole_sheet_verified": False},
    )
    monkeypatch.setitem(sys.modules, "eagle_power_publication", module)
    monkeypatch.setattr(api, "_registered", lambda _: {"family/test": hashes[:2]})
    monkeypatch.setattr(
        api, "inspect", lambda *data: seen.append(data) or {"status": "power_discrepancy"}
    )
    return (api.PUBLISHED, *hashes), files, seen


def test_publication_binds_both_xml_files_and_the_print(tmp_path, api, published):
    args, _, seen = published
    expected = {"schematic_sha256": args[1], "board_sha256": args[2], "publication_sha256": args[3]}
    assert api.review(tmp_path, "snapshot", *args) == expected and not seen
    assert api.review(tmp_path, "inspect", *args) == {
        "binding": expected,
        "observations": {"status": "power_discrepancy"},
        "publication": {"whole_sheet_verified": False},
    }
    assert seen == [(b".sch", b".brd"), (b".sch", b".brd", b".pdf")]


@pytest.mark.parametrize("index", range(3))
def test_publication_rejects_any_changed_file(tmp_path, api, published, index):
    args, files, seen = published
    api.review(tmp_path, "snapshot", *args)
    files[index].write_bytes(b"other edition")
    for action in ("snapshot", "inspect"):
        with pytest.raises(ValueError, match="file changed"):
            api.review(tmp_path, action, *args)
    assert not seen


def test_publication_is_mandatory_only_for_the_registered_triple(tmp_path, api, published):
    args, _, seen = published
    for wrong in (args[:3], (*args[:3], "0" * 64), ("p383-20261229", *args[1:])):
        with pytest.raises(ValueError, match="publication"):
            api.review(tmp_path, "snapshot", *wrong)
    with pytest.raises(ValueError):
        api.read_pair(tmp_path, *args[:3])
    assert not seen


def test_publication_registration_narrows_the_original_inventory(api):
    original = api._registered("p383-20261229")
    assert api._registered(api.PUBLISHED) == {api.PUBLISHED_NAME: original[api.PUBLISHED_NAME]}


def test_multi_sheet_registry_rejects_different_edition_or_campaign(api, tmp_path):
    from eagle_power_pages import P391

    cases = api._registered(api.MULTI_SHEET)
    assert cases == P391 and len(cases) == 3
    a, b, _ = cases.values()
    with pytest.raises(ValueError, match="unregistered pair"):
        api.review(tmp_path, "inspect", api.MULTI_SHEET, a[0], b[1])
    with pytest.raises(ValueError, match="unregistered pair"):
        api.review(tmp_path, "inspect", "p383-20261229", *a)
    with pytest.raises(ValueError, match="publication required"):
        api.review(tmp_path, "inspect", api.MULTI_SHEET, *a, "0" * 64)


@pytest.mark.parametrize("stem", ["SOM EVAL BOARD V101", "SOM EVAL BOARD V1.1"])
def test_multi_sheet_host_keeps_exact_registered_spaces(api, tmp_path, monkeypatch, stem):
    import eagle_power_pages

    key = "som-eval-board/" + stem
    base = tmp_path / ".cader/runs" / api.MULTI_SHEET / "holdout/public"
    (base / "som-eval-board").mkdir(parents=True)
    for ext in (".sch", ".brd"):
        (base / (key + ext)).write_bytes(ext.encode())
    pair = tuple(api.sha(raw) for raw in (b".sch", b".brd"))
    monkeypatch.setattr(eagle_power_pages, "P391", {key: pair})
    monkeypatch.setattr(eagle_power_pages, "inspect", lambda *args: args)
    binding = api.review(tmp_path, "snapshot", api.MULTI_SHEET, *pair)
    assert api.review(tmp_path, "inspect", api.MULTI_SHEET, *pair) == {
        "binding": binding,
        "observations": (b".sch", b".brd"),
    }
    for bad in (key + " ", key.replace(" ", "  "), key.replace(" ", "/"), "other/" + stem):
        monkeypatch.setattr(eagle_power_pages, "P391", {bad: pair})
        with pytest.raises(ValueError):
            api.review(tmp_path, "snapshot", api.MULTI_SHEET, *pair)


@pytest.fixture
def mapped_site(api, tmp_path, monkeypatch):
    import sys

    import eagle_power_pages as pages

    family, name = api.MAP_NAME.split("/")
    base = tmp_path / ".cader" / "runs" / api.BOARD_MAP / "holdout" / "public" / family
    base.mkdir(parents=True)
    files = [base / filename for filename in (name + ".sch", name + ".brd", "uClouds_PCB_MAP.pdf")]
    for file in files:
        file.write_bytes(file.suffix.encode())
    hashes = tuple(api.sha(file.read_bytes()) for file in files)
    monkeypatch.setattr(pages, "P391", {api.MAP_NAME: hashes[:2]})
    monkeypatch.setattr(pages, "inspect", lambda *data: data)
    module = SimpleNamespace(
        SOURCE_SHA256=hashes[0],
        BOARD_SHA256=hashes[1],
        PDF_SHA256=hashes[2],
        inspect=lambda *data: data,
    )
    monkeypatch.setitem(sys.modules, "eagle_pad_site", module)
    return (api.BOARD_MAP, *hashes), files


def test_board_map_requires_exact_same_edition_and_original_page_report(api, tmp_path, mapped_site):
    args, files = mapped_site
    binding = api.review(tmp_path, "snapshot", *args)
    assert binding == dict(
        schematic_sha256=args[1], board_sha256=args[2], publication_sha256=args[3]
    )
    assert api.review(tmp_path, "inspect", *args) == {
        "binding": binding,
        "observations": (b".sch", b".brd"),
        "pad_site": (b".sch", b".brd", b".pdf"),
    }
    for wrong in (args[:3], (*args[:3], "0" * 64), (api.MULTI_SHEET, *args[1:])):
        with pytest.raises(ValueError, match="publication"):
            api.review(tmp_path, "snapshot", *wrong)
    with pytest.raises(ValueError, match="publication"):
        api.read_pair(tmp_path, *args[:3])
    # No fallback from the board map to a PDF named after the schematic.
    files[2].rename(files[0].with_suffix(".pdf"))
    with pytest.raises(FileNotFoundError):
        api.review(tmp_path, "inspect", *args)


@pytest.mark.parametrize("index", range(3))
def test_each_site_input_is_reread_and_checked_on_execution(api, tmp_path, mapped_site, index):
    args, files = mapped_site
    api.review(tmp_path, "snapshot", *args)
    files[index].write_bytes(b"substituted")
    with pytest.raises(ValueError, match="file changed"):
        api.review(tmp_path, "inspect", *args)


def test_map_binding_cannot_be_transferred_to_a_different_sheet_set(api, tmp_path):
    from eagle_power_pages import P391

    assert api._registered(api.BOARD_MAP) == {api.MAP_NAME: P391[api.MAP_NAME]}
    for name, pins in P391.items():
        if name != api.MAP_NAME:
            with pytest.raises(ValueError, match="unregistered pair"):
                api.review(tmp_path, "snapshot", api.BOARD_MAP, *pins, "0" * 64)


@pytest.fixture
def power_differences(api, tmp_path, monkeypatch):
    import sys

    import eagle_p383

    alias_name = "sample/edition"

    def sample(name, content):
        stem = tmp_path / ".cader/runs" / api.POWER_DIFFERENCES / "holdout/public" / name
        stem.parent.mkdir(parents=True)
        files = []
        for ext, raw in zip((".sch", ".brd", ".pdf")[: len(content)], content, strict=True):
            f = stem.with_suffix(ext)
            f.write_bytes(raw)
            files.append(f)
        return tuple(api.sha(raw) for raw in content), files

    a, af = sample(alias_name, (b"instance", b"signals"))
    g, gf = sample(api.PUBLISHED_NAME, (b"contacts", b"check", b"print"))
    alias = SimpleNamespace(
        NAME=alias_name, SOURCE_SHA256=a[0], BOARD_SHA256=a[1], inspect=lambda *b: ("alias", *b)
    )
    publication = SimpleNamespace(
        SOURCE_SHA256=g[0],
        BOARD_SHA256=g[1],
        PDF_SHA256=g[2],
        inspect=lambda *b: ("publication", *b),
    )
    monkeypatch.setitem(eagle_p383.P383, api.PUBLISHED_NAME, g[:2])
    monkeypatch.setitem(sys.modules, "eagle_supply_alias", alias)
    monkeypatch.setitem(sys.modules, "eagle_power_publication", publication)
    monkeypatch.setitem(
        sys.modules, "eagle_ground_site", SimpleNamespace(inspect=lambda *b: ("site", *b))
    )
    monkeypatch.setattr(api, "inspect", lambda *b: ("contacts", *b))
    return a, g, af + gf


def test_differences_scope_is_bound_by_edition_and_file_count(api, tmp_path, power_differences):
    alias, ground, _ = power_differences

    def read(action, hashes):
        return api.review(tmp_path, action, api.POWER_DIFFERENCES, *hashes)

    for hashes, scope in ((alias, "supply_alias"), (ground, "ground_sites")):
        binding = read("snapshot", hashes)
        assert binding == dict(
            zip(
                ("schematic_sha256", "board_sha256", "publication_sha256")[: len(hashes)],
                hashes,
                strict=True,
            ),
            scope=scope,
        )
        reply = read("inspect", hashes)
        if hashes == alias:
            assert reply == dict(binding=binding, observations=("alias", b"instance", b"signals"))
        else:
            assert reply == dict(
                binding=binding,
                observations=("contacts", b"contacts", b"check"),
                publication=("publication", b"contacts", b"check", b"print"),
                ground_sites=("site", b"contacts", b"check", b"print"),
            )
    for wrong in (
        ground[:2],
        (*alias, ground[2]),
        (*ground[:2], "0" * 64),
        (*ground[:2], "../fake.pdf"),
        (alias[0], ground[1]),
        (ground[0], alias[1], ground[2]),
    ):
        for action in ("snapshot", "inspect"):
            with pytest.raises(ValueError):
                read(action, wrong)
    with pytest.raises(ValueError, match="unregistered pair"):
        api.review(tmp_path, "inspect", api.PUBLISHED, *alias)
    with pytest.raises(ValueError, match="publication"):
        api.read_pair(tmp_path, api.POWER_DIFFERENCES, *ground[:2])


@pytest.mark.parametrize("index", range(5))
def test_differences_recheck_all_five_originals(api, tmp_path, power_differences, index):
    a, g, files = power_differences
    current = a if index < 2 else g
    other = g if index < 2 else a
    api.review(tmp_path, "snapshot", api.POWER_DIFFERENCES, *current)
    files[index].write_bytes(b"changed")
    with pytest.raises(ValueError, match="file changed"):
        api.review(tmp_path, "inspect", api.POWER_DIFFERENCES, *current)
    assert api.review(tmp_path, "inspect", api.POWER_DIFFERENCES, *other)["binding"] == api.review(
        tmp_path, "snapshot", api.POWER_DIFFERENCES, *other
    )


@pytest.fixture
def supply_print(api, tmp_path, monkeypatch, power_differences):
    import sys

    a, _, _ = power_differences
    base = tmp_path / ".cader/runs" / api.SUPPLY_PRINT / "holdout/public/sample"
    base.mkdir(parents=True)
    files = [base / ("edition" + suffix) for suffix in (".sch", ".brd", "-schematic.pdf")]
    for path, data in zip(files, (b"instance", b"signals", b"power page"), strict=True):
        path.write_bytes(data)
    hashes = (*a, api.sha(b"power page"))
    edition = SimpleNamespace(
        SOURCE_SHA256=a[0],
        BOARD_SHA256=a[1],
        PDF_SHA256=hashes[2],
        inspect=lambda *b: ("print", *b),
    )
    monkeypatch.setitem(sys.modules, "eagle_supply_print", edition)
    return hashes, files


def test_supply_print_is_an_explicit_new_edition_with_the_old_observations(
    api, tmp_path, supply_print
):
    hashes, files = supply_print
    old = api.review(tmp_path, "inspect", api.POWER_DIFFERENCES, *hashes[:2])
    binding = api.review(tmp_path, "snapshot", api.SUPPLY_PRINT, *hashes)
    assert binding == {**old["binding"], "scope": "supply_print", "publication_sha256": hashes[2]}
    assert api.review(tmp_path, "inspect", api.SUPPLY_PRINT, *hashes) == dict(
        binding=binding,
        observations=old["observations"],
        supply_print=("print", b"instance", b"signals", b"power page"),
    )
    for bad in (hashes[:2], (*hashes[:2], "0" * 64), (*hashes[:2], "../new.pdf"), hashes[::-1]):
        with pytest.raises(ValueError):
            api.review(tmp_path, "snapshot", api.SUPPLY_PRINT, *bad)
    with pytest.raises(ValueError):
        api.read_pair(tmp_path, api.SUPPLY_PRINT, *hashes[:2])
    with pytest.raises(ValueError):
        api.review(tmp_path, "snapshot", api.POWER_DIFFERENCES, *hashes)
    files[2].rename(files[0].with_suffix(".pdf"))
    with pytest.raises(FileNotFoundError):
        api.review(tmp_path, "inspect", api.SUPPLY_PRINT, *hashes)
    assert api.review(tmp_path, "inspect", api.POWER_DIFFERENCES, *hashes[:2]) == old


@pytest.mark.parametrize("position", range(3))
def test_supply_print_rejects_a_changed_schematic_board_or_print(
    api, tmp_path, supply_print, position
):
    hashes, files = supply_print
    api.review(tmp_path, "snapshot", api.SUPPLY_PRINT, *hashes)
    files[position].write_bytes(b"substitute")
    for stage in ("inspect", "snapshot"):
        with pytest.raises(ValueError, match="file changed"):
            api.review(tmp_path, stage, api.SUPPLY_PRINT, *hashes)
