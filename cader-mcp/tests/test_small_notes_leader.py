"""Synthetic slanted-leader controls. No OCR, files or font dependency."""

import hashlib
from copy import deepcopy
from types import SimpleNamespace

import pytest

from cader_mcp import small_notes_leader as leader

_LABEL = "断路器接线"


def _rows(prefix="1", body=_LABEL):
    result = []
    for i in range(3):
        bounds = [0, 40 * i, 14 + 16 * len(body), 40 * i + 16]
        result.append(
            dict(
                kind="callout",
                review_only=True,
                deskew=1.5,
                box=bounds[:],
                interval=bounds,
                frame=[0, 0, 300, 140],
                grayscale=[body if i else prefix + body, 0.98 if i else 0.86],
                binary=[body, 0.76],
            )
        )
    return result


def _images(count=5, seed=10):
    np = pytest.importorskip("numpy")
    pytest.importorskip("cv2")
    line = np.zeros((26, 14 + 16 * count + 10), np.uint8)
    for i in range(count):
        x = 5 + 14 + 16 * i
        ink = np.random.default_rng(seed + i).integers(0, 2, (16, 16), dtype=np.uint8)
        ink[::3, ::2] = 1
        ink[1::3, 1::2] = 1
        line[5:21, x : x + 16] = ink * 245
    line[21:23, 11:-5] = 230
    target = line.copy()
    for y in range(21):
        x = round(6 + 0.3 * y)
        target[y, x - 1 : x + 2] = 245
    return [target, line.copy(), line.copy()]


@pytest.mark.parametrize("prefix", ["/", "，", "0", "1", "9"])
def test_only_two_unchanged_observers_and_original_offset(prefix):
    rows = _rows(prefix)
    assert leader._pool(rows) == {0: [1, 2]}
    assert leader._target(rows[0])
    assert not leader._pool(rows[:2])
    assert not leader._pool(rows * 55)
    assert not leader._pool(rows * 9)


@pytest.mark.parametrize(
    "prefix", ["", "A", "一", "端", "百", "５", "--", "+", ">", "-", " ", "/3", "²"]
)
def test_unrelated_signs_letters_and_native_characters_are_outside_scope(prefix):
    assert not leader._pool(_rows(prefix))


@pytest.mark.parametrize(
    "fault",
    [
        "suffix",
        "ambiguous",
        "letter",
        "numeral",
        "second",
        "weak",
        "reader",
        "low",
        "kind",
        "overlap",
        "interval",
        "skew",
        "unreviewed",
        "pitch",
        "wide",
    ],
)
def test_unconfirmed_labels_abstain_before_image_work(fault):
    rows = _rows()
    a, b, c = rows
    if fault == "suffix":
        a["binary"][0] = "断路器连线"
    if fault == "ambiguous":
        a["binary"][0] = a["grayscale"][0]
    if fault == "letter":
        a["binary"][0] = "断路器连A"
    if fault == "numeral":
        rows = _rows(body="开关一号线")
    if fault == "second":
        c["grayscale"][0] = "断路器连线"
    if fault == "weak":
        b["grayscale"][1] = 0.94
    if fault == "reader":
        a["binary"][1] = 0.59
    if fault == "low":
        a["grayscale"][1] = 0.79
    if fault == "kind":
        a["kind"] = "paragraph"
    if fault == "overlap":
        a["box"] = b["box"]
    if fault == "interval":
        a["interval"] = c["interval"]
    if fault == "skew":
        a["deskew"] = 4
    if fault == "unreviewed":
        a["review_only"] = False
    if fault == "pitch":
        a["interval"][3] = 9
    if fault == "wide":
        a["interval"][2] = 385
    assert not leader._compare(rows, [])


@pytest.mark.parametrize("n", [4, 5, 7, 9, 12])
@pytest.mark.parametrize("prefix", ["，", "7"])
def test_same_ink_at_multiple_positions_keeps_digit_and_original_readings(n, prefix):
    rows = _rows(prefix, body="断路器接线说明绘制标记图"[:n])
    original = deepcopy(rows)
    patches = _images(n, seed=2 * n)
    saved = [x.copy() for x in patches]
    expected = [dict(index=0, at=0, first=1, second=2, protected=prefix.isdigit())]
    assert leader._stable(rows, patches) == expected
    assert rows == original
    assert all((a == b).all() for a, b in zip(patches, saved, strict=True))
    expected[0].update(index=2, first=0, second=1)
    assert leader._compare(rows[::-1], patches[::-1]) == expected


@pytest.mark.parametrize(
    "fault",
    [
        "break",
        "clipped",
        "no-foot",
        "no-joint",
        "vertical",
        "opposite",
        "curved",
        "branch",
        "filled",
        "ruled",
        "blank",
        "first",
        "second",
        "wrong-character",
        "competing",
        "ambiguous",
        "overlap",
        "frame",
    ],
)
def test_real_prefix_or_unrelated_body_cannot_be_confirmed_by_a_text_vote(fault):
    rows = _rows()
    panels = _images()
    a, b, c = panels
    if fault == "break":
        a[10, :18] = 0
    if fault == "clipped":
        a[:5, :18] = 0
    if fault == "no-foot":
        a[21:] = 0
    if fault == "no-joint":
        a[21:, :35] = 0
    if fault == "vertical":
        a[:21, :18] = 0
        a[:21, 10:13] = 255
    if fault == "opposite":
        a[:21, :18] = a[:21, :18][:, ::-1]
    if fault == "curved":
        a[10:13, :18] = a[1:4, :18]
    if fault == "branch":
        a[13, 2:17] = 255
    if fault == "filled":
        a[:, :18] = 255
    if fault == "ruled":
        a[5:21, :] = 255
    if fault == "blank":
        a.fill(0)
    if fault == "first":
        b.fill(0)
    if fault == "second":
        c.fill(0)
    if fault == "wrong-character":
        b[:, 19:35] = 255 - b[:, 19:35]
    if fault in ("competing", "ambiguous"):
        extra = deepcopy(c)
        d = deepcopy(rows[-1])
        d.update(box=[0, 120, 94, 136], interval=[0, 120, 94, 136])
        if fault == "competing":
            d["grayscale"][0] = "断路器连线"
        rows.append(d)
        panels.append(extra)
    if fault == "overlap":
        rows[2]["box"] = rows[1]["box"]
    if fault == "frame":
        rows[1]["interval"] = rows[2]["interval"]
    assert not leader._compare(rows, panels)


@pytest.mark.parametrize(
    ("events", "retained"),
    [("11111100", True), ("11111000", False), ("01111111", False), ("11111112", False)],
)
def test_original_and_six_stable_views_no_conflicting_pair(monkeypatch, events, retained):
    rows = _rows()
    patches = _images()
    seq = iter(events)

    def result(*_):
        marker = next(seq)
        return (
            []
            if marker == "0"
            else [dict(index=0, at=0, first=1, second=2 if marker == "1" else 3, protected=True)]
        )

    monkeypatch.setattr(leader, "_compare", result)
    assert bool(leader._stable(rows, patches)) == retained


def test_no_unbound_png_or_packet():
    raw = b"mock"
    for expected, packet in [("5" * 64, {}), (hashlib.sha256(raw).hexdigest(), {"input": 1})]:
        with pytest.raises(ValueError):
            leader.review(
                raw, packet, expected_sha256=expected, packet_sha256=leader.adapt.digest({})
            )


@pytest.mark.parametrize("fault", ["ok", "budget", "bool", "missing", "size", "length", "mutation"])
def test_review_retains_budget_and_auditable_position_only(monkeypatch, fault):
    packet = {"marker": 0}
    source = "0" * 64
    binding = leader.adapt.digest(packet)
    rows = _rows()
    panels = [SimpleNamespace(shape=(26, 104)) for _ in rows]
    used = {"budget": 1441, "bool": True, "missing": None}.get(fault, 1440)
    if fault == "size":
        panels[0].shape = (26, 105)
    if fault == "length":
        panels.pop()
    monkeypatch.setattr(leader.route, "_inputs", lambda *_: (used, rows, panels))
    flags = [dict(index=0, at=0, first=1, second=2, protected=True)]

    def checked(*_):
        if fault == "mutation":
            packet["marker"] = 1
        return flags

    monkeypatch.setattr(leader, "_stable", checked)

    def execute():
        return leader.review(b"x", packet, expected_sha256=source, packet_sha256=binding)

    if fault != "ok":
        with pytest.raises(ValueError):
            execute()
        return
    report = execute()
    assert report["attempts"] == 0 and report["total_attempts"] == 1440
    assert report["review_only"] and not report["delivery"]
    assert report["source_sha256"] == source and report["packet_sha256"] == binding
    assert report["flags"] == flags and report["flags_sha256"] == leader.adapt.digest(flags)
    assert _LABEL not in str(report)
