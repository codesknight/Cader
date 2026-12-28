"""Cross-file observations must not silently become signed declarations."""

import csv
import importlib
from hashlib import sha256
from pathlib import Path

import pytest

ezdxf = pytest.importorskip("ezdxf")


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return tuple(importlib.import_module("terminal_" + name) for name in ("observation", "cores"))


def test_slanted_segment_checks_each_rim_and_keeps_labels_separate(api):
    obs, _ = api
    ports = [
        dict(
            strip="X",
            terminal=str(j),
            number=str(j),
            issues=["unlabelled"],
            marker=dict(x=10 * j, y=0.01 * j, r=1, handle=str(j)),
        )
        for j in range(3)
    ]
    ab = (1, 0, 9, 0.01, "a", "0")
    bc = (19, 0.02, 11, 0.01, "b", "0")
    bundle = dict(local=["X", "2"], code="C")
    result = obs.trace_unlabelled(dict(ports=ports, edges=[]), [ab, bc], [bundle])
    assert len(result["terminals"]) == 2
    first = result["terminals"][0]
    assert first["core"] is None and first["peers"][1]["bundle"] == bundle
    assert first["peers"][1]["lines"] == ["a", "b"]
    assert all(h["tilted"] and not h["review"] for h in result["links"])
    assert obs.links(ports, [(1, 0, 19, 0.02, "c", "0")])[0]["review"] == "intermediate_marker"
    assert obs.links(ports, [(1, 0, 8.99, 0.01, "c", "0")])[0]["review"] == "rim_mismatch"
    assert all(h["review"] == "duplicate_link" for h in obs.links(ports, [ab, ab]))


def frozen(path):
    return path, sha256(path.read_bytes()).hexdigest()


def dataset(module, root, mode="match"):
    scope = ("project", "drawing", "revA")

    def register(name, header, rows):
        p = root / name
        with p.open("w", newline="", encoding="utf8") as out:
            csv.writer(out).writerows([header, *rows])
        return frozen(p)

    sheets = {}
    for sheet in ("A", "B"):
        base = [*scope, sheet]
        doc = ezdxf.new()
        doc.blocks.new("END")
        for k in ("1", "2"):
            block = doc.modelspace().add_blockref("END", (int(k) * 5, 0))
            core = str(3 - int(k)) if sheet == "B" and mode == "swap" else k
            for label, text in zip(module.TAGS, ["C", core, "X", k], strict=True):
                a = block.add_attrib(label, text)
                if mode == "hidden" and label == "CORE" and sheet == "A":
                    a.dxf.flags = 1
        path = root / (sheet + ".dxf")
        doc.saveas(path)
        sheets[sheet] = dict(
            dxf=frozen(path),
            devices=register(
                sheet + "d.csv", module.DEVICE, [base + ["X", k, "strip"] for k in ("1", "2")]
            ),
            network=register(
                sheet + "n.csv",
                module.NETWORK,
                [
                    base + ["X", k, "connected", "Z" if mode == "badnet" and sheet == "B" else "N"]
                    for k in ("1", "2")
                ],
            ),
        )
    cores = {
        "A": register(
            "cores.csv",
            module.CROSS_CORE,
            [[*scope, "A", "C", k, "X", k, "B", "X", k] for k in ("1", "2")],
        )
    }
    return scope, sheets, cores


@pytest.mark.parametrize("mode", ["match", "swap", "hidden"])
def test_shared_net_does_not_mask_swapped_cores(api, tmp_path, mode):
    _, module = api
    scope, sheets, cores = dataset(module, tmp_path, mode)
    r = module.compare(scope, sheets, cores)
    assert not r["signoff_verified"] and not r["write_authorized"]
    assert r["scoped_match"] == (mode == "match")
    assert (
        r["counts"]
        == [{"match": 2}, {"same_net_wrong_terminal": 2}, {"incomplete": 2}][
            ["match", "swap", "hidden"].index(mode)
        ]
    )
    sheets["B"]["network"][0].write_bytes(b"changed")
    with pytest.raises(ValueError, match="digest"):
        module.compare(scope, sheets, cores)


def test_inconsistent_registers_and_reused_views(api, tmp_path):
    _, module = api
    scope, sheets, cores = dataset(module, tmp_path, "badnet")
    with pytest.raises(ValueError, match="disagree"):
        module.compare(scope, sheets, cores)
    sheets["B"]["dxf"] = sheets["A"]["dxf"]
    with pytest.raises(ValueError, match="reused"):
        module.compare(scope, sheets, cores)


@pytest.mark.parametrize("reverse", [False, True])
def test_circle_penetration_is_review_only_even_with_exact_other_end(api, reverse):
    obs, _ = api
    ports = [
        dict(
            strip="X",
            terminal=str(j),
            number=str(j),
            issues=["unlabelled"],
            marker=dict(x=10 * j, y=0, r=1, handle=str(j)),
        )
        for j in range(3)
    ]
    first = (9.2, 0, 0.8, 0, "a", "0") if reverse else (0.8, 0, 9.2, 0, "a", "0")
    second = (11, 0, 19, 0, "b", "0")
    ref = dict(ports=ports, edges=[])
    r = obs.trace_unlabelled(ref, [first, second], [])
    hit = r["links"][0]
    assert hit["review"] == "rim_mismatch"
    assert hit["intersections"] == [(1, 0), (9, 0)]
    row = r["terminals"][0]
    assert row["peers"] == [] and row["core"] is None and not r["write_authorized"]
    assert row["review_paths"][-1]["lines"] == ["a", "b"]
    for lines in ([first, first], [(0.8, 0, 8.999, 0, "c", "0")], [(0.8, 0, 19.2, 0, "d", "0")]):
        bad = obs.trace_unlabelled(ref, lines, [])
        assert not bad["terminals"][0]["review_paths"]
        assert not any(h["intersections"] for h in bad["links"])


@pytest.mark.parametrize("mode", ["match", "swap"])
def test_explicit_nested_profile_and_same_net_swaps(api, tmp_path, mode):
    _, module = api
    scope, sheets, cores = dataset(module, tmp_path, mode)
    profile = {"PLUG": dict(zip(module.TAGS, ("电缆", "芯号", "TAG1", "TERM01"), strict=True))}
    path = sheets["B"]["dxf"][0]
    d = ezdxf.readfile(path)
    d.blocks.new("PLUG")
    parent = d.blocks.new("BOX")
    for b in list(d.modelspace().query("INSERT")):
        b.dxf.name = "PLUG"
        for a in b.attribs:
            a.dxf.tag = profile["PLUG"][a.dxf.tag]
        d.modelspace().move_to_layout(b, parent)
    box = d.modelspace().add_blockref("BOX", (0, 0))
    d.saveas(path)
    sheets["B"]["dxf"] = frozen(path)
    assert not module.compare(scope, sheets, cores)["scoped_match"]
    r = module.compare(scope, sheets, cores, profiles=profile)
    assert r["scoped_match"] == (mode == "match")
    assert r["counts"] == {("match" if mode == "match" else "same_net_wrong_terminal"): 2}
    assert not r["signoff_verified"] and not r["write_authorized"]
    box.dxf.invisible = 1
    assert module.observe(d, profiles=profile) == ([], 2)
    box.dxf.invisible = 0
    d.modelspace().add_blockref("BOX", (50, 0))
    ends, bad = module.observe(d, profiles=profile)
    assert not bad and len({x["path"] for x in ends}) == 4
    parent.query("INSERT")[0].add_attrib("CORE", "other")
    assert module.observe(d, profiles=profile)[1] == 2
    with pytest.raises(ValueError, match="ambiguous"):
        module.observe(d, profiles={"PLUG": dict.fromkeys(module.TAGS, "N")})
    parent.add_blockref("BOX", (0, 0))
    with pytest.raises(ValueError, match="unsafe"):
        module.observe(d, profiles=profile)


@pytest.mark.parametrize("mode", ["match", "swap"])
def test_distinct_pinned_signatures_cover_inputs_without_approving_topology(api, tmp_path, mode):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    module = importlib.import_module("terminal_witness")
    scope, sheets, cores = dataset(api[1], tmp_path, mode)
    for name, group in sheets.items():
        f = tmp_path / (name + ".dwg")
        f.write_bytes(b"AC1032FIXTURE" + name.encode())
        group["dwg"] = frozen(f)
    args = scope, sheets, cores
    payload = module.manifest(*args)
    signing = {k: Ed25519PrivateKey.generate() for k in ("issuer", "reviewer")}
    public = {k: v.public_key().public_bytes_raw() for k, v in signing.items()}
    receipts = {k: v.sign(k.encode() + b"\0" + payload) for k, v in signing.items()}
    opts = dict(trusted_keys=public, signatures=receipts)
    r = module.review(*args, **opts)
    assert r["signatures_verified"] and r["scoped_match"] == (mode == "match")
    assert not any(
        r[k]
        for k in (
            "signoff_verified",
            "independent_origin_verified",
            "engineering_verified",
            "write_authorized",
        )
    )
    with pytest.raises(ValueError, match="signature"):
        module.review(*args, profiles={}, **opts)
    with pytest.raises(ValueError, match="distinct"):
        module.review(
            *args, trusted_keys=dict.fromkeys(public, public["issuer"]), signatures=receipts
        )
    with pytest.raises(ValueError, match="signature"):
        module.review(
            *args, trusted_keys=public, signatures=dict.fromkeys(public, receipts["issuer"])
        )
    a, b = sheets.values()
    a["dwg"], b["dwg"] = b["dwg"], a["dwg"]
    with pytest.raises(ValueError, match="signature"):
        module.review(*args, **opts)
    b["dwg"][0].write_bytes(b"AC1032CHANGED")
    with pytest.raises(ValueError, match="digest"):
        module.review(*args, **opts)
