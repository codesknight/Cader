"""Synthetic A3 vector/raster controls. No AutoCAD or field material."""

import importlib
import json
from collections import Counter
from pathlib import Path

import pytest

ezdxf = pytest.importorskip("ezdxf")
np = pytest.importorskip("numpy")
pytest.importorskip("pypdfium2")


@pytest.fixture
def plot(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("terminal_plot_delta")


def make_pdf(path, drawing, *, width=1191):
    data = bytearray(b"%PDF-1.4\n")
    stream = drawing.encode("ascii")
    offsets = []
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Count 1 /Kids [3 0 R] >>",
        f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {width} 842] ".encode()
        + b"/Resources << >> /Contents 4 0 R >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
    ]
    for i, obj in enumerate(objects, 1):
        offsets.append(len(data))
        data.extend(b"%d 0 obj\n" % i + obj + b"\nendobj\n")
    start = len(data)
    data.extend(b"xref\n0 5\n0000000000 65535 f \n")
    for offset in offsets:
        data.extend(b"%010d 00000 n \n" % offset)
    data.extend(b"trailer\n<< /Size 5 /Root 1 0 R >>\nstartxref\n%d\n" % start + b"%%EOF\n")
    path.write_bytes(data)


def test_pdf_segments_are_transformed_and_counted(plot, tmp_path):
    path = tmp_path / "f.pdf"
    make_pdf(path, "2 0 0 2 3 4 cm 1 2 m 6 2 l 1 2 l S 1 2 m 5 3 l 2 1 l f 1 2 m 0 1 2 3 4 5 c S")
    assert plot._segments(path) == Counter({((5, 8), (15, 8)): 2})
    make_pdf(path, "1 2 m 6 2 l S", width=1200)
    with pytest.raises(ValueError, match="registration"):
        plot._segments(path)


def test_no_unique_vector_from_shared_or_quantized_positions(plot):
    a = ((0, 0), (5, 1))
    b = ((0, 0), (5.1, 1))
    c = ((1, 1), (2, 2))
    target = {"x": a[::-1]}
    assert plot._locate(target, Counter([a, c])) == {"x": a}
    for full in [[a, a], [a, b], [c], []]:
        with pytest.raises(ValueError, match="vector"):
            plot._locate(target, Counter(full))
    with pytest.raises(ValueError, match="shared"):
        plot._locate({"x": a, "y": b}, Counter([a, c]))
    with pytest.raises(ValueError, match="cancelled"):
        plot._trace({"x": a, "y": c}, {"x": c, "y": a}, Counter([a, c]), Counter([a, c]))
    with pytest.raises(ValueError, match="unexplained"):
        plot._trace(target, target, Counter([a, c]), Counter([a]))


def test_overlap_and_zero_pixels_are_distinct(plot):
    a = np.zeros((20, 20), dtype=np.uint8)
    b = a.copy()
    b[19, [0, 4, 9, 19]] = 50
    lines = {"left": ((0, 0), (5, 0)), "right": ((4, 0), (10, 0)), "none": ((0, 10), (5, 10))}
    r = plot._pixels([a, b, a], lines, lines, 1)
    assert r["changed"] == 4 and r["shared"] == r["outside"] == 1
    assert r["lines"]["left"] == r["lines"]["right"] == dict(near=2, exclusive=1)
    assert r["lines"]["none"] == dict(near=0, exclusive=0)
    with pytest.raises(ValueError, match="sizes"):
        plot._pixels([a, b[:10], a], lines, lines, 1)


def test_line_selection_is_strict(plot):
    doc = ezdxf.new()
    e = doc.modelspace().add_line((1, 2), (3, 4))
    for pair in [((1, 2), (3, 4, 1)), ((-1, 2), (3, 4)), ((5, 5), (5, 5))]:
        e.dxf.start, e.dxf.end = pair
        with pytest.raises(ValueError):
            plot._project(doc, [e.dxf.handle], [0, 0, 420, 297])
    with pytest.raises(ValueError, match="missing"):
        plot._project(doc, ["absent"], [0, 0, 420, 297])
    doc.layers.get("0").off()
    with pytest.raises(ValueError, match="printable"):
        plot._project(doc, [e.dxf.handle], [0, 0, 420, 297])


def proofs(tmp_path, endpoints=(100, 105, 100), pdf_ends=None):
    from terminal_acceptance import _digest

    runs = []
    digests = []
    window = [0, 0, 420, 297]
    for j, end in enumerate(endpoints):
        folder = tmp_path / str(j)
        (folder / "dwg-read").mkdir(parents=True)
        (folder / "dwg-proof").mkdir()
        src = folder / "source.dwg"
        src.write_bytes(f"fictional {j}".encode())
        sha = _digest(src)
        digests.append(sha)
        dxf = folder / "dwg-read/database.dxf"
        doc = ezdxf.new()
        handle = doc.modelspace().add_line((50, 60), (end, 60)).dxf.handle
        doc.saveas(dxf)
        receipt = dict(source=sha, dxf=_digest(dxf), original_unchanged=True)
        (dxf.parent / "receipt.json").write_text(json.dumps(receipt))
        pdf = folder / "dwg-proof/proof.pdf"
        u = 72 / 25.4
        x = (pdf_ends or endpoints)[j]
        make_pdf(pdf, f"{50 * u} {60 * u} m {x * u} {60 * u} l S")
        record = dict(
            ok=True,
            original_unchanged=True,
            edits=0,
            source=dict(format="dwg", sha256=sha),
            plot=dict(
                window=window.copy(),
                source_sha256=sha,
                sha256=_digest(pdf),
                monochrome=True,
                paper_mm=[420, 297],
            ),
        )
        runs.append((folder, record))
    return runs, digests, window, [handle]


def test_trace_real_fixture_pdf_and_reject_stale_sources(plot, tmp_path):
    runs, hashes, window, keys = proofs(tmp_path)
    report = plot.review_plot_changes(runs, hashes, window, keys)
    assert report["restored_strokes_equal"] and report["max_error_pt"] < 0.001
    assert not any(
        report[k] for k in ("write_authorized", "engineering_verified", "signoff_verified")
    )
    for scale in report["scales"].values():
        assert scale["changed"] == scale["lines"][keys[0]]["exclusive"] > 0
        assert scale["outside"] == scale["restored"] == 0
    for args in [
        (runs, hashes[::-1], window, keys),
        (runs, hashes, window, keys * 2),
        (runs, hashes, [1, 0, 420, 297], keys),
        (runs[:1] * 3, hashes, window, keys),
    ]:
        with pytest.raises(ValueError):
            plot.review_plot_changes(*args)
    runs[0][1]["plot"]["window"][0] += 1
    with pytest.raises(ValueError, match="wrong plot"):
        plot.review_plot_changes(runs, hashes, window, keys)


@pytest.mark.parametrize(
    ("model", "vector", "reason"),
    [
        ((100, 100, 100), (100, 100.01, 100), "moved endpoint"),
        ((100, 105, 100.01), (100, 105, 100), "restored LINE"),
        ((100, 105, 100), (100, 105.1, 100), "correspondence"),
    ],
)
def test_small_deltas_cannot_substitute_for_model(plot, tmp_path, model, vector, reason):
    with pytest.raises(ValueError, match=reason):
        plot.review_plot_changes(*proofs(tmp_path, model, vector))


def test_subgrid_change_is_retained_for_review(plot, tmp_path):
    case = proofs(tmp_path, (100, 100.01, 100), (100, 100, 100))
    result = plot.review_plot_changes(*case)
    assert result["no_vector_change"] == case[-1]
    assert not any(row["changed"] for row in result["scales"].values())
    assert not result["write_authorized"] and not result["engineering_verified"]
