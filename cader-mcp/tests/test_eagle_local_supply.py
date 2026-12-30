"""Local-only supply attached to a terminal-bearing branch."""

import importlib
from pathlib import Path

import pytest
from test_eagle_ground_probe import _forbidden, _sheet
from test_eagle_ground_scope import _swap, _translate


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_branch_candidate")


def _local(reverse=0, tee=True, records=1):
    xml = _sheet(reverse=reverse, tee=tee, leaf=False, direct=False, records=records)
    old = b'y1="11"' if reverse & 8 else b'y2="11"'
    assert xml.count(old) == 1
    return (
        xml.replace(old, old.replace(b"11", b"6"))
        .replace(
            b"</parts>",
            b'<part name="H" library="L" deviceset="Package" device=""/></parts>',
        )
        .replace(b"</instances>", b'<instance part="H" gate="g" x="5" y="6"/></instances>')
        .replace(
            b"</segment>",
            b'<pinref part="H" gate="g" pin="P"/>'
            b'<wire x1="0" y1="6" x2="0" y2="11" width="0.1" layer="91"/>'
            b'<wire x1="0" y1="6" x2="5" y2="6" width="0.1" layer="91"/>'
            b'<junction x="0" y="6"/></segment>',
        )
    )


@pytest.mark.parametrize("reverse", range(16))
@pytest.mark.parametrize("tee", [False, True])
def test_isolated_supply_leaf_has_a_real_pad_on_its_arm(api, monkeypatch, reverse, tee):
    data = _translate(_local(reverse, tee))
    for name in ("patch", "plan", "repair", "combine", "shortfalls", "segment_edits"):
        monkeypatch.setattr(api.sheet, name, _forbidden)
    monkeypatch.setattr(api.probe.boards, "_inventory", _forbidden)
    monkeypatch.setattr(api.probe.boards, "compare_prediction", _forbidden)
    candidate, edits, report = api._observe(data)
    assert report["local_supply_leaf"] is True
    assert report["remote_pads"] == 0
    assert report["missing_before"] == (9 if tee else 6)
    assert report["partitions"] == 15 and report["partitions_restored"] == 1
    assert _swap(data, edits) == candidate and _swap(candidate, edits, True) == data
    assert all(not report[k] for k in report if k.endswith(("_verified", "_authorized")))
    with pytest.raises(ValueError):
        api.inspect(candidate)


def test_supply_does_not_replace_the_absent_terminal(api):
    with pytest.raises(ValueError):
        api.inspect(_sheet(leaf=False, direct=False))
    assert api.inspect(_sheet())["local_supply_leaf"] is False


@pytest.mark.parametrize(
    ("old", "new"),
    [
        (b'<net name="LineA">', b'<net name="Other">'),
        (b'direction="sup"', b'direction="pas"'),
        (b'<junction x="0" y="6"/>', b""),
        (
            b'<junction x="0" y="6"/>',
            b'<junction x="0" y="6"/><junction x="0" y="11"/>',
        ),
        (b'part="S" gate="g" x="0" y="11"', b'part="S" gate="g" x="0" y="6"'),
        (b"</segment>", b'<label x="0" y="11"/></segment>'),
        (b"</segment>", b'<label x="0" y="8"/></segment>'),
        (b"</segment>", b'<label x="-8" y="0"/></segment>'),
        (
            b"</segment>",
            b'<wire x1="0" y1="11" x2="0" y2="13" width="0.1" layer="91"/></segment>',
        ),
        (
            b"</segment>",
            b'<wire x1="-0.1" y1="0" x2="0.1" y2="0" width="0.1" layer="91"/></segment>',
        ),
    ],
)
def test_local_supply_boundaries(api, old, new):
    data = _local()
    assert old in data
    with pytest.raises(ValueError, match="^unverified branch candidate$"):
        api.inspect(data.replace(old, new, 1))


def test_two_supply_leaves_on_same_branch_are_not_unique(api):
    data = (
        _local()
        .replace(
            b"</parts>",
            b'<part name="T" library="L" deviceset="Supply" device=""/></parts>',
        )
        .replace(b"</instances>", b'<instance part="T" gate="g" x="-5" y="6"/></instances>')
        .replace(
            b"</segment>",
            b'<pinref part="T" gate="g" pin="LineA"/>'
            b'<wire x1="0" y1="6" x2="-5" y2="6" width="0.1" layer="91"/></segment>',
        )
    )
    with pytest.raises(ValueError):
        api.inspect(data)
