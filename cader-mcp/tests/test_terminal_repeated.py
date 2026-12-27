"""Two independently drawn bundle bars sharing a schedule code."""

import importlib
from pathlib import Path

import pytest

ezdxf = pytest.importorskip("ezdxf")


@pytest.fixture
def modules(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return [
        importlib.import_module(name)
        for name in ("terminal_repeated", "terminal_strip", "cable_schedule")
    ]


def sample(change):
    schedule, wiring, layout = (ezdxf.new() for _ in range(3))
    m = schedule.modelspace()
    for x in range(0, 101, 25):
        m.add_line((x, 0), (x, 40))
    for y in range(0, 41, 10):
        m.add_line((0, y), (100, y))
    size = {"above": "4", "equal": "6", "bad_spec": "0"}.get(change, "7")
    target = {
        "boundary": "设备甲(123)",
        "extra_number": "设(123)备(456)甲",
        "exact": "设备甲",
        "short_number": "设备(12)甲",
    }.get(change, "设备(123)甲")
    fields = [
        ["电缆编号", "起点", "终点", "电缆规格"],
        ["K1", target, "设备甲" if change == "both" else "B", f"AX-1,{size}×1.5"],
        ["K2", "设备乙", "设备(456)甲" if change == "collision" else "C", "AX-1,4X1.5"],
        ["K1" if change == "duplicate_row" else "K3", "设备丙", "D", "AX-1,4X1.5"],
    ]
    for j, row in enumerate(fields):
        for i, value in enumerate(row):
            e = m.add_text(value, height=1).set_placement((25 * i + 1, 37 - 10 * j))
            if change == "hidden_spec" and (i, j) == (3, 1):
                e.dxf.invisible = 1
    m = wiring.modelspace()
    owners = {}
    cells = []
    groups = []

    def add(e, page):
        owners[e.dxf.handle] = page
        return e.dxf.handle

    def label(text, x, y, page):
        return add(m.add_text(text, height=1, rotation=90).set_placement((x, y)), page)

    for j in range(2):
        page = "A" if j == 0 or change == "same_page" else "B"
        start = 20 * j
        name = "X1" if j == 0 or change == "same_strip" else "X2"
        heading = label(name, start - 1, 1, page)
        groups.append(
            dict(supported=not (change == "title" and j), role="strip", by_sheet={page: [heading]})
        )
        for i in range(3):
            n = "5" if i == 2 and j and change == "gap" else str(i + 1)
            x = start + 2 * i + 1
            num = label(n, x, 1, page)
            cells.append(
                dict(
                    strip=name,
                    terminal=n,
                    heading=heading,
                    number=num,
                    bounds=[x - 1, 0, x + 1, 2],
                    cap=5,
                    issues=["unlabelled"],
                )
            )
            if j == 1 and ((change == "end" and i == 2) or (change == "middle" and i == 1)):
                continue
            add(m.add_line((x, 5), (x, 6.5)), "A" if j and change == "wrong_sheet" else page)
        if change == "untraced" and j:
            add(m.add_line((start + 2, 5), (start + 2, 6.5)), page)
        for _ in range(2 if change == "duplicate_bar" and j else 1):
            add(m.add_lwpolyline([(start + 5, 6.5), (start + 1, 6.5)]), page)
        add(m.add_lwpolyline([(start + 3, 6.5), (start + 3, 15)]), page)
        label("K1", start + 2.4, 7.5, page)
        value = "引自设备乙" if change == "disagree" and j else "引自设备甲"
        label(value, start + 4.9, 7.5, "A" if change == "label_sheet" and j else page)
        if change == "ambiguous_label" and j:
            label(value, start + 4.9, 7.5, page)
    if change == "third":
        label("K1", 90, 4, "A")
    for i, value in enumerate(("设备乙", "设备丙")):
        label("K" + str(i + 2), 55 + 10 * i, 7.5, "S")
        prefix = "其他" if change == "weak" and i else "引自"
        label(prefix + value, 57.5 + 10 * i, 7.5, "S")
    for i in range(2 if change == "layout_duplicate" else 1):
        layout.modelspace().add_text(
            "K1", rotation=90 if change == "layout_angle" else 0
        ).set_placement((10 * i, 0))
    return dict(wiring=wiring, layout=layout, schedule=schedule), dict(groups=groups), cells, owners


def run(modules, change):
    review, strip, schedule = modules
    docs, identity, ports, owners = sample(change)
    words, lines, _ = strip.primitives(docs["wiring"])
    loc = strip.primitives(docs["layout"])[0]
    rows = [r for panel in schedule.inspect(docs["schedule"])["tables"] for r in panel["rows"]]
    matches = strip.correspondence(rows, words, loc)
    assert not matches
    paths = strip.bundle_evidence(docs["wiring"], ports, rows, matches)
    return review.review_repeated(
        docs, rows, words, lines, loc, owners, identity, ports, paths[::-1]
    )


@pytest.mark.parametrize("change", ["below", "same_page", "exact", "equal", "above"])
def test_repeated_tag_never_unions_the_two_terminal_ranges(modules, change):
    result = run(modules, change)
    assert not result["signoff_verified"] and not result["write_authorized"]
    (item,) = result["candidates"]
    assert item["observed"] == 6
    assert item["relation"] == (change if change in ("equal", "above") else "below")
    assert item["connection_state"] == "unknown"
    assert item["description"]["omitted_number"] == (change != "exact")
    assert len(item["description"]["witnesses"]) == 2
    left, right = item["groups"]
    assert (left["sheet"] == right["sheet"]) == (change == "same_page")
    assert left["strip"] != right["strip"]
    assert left["terminals"] == right["terminals"] == ["1", "2", "3"]
    assert left["paths"][0][2] != right["paths"][0][2]
    assert all("core" not in g for g in (left, right))


@pytest.mark.parametrize(
    "change",
    [
        "same_strip",
        "wrong_sheet",
        "label_sheet",
        "title",
        "end",
        "middle",
        "gap",
        "untraced",
        "duplicate_bar",
        "third",
        "weak",
        "disagree",
        "ambiguous_label",
        "layout_duplicate",
        "layout_angle",
        "bad_spec",
        "hidden_spec",
        "duplicate_row",
        "boundary",
        "extra_number",
        "short_number",
        "both",
        "collision",
    ],
)
def test_partial_or_conflicting_evidence_is_withheld(modules, change):
    assert not run(modules, change)["candidates"]
