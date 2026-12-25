"""Synthetic regression tests for a Cader modelspace, with no external fonts or CAD."""

import hashlib
import importlib
import io

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("cv2")
ezdxf = pytest.importorskip("ezdxf")
vectors = importlib.import_module("cader_mcp.local_vectors")
patch = importlib.import_module("cader_mcp.local_patch")
proof = importlib.import_module("cader_mcp.local_proof")
sheet = importlib.import_module("cader_mcp.sheet_dxf")
guard = importlib.import_module("cader_mcp.small_guard")


def sample(tmp_path):
    doc = ezdxf.new("R2010")
    for layer in ("TEXT_HINT", "LINES", "LABELS"):
        doc.layers.add(layer)
    doc.styles.add("CADER", font="simhei.ttf")
    m = doc.modelspace()
    m.add_text("0", dxfattribs=dict(style="CADER", insert=(2, -2), layer="LABELS"))
    m.add_lwpolyline(
        [(20, -30), (20, -40), (24, -40)], dxfattribs=dict(layer="TEXT_HINT", const_width=1)
    )
    wire = m.add_lwpolyline([(19, 0), (19, -80)], dxfattribs=dict(layer="LINES", const_width=1))
    old = tmp_path / "source.dxf"
    doc.saveas(old)
    plan = sheet.typed_export(doc, {"id": "local"})
    plan.update(label_targets=[[2, 2, 6, 6]])
    glyph = np.zeros((90, 65), np.uint8)
    glyph[:, 19] = 1
    glyph[30:41, 20] = 1
    glyph[40, 20:25] = 1
    label = dict(type="TEXT", layer="LABELS", at=[20, -40], factor=0.88, height=11, value="线1")
    guess = dict(box=[20, 30, 25, 41], window=0, label=label)
    return old, plan, glyph, guess, wire.dxf.handle


def test_local_patch_keeps_wire_handle_and_original_bytes(tmp_path):
    old, plan, glyph, guess, wire = sample(tmp_path)
    updated, edits, cuts, states = vectors.select(glyph, plan, [], None, [guess], ["trial"])
    assert cuts == {1: 0} and states == ["trial"]
    out = tmp_path / "candidate.dxf"
    raw = old.read_bytes()
    with old.open("rb") as stream, out.open("xb") as dest:
        journal = patch.splice(stream, dest, plan, edits, cuts)
    doc = ezdxf.readfile(out)
    assert not doc.audit().has_errors
    assert doc.entitydb[wire].dxf.const_width == 1
    assert doc.entitydb[journal["inserted"][0]["handle"]].dxf.text == "线1"
    assert sheet.typed_export(doc, plan["source"])["entities"] == updated["entities"]
    assert raw == old.read_bytes()
    patch.check(old, hashlib.sha256(out.read_bytes()).hexdigest(), plan, edits, cuts, journal)
    altered = out.read_bytes().replace(b"simhei.ttf", b"other.ttf")
    with pytest.raises(ValueError, match="unattributed"):
        patch.check(old, hashlib.sha256(altered).hexdigest(), plan, edits, cuts, journal)


def test_paragraph_round_trip_and_format_tamper(tmp_path):
    from cader_mcp.text_atlas import paragraph

    old, plan, glyph, guess, wire = sample(tmp_path)
    guess["label"] = paragraph(guess["label"], 11, 0.95, 0.86, 0.92, 0, 0.25)
    updated, edits, cuts, _ = vectors.select(glyph, plan, [], None, [guess], ["trial"])
    out = tmp_path / "pair.dxf"
    with old.open("rb") as stream, out.open("xb") as dest:
        journal = patch.splice(stream, dest, plan, edits, cuts)
    guard.vectors(out, updated, glyph.shape)
    doc = ezdxf.readfile(out)
    mt = doc.entitydb[journal["inserted"][0]["handle"]]
    assert mt.plain_text() == "线1"
    mt.dxf.width = 3
    doc.saveas(out)
    with pytest.raises(ValueError, match="changed paragraph"):
        guard.vectors(out, updated, glyph.shape)


@pytest.mark.parametrize("layer", ["DOT", "LINES", "REPAIR", "LEADS", "DEVICES"])
def test_reject_protected_layer(tmp_path, layer):
    _, plan, ink, g, _ = sample(tmp_path)
    plan["entities"][1]["layer"] = layer
    result, edits, cuts, _ = vectors.select(ink, plan, [], None, [g], ["trial"])
    assert result == plan and not cuts and not edits


@pytest.mark.parametrize("reason", ["crossing", "port", "width", "boundary", "seam", "outside"])
def test_never_clip_shared_or_unowned_paths(tmp_path, reason):
    _, plan, ink, g, _ = sample(tmp_path)
    records = []
    stroke = plan["entities"][1]
    if reason == "crossing":
        ink[32, :] = 1
    if reason == "port":
        records = [dict(ports=[dict(start=[20, 30], end=[32, 30])])]
    if reason == "width":
        stroke["width"] = 4
    if reason == "boundary":
        stroke["points"].append([26, -40])
    if reason == "seam":
        plan["entities"].append(dict(stroke, points=[[12, -35], [20, -35], [20, -39]]))
    if reason == "outside":
        ink[30:40, 21:25] = 1
    result, edits, cuts, _ = vectors.select(ink, plan, records, None, [g], ["trial"])
    assert result == plan and not edits and not cuts


def test_splice_refuses_protected_handle_and_invalid_geometry(tmp_path):
    old, plan, ink, g, _ = sample(tmp_path)
    with old.open("rb") as stream, pytest.raises(ValueError, match="protected"):
        patch.splice(stream, io.BytesIO(), plan, [g], {2: 0})
    g["box"][0] = -1
    with pytest.raises(ValueError, match="nonlocal"):
        vectors.select(ink, plan, [], None, [g], ["trial"])


def test_marginal_scores_match_full_page_with_dilation_halo():
    rng = np.random.default_rng(921)
    source, old, new = rng.integers(0, 2, (3, 80, 90), dtype=np.uint8)
    for x, y in [(3, 3), (25, 12), (60, 61)]:
        box = [x, y, x + 11, y + 16]
        mask = np.s_[y - 2 : y + 18, x - 2 : x + 13]
        expected = old.copy()
        expected[mask] = new[mask]
        actual = proof.contribution(source, old, new, box, proof._counts(source, old))
        assert actual == pytest.approx(proof._score(proof._counts(source, expected)))


def test_competition_vetoes_negative_page_margins_and_different_sources():
    entry = dict(window=4, index=20, box=[8, 10, 17, 22])
    row = dict(window=4, index=20, keep=True, propose=False, after=[0.99, 0.92])
    report = dict(source="a", observations="b", before="c", rows=[row])
    assert not proof.select([(report, [entry])])
    good = dict(report, rows=[dict(row, propose=True, after=[0.97, 0.91])])
    assert proof.select([(report, [entry]), (good, [entry])]) == [entry]
    with pytest.raises(ValueError, match="different proof inputs"):
        proof.select([(report, [entry]), (dict(good, source="other"), [entry])])


def test_reprint_can_only_remove_windows():
    entries = [dict(index=i, window=i + 15) for i in range(3)]
    rows = [dict(e, keep=i != 1, spill=int(i == 2)) for i, e in enumerate(entries)]
    assert proof.retry(dict(rows=rows), entries) == [entries[0]]
    with pytest.raises(ValueError, match="order"):
        proof.retry(dict(rows=rows), entries[::-1])


def test_prior_plot_requires_corner_agreement_and_independent_fit():
    from cader_mcp.sheet_plot_calibration import stable_window

    size = (12000, 8000)
    prior = [-3.32, 0.73, -0.00046]
    fresh = (-3.321, 0.731, -0.00046015)
    assert stable_window(size, None, prior) is None
    assert stable_window(size, fresh, None) == fresh
    assert stable_window(size, fresh, prior) == tuple(prior)
    assert stable_window(size, fresh, [*prior[:2], -0.00048]) == fresh
    with pytest.raises(ValueError):
        stable_window(size, fresh, [0, 0, float("nan")])


def test_content_checks_distinguish_print_pass_from_wrong_digits_and_unmatched_labels():
    from cader_mcp.local_benchmark import content_audit

    ref = dict(
        transform=[1, 0, 0],
        labels=[
            dict(anchor=[x, 0], value=str(i), height=9, rotation=0)
            for i, x in enumerate([15, 45, 75, 105])
        ],
    )
    entities = [
        dict(value=t, at=[x, 0]) for t, x in zip("01278", [15, 45, 82, 105, 180], strict=True)
    ]
    current = dict(
        entities=entities, label_targets=[[x, 0, x + 5, 10] for x in (15, 45, 82, 105, 180)]
    )
    assert content_audit(dict(label_targets=current["label_targets"][:1]), current, ref) == [
        "strict",
        "same_text_shifted",
        "different_text_close",
        "no_reference",
    ]
