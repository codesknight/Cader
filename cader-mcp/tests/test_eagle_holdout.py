"""Offline identities, physical inventory, and mixed rejection on tiny public fixtures."""

import importlib
from pathlib import Path

import pytest


@pytest.fixture
def fixture_api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_holdout")


def board(markup, *, name="U", urn='library_urn="urn:1"'):
    return f"""<eagle><drawing><board>
    <libraries>
      <library name="L"><packages><package name="S"><pad name="1"/></package></packages></library>
      <library name="L" urn="urn:1"><packages>
        <package name="S">{markup}</package></packages></library>
    </libraries>
    <elements>
      <element name="U" package="S" library="L" value="10k"/>
      <element name="M" package="S" library="L" {urn} value="label"/>
    </elements>
    <signals><signal name="N"><contactref element="{name}" pad="1"/></signal></signals>
    </board></drawing></eagle>""".encode()


@pytest.mark.parametrize("layer", ["21", "22"])
def test_only_pure_silkscreen_can_be_omitted(fixture_api, layer):
    data = board(f'<description>art</description><polygon layer="{layer}"/>')
    dev, pads, graphics = fixture_api.reference(data)
    assert graphics == ["M"] and set(dev) == {"U", "M"} and pads == {("U", "1"): "N"}
    with pytest.raises(ValueError, match="connected graphic"):
        fixture_api.reference(board('<circle layer="21"/>', name="M"))


@pytest.mark.parametrize(
    "shape",
    [
        '<polygon layer="1"/>',
        '<wire layer="16"/>',
        '<polygon layer="21"/><pad name="1"/>',
        '<circle layer="22"/><hole/>',
        "<text/>",
        "<description/>",
        "",
    ],
)
def test_pad_copper_hole_and_unknown_content_stay_in_inventory(fixture_api, shape):
    for data in (board(shape), board(shape).replace(b'value="label"', b'value=""')):
        assert not fixture_api.reference(data)[2]


def test_no_fallback_for_duplicate_or_foreign_libraries(fixture_api):
    data = board('<circle layer="21"/>')
    with pytest.raises(ValueError, match="duplicate library identity"):
        fixture_api.reference(data.replace(b' urn="urn:1"', b""))
    with pytest.raises(ValueError, match="missing library identity"):
        fixture_api.reference(data.replace(b'library_urn="urn:1"', b'library_urn="urn:2"'))
    assert not fixture_api.reference(data.replace(b'library_urn="urn:1"', b""))[2]


def test_campaign_sample_never_selects_two_ends_of_one_wire(fixture_api):
    campaign = importlib.import_module("eagle_campaign")
    options = {"A": [(1, "x1"), (1, "x2"), (2, "y2")], "B": [(3, "x1"), (4, "x1")]}
    groups = list(campaign.cases(options, 3, None))
    assert len(groups) == 7 and all(len({w for _, w, _ in g}) == 3 for g in groups)
    subset = list(campaign.cases(options, 3, 4))
    assert len(set(subset)) == 4 and set(subset) <= set(groups)
    assert list(campaign.cases(options, 3, 4)) == subset
