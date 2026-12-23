"""Same-sheet corroboration without CAD, a real OCR backend or external data."""

from collections import Counter

import pytest


@pytest.fixture
def probe(monkeypatch):
    np = pytest.importorskip("numpy")
    pytest.importorskip("cv2")
    from cader_mcp import sheet_identifier as ident

    ink = np.zeros((180, 120), np.uint8)
    line = np.zeros((16, 42), np.uint8)
    for pos in (0, 11, 22, 33):
        line[[0, -1], pos : pos + 9] = 1
        line[:, [pos, pos + 8]] = 1
    for y in (10, 46, 82, 118):
        ink[y : y + 16, 20:62] = line

    def label(value, y):
        return dict(
            text=value, quad=[[20, y], [61, y], [61, y + 15], [20, y + 15]], score=0.98, angle=0
        )

    audit = Counter()
    monkeypatch.setattr(ident, "_reread", lambda p: [("QF01", 0.97)] * 2)
    monkeypatch.setattr(ident, "_proof", lambda *a, **kw: dict(style="CADER", score=0.94))

    def inspect(peers, old="QF0I", value="QF01"):
        return ident.verify_context(ink, line, [20, 10, 62, 26], 0, old, value, peers, audit)

    return ident, inspect, label, audit


def test_repeated_code_requires_separate_positions_and_actual_glyph(probe):
    _, inspect, label, audit = probe
    peers = [label("QF01", 46), label("QF01", 82)]
    assert inspect(peers)[0] == "supported"
    assert audit["id_template_alternate"] == 1
    assert inspect([peers[0], peers[0], label("QF01", 10)])[0] == "pattern_only"
    assert inspect([peers[0], dict(peers[1], angle=90)])[0] == "pattern_only"
    assert inspect(peers + [label("QF0I", 118)])[0] == "conflict"


def test_neighbors_never_generate_or_complete_digits(probe):
    _, inspect, label, _ = probe
    peers = [label("QF00", 46), label("QF02", 82)]
    assert inspect(peers) == ("pattern_only", None)
    assert inspect(peers, old="QF0") == ("structure", None)
    assert inspect([label("KM01", 46), label("KM01", 82)]) == ("sparse", None)
    assert inspect([label("QF0I", 46)]) == ("prior", None)


def test_local_read_visual_or_template_conflict_each_veto(probe, monkeypatch):
    ident, inspect, label, audit = probe
    peers = [label("QF01", 46), label("QF01", 82)]
    assert inspect(peers + [label("KM0I", 118)]) == ("template_veto", None)
    assert audit["id_template_conflict"] == 1
    monkeypatch.setattr(ident, "_proof", lambda *a, **kw: None)
    assert inspect(peers) == ("visual_veto", None)
    monkeypatch.setattr(ident, "_reread", lambda p: [("QF01", 0.96), ("QF0I", 0.99)])
    assert inspect(peers) == ("read_veto", None)
