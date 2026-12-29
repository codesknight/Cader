"""Compare the four registered A3 prints with their six-terminal DWG saves.

The host binds stage order, independent print runs and original manifest
fields, and verifies the revision cycle and movements. Identical-looking
prints do not identify their source. No paths, commands or output files.
"""

import re
from collections import Counter
from datetime import datetime
from io import BytesIO
from itertools import pairwise

import eagle_sheet_cycle as cycle
import eagle_sheet_ink as ink
import eagle_six_delta as delta
import eagle_six_replay as replay
import numpy as np
import pypdfium2 as pdfium
from cader_mcp.native_dimstyle import _handle, _require
from cader_mcp.native_dwg import _inventory
from eagle_sheet_wires import _STAGES, Proof
from pdfminer.pdfdocument import PDFDocument
from pdfminer.pdfparser import PDFParser


def _proof(stage, saved, fresh, pdf, record):
    cycle._export(saved)
    cycle._export(fresh)
    _require(fresh.dwg == saved.dwg and fresh.survey == saved.survey)
    digest = cycle._hash(pdf, 2 << 20)
    _require(
        len(pdf) >= 64 and pdf.startswith(b"%PDF-") and pdf.rstrip().endswith(b"%%EOF")
    )
    cycle._same(
        record,
        {
            "stage": stage,
            "plot": {
                "source_sha256": saved.dwg_sha256,
                "sha256": digest,
                "window": list(replay._WINDOW),
                "paper_mm": [420, 297],
                "review_only": True,
                "monochrome": True,
            },
            "sheet": {
                "dwg_sha256": None,
                "dxf_sha256": fresh.native_sha256,
                "entities": 2541,
                "text_entities": 724,
            },
            "insunits": 4,
            "warnings": [],
        },
    )
    # Plain list equality would accept a float in place of a registered integer.
    for key in ("window", "paper_mm"):
        _require(all(type(v) is int for v in record["plot"][key]))
    return Proof(fresh.native, pdf, fresh.native_sha256, digest)


def _reread(saved, fresh):
    timers = cycle._relation(saved, fresh, "repeat")
    _require(type(timers) is int and timers == 2)
    doc = cycle._drawing(fresh)
    cycle._survey(fresh.survey, doc)
    cycle._same(_inventory(doc), fresh.receipt["database"])
    counts, owners = Counter(), set()
    for layout in doc.layouts:
        owner = _handle(layout.layout_key)
        _require(
            layout.is_alive
            and owner not in owners
            and layout.block_record.is_any_layout
            and doc.entitydb.get(owner) is layout.block_record
        )
        owners.add(owner)
        for entity in layout:
            _require(
                entity.is_alive
                and entity.dxf.owner == owner
                and doc.entitydb.get(_handle(entity.dxf.handle)) is entity
            )
            counts[entity.dxftype()] += 1
    cycle._same(dict(counts), fresh.receipt["native_top_level"])
    _require(doc.units == 4 and replay._covers_model(doc, replay._WINDOW))
    delta.compare(delta.capture(cycle._drawing(saved)), delta.capture(doc), ())
    return timers


def _stamp(pdf, document):
    # Relative order only. These dates carry no zone and can be rewritten.
    (info,) = PDFDocument(PDFParser(BytesIO(pdf))).info
    created = document.get_metadata_value("CreationDate")
    _require(
        re.fullmatch(r"D:[0-9]{14}", created)
        and created == document.get_metadata_value("ModDate")
        and created.encode("ascii") == info["CreationDate"] == info["ModDate"]
    )
    return datetime.strptime(created, "D:%Y%m%d%H%M%S")


def _paper(pdf):
    # The later ink comparison uses grayscale. Check the actual RGB page too.
    with pdfium.PdfDocument(pdf) as document:
        _require(len(document) == 1)
        stamp = _stamp(pdf, document)
        page = document[0]
        _require(page.get_rotation() == 0 and page.get_size() == ink._PAGE[2:])
        _require(tuple(page.get_mediabox()) == tuple(page.get_cropbox()) == ink._PAGE)
        raster = page.render(scale=1)
        try:
            rgb = np.asarray(raster.to_pil().convert("RGB"))
            _require(rgb.shape == (842, 1191, 3) and rgb.dtype == np.uint8)
            _require(rgb.min() < 250 and np.ptp(rgb, axis=-1).max() <= 2)
        finally:
            raster.close()
        return stamp


def inspect(
    *,
    saved: tuple,
    fresh: tuple,
    pdfs: tuple,
    records: tuple,
    moves: tuple,
    font: bytes,
    font_sha256: str,
) -> dict:
    """Require damaged, clean, fixed, undo in that order. Return aggregates only."""
    try:
        for group in (saved, fresh, pdfs, records, moves):
            _require(type(group) is tuple and len(group) == 4)
        _require(type(font_sha256) is str and cycle._hash(font) == font_sha256)
        proofs = tuple(
            _proof(*parts)
            for parts in zip(_STAGES, saved, fresh, pdfs, records, strict=True)
        )
        _require(len({e.dwg_sha256 for e in saved}) == 4)
        _require(len({e.native_sha256 for e in saved + fresh}) == 8)
        _require(len({p.pdf_sha256 for p in proofs}) == 4)
        _require(all(e.survey == saved[0].survey for e in saved))
        cycle._versions(saved)
        timers = [_reread(a, b) for a, b in zip(saved, fresh, strict=True)]
        stamps = [_paper(p.pdf) for p in proofs]
        _require(all(a < b for a, b in pairwise(stamps)))
        result = ink.inspect(*proofs, moves=moves, font=font, font_sha256=font_sha256)
        return {
            "ink": result,
            "registered_prints": 4,
            "repeated_timer_fields": timers,
            "review_only": True,
            "write_authorized": False,
            "complete_database": False,
            "physical_continuity_verified": False,
            "engineering_verified": False,
        }
    except Exception:  # noqa: BLE001 - keep private metadata and reader errors local
        raise ValueError("unverified registered sheet prints") from None
