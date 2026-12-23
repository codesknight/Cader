import pytest

from cader_mcp.sheet_fusion import merge, regions
from cader_mcp.sheet_truth import score


@pytest.mark.parametrize(
    ("turn", "bounds"), [(0, (30, 40, 50, 80)), (90, (50, 100, 130, 110)), (270, (90, 30, 170, 40))]
)
def test_layout_window(turn, bounds):
    tag = "<｜ref｜>table<｜/ref｜><｜box｜>[[100,200,200,600]]<｜/box｜>\n<td>QF2</td>"
    page = dict(window=[10, 20, 200, 100, turn], source="A", text=tag)
    assert list(regions(page)) == [(bounds, turn, {"QF2"})]
    a, b, c, d = bounds
    word = dict(box=[a, b, c, d], text="QF2", score=0.88, angle=turn)
    prior = dict(source=dict(sha256="A"), labels=[])
    local = dict(source=prior["source"], words=[word])
    assert merge(prior, local, [page])["local"][0]["confirmed"]
    for other in (
        dict(page, source="B"),
        dict(page, text="QF2"),
        dict(page, text=tag.replace("100,", "1200,")),
        dict(page, text=tag.replace("QF2", "QF21")),
    ):
        assert not merge(prior, local, [other])["local"][0]["confirmed"]
    assert merge(prior, dict(local, words=[]), [page])["local"] == []
    with pytest.raises(ValueError):
        merge(prior, dict(local, source={}), [])


def manual(nets):
    return dict(
        source="fixture",
        terminals=[
            dict(port=f"{i}.0", name=p, net=n)
            for i, (p, n) in enumerate(zip("LRTB", nets, strict=True))
        ],
    )


def test_netlist_must_bind_and_detect_both_faults():
    report = dict(
        source="fixture",
        output_network=dict(nets=[dict(ports=["0.0", "2.0"]), dict(ports=["1.0", "3.0"])]),
    )
    result = score(report, manual("AABB"))
    assert len(result["missing"]) == len(result["unexpected"]) == 2
    with pytest.raises(ValueError):
        score(report, dict(manual("ABAB"), source="foreign"))
    invalid = manual("ABAB")
    invalid["terminals"][1]["port"] = "0.0"
    with pytest.raises(ValueError):
        score(report, invalid)


@pytest.mark.parametrize(
    ("kind", "nets"), [("cross", "AABB"), ("dot", "AAAA"), ("tee", "AABA"), ("gap", "ABCC")]
)
def test_external_truth(kind, nets):
    cv2 = pytest.importorskip("cv2")
    import numpy as np

    from cader_mcp.sheet_repair import repair_branches
    from cader_mcp.sheet_semantics import network

    src = np.zeros((65, 65), np.uint8)
    src[32, 8:57] = 1
    src[8:57, 32] = 1
    if kind == "dot":
        cv2.circle(src, (32, 32), 5, 1, -1)
    if kind == "tee":
        src[12:32, 32] = 0
    if kind == "gap":
        src[32, 28:32] = 0
        src[32, 33:37] = 0
    rec = [
        dict(bounds=[x, y, x + 1, y + 1], ports=[dict(start=[x, y], end=[32, 32], stop="branch")])
        for x, y in ((8, 32), (56, 32), (32, 8), (32, 56))
    ]
    graph = dict(nodes=[])

    def audit(image):
        return score(
            dict(source="fixture", output_network=network(image, rec, graph)), manual(nets)
        )

    assert audit(src) == dict(
        pairs=6,
        connected={"tee": 3, "dot": 6, "cross": 2, "gap": 1}[kind],
        missing=[],
        unexpected=[],
        unchecked_ports=0,
    )
    if kind not in ("tee", "cross"):
        return
    draft = src.copy()
    draft[35, 32] = 0
    assert audit(draft)["missing"]

    def emit(layer, path, closed, width):
        cv2.polylines(draft, [np.rint(path).astype(np.int32)], closed, 1, width)

    assert not repair_branches(src, draft, rec, graph, network(src, rec, graph), emit, src)
    assert repair_branches(
        src, draft, rec, graph, network(src, rec, graph), emit, np.zeros_like(src)
    )
    assert audit(draft) == audit(src)


def test_local_text_rotation_and_width():
    pytest.importorskip("cv2")
    import numpy as np

    from cader_mcp.sheet_calibration import separate
    from cader_mcp.sheet_feedback import accepted, proposals
    from cader_mcp.sheet_regions import words

    truth = np.zeros((130, 130), np.uint8)
    truth[20:86:8, 50:68] = 1
    truth[20:85, 52:54] = 1
    grid = truth.copy()
    grid[10, :] = 1
    assert np.array_equal(separate(grid, 96), truth)
    row = dict(type="TEXT", height=18, at=[67, -84], rotation=90, factor=1)
    import cv2

    translated = np.roll(truth, 3, axis=0)
    assert not list(proposals(truth, translated, [row], [[50, 20, 68, 85]]))
    draft = cv2.warpAffine(
        truth, np.array([[1.0, 0, 0], [0, 0.92, 84 * 0.08]]), truth.shape, flags=cv2.INTER_NEAREST
    )
    edits = list(proposals(truth, draft, [row], [[50, 20, 68, 85]]))
    assert edits[0]["at"] == row["at"]
    assert edits[0]["factor"] > 1
    assert accepted(truth, draft, truth, edits)
    assert not accepted(truth, draft, draft, edits)
    assert not words(np.zeros_like(grid), False, 5)


def test_review_queue_prioritizes_missing_ink():
    pytest.importorskip("cv2")
    import numpy as np

    from cader_mcp.sheet_inspection import rank

    source = np.zeros((500, 640), np.uint8)
    source[12:30, 10:55] = 1
    proof = source.copy()
    boxes = [[10, 12, 55, 30]]
    assert not rank(source, proof, boxes)["issues"]
    proof[:] = 0
    queue = rank(source, proof, boxes)
    assert queue["windows"] == [[0, 0, 400, 320]]
    assert queue["issues"][0]["ink_ratio"] == 0 and not queue["quality_accepted"]
    with pytest.raises(ValueError):
        rank(source, proof[1:], boxes)
