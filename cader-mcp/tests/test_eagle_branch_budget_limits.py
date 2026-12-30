"""Per-traversal limits on a synthetic four-arm sheet. No corpus or board access."""

import importlib
from pathlib import Path

import pytest
from test_eagle_branch_candidate import local_only


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_branch_candidate")


def _append(raw, section, payload):
    end = f"</{section}>".encode()
    assert end in raw
    return raw.replace(end, payload.encode() + end, 1)


def _extra(raw, devices):
    parts = "".join(
        f'<part name="R{i}" library="L" deviceset="Package" device="{name}"/>'
        for i, name in enumerate(devices)
    )
    nodes = "".join(
        f'<instance part="R{i}" gate="g" x="{100 + i}" y="80"/>' for i in range(len(devices))
    )
    return _append(_append(raw, "parts", parts), "instances", nodes)


def _rows(n, template):
    return "".join(template.format(i=i) for i in range(2, n + 2))


def _lands(raw, n):
    return _append(
        raw,
        "package",
        _rows(n, '<smd name="{i}" layer="1" x="{i}" y="0" dx="1" dy="1"/>'),
    )


def _sample(kind, extra):
    raw = local_only(tee=False)
    if kind == "pads":
        # Four connected single-pad instances plus 60*136 and 28/29 unused pads.
        # Every referenced pad exists. No individual field exceeds 1024 bytes.
        raw = _lands(raw, 135)
        for variant, count in (("wide", 136), ("last", 28 + extra)):
            pads = " ".join(map(str, range(1, count + 1)))
            raw = _append(
                raw,
                "devices",
                f'<device name="{variant}" package="Q"><connects>'
                f'<connect gate="g" pin="P" pad="{pads}"/></connects></device>',
            )
        return _extra(raw, ["wide"] * 60 + ["last"])
    raw = _extra(raw, [""] * 60)
    if kind == "connects":
        # Charge the full contacts lookup even for an unplaced gate. The old
        # pin bound remains <=8192 and no pads on that gate get expanded.
        n = 126 + extra
        pins = _rows(n, '<pin name="P{i}" x="{i}" y="0"/>')
        raw = _append(_lands(raw, n), "symbols", f'<symbol name="Unused">{pins}</symbol>')
        raw = _append(raw, "gates", '<gate name="unused" symbol="Unused"/>')
        return _append(raw, kind, _rows(n, '<connect gate="unused" pin="P{i}" pad="{i}"/>'))
    tag, cost, template = {
        "devicesets": ("devicesets", 5, '<deviceset name="D{i}"/>'),
        "symbols": ("symbols", 5, '<symbol name="S{i}"/>'),
        "symbol_children": (
            "symbol",
            1,
            '<circle x="{i}" y="0" radius="1" width="0.1" layer="94"/>',
        ),
        "gates": ("gates", 3, '<gate name="G{i}" symbol="Std"/>'),
        "devices": ("devices", 3, '<device name="X{i}" package="Q"/>'),
    }[kind]
    # Four arms plus 60 unused instances share one cached definition. Each
    # lookup still examines all siblings at each of its two XPath levels.
    return _append(raw, tag, _rows(128 - cost + extra, template))


@pytest.mark.parametrize(
    "kind",
    [
        "devicesets",
        "symbols",
        "symbol_children",
        "gates",
        "devices",
        "connects",
        "pads",
    ],
)
def test_small_pin_product_does_not_skip_staged_limits(api, kind):
    budget = api.probe.supply.budget
    family = kind in {"devices", "connects", "pads"}
    for extra in (0, 1):
        raw = _sample(kind, extra)
        doc = api.probe.supply.tree._document(raw, "schematic")
        page = doc.find("sheets/sheet")
        assert budget._small(doc, page)
        legacy = api.inspect(raw)
        assert legacy["changed_endpoints"] == 4 and legacy["review_only"]
        if extra == 0:
            counts = budget._scan(doc, page, connections=family)
            assert counts[kind] == 8192
            assert api.inspect_staged(raw) == legacy
        else:
            with pytest.raises(ValueError):
                budget._scan(doc, page, connections=family)
            with pytest.raises(ValueError, match="^unverified branch candidate$"):
                api.inspect_staged(raw)


def test_unused_large_symbol_affects_only_legacy_bound(api):
    raw = local_only(tee=False)
    expected = api.inspect(raw)
    for n in (2048, 2049):
        pins = _rows(n, '<pin name="P{i}" x="{i}" y="0"/>')
        changed = _append(raw, "symbols", f'<symbol name="Unused">{pins}</symbol>')
        assert api.inspect_staged(changed) == expected
        if n == 2048:
            assert api.inspect(changed) == expected
        else:
            with pytest.raises(ValueError):
                api.inspect(changed)


@pytest.mark.parametrize("mode", ["single", "clean", "multiple"])
def test_connections_only_after_one_intersection(api, monkeypatch, mode):
    raw = local_only(tee=False)
    if mode == "clean":
        raw = api._observe(raw)[0]
    if mode == "multiple":
        extra = "".join(
            f'<wire x1="{a}" y1="{b}" x2="{c}" y2="{d}" width="0.1" layer="91"/>'
            for a, b, c, d in (
                (90, 100, 99, 100),
                (101, 100, 110, 100),
                (100, 90, 100, 99),
                (100, 101, 100, 110),
            )
        )
        raw = _append(raw, "segment", extra)
    calls = []
    probe = api.probe
    budget = probe.supply.budget
    scan = budget._scan

    def tracked(doc, page, *, connections):
        calls.append("connect" if connections else "geometry")
        return scan(doc, page, connections=connections)

    monkeypatch.setattr(budget, "_scan", tracked)

    def trace(module, name):
        original = getattr(module, name)

        def record(*args):
            calls.append(name)
            return original(*args)

        monkeypatch.setattr(module, name, record)

    trace(probe, "_locations")
    trace(probe, "_locate")
    trace(probe.boards, "predict")
    first = ["geometry", "_locations", "_locate"]
    if mode == "single":
        assert api.inspect_staged(raw)["candidate_only"]
        assert calls[:5] == first + ["connect", "predict"]
        assert calls.count("geometry") == calls.count("connect") == 1
    else:
        with pytest.raises(ValueError):
            api.inspect_staged(raw)
        assert calls == first
