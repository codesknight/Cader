"""No user drawings, installed CJK font, CAD, OCR or credentials required."""

import pytest

np = pytest.importorskip("numpy")
ezdxf = pytest.importorskip("ezdxf")
pytest.importorskip("cv2")
audit = pytest.importorskip("cader_mcp.corpus_render_audit")


class _Glyph:
    def __init__(self, value):
        self.vertices = np.array([] if value is None else [value, value + 1])

    def __len__(self):
        return len(self.vertices)

    def np_vertices(self):
        return self.vertices


class _Renderer:
    def get_text_path(self, char, face, height):
        assert height == 10
        if char == "\u0378" or (face == "limited" and char == "甲"):
            return _Glyph(0)
        if face == "limited" and char == "乙":
            return _Glyph(None)
        return _Glyph(ord(char))


def test_missing_outline_is_counted_by_style_character_and_row():
    records = [
        ("a", "limited", "甲乙甲"),
        ("a", "limited", "乙丙"),
        ("b", "other", "甲乙"),
        ("a", "limited", "QF7"),
    ]
    counts, styles = audit.glyph_audit(records, _Renderer())
    assert styles == {"a"}
    assert counts == dict(
        labels=4,
        chinese=3,
        han=7,
        missing=4,
        affected=2,
        all_missing=1,
        unique=3,
        unique_missing=2,
        styles_missing=1,
    )
    with pytest.raises(ValueError, match="unresolved"):
        audit.glyph_audit([("a", None, "甲")], _Renderer())


def test_style_selection_preserves_non_chinese_and_other_styles():
    doc = ezdxf.new()
    doc.styles.new("example")
    m = doc.modelspace()
    a = m.add_text("甲")
    b = m.add_text("K1")
    c = m.add_text("乙", dxfattribs={"style": "example"})
    ctx = audit._HanContext(doc, {"standard"}, "replacement")
    assert ctx.resolve_font(a) == "replacement"
    assert ctx.resolve_font(b) == ctx.fonts["standard"]
    assert ctx.resolve_font(c) == ctx.fonts["example"]
    assert a.dxf.style == "Standard"


def test_reference_mapping_is_multiset_with_identical_positions():
    doc = ezdxf.new()
    e = doc.modelspace().add_text("甲", height=3)
    ctx = audit.base.RenderContext(doc)
    align, pos, _ = e.get_placement()
    label = dict(value="甲", height=3, rotation=0, anchor=list(pos)[:2], alignment=align.name)
    assert len(list(audit._records(doc, ctx, {"labels": [label]}))) == 1
    with pytest.raises(ValueError, match="unmapped"):
        list(audit._records(doc, ctx, {"labels": [label, label]}))


def test_fixed_projection_does_not_recenter_original_ink_and_bounds_dimensions():
    doc = ezdxf.new()
    model = doc.modelspace()
    model.add_line((0, 0), (100, 60))
    png, tx = audit.base.render(doc, long=320, short=200, margin=30)
    original = np.asarray(audit.base.raster(png))
    model.add_line((102, 0), (107, 2))
    proj = dict(pixels=[320, 200], transform=tx)
    png2, tx2 = audit.base.render(doc, long=320, short=200, margin=30, projection=proj)
    assert tx == tx2
    after = np.asarray(audit.base.raster(png2))
    edge = int(102 * tx[0] + tx[1]) - 3
    assert np.array_equal(original[:, :edge], after[:, :edge])
    assert np.array_equal(original[original > 0], after[original > 0])
    assert np.count_nonzero(original != after) > 0
    for bad in [
        dict(pixels=[100_000, 20]),
        dict(transform=[0, 10, 10]),
        dict(transform=[1, np.inf, 0]),
    ]:
        with pytest.raises(ValueError, match="fixed_projection"):
            audit.base.render(doc, long=320, short=200, margin=30, projection=proj | bad)


def test_existing_diagnostic_not_rewritten(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (audit.RUN / "benchmark").mkdir(parents=True)
    with pytest.raises(ValueError, match="diagnostic exists"):
        audit.prepare()
