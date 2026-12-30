"""No board, reference or ordinal is ever passed to an observer."""

import hashlib
import importlib
import json
from pathlib import Path

import pytest
from test_eagle_ground_probe import _sheet


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def encode(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_branch_trial")


def source(reverse=0):
    raw = _sheet(reverse=reverse).replace(b"<wire ", b"\n<wire ")
    for old in (b"-1.3", b"0.71", b"-0.91", b"0.27"):
        token = b'="' + old + b'"'
        assert raw.count(token) == 1
        raw = raw.replace(token, b'="0"')
    return raw


def board():
    elements = "".join(
        f'<element name="{x}" library="L" package="Q" value="dummy"/>' for x in "ABCDEF"
    )
    links = "".join(f'<contactref element="{x}" pad="1"/>' for x in "ABCDEF")
    return f"""<eagle><drawing><board><libraries><library name="L">
<packages><package name="Q"><smd name="1" layer="1" x="0" y="0" dx="1" dy="1"/></package></packages>
</library></libraries><elements>{elements}</elements>
<signals><signal name="LineA">{links}</signal></signals></board></drawing></eagle>""".encode()


def refused(blob):
    return {"sample": digest(blob), "status": "refused"}


def observations(api, data):
    # Only a test double. Infer field reversals directly from the fixture.
    root = api.sheet.ET.fromstring(data)
    wires = root.findall("drawing/schematic/sheets/sheet/nets/net/segment/wire")
    changes = {}
    for j, w in enumerate(wires):
        for key in ("x1", "x2", "y1", "y2"):
            old = w.get(key)
            if old in ("-0.301", "0.337", "-0.373", "0.409"):
                changes[j] = (key, old, "0")
    if len(changes) != 4 or any(w.get("x1") == "-0.1" for w in wires):
        return refused(data)
    candidate = api.sheet.patch(data, changes)
    return {
        "sample": digest(data),
        "status": "proposed",
        "candidate": digest(candidate),
        "edits": digest(encode(sorted(changes.items()))),
    }


def score(api, sch, pcb, blob):
    args = (sch, pcb, blob)
    return api.grade(*args, expected=tuple(map(digest, args)))


@pytest.mark.parametrize("mask", range(16))
def test_commit_order_and_independent_reconstruction(api, mask, monkeypatch):
    sch = source(mask)
    calls = []

    def ask(raw):
        calls.append(raw)
        return observations(api, raw)

    with monkeypatch.context() as m:
        m.setattr(api.boards, "_inventory", lambda *_: pytest.fail("premature board access"))
        m.setattr(api.lands, "audit", lambda *_: pytest.fail("premature mapping access"))
        payload = api.predict(sch, ask)
    assert len(set(calls)) == len(calls) == 3 and calls[0] == sch
    assert b"LineA" not in payload and b"wire" not in payload
    report = score(api, sch, board(), payload)
    assert report["board"] == "matched" and report["original"] == "refused"
    assert (
        report["sites"] == report["ready"] == report["exact"] == report["exact_with_board_map"] == 1
    )
    assert report["blocked_proposals"] == report["blocked_errors"] == report["wrong"] == 0
    assert report["review_only"]
    assert (
        report["physical_continuity_verified"]
        is report["engineering_verified"]
        is report["write_authorized"]
        is False
    )
    assert len(calls) == 3


@pytest.mark.parametrize("key", ["candidate", "edits"])
def test_neither_digest_alone_counts(api, key):
    def alter(raw):
        obs = observations(api, raw)
        if key in obs:
            obs[key] = "1" * 64
        return obs

    payload = api.predict(source(), alter)
    report = score(api, source(), board(), payload)
    assert report["wrong"] == 1 and not report["exact"]


@pytest.mark.parametrize(
    "wrong", [b"legacy", b"<eagle/>", b"<eagle><drawing><board/>", b"<!ENTITY bad>"]
)
def test_malformed_board_does_not_rewrite_prediction(api, wrong):
    blob = api.predict(source(), lambda x: observations(api, x))
    x = score(api, source(), wrong, blob)
    assert x["board"] == "unsupported" and x["exact"] == 1 and x["exact_with_board_map"] == 0


def test_board_mismatch_records_exact_separately(api):
    blob = api.predict(source(), lambda x: observations(api, x))
    x = score(api, source(), board().replace(b"LineA", b"LineB"), blob)
    assert x["board"] == "mismatch" and x["exact"] == 1 and x["exact_with_board_map"] == 0


def test_unusable_source_stays_in_original_controls(api):
    blob = api.predict(b"legacy", refused)
    row = score(api, b"legacy", board(), blob)
    assert row["baseline"] == row["board"] == "unsupported"
    assert row["original"] == "refused" and row["sites"] == row["ready"] == 0


def test_uninjectable_case_stays_in_denominator(api):
    sch = source().replace(b"\n<wire ", b"<wire ")
    record = api.predict(sch, refused)
    result = score(api, sch, board(), record)
    assert result["syntax"] == result["sites"] == 1 and result["ready"] == 0


@pytest.mark.parametrize(
    "mode", ["exception", "unknown", "crossuse", "path", "partial", "bool", "whitespace"]
)
def test_bad_worker_never_disappears(api, mode):
    def broken(blob):
        if mode == "exception":
            raise TimeoutError("PRIVATE")
        row = refused(blob)
        if mode == "crossuse":
            row["sample"] = "1" * 64
        if mode == "unknown":
            row["status"] = "approved"
        if mode == "path":
            row["path"] = "PRIVATE"
        if mode == "partial":
            row["status"] = "proposed"
        if mode == "bool":
            row["status"] = True
        if mode == "whitespace":
            row["sample"] += "\n"
        return row

    record = api.predict(source(), broken)
    assert b"PRIVATE" not in record
    report = score(api, source(), board(), record)
    assert report["errors"] == report["blocked_errors"] == 1 and report["original"] == "error"


def test_report_unsafe_proposals_and_no_dropping_negatives(api):
    def constant(blob):
        return {**refused(blob), "status": "proposed", "candidate": "0" * 64, "edits": "2" * 64}

    result = score(api, source(), board(), api.predict(source(), constant))
    assert result["blocked_proposals"] == result["wrong"] == 1 and result["original"] == "proposed"


@pytest.mark.parametrize(
    "mode", ["add", "delete", "flip", "trailing", "swap", "missing", "weight", "duplicate"]
)
def test_cannot_change_a_challenge_by_repinning_the_receipt(api, mode):
    item = json.loads(api.predict(source(), refused))
    site = item["sites"][0]
    if mode == "add":
        item["sites"].append(site)
    if mode == "delete":
        item["sites"].clear()
    if mode == "flip":
        site["damage"]["sample"] = "a" * 64
    if mode == "swap":
        site["damage"], site["blocked"] = site["blocked"], site["damage"]
    if mode == "missing":
        del site["blocked"]
    if mode == "weight":
        site["score"] = 100
    raw = encode(item)
    if mode == "trailing":
        raw += b" "
    if mode == "duplicate":
        raw = b'{"baseline":"clean",' + raw[1:]
    with pytest.raises(ValueError, match="^unverified branch trial$"):
        score(api, source(), board(), raw)


@pytest.mark.parametrize("index", range(3))
def test_unbound_input(api, index):
    args = source(), board(), api.predict(source(), refused)
    pins = list(map(digest, args))
    pins[index] = "a" * 64
    with pytest.raises(ValueError):
        api.grade(*args, expected=tuple(pins))


@pytest.mark.parametrize("bad", [None, b"", b"x" * (1 << 21), bytearray(b"bad")])
def test_input_bounds(api, bad):
    with pytest.raises(ValueError, match="^unverified prediction$"):
        api.predict(bad, refused)
