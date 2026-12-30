"""Synthetic route-only checks. No host paths or drawings required."""

import hashlib
import importlib
from pathlib import Path

import pytest
from test_eagle_local_supply import _local


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_branch_routes")


def _fixture(api):
    raw = _local(tee=False)
    restored = raw.replace(b'x2="-1.3"', b'x2="0"').replace(b'x1="0.71"', b'x1="0"')
    restored = restored.replace(b'y2="-0.91"', b'y2="0"').replace(b'y1="0.27"', b'y1="0"')
    elements = "".join(
        f'<element name="{k}" library="L" package="Q" value="" x="{x}" y="{y}"/>'
        for k, x, y in [("A", -6, 0), ("C", 6, 0), ("D", 0, -6), ("H", 0, 6)]
    )
    refs = "".join(f'<contactref element="{k}" pad="1"/>' for k in "ACDH")
    wires = "".join(
        f'<wire x1="0" y1="0" x2="{x}" y2="{y}" width="0.2" layer="1"/>'
        for x, y in ((-6, 0), (6, 0), (0, -6), (0, 6))
    )
    board = f"""<eagle><drawing><board><libraries><library name="L"><packages>
    <package name="Q"><smd name="1" x="0" y="0" layer="1" dx="1" dy="1"/></package>
    </packages></library></libraries><elements>{elements}</elements>
    <signals><signal name="LineA">{refs}{wires}</signal></signals>
    </board></drawing></eagle>""".encode()
    return raw, board, restored


def _pins(*items):
    return tuple(hashlib.sha256(x).hexdigest() for x in items)


def _run(api, items):
    return api.inspect(*items[:2], expected=_pins(*items))


def test_simple_tree(api):
    report = _run(api, _fixture(api))
    assert report["local_supply_leaf"] is True
    assert report["nodes"] == 5
    assert report["surface_terminals"] == report["explicit_edges"] == 4
    assert report["missing_pairs_covered"] == report["all_terminal_pairs"] == 6
    assert report["min_missing_pairs_per_edge"] == report["max_missing_pairs_per_edge"] == 3
    assert report["vias"] == 0
    assert report["explicit_tree_matched"] and report["review_only"]
    assert all(type(x) in (int, bool) for x in report.values())
    assert all(not report[k] for k in report if k.endswith(("_authorized", "_verified")))


def test_two_vias_are_two_distinct_edges(api):
    raw, board, restored = _fixture(api)
    board = board.replace(
        b'x2="6" y2="0" width="0.2" layer="1"/>',
        b'x2="2" y2="0" width="0.2" layer="1"/>'
        b'<via x="2" y="0" drill="0.3" extent="1-16"/>'
        b'<wire x1="2" y1="0" x2="4" y2="0" width="0.2" layer="16"/>'
        b'<via x="4" y="0" drill="0.3" extent="1-16"/>'
        b'<wire x1="4" y1="0" x2="6" y2="0" width="0.2" layer="1"/>',
    )
    check = _run(api, (raw, board, restored))
    assert check["explicit_edges"] == 8 and check["vias"] == 2
    for x in (2, 4):
        bad = board.replace(f'<via x="{x}" y="0" drill="0.3" extent="1-16"/>'.encode(), b"")
        with pytest.raises(ValueError):
            _run(api, (raw, bad, restored))


@pytest.mark.parametrize("which", [0, 1, 2])
def test_one_changed_commitment(api, which):
    data = _fixture(api)
    pins = list(_pins(*data))
    pins[which] = "0" * 64
    with pytest.raises(ValueError, match="^unverified branch routes$"):
        api.inspect(*data[:2], expected=tuple(pins))


@pytest.mark.parametrize(
    ("old", "new"),
    [
        (b'x2="6"', b'x2="5.99"'),
        (b'x2="6"', b'x2="-6"'),
        (b'width="0.2" layer="1"', b'width="0.2" layer="16"'),
        (b'width="0.2" layer="1"', b'width="0.2" layer="19"'),
        (b"<wire ", b'<wire curve="90" '),
        (b"<wire ", b'<wire curve="2" '),
        (b'element="H"', b'element="D"'),
        (b'element="A"', b'element="Z"'),
        (b'signal name="LineA"', b'signal name="Other"'),
        (b"</signal>", b'<polygon layer="1"/></signal>'),
        (
            b"</signal>",
            b'<wire x1="1" y1="1" x2="2" y2="1" width="0.2" layer="1"/></signal>',
        ),
        (
            b"</signal>",
            b'<wire x1="0" y1="0" x2="1" y2="1" width="0.2" layer="1"/></signal>',
        ),
        (
            b"</signal>",
            b'<wire x1="6" y1="0" x2="0" y2="6" width="0.2" layer="1"/></signal>',
        ),
        (
            b"</signals>",
            b'<signal name="B">'
            b'<wire x1="1" y1="-2" x2="1" y2="2" width="0.2" layer="1"/></signal></signals>',
        ),
        (
            b"</signals>",
            b'<signal name="B">'
            b'<wire x1="0" y1="0" x2="1" y2="2" width="0.2" layer="1"/></signal></signals>',
        ),
        (b"<smd ", b'<smd name="2" x="0" y="0" layer="1" dx="1" dy="1"/><smd '),
    ],
)
def test_authenticated_but_unsupported_board(api, old, new):
    raw, b, reference = _fixture(api)
    assert old in b
    with pytest.raises(ValueError, match="^unverified branch routes$"):
        _run(api, (raw, b.replace(old, new, 1), reference))
