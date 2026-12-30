"""Synthetic role binding, file custody and redaction. No external input."""

import hashlib
import importlib
import json
from pathlib import Path

import pytest


@pytest.fixture
def api(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    monkeypatch.chdir(tmp_path)
    return importlib.import_module("eagle_pair_study")


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def packed(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def payload():
    origin = sha(b"source")
    return {
        "protocol": "cader.four-arm.v1",
        "baseline": "clean",
        "original": {"sample": origin, "status": "refused"},
        "sites": [
            {
                "injection": "ready",
                "damage": {
                    "candidate": origin,
                    "sample": sha(f"d{i}".encode()),
                    "edits": sha(f"e{i}".encode()),
                    "status": "proposed",
                },
                "blocked": {"sample": sha(f"b{i}".encode()), "status": "refused"},
            }
            for i in range(2)
        ],
    }


def pins(files):
    a, b, c = (f.read_bytes() for f in files)
    items = json.loads(c)["sites"]
    return tuple(
        sha(
            (
                "cader.branch-pair.v1\n"
                + role
                + "\n"
                + sha(a)
                + "\n"
                + sha(b)
                + "\n"
                + sha(c)
                + "\n"
                + sha(packed(row))
                + "\n"
            ).encode()
        )
        for role, row in zip(("first", "second"), items, strict=True)
    )


@pytest.fixture
def study(api):
    folder = Path(".cader/runs/p3119-20261230/cases")
    folder.mkdir(parents=True)
    files = [folder / "source.sch", folder / "source.brd", folder / "observation.json"]
    for f, raw in zip(files, (b"source", b"board", packed(payload())), strict=True):
        f.write_bytes(raw)
    return files, pins(files)


def test_one_capture_per_request(api, study, monkeypatch):
    files, (a, b) = study
    stamp = {"scope": "branch_pair", "first_sha256": a, "second_sha256": b}
    raw = tuple(f.read_bytes() for f in files)
    assert api.review("snapshot", api.CAMPAIGN, a, b) == stamp

    def check(bound, *blobs):
        files[0].write_bytes(b"replacement")
        assert bound == stamp and blobs == raw
        return 123

    monkeypatch.setattr(api, "_inspect", check)
    assert api.review("inspect", api.CAMPAIGN, a, b) == 123
    with pytest.raises(ValueError, match="^unverified$"):
        api.review("snapshot", api.CAMPAIGN, a, b)


def test_unsupported_request_never_reads(api, study, monkeypatch):
    _, (a, b) = study
    monkeypatch.setattr(api.archive, "_read", lambda *_: pytest.fail("unexpected read"))
    for action, campaign, x, y in (
        ("repair", api.CAMPAIGN, a, b),
        ("inspect", api.CAMPAIGN + "/..", a, b),
        ("snapshot", api.CAMPAIGN, a, a),
        ("snapshot", api.CAMPAIGN, a.upper(), b),
        ("inspect", api.CAMPAIGN, a, b + "\n"),
        ("inspect", api.CAMPAIGN, True, b),
    ):
        with pytest.raises(ValueError, match="^unverified$"):
            api.review(action, campaign, x, y)


@pytest.mark.parametrize("action", ["snapshot", "inspect"])
@pytest.mark.parametrize(
    "issue",
    [
        "order",
        "source",
        "board",
        "duplicate",
        "extra",
        "swapped",
        "reused",
        "digest",
        "lf",
        "absent",
        "big",
        "unknown",
        "empty",
        "opposite",
    ],
)
def test_capture_rejection(api, study, monkeypatch, action, issue):
    files, (a, b) = study
    x, y, obs = files
    obj = payload()
    first, second = obj["sites"]
    if issue == "order":
        a, b = b, a
    elif issue == "source":
        x.write_bytes(b"different")
    elif issue == "board":
        y.write_bytes(b"different")
    elif issue == "swapped":
        obj["sites"].reverse()
        obs.write_bytes(packed(obj))
    elif issue == "duplicate":
        obs.write_bytes(b'{"baseline":"clean",' + packed(obj)[1:])
    elif issue == "lf":
        obs.write_bytes(packed(obj) + b"\n")
        a, b = pins(files)
    elif issue == "absent":
        obs.rename(obs.with_suffix(".absent"))
    elif issue == "big":
        obs.write_bytes(b"x" * 4097)
    elif issue == "empty":
        y.write_bytes(b"")
    else:
        if issue == "digest":
            first["damage"]["edits"] = sha(b"board")
        elif issue == "extra":
            first["private"] = "SECRET"
        elif issue == "unknown":
            first["damage"]["candidate"] = sha(b"unknown")
        elif issue == "opposite":
            second["blocked"]["status"] = "proposed"
        elif issue == "reused":
            second["damage"]["edits"] = first["blocked"]["sample"]
        obs.write_bytes(packed(obj))
        a, b = pins(files)
    monkeypatch.setattr(api, "_inspect", lambda *_: pytest.fail("unexpected evaluation"))
    with pytest.raises(ValueError, match="^unverified$"):
        api.review(action, api.CAMPAIGN, a, b)


def test_error_redaction(api, study, monkeypatch):
    _, digests = study

    def fail(*_):
        raise RuntimeError("SECRET")

    monkeypatch.setattr(api, "_inspect", fail)
    with pytest.raises(ValueError, match="^unverified$") as exc:
        api.review("inspect", api.CAMPAIGN, *digests)
    assert exc.value.__suppress_context__


def test_single_gap_claim_and_reversible_bytes(api, monkeypatch):
    samples = importlib.import_module("eagle_pair_samples")
    claim = {
        "changed_endpoints": 4,
        "unchanged_wires": 172,
        "changed_markers": 0,
        "center_records": 1,
        "inverse_byte_match": True,
        "arm_groups": 4,
        "partitions": 15,
        "partitions_restored": 1,
        "missing_before": 6,
        "remote_pads": 0,
        "local_supply_leaf": False,
        "candidate_only": True,
        "marker_identity_unique": True,
        "physical_continuity_verified": False,
        "repair_authorized": False,
        "original_bytes_verified": False,
        "review_only": True,
        "write_authorized": False,
        "board_verified": False,
        "engineering_verified": False,
    }
    # This test isolates the grader. Use actual lexical forward and inverse patches.
    damaged = (
        b"<eagle><drawing><schematic><sheets><sheet><nets><net><segment>\n"
        + b'<wire x1="1" layer="91"/>\n' * 4
        + b"</segment></net></nets></sheet></sheets></schematic></drawing></eagle>"
    )
    source = damaged.replace(b'x1="1"', b'x1="0"')
    changes = {i: ("x1", "1", "0") for i in range(4)}
    result = (source, changes, claim)
    monkeypatch.setattr(samples.candidate, "_observe", lambda data: result)
    record, reverse = samples._proposal(damaged, source, changes)
    assert record["candidate"] == sha(source)
    assert samples.sheet.patch(source, reverse) == damaged
    for forged in (
        (source + b" ", changes, claim),
        (source, changes | {1: ("x1", "1", "0.0")}, claim),
        (source, {True if k == 1 else k: v for k, v in changes.items()}, claim),
        (source, changes, claim | {"write_authorized": True}),
        (source, changes, claim | {"inverse_byte_match": 1}),
        (source, changes, claim | {"changed_markers": 1}),
        (source, changes, claim | {"debug": "SECRET"}),
    ):
        result = forged
        with pytest.raises(ValueError):
            samples._proposal(damaged, source, changes)
