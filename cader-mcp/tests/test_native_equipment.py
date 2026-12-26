"""Geometric category suggestions have no authority over connectivity or text."""

import pytest

from cader_mcp.native_equipment import EquipmentIndex, Prototype, outline_key
from cader_mcp.native_spans import SymbolIndex

ezdxf = pytest.importorskip("ezdxf")


def shape(doc, name):
    block = doc.blocks.new(name, base_point=(7, 4))
    block.add_line((7, 4), (9, 4))
    block.add_lwpolyline([(9, 4), (9, 6), (8, 7)])
    block.add_arc((8, 5), 0.3, 27, 260)
    block.add_solid([(7, 4), (7, 5), (7.5, 4)])
    block.add_circle((8, 6), 0.2)
    return block


def test_anonymous_geometry_survives_rotation_scale_and_nested_bases():
    doc = ezdxf.new()
    proto = shape(doc, "alpha")
    proto.add_text("hidden training label")
    expected = outline_key(proto)
    assert expected and outline_key(reversed(list(proto))) == expected
    clone = shape(doc, "unrelated")
    clone.add_text("different label")
    wrapper = doc.blocks.new("wrapper", base_point=(-1, -4))
    wrapper.add_blockref("unrelated", (3, 0), dxfattribs={"rotation": 57})
    query = doc.modelspace().add_blockref(
        "wrapper", (800, 345), dxfattribs={"rotation": 32, "xscale": 3, "yscale": 3, "zscale": 3}
    )
    query.add_attrib("TAG", "should not be read")
    assert outline_key([query]) == expected
    catalog = EquipmentIndex(
        [Prototype("A", "switch", expected)] * 5 + [Prototype("B", "switch", expected)]
    )
    assert catalog.identify([query], family="C") == {
        "status": "suggested",
        "category": "switch",
        "supporting_families": 2,
    }
    query.dxf.xscale = -3
    assert outline_key([query]) != expected


def test_family_exclusion_and_disagreement_override_frequency():
    doc = ezdxf.new()
    proto = shape(doc, "anon")
    key = outline_key(proto)
    item = Prototype("project", "relay", key)
    assert EquipmentIndex([item]).identify(proto, family="project") == {"status": "unmatched"}
    catalog = EquipmentIndex([item] * 50 + [Prototype("unrelated", "lamp", key)])
    assert catalog.identify(proto, family="new") == {"status": "conflict", "categories": 2}
    assert catalog.identify(proto, family="project")["category"] == "lamp"
    with pytest.raises(ValueError):
        catalog.identify(proto, family=" ")
    with pytest.raises(ValueError):
        EquipmentIndex([Prototype("project", "", key)])


def test_marker_cannot_form_a_symbol_or_be_silently_removed():
    doc = ezdxf.new()
    m = doc.modelspace()
    m.add_line((0, 0), (0, 0))
    m.add_line((3, 0), (3, 0))
    assert outline_key(m) is None
    a = m.add_line((0, 0), (1, 1))
    b = m.add_line((2, 1), (1, 1))
    assert outline_key(m) and outline_key(m) != outline_key([a, b])
    m.add_line((3, 0, 1), (4, 0, 1))
    assert outline_key(m) is None


@pytest.mark.parametrize("mode", ["nested_cycle", "external", "hatch", "array", "invisible"])
def test_does_not_use_partial_unsupported_geometry(mode):
    doc = ezdxf.new()
    proto = shape(doc, "prototype")
    query = doc.modelspace().add_blockref("prototype", (1, 2))
    if mode == "nested_cycle":
        proto.add_blockref("prototype", (1, 2))
    elif mode == "external":
        proto.block.dxf.flags |= 4
    elif mode == "hatch":
        proto.add_hatch()
    elif mode == "array":
        query.grid(size=(2, 3), spacing=(2, 3))
    else:
        query.dxf.invisible = 1
    assert EquipmentIndex([]).identify([query], family="any") == {"status": "unsupported"}


def test_bad_arc_in_an_unrelated_block_does_not_abort_local_index(monkeypatch):
    import ezdxf.path

    doc = ezdxf.new()
    good = doc.blocks.new("ok")
    good.add_line((1, 0), (4, 0))
    good.add_line((4, 0), (4, 3))
    invalid = doc.blocks.new("invalid")
    invalid.add_lwpolyline([(0, 0), (0, 0)])

    def fail(entity):
        raise ValueError("Invalid major axis (null vector)")

    monkeypatch.setattr(ezdxf.path, "make_path", fail)
    assert SymbolIndex(doc).identify(good)["block"] == "ok"
