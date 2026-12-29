"""Synthetic, offline edition bindings for the two six-edit controls."""

import importlib
import json
import sys
from collections import Counter
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def recheck(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    monkeypatch.chdir(tmp_path)
    return importlib.import_module("eagle_recheck")


@pytest.fixture
def acceptance(recheck):
    pytest.importorskip("ezdxf")
    pytest.importorskip("pypdfium2")
    pytest.importorskip("pdfplumber")
    return importlib.import_module("eagle_acceptance")


def _write(file, data):
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_bytes(data if type(data) is bytes else json.dumps(data).encode())


def _handles(size=36):
    return [f"{i + 160:X}" for i in range(size)]


def _edits(order):
    return [{"handle": h, "endpoint": {"start": [i, -1, 0]}} for i, h in enumerate(order[:6])]


@pytest.mark.parametrize(
    ("case", "key", "title"),
    [(33, "p391-33", "P3.91"), (34, "p395-34", "P3.95"), (35, "p396-35", "P3.96")],
)
def test_registration_without_cad_dependencies(recheck, case, key, title, monkeypatch):
    monkeypatch.setitem(sys.modules, "eagle_projection", None)
    edition = recheck.tee_edition(case)
    peer = recheck.tee_edition(34 if case == 33 else 33)
    assert (edition.KEY, edition.TITLE) == (key, title)
    assert recheck._reference(case) == (edition.NAME, edition.INPUTS)
    assert {edition.DAMAGE, *edition.INPUTS}.isdisjoint({peer.DAMAGE, *peer.INPUTS})
    monkeypatch.setattr(edition, "TITLE", peer.TITLE)
    with pytest.raises(ValueError, match="different double-tee edition"):
        recheck._reference(case)


@pytest.mark.parametrize(
    "change",
    [
        "other",
        "duplicate",
        "casefold",
        "unregistered",
        "foreign",
        "repeated",
        "too_few",
        "too_many",
        "not_object",
    ],
)
@pytest.mark.parametrize("case", [34, 35])
def test_order_and_scope_must_match_the_edition(recheck, change, case):
    order = _handles()
    request = {"edits": _edits(order)}
    recheck._tee_inventory(case, order, request)
    match change:
        case "other":
            order = _handles(96)
        case "duplicate":
            order[-1] = order[0]
        case "casefold":
            order[-1] = order[0].lower()
        case "unregistered":
            order[-1] = "0"
        case "foreign":
            request["edits"][0]["handle"] = "FFF"
        case "repeated":
            request["edits"][0] = request["edits"][1]
        case "too_few":
            request["edits"].pop()
        case "too_many":
            request["edits"].append({"handle": order[6]})
        case "not_object":
            request["edits"][0] = []
    with pytest.raises(ValueError, match="wire inventory"):
        recheck._tee_inventory(case, order, request)


@pytest.mark.parametrize("case", [33, 34, 35])
def test_host_pins_input_pair_and_repair_copy(recheck, tmp_path, monkeypatch, case):
    runs = tmp_path / ".cader/runs"
    root = runs / recheck.TEE_CAMPAIGNS[case] / "holdout"
    folder = root / "new" / str(case)
    edition = recheck.tee_edition(case)
    sha = recheck.sha
    pair = (sha(b"clean"), sha(b"board"))
    monkeypatch.setattr(edition, "INPUTS", pair)
    source = root / "public" / edition.NAME
    _write(source.with_suffix(".sch"), b"clean")
    _write(source.with_suffix(".brd"), b"board")
    _write(folder / "before.dxf", b"import")
    _write(folder / "clean.dxf", b"original")
    summary = {"source": sha(b"import"), "fixed": pair[0], "damaged": edition.DAMAGE}
    _write(folder / "summary.json", summary)
    handles = _handles(96 if case == 33 else 36)
    _write(folder / "wire-order.json", handles)
    request = {"edits": _edits(handles), "sha256": sha(b"before")}
    _write(folder / "dwg-edits.json", request)
    run = "engineering-aaaaaaaa-0000-0000-0000-000000000001"
    digest = sha(b"fixed")
    calls = []

    def read(self, log, source, *, plot=False, edit=False):
        assert self.edit_count == 6
        calls.append((log.stem, plot, edit))
        if not plot:
            return run, sha(log.stem.encode())

    monkeypatch.setattr(recheck.Inventory, "run", read)
    assert recheck.snapshot(root, case, run, digest)["drawing_sha256"] == digest
    assert len(calls) == 8 and [name for name, _, edited in calls if edited] == ["fixed", "undo"]
    for other in {33, 34, 35} - {case}:
        with pytest.raises(ValueError, match="different double-tee campaign"):
            recheck.snapshot(root, other, run, digest)
    with pytest.raises(ValueError, match="wrong repaired copy"):
        recheck.snapshot(root, case, run, sha(b"undo"))
    for field, wrong in (
        ("damaged", recheck.tee_edition(34 if case == 33 else 33).DAMAGE),
        ("damaged", recheck.tee_edition(34 if case == 35 else case).REFUSED),
        ("fixed", sha(b"fake")),
    ):
        _write(folder / "summary.json", {**summary, field: wrong})
        with pytest.raises(ValueError, match="fault"):
            recheck.snapshot(root, case, run, digest)
    _write(folder / "summary.json", summary)
    _write(folder / "dwg-edits.json", {**request, "sha256": digest})
    with pytest.raises(ValueError, match="repair source"):
        recheck.snapshot(root, case, run, digest)
    _write(source.with_suffix(".brd"), b"substitute")
    with pytest.raises(ValueError, match="wrong reference"):
        recheck.snapshot(root, case, run, digest)


def _geometry(original):
    return {
        "wires": 36,
        "instances": 23,
        "pins": 27,
        "contours": 3652,
        "junctions": 8,
        "pairs": 31 if original else 17,
        "missed": 0 if original else 14,
        "extra": 0,
    }


@pytest.mark.parametrize(
    "change", ["extra", "title", "other", "wrong_board", "old_wire_order", "missing", "foreign"]
)
@pytest.mark.parametrize("case", [34, 35])
def test_reference_rejects_the_other_edition_or_stale_projection(
    acceptance, recheck, monkeypatch, tmp_path, change, case
):
    api = acceptance
    edition = recheck.tee_edition(case)
    base = tmp_path / recheck.TEE_CAMPAIGNS[case] / "holdout"
    folder = base / "new" / str(case)
    monkeypatch.setitem(
        sys.modules,
        "eagle_supply_cross",
        SimpleNamespace(witness=lambda p: {"bound": p == base / "public"}),
    )
    handles = _handles()
    doc = SimpleNamespace(modelspace=lambda: _Space(handles))
    damaged, clean = b"broken", b"original"
    trial = (damaged, clean, {}, {}, {i: i for i in range(6)}, {}, {})
    monkeypatch.setattr(edition, "INPUTS", (api.sha(clean), api.sha(b"board")))
    monkeypatch.setattr(edition, "DAMAGE", api.sha(damaged))

    def replay(public, key):
        assert key == edition.KEY and public == base / "public"
        return trial

    monkeypatch.setattr(api.eagle_projection, "replay", replay)
    monkeypatch.setattr(api.double_tee_checks, "switch_evidence", lambda *_: {"switch": True})
    monkeypatch.setattr(api.ezdxf, "readfile", lambda _: doc)

    def verify(doc, source, devices, pads, wires, **options):
        assert options == {"supply_review": True, "title": edition.TITLE}
        return _geometry(source == clean)

    monkeypatch.setattr(api.eagle_projection, "verify_geometry", verify)
    plans = _edits(handles)
    monkeypatch.setattr(api.walrus_cad, "plans_for", lambda *_: plans)
    calls = []

    def validate(edits, order, proposed, *, damaged):
        assert edits is trial[4] and order == handles and proposed == plans and damaged == trial[0]
        calls.append(True)

    monkeypatch.setattr(edition, "check_plans", validate)
    _write(folder / "before.dxf", b"before")
    _write(
        folder / "summary.json",
        {
            "source": api.sha(b"before"),
            "damaged": edition.DAMAGE,
            "fixed": edition.INPUTS[0],
            "before": {},
            "after": {},
        },
    )
    _write(folder / "wire-order.json", handles)
    pub = {}
    assert api._reference(base, folder, publication=pub)[-1] == plans
    expected = {"switch_tee": {"switch": True}}
    if case == 35:
        expected["supply_cross"] = {"bound": True}
    assert calls == [True] and pub == expected
    match change:
        case "extra":
            monkeypatch.setattr(
                api.eagle_projection,
                "verify_geometry",
                lambda *_a, **_kw: {**_geometry(False), "extra": True},
            )
        case "title":
            monkeypatch.setattr(
                api.eagle_projection, "mic_title", lambda _: "P3.96" if case == 34 else "P3.95"
            )
        case "other":
            monkeypatch.setattr(edition, "DAMAGE", recheck.tee_edition(33).DAMAGE)
        case "wrong_board":
            monkeypatch.setattr(edition, "INPUTS", recheck.tee_edition(33).INPUTS)
        case "old_wire_order":
            _write(folder / "wire-order.json", _handles(96))
        case "missing":
            (folder / "summary.json").unlink()
        case "foreign":
            base = tmp_path / "p391-20261229/holdout"
            folder = base / "new" / str(case)
    with pytest.raises(ValueError):
        api._reference(base, folder, publication={})
    assert calls == [True]


class _Space:
    def __init__(self, handles):
        self.handles = handles

    def __len__(self):
        return 100

    def query(self, selection):
        assert selection == 'LINE[layer=="WIRE"]'
        return [SimpleNamespace(dxf=SimpleNamespace(handle=h)) for h in self.handles]


@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "model",
        "topology",
        "window",
        "labels",
        "empty",
        "extra_wire",
        "short_edits",
        "native_title",
    ],
)
@pytest.mark.parametrize("case", [34, 35])
def test_switch_acceptance_binds_each_drawing_and_proof(
    acceptance, tmp_path, monkeypatch, fault, case
):
    api = acceptance
    base = tmp_path / api.TEE_CAMPAIGNS[case] / "holdout"
    folder = base / "new" / str(case)
    order = _handles()
    plans = _edits(order)
    _write(folder / "dwg-edits.json", {"edits": plans[:-1] if fault == "short_edits" else plans})

    def reference(root, work, *, publication, p367):
        assert root == base and work == folder and not p367
        publication["switch_tee"] = {"central_arms": 4}
        return b"fixed", b"broken", {}, {}, order, plans

    def saved(root, tag, *args, **kwargs):
        fixed = tag in ("fixed", "clean")
        count = 7 if fault == "extra_wire" else 6
        doc = SimpleNamespace(tag=tag, modelspace=lambda: range(100))
        doc.entitydb = {
            h: SimpleNamespace(
                dxf=SimpleNamespace(start=(i, -int(fixed and i < count), 0), end=(i, 1, 0))
            )
            for i, h in enumerate(order)
        }
        return root / tag, doc

    def proof(root, tag, source, doc, *, p367):
        window = [-12, -12, 275, 192]
        if fault == "window" and tag == "clean":
            window[0] = -11
        size = 98 if fault == "model" and tag == "undo" else 100
        checked = SimpleNamespace(tag=tag, modelspace=lambda: range(size), proof=True)
        return (None, {"plot": {"window": window}}), tag, checked

    sequence = []

    def verify(doc, sch, devices, pads, handles, **options):
        assert handles == order
        assert options == {
            "title": api.tee_edition(case).TITLE,
            "supply_review": True,
            "native": True,
        }
        original = doc.tag in ("clean", "fixed")
        assert (sch == b"fixed") == original
        is_proof = getattr(doc, "proof", False)
        if fault == "native_title" and not is_proof and doc.tag == "fixed":
            raise ValueError("wrong switch title")
        counts = _geometry(original)
        if fault == "topology" and is_proof and doc.tag == "before":
            counts["pairs"] = 55
        return counts

    def inspect(doc, sch, page):
        assert page == doc.tag
        assert (sch == b"fixed") == (doc.tag in ("fixed", "clean"))
        sequence.append(page)
        if fault == "empty":
            return (), {}
        return (), {"labels": 9 if fault == "labels" and page == "undo" else 10}

    monkeypatch.setattr(api, "_reference", reference)
    monkeypatch.setattr(api, "_saved", saved)
    monkeypatch.setattr(api, "_print", proof)
    monkeypatch.setattr(api, "_compare", lambda *a, **kw: {"scoped_match": True})
    monkeypatch.setattr(api.eagle_projection, "verify_geometry", verify)
    monkeypatch.setattr(api.eagle_projection, "bind_endpoints", lambda doc, expected: expected)
    monkeypatch.setattr(
        api.pdfplumber, "open", lambda file: nullcontext(SimpleNamespace(pages=[file]))
    )
    monkeypatch.setattr(api.paths, "strokes", lambda page: page)
    monkeypatch.setattr(
        api.paths,
        "_register",
        lambda wires, printed, changed, frame: (wires, Counter(wires.keys())),
    )
    monkeypatch.setitem(sys.modules, "eagle_switch_plot", SimpleNamespace(check=inspect))
    monkeypatch.setitem(
        sys.modules,
        "eagle_switch_contacts",
        SimpleNamespace(
            inspect=lambda doc, page: {"crossing_texts": 2},
            inspect_layout=lambda doc, page: {"crossing_texts": 0},
        ),
    )
    if fault != "none":
        with pytest.raises(ValueError):
            api.assess(base, case)
        return
    result = api.assess(base, case)
    assert sequence == ["before", "fixed", "undo", "clean"]
    assert result["switch_tee"] == {
        "central_arms": 4,
        "labels": 10,
        "verified_prints": 4,
        "contacts": {"crossing_texts": 2 if case == 34 else 0},
    }
    assert result["print_paths"]["changed_endpoints"] == 6
    assert result["print_paths"]["printed_wires"] == 36
    assert not result["write_authorized"] and not result["signoff_verified"]
