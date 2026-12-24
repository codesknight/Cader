"""Post-unseal input diagnostics. Never imports an OCR model or alters the source trials."""

from __future__ import annotations

import json
import logging
import re
from collections import Counter
from pathlib import Path

import numpy as np
from ezdxf.addons.drawing.unified_text_renderer import UnifiedTextRenderer
from ezdxf.fonts import fonts

from . import corpus_blind as base
from . import corpus_organizations as org

RUN = org.RUN / "font-diagnostic"
HAN = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\U00020000-\U000323af]")


def _style(e):
    return e.dxf.get("style", "Standard").casefold()


def glyph_audit(records, renderer=None):
    """Probe actual paths for (style, resolved face, text) triples. Counts contain no text."""
    if renderer is None:
        renderer = UnifiedTextRenderer()
    counters = Counter(labels=0, chinese=0, han=0, missing=0, affected=0, all_missing=0)
    missing_styles = set()
    missing_chars = set()
    all_chars = set()
    cache = {}

    def path(face, ch):
        key = face, ch
        if key not in cache:
            if len(cache) >= 65536:
                raise ValueError("glyph audit too large")
            p = renderer.get_text_path(ch, face, 10)
            cache[key] = base.sha(p.np_vertices().tobytes()) if len(p) else None
        return cache[key]

    for style, face, text in records:
        counters["labels"] += 1
        chars = HAN.findall(text)
        if not chars:
            continue
        all_chars.update(chars)
        counters["chinese"] += 1
        counters["han"] += len(chars)
        if face is None:
            raise ValueError("unresolved font face")
        sentinel = path(face, "\u0378")
        misses = [c for c in chars if not path(face, c) or path(face, c) == sentinel]
        if misses:
            counters["missing"] += len(misses)
            counters["affected"] += 1
            counters["all_missing"] += int(len(misses) == len(chars))
            missing_styles.add(style)
            missing_chars.update(misses)
    return dict(
        counters,
        unique=len(all_chars),
        unique_missing=len(missing_chars),
        styles_missing=len(missing_styles),
    ), missing_styles


def _records(doc, ctx, ref):
    keys = Counter(
        (row["value"], tuple(row["anchor"]), row["rotation"], row["height"], row["alignment"])
        for row in ref["labels"]
    )
    for entity in doc.modelspace().query("TEXT"):
        a = entity.dxf
        alignment, anchor, _ = entity.get_placement()
        k = a.text, tuple(anchor)[:2], a.rotation % 360, a.height, alignment.name
        if keys[k] > 0:
            keys[k] -= 1
            yield _style(entity), ctx.resolve_font(entity), a.text
    if any(keys.values()):
        raise ValueError("unmapped reference anchor")


class _HanContext(base.RenderContext):
    """Preserve every DXF attribute and the font of other entities."""

    def __init__(self, doc, styles, face):
        self.replacements = frozenset(styles)
        self.replacement = face
        super().__init__(doc)

    def resolve_font(self, entity):
        if (
            entity.dxftype() == "TEXT"
            and _style(entity) in self.replacements
            and HAN.search(entity.dxf.text)
        ):
            return self.replacement
        return super().resolve_font(entity)


def _face(records, styles):
    chars = {ord(ch) for key, _, value in records if key in styles for ch in HAN.findall(value)}
    for name in ("simsun.ttc", "simhei.ttf", "msyh.ttc"):
        if not fonts.font_manager.has_font(name):
            continue
        face = fonts.find_font_face(name)
        if Path(face.filename).name.lower() != name:
            continue
        tt = fonts.font_manager.get_ttf_font(name)
        cmap = tt.getBestCmap() or {}
        if chars and all(cmap.get(c) not in (None, ".notdef") for c in chars):
            return face, dict(
                name=name, sha256=base.digest(Path(tt.reader.file.name)), verified_han=len(chars)
            )
    raise ValueError("no verified local Chinese face")


def comparison(doc, ref, clean):
    """Control the canvas, alignment attributes and geometry, then test missing paths again."""
    png, tx = base.render(doc)
    if tx != ref["transform"] or png != clean:
        raise ValueError("cannot reproduce original rendering")
    records = list(_records(doc, base.RenderContext(doc), ref))
    before, styles = glyph_audit(records)
    if not styles:
        raise ValueError("no missing Han in source")
    face, font = _face(records, styles)
    ctx = _HanContext(doc, styles, face)
    after, remaining = glyph_audit(_records(doc, ctx, ref))
    if remaining or before["han"] != after["han"]:
        raise ValueError("font did not repair missing Han")
    corrected, newtx = base.render(doc, context=ctx, projection=ref)
    check = org.previous._reference(doc, corrected, newtx)
    if check != ref:
        raise ValueError("different geometry or reference mapping")
    change = int(
        np.count_nonzero(np.asarray(base.raster(clean)) != np.asarray(base.raster(corrected)))
    )
    if not change:
        raise ValueError("unchanged image")
    return corrected, dict(
        before=before,
        after=after,
        font=font,
        changed_pixels=change,
        pixels=ref["pixels"],
        probes=ref["probes"],
        support=ref["support"],
        reference_reproduced=True,
    )


def prepare():
    """Freeze a separate input cohort only after the original trials were scored."""
    level = logging.root.manager.disable
    threads = base.cv2.getNumThreads()
    logging.disable(logging.CRITICAL)
    base.cv2.setNumThreads(1)
    try:
        return _prepare()
    finally:
        logging.disable(level)
        base.cv2.setNumThreads(threads)


def _prepare():
    bench = base._local(RUN / "benchmark", RUN)
    if bench.exists():
        raise ValueError("diagnostic exists")
    old = org.RUN / "benchmark"
    org._verify_code()
    for root in (org.RUN, org.RUN / "degraded"):
        if not (root / "scores.json").is_file():
            raise ValueError("only after unsealing")
        base._verify_membership(root)
    (case,) = base.load_rows(old / "cases.jsonl")
    row = case["row"]
    if row["mode"] != "model" or not re.fullmatch("[a-f0-9]{64}", row["source"]):
        raise ValueError("expected full model")
    drawing = base._local(org.RUN / "converted" / row["source"] / "source.dxf", org.RUN)
    if base.digest(drawing) != row["dxf_sha256"]:
        raise ValueError("changed private DXF")
    initial = case["id"]
    clean = (old / "inputs" / (initial + ".png")).read_bytes()
    truth = (old / "reference" / (initial + ".json")).read_bytes()
    corrected, audit = comparison(base.ezdxf.readfile(drawing), json.loads(truth), clean)
    key = "B" + base.sha(corrected)[:12]
    bench.mkdir(parents=True, exist_ok=False)
    inputs = bench / "inputs"
    inputs.mkdir()
    (bench / "reference").mkdir()
    target = inputs / (key + ".png")
    target.write_bytes(corrected)
    (bench / "reference" / (key + ".json")).write_bytes(truth)
    case["id"] = key
    row.update(clean=initial, png_sha256=base.sha(corrected))
    base._write(bench / "cases.jsonl", case)
    base._write(inputs / "manifest.jsonl", dict(id=key, sha256=base.sha(corrected)))
    base._write(
        bench / "summary.json",
        dict(
            count=1,
            manifest_sha256=base.digest(inputs / "manifest.jsonl"),
            cases_sha256=base.digest(bench / "cases.jsonl"),
            source_manifest=base.digest(old / "inputs/manifest.jsonl"),
            source_png=base.sha(clean),
            png_sha256=base.sha(corrected),
            answer_sha256=base.sha(truth),
            **audit,
        ),
    )
    return target, audit
