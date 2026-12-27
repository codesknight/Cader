"""Device names check page order without making physical connections."""

import importlib
from pathlib import Path

import pytest


@pytest.fixture
def identity(monkeypatch):
    pytest.importorskip("ezdxf")
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("terminal_identity")


def example():
    rows = []
    words = []
    owners = {}
    heads = {}
    groups = []
    for prefix, role in [("AB", "device"), ("CD", "device"), ("XAB", "strip"), ("XCD", "strip")]:
        is_device = role == "device"
        sheets = [prefix + "1", prefix + "2"] if is_device else [prefix + "1"]
        rows.append(dict(handle=prefix, sheets=sheets[:1]))
        groups.append(dict(sheets=sheets, title_sheet=sheets[-1]))
        words.append((0, 0, prefix, prefix, 0, 120))
        for j in (1, 2):
            key = prefix + str(j)
            name = prefix + ("-" if is_device else "") + str(j)
            handle = key + "-text"
            heads[handle] = {(role, name)}
            words.append((0, 0, name, handle, 0 if is_device else 90, 4))
            owners[handle] = key if is_device else sheets[0]
    return groups, rows, words, owners, heads


def test_order_for_multiple_rows_does_not_depend_on_entity_iteration(identity):
    groups, rows, words, owners, heads = example()
    result = identity._families(groups, rows, words[::-1], owners, heads)
    assert all(r["supported"] for r in result)
    assert result[0]["headings"] == ["AB1-text", "AB2-text"]
    assert result[0]["title_sheet"] not in rows[0]["sheets"]
    names = {w[3]: w[2] for w in words}
    pairs = identity._pairings(result, names)
    assert pairs["XAB2-text"] == "AB2-text" and len(pairs) == 4
    assert not identity._pairings([result[0], result[2]], names)


@pytest.mark.parametrize(
    "change",
    [
        "swap",
        "foreign",
        "missing",
        "bare",
        "same_number",
        "wrong_angle",
        "duplicate",
        "competing",
        "no_label",
        "second_label",
        "overlap",
        "missing_witness",
        "height",
        "leading_zero",
    ],
)
def test_page_count_alone_cannot_prove_order(identity, change):
    groups, rows, words, owners, heads = example()
    key = "AB2-text"
    if change == "swap":
        owners[key], owners["AB1-text"] = "AB1", "AB2"
    elif change == "foreign":
        owners[key] = "CD2"
    elif change in ("missing", "bare", "leading_zero", "same_number"):
        replacement = {"bare": "AB", "leading_zero": "AB-02", "same_number": "AB-1"}.get(change)
        words = [w for w in words if w[3] != key]
        if replacement:
            words.append((0, 0, replacement, key, 0, 4))
            heads[key] = {("device", replacement)}
    elif change in ("wrong_angle", "height"):
        words[2] = (
            0,
            0,
            "AB-2",
            key,
            90 if change == "wrong_angle" else 0,
            4 if change == "wrong_angle" else 3,
        )
    elif change == "duplicate":
        words.append((0, 0, "AB-1", "unbound", 0, 4))
    elif change == "competing":
        heads[key].add(("device", "AB-3"))
    elif change == "no_label":
        rows.pop(0)
    elif change == "second_label":
        rows.append(dict(handle="CD", sheets=["AB2"]))
    elif change == "overlap":
        rows[0]["sheets"].append("CD2")
    else:
        del heads[key]
    result = identity._families(groups, rows, words, owners, heads)
    assert not result[0]["supported"]
    assert "XAB2-text" not in identity._pairings(result, {w[3]: w[2] for w in words})


def test_missing_last_heading_in_single_page_strip_is_detected(identity):
    groups, rows, words, owners, heads = example()
    words = [w for w in words if w[3] != "XAB2-text"]
    result = identity._families(groups, rows, words, owners, heads)
    assert result[2]["reason"] == "incomplete_heading" and not result[2]["supported"]


def test_numeric_conflict_reports_both_observations_without_an_edit(identity):
    names = {"s": "XAB1", "a": "AB-1", "b": "CD-1", "n": "5", "label": "CD-1-6"}
    names.update(pin="6", num="6", terminal="5")
    owners = {
        "s": "S",
        "n": "S",
        "label": "S",
        "b": "B",
        "pin": "B",
        "circle": "B",
        "a": "A",
        "pt": "A",
        "num": "A",
        "terminal": "A",
        "id": "A",
        "pol": "A",
    }
    pairs = {"s": "a", "other": "b"}
    source = ["s", "n", "label"]
    back = dict(
        heading="a",
        sheet="A",
        device="AB-1",
        strip="XAB1",
        terminal="5",
        pin="6",
        marker="pt",
        pin_label="num",
        terminal_label="terminal",
        alias="id",
        sign_label="pol",
    )
    claim = dict(
        local=["XAB1", "5"],
        remote=["CD-1", "6"],
        source=source,
        column=dict(
            heading="b", marker="circle", pin_label="pin", pin="6", sheet="B", device="CD-1"
        ),
        returns=[back],
    )
    (result,) = identity._references([], [claim], pairs, names, owners)
    assert result["reverse_agrees"] and not result["agrees"]
    assert result["expected"] == "a" and result["observed"] == "b"
    owners["id"] = "B"
    assert not identity._references([], [claim], pairs, names, owners)[0]["reverse_agrees"]
    claim["returns"].append(back)
    assert "reverse_agrees" not in identity._references([], [claim], pairs, names, owners)[0]
    owners["label"] = "C"
    assert not identity._references([], [claim], pairs, names, owners)


def test_explicit_reference_cannot_be_relabelled_by_sequence(identity):
    names = {"s": "XAB1", "a": "AB-1", "n": "5", "label": "AB-1-X6", "pin": "X6"}
    owners = {"s": "S", "n": "S", "label": "S", "a": "A", "pin": "A", "circle": "A"}
    edge = dict(
        local=["XAB1", "5"],
        remote=["AB-1", "X6"],
        evidence=["s", "n", "label", "a", "pin", "circle"],
    )
    args = ([edge], [], {"s": "a"}, names, owners)
    (hit,) = identity._references(*args)
    assert hit["agrees"] and hit["kind"] == "explicit"
    names["label"] = "AB-2-X6"
    assert not identity._references(*args)
    names["label"] = "AB-1-X6"
    owners["pin"] = "B"
    assert not identity._references(*args)


@pytest.mark.parametrize("change", ["none", "wrong_page", "different_number", "no_catalog"])
def test_unlabelled_context_identifies_a_device_page_only(identity, monkeypatch, change):
    groups, rows, words, owners, heads = example()
    catalog = dict(files=dict(wiring=dict(groups=groups if change != "no_catalog" else [])))
    monkeypatch.setattr(identity, "inspect_exterior", lambda d, v: dict(row_labels=rows))
    pins = {}
    ports = []
    for h, entries in heads.items():
        ((role, name),) = entries
        if role == "device":
            pins[name] = dict(heading=h, device=name)
        else:
            ports.append(dict(heading=h, strip=name, terminal="1", number=h + "-n"))
    report = dict(ports=ports, pins=pins, edges=[])
    single = dict(ports=[], numeric_review=dict(claims=[]))
    item = dict(number="XAB1-text-n", local=["XAB1", "1"])
    owners[item["number"]] = "XAB1" if change != "wrong_page" else "AB1"
    words.append((0, 0, "1" if change != "different_number" else "2", item["number"], 90, 3))
    result = identity.page_identity(
        None, dict(owners=owners), catalog, report, single, dict(terminals=[item]), words
    )
    assert not result["signoff_verified"] and not result["write_authorized"]
    if change == "none":
        (context,) = result["unlabelled_context"]
        assert context["strip_sheet"] == "XAB1" and context["device_sheet"] == "AB1"
        assert context["connection_state"] == "unknown"
        assert "pin" not in context and "core" not in context
    else:
        assert not result["unlabelled_context"]
