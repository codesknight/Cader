"""Cross-release evidence from synthetic local ledgers only."""

import importlib
from dataclasses import replace
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_release_links")


def sample(api):
    old = {}
    new = {}
    for i, name, other in [(1, "AA", "AA"), (2, "BB", "BB"), (3, "AA", "BB"), (4, "BB", "AA")]:
        a, b = (10, i), (9, i)
        old[a] = api.Link(name, "R0", ((a, b),), (((f"R{i}", "1"), b),))
        new[a] = replace(old[a], word=other)

    def ledger(rows):
        return {entry.terminals[0][0]: entry.word for entry in rows.values()}

    return old, new, ledger(old), ledger(new)


def test_coincident_labels_do_not_transfer(api):
    old, new, first, second = sample(api)
    reference = first.copy(), second.copy()
    expected = dict(
        same_flag_locations=4,
        paired_terminals=4,
        changed_labels=2,
        changed_pad_signals=2,
        old_pairs=2,
        new_pairs=2,
        common_pairs=0,
        substitution_lost=2,
        substitution_extra=2,
        review_only=True,
    )
    assert api.compare(old, new, first, second) == expected
    assert api.compare(new, old, second, first) == expected
    assert (first, second) == reference
    with pytest.raises(ValueError, match="two-position"):
        api.compare(old, old, first, first)
    with pytest.raises(ValueError, match="corroborated"):
        api.compare(old, new, first, first)
    with pytest.raises(ValueError, match="flag anchors"):
        api.compare(old, {}, first, second)


@pytest.mark.parametrize(
    "change",
    [
        {"word": "FOREIGN"},
        {"rotation": "R180"},
        {"segments": ()},
        {"terminals": ()},
        {"terminals": ((("R9", "1"), (9, 1)),)},
    ],
)
def test_same_positions_are_insufficient(api, change):
    old, new, first, second = sample(api)
    new[10, 1] = replace(new[10, 1], **change)
    with pytest.raises(ValueError):
        api.compare(old, new, first, second)


@pytest.mark.parametrize(
    "bad",
    [
        [(0, 0)],
        [(0, 1), (1, 0)],
        [(0, 1), (2, 3)],
        [(0, 1), (1, 2), (2, 3), (3, 1)],
        [(0, 1), (0, 2)],
        [(1, 2)],
    ],
)
def test_only_connected_acyclic_segments_with_one_tip(api, bad):
    assert api._component([(0, 1), (1, 2), (1, 3)], 0) == {0, 1, 2, 3}
    with pytest.raises(ValueError):
        api._component(bad, 0)


def test_local_flag_pins_must_exhaust_the_board_signal(api, monkeypatch):
    scheme = ET.fromstring("""<schematic><sheets><sheet><nets><net name="AA">
    <segment><label x="10" y="1" xref="yes" layer="95" size="1.27"/>
    <wire x1="9" y1="1" x2="10" y2="1"/><pinref part="A" gate="G" pin="1"/></segment>
    <segment><label x="10" y="2" xref="yes" layer="95" size="1.27"/>
    <wire x1="9" y1="2" x2="10" y2="2"/><pinref part="B" gate="G" pin="1"/></segment>
    </net></nets></sheet></sheets></schematic>""")
    points = {("A", "G", "1"): (9, 1), ("B", "G", "1"): (9, 2)}
    monkeypatch.setattr(api.sheet, "ports", lambda *_: (points, dict.fromkeys(points, ("1",)), {}))
    pads = {("A", "1"): "AA", ("B", "1"): "AA"}
    assert len(api._links(scheme, {}, pads)) == 2
    with pytest.raises(ValueError, match="incomplete paired terminals"):
        api._links(scheme, {}, {**pads, ("B", "2"): "AA"})
    with pytest.raises(ValueError, match="unbound flag pad"):
        api._links(scheme, {}, {**pads, ("A", "1"): "BB"})
    points["A", "G", "1"] = (9, 2)
    with pytest.raises(ValueError, match="no local terminal"):
        api._links(scheme, {}, pads)


def test_canonical_release_identifiers(api):
    assert [api.flags.key_for(i) for i in (22, "23", 24)] == ["p380-22", "p381-23", "p381-24"]
    assert all(api.flags.key_for(i) is None for i in ("023", 23.0, "24 ", 25, None))
    assert tuple(api.flags.EXAMPLES[api.flags.key_for(i)] for i in (23, 24)) == api.EDITIONS


@pytest.mark.parametrize("suffix", [".sch", ".brd", ".pdf"])
@pytest.mark.parametrize("case", [23, 24])
def test_peer_must_be_pinned_before_reading_the_repair(api, case, suffix, monkeypatch, tmp_path):
    pytest.importorskip("ezdxf")
    pytest.importorskip("pdfplumber")
    pytest.importorskip("numpy")
    recheck = importlib.import_module("eagle_recheck")
    monkeypatch.chdir(tmp_path)
    root = Path.cwd() / ".cader/runs/p381-20261229/holdout"
    for name in api.EDITIONS:
        hashes = {}
        for ext in (".sch", ".brd", ".pdf"):
            target = root / "public" / (name + ext)
            target.parent.mkdir(parents=True, exist_ok=True)
            data = (name + ext).encode()
            hashes[ext] = api.sheet.sha(data)
            target.write_bytes(data)
        monkeypatch.setitem(api.blind.P378, name, (hashes[".sch"], hashes[".brd"]))
        monkeypatch.setitem(api.flags.paper.SHEET_ONE, name, hashes[".pdf"])
    primary, peer = api.EDITIONS if case == 23 else api.EDITIONS[::-1]
    assert recheck._reference(case) == (primary, api.blind.P378[primary])
    (root / "public" / (peer + suffix)).write_bytes(b"edited")
    with pytest.raises(ValueError, match="unbound release comparison"):
        recheck.snapshot(root, case, "engineering-aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee", "a" * 64)


def test_shape_matches_only_within_one_plot_increment(api):
    first = ((2,), ((0, 0), (3, 4)))
    assert api.flags._same_shape(first, ((2,), ((0, 0), (3.12, 3.88))))
    assert not api.flags._same_shape(first, ((2,), ((0, 0), (3.1201, 4))))
    assert not api.flags._same_shape(first, ((1, 1), first[1]))


def test_release_ink_is_compared_independently_of_annotation_text(api):
    # Eight synthetic pairs with the expected aggregate stroke and vertex counts.
    from types import SimpleNamespace

    view = SimpleNamespace(height=842, lines=[], curves=[], rects=[])
    records = []
    for i in range(16):
        label = i // 2
        x = 30 * i
        count = 6 if label < 3 else 5
        records.append((str(label), (x + 24, 0, x, 10)))
        for j in range(count):
            size = 3 if (j == 0 and label == 0) else 4
            if j == 1:
                size = 3
            if j == 2 and label < 2:
                size = 3
            ops = [("m", (x + 1 + j, 839.1))]
            for k in range(1, size):
                ops.append(("l", (x + 1 + j + label + k, 839.1 - 4.2 * k / (size - 1))))
            view.curves.append(
                dict(
                    path=ops,
                    x0=x + 1 + j,
                    y0=2.9,
                    x1=x + j + label + size,
                    y1=7.1,
                    linewidth=0.48,
                    stroke=True,
                    fill=False,
                    dash=None,
                    stroking_color=(0, 0, 0),
                )
            )
    api.flags._release_strokes(view, records)
    swapped = list(records)
    swapped[0] = (records[2][0], records[0][1])
    swapped[2] = (records[0][0], records[2][1])
    with pytest.raises(ValueError, match="different or ambiguous"):
        api.flags._release_strokes(view, swapped)
    with pytest.raises(ValueError, match="ambiguous flag strokes"):
        api.flags._release_strokes(view, records[:-1] + [records[0]])
    view.curves[0]["dash"] = [1]
    with pytest.raises(ValueError, match="ambiguous flag strokes"):
        api.flags._release_strokes(view, records)
    view.curves.pop(0)
    with pytest.raises(ValueError, match="incomplete"):
        api.flags._release_strokes(view, records)
