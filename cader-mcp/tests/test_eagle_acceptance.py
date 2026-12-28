"""Offline synthetic DXF/PDF evidence only. No CAD process or model invocation."""

import importlib
import json
from pathlib import Path

import pytest

ezdxf = pytest.importorskip("ezdxf")
pytest.importorskip("pypdfium2")
pytest.importorskip("pdfplumber")


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_acceptance")


def _pdf(length, position=70):
    stroke = b"20 200 m %d 200 l S\n" % length
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Count 1 /Kids [3 0 R] >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 1190.55 841.89] "
        b"/Resources <<>> /Contents 4 0 R /Annots [5 0 R] >>",
        b"<< /Length %d >>\nstream\n" % len(stroke) + stroke + b"endstream",
        b"<< /Type /Annot /Subtype /Square /F 2 /Rect [%d 100 160 115] "
        b"/T (AutoCAD SHX Text) /Contents (U1) >>" % position,
    ]
    doc = b"%PDF-1.4\n"
    offsets = []
    for i, obj in enumerate(objects, 1):
        offsets.append(len(doc))
        doc += b"%d 0 obj\n" % i + obj + b"\nendobj\n"
    start = len(doc)
    doc += b"xref\n0 6\n0000000000 65535 f \n"
    for offset in offsets:
        doc += b"%010d 00000 n \n" % offset
    return doc + b"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % start


def _proof(api, root, tag, *, position=70, window=(-1, -1, 15, 10)):
    folder = root / "campaign" / "new" / "0"
    run = root / ("engineering-" + tag)
    saved = folder / tag
    for path in (saved, run / "sheet-1", run / "dwg-read", run / "dwg-proof"):
        path.mkdir(parents=True, exist_ok=True)
    source = saved / "result.dwg"
    source.write_bytes(b"fixture only" + tag.encode())
    (run / "source.dwg").write_bytes(source.read_bytes())
    source_hash = api._digest(source)
    doc = ezdxf.new()
    length = 10 if tag in ("clean", "fixed") else 8
    doc.modelspace().add_line((0, 0), (length, 0))
    dxf = run / "dwg-read/database.dxf"
    doc.saveas(dxf)
    (run / "sheet-1/drawing.dxf").write_bytes(dxf.read_bytes())
    model = run / "sheet-1/model.json"
    model.write_bytes(b"{}")
    pdf = run / "dwg-proof/proof.pdf"
    pdf.write_bytes(_pdf(length * 10, position))
    receipt = dict(source=source_hash, dxf=api._digest(dxf), original_unchanged=True)
    (run / "dwg-read/receipt.json").write_text(json.dumps(receipt))
    sheet = dict(
        directory="sheet-1",
        route=dict(strategy="native"),
        dxf_sha256=receipt["dxf"],
        model_sha256=api._digest(model),
    )
    plot = dict(
        review_only=True,
        monochrome=True,
        file="dwg-proof/proof.pdf",
        source_sha256=source_hash,
        sha256=api._digest(pdf),
        paper_mm=[420, 297],
        window=window,
    )
    manifest = dict(
        schema="cader.engineering.v1",
        source=dict(format="dwg", sha256=source_hash),
        original_unchanged=True,
        engineering_verified=False,
        edits=0,
        plot=plot,
        sheets=[sheet],
    )
    (run / "manifest.json").write_text(json.dumps(manifest))
    log = folder / f"proof{tag}.log"
    log.write_text(json.dumps(dict(manifest, ok=True, runDirectory=str(run))))
    return api._print(folder, tag, saved, doc)


def test_proofs_separate_pixel_change_from_annotation_drift(api, tmp_path):
    proofs = {t: _proof(api, tmp_path, t) for t in ("before", "fixed", "undo", "clean")}
    result = api._compare(proofs)
    assert result["scoped_match"] and result["repair_visible"]
    assert all(n > 0 for n in result["before_fixed_changed_pixels"].values())
    assert result["text"]["clean"] == {"characters": 0, "shx_annotations": 1}
    proofs["fixed"] = _proof(api, tmp_path, "fixed", position=75)
    result = api._compare(proofs)
    assert not result["scoped_match"]
    assert not result["pairs"]["clean_fixed"]["text_positions"]
    assert result["pairs"]["clean_fixed"]["changed_pixels"] == {"72": 0, "144": 0}
    proofs["fixed"] = _proof(api, tmp_path, "fixed", window=(-1, -1, 16, 10))
    with pytest.raises(ValueError, match="different print windows"):
        api._compare(proofs)


def test_rejects_clips_replaced_source_and_replaced_pdf(api, tmp_path):
    with pytest.raises(ValueError, match="clipped"):
        _proof(api, tmp_path, "before", window=(-1, -1, 4, 10))
    (run, record), pdf, doc = _proof(api, tmp_path, "before")
    pdf.write_bytes(_pdf(60))
    with pytest.raises(ValueError, match="inconsistent native proof"):
        api._proof_files(run, record)
    folder = tmp_path / "campaign/new/0"
    saved = folder / "before"
    (saved / "result.dwg").write_bytes(b"stale")
    with pytest.raises(ValueError, match="source or manifest mismatch"):
        api._print(folder, "before", saved, doc)


def test_rejects_wrong_campaign_or_counterfeit_evidence(api, tmp_path):
    with pytest.raises(ValueError, match="case not in pinned projections"):
        api.assess(tmp_path, 0)
    with pytest.raises(ValueError, match="case index"):
        api.assess(tmp_path, False)


def test_projection_metadata_is_checked_against_the_replay(api, tmp_path, monkeypatch):
    def replay(public, key):
        assert public == tmp_path / "public" and key == "p365-1"
        return b"damaged", b"clean", {}, {}, {}, {"missing": [("a", "b")]}, {}

    monkeypatch.setattr(api.eagle_projection, "replay", replay)
    monkeypatch.setattr(api.eagle_projection, "verify_geometry", lambda *_: {})
    monkeypatch.setattr(api.walrus_cad, "plans_for", lambda *_: [])
    folder = tmp_path / "new/1"
    folder.mkdir(parents=True)
    doc = ezdxf.new()
    wire = doc.modelspace().add_line((0, 0), (1, 0), dxfattribs={"layer": "WIRE"})
    doc.saveas(folder / "before.dxf")
    doc.saveas(folder / "clean.dxf")
    handles = [wire.dxf.handle]
    assert api._reference(tmp_path, folder)[4] == handles
    summary = {
        "source": api._digest(folder / "before.dxf"),
        "damaged": api.sha(b"damaged"),
        "fixed": api.sha(b"clean"),
        "before": {"missing": [["a", "b"]]},
        "after": {},
    }
    target = folder / "summary.json"
    target.write_text(json.dumps(summary))
    with pytest.raises(ValueError, match="incomplete projection"):
        api._reference(tmp_path, folder)
    (folder / "wire-order.json").write_text(json.dumps(handles))
    assert api._reference(tmp_path, folder)[4] == handles
    for key in summary:
        target.write_text(json.dumps({**summary, key: "wrong"}))
        with pytest.raises(ValueError, match="metadata mismatch"):
            api._reference(tmp_path, folder)
    target.write_text(json.dumps(summary))
    (folder / "wire-order.json").write_text("[]")
    with pytest.raises(ValueError, match="metadata mismatch"):
        api._reference(tmp_path, folder)
