"""No private drawings. The examples are constructed CAD records and raster shapes."""

import json

import pytest

np = pytest.importorskip("numpy")
cv2 = pytest.importorskip("cv2")
ezdxf = pytest.importorskip("ezdxf")
p = pytest.importorskip("cader_mcp.corpus_projects")


def test_historical_tags_include_continued_text_and_attribute_without_numeric_group_mixup():
    data = (
        "  0\r\nSECTION\r\n  2\r\nENTITIES\r\n  0\r\nTEXT\r\n  1\r\n示例设计研究院\r\n"
        " 70\r\n1\r\n 10\r\n23\r\n  0\r\nMTEXT\r\n  3\r\n合成试验\r\n  1\r\n配电工程\r\n"
        "  0\r\nATTRIB\r\n  1\r\n示例甲\r\n  0\r\nENDSEC\r\n"
    )
    assert list(p._text_values(data.encode("gbk"))) == [
        "示例设计研究院",
        "合成试验配电工程",
        "示例甲",
    ]
    with pytest.raises(ValueError):
        list(p._text_values(b"AutoCAD Binary DXF"))


def test_design_firm_and_project_must_both_be_new():
    values = [
        "设计单位：测试甲方电力设计院有限公司",
        "工程名称：示例学校配电工程",
        "本工程注意事项",
    ]
    units, jobs = p._evidence(values, b"demo", set())
    assert len(units) == len(jobs) == 1
    assert not p._evidence(values, b"demo", units)[0]
    assert not p._evidence(values, b"demo", jobs)[1]
    assert units.isdisjoint(p._evidence(values, b"other", set())[0])
    assert p._normalize(r"\U+4E00 二  ３") == "一二3"


def test_unplaced_block_and_invisible_text_do_not_prove_origin():
    doc = ezdxf.new()
    model = doc.modelspace()
    block = doc.blocks.new("HIDDEN_FIRM")
    block.add_text("测试甲方电力设计院有限公司")
    model.add_text("不应看到", dxfattribs={"invisible": 1})
    model.add_text("示例学校配电工程")
    fields = p._evidence([e.dxf.text for e in p._visible(doc, model)], b"demo", set())
    assert not fields[0] and fields[1]
    model.add_blockref("HIDDEN_FIRM", (10, 20))
    assert all(p._evidence([e.dxf.text for e in p._visible(doc, model)], b"demo", set()))


def test_offsheet_basepoint_filter_requires_almost_all_geometry_on_sheet():
    doc = ezdxf.new()
    m = doc.modelspace()
    m.add_text("empty").set_placement((100000, 100000))
    m.add_line((0, 0), (1, 1))
    png = cv2.imencode(".png", np.zeros((100, 100), np.uint8))[1].tobytes()
    frame = dict(transform=[1, 0, 99], pixels=[100, 100])
    with pytest.raises(ValueError, match="outside_frame"):
        p.base.profiles(m, png, frame=frame)
    for i in range(60):
        m.add_line((i, 20), (i + 1, 22))
    _, geometry = p.base.profiles(m, png, frame=frame)
    assert frame["off_sheet_points"] == 1
    assert np.count_nonzero(geometry > 0) > 10


def test_degrade_does_not_change_dimensions_and_is_repeatable():
    gray = np.full((225, 350), 255, np.uint8)
    cv2.line(gray, (12, 22), (215, 210), 0, 1)
    png = cv2.imencode(".png", gray)[1].tobytes()
    test = p.degrade(png)
    assert test == p.degrade(png) and test != png
    decoded = cv2.imdecode(np.frombuffer(test, np.uint8), 0)
    assert decoded.shape == gray.shape
    assert decoded[21:24, 11:14].min() < 240


def test_unseal_requires_every_submission_before_any_scoring(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(ValueError, match="unsealing"):
        p.score()
    for root in (p.RUN, p.RUN / "degraded"):
        dest = root / "benchmark/inputs"
        dest.mkdir(parents=True)
        (dest / "manifest.jsonl").write_text(json.dumps(dict(id="synthetic")) + "\n")
    checked = []

    def check(root, *args):
        checked.append(root)
        if root.name == "degraded":
            raise ValueError("missing seal")

    monkeypatch.setattr(p.base, "_verify_outputs", check)
    monkeypatch.setattr(p.base, "score", lambda **kwargs: pytest.fail("premature scoring"))
    with pytest.raises(ValueError, match="missing seal"):
        p.score(unseal=True)
    assert checked == [p.RUN, p.RUN / "degraded"]
