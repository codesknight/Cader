"""Freeze preflight-only sources for separate, local pixel-to-DXF trials."""

from __future__ import annotations

import json
import logging
import math
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from ezdxf import bbox

from . import corpus_blind as base
from . import corpus_organizations as org
from . import corpus_render_audit as font

RUN = Path(".cader/runs/p317-20261224/blind")
PRIOR = org.RUN
MAX_CASES = 3


@dataclass(frozen=True)
class Edition:
    folder: Path
    previous: Path
    baseline: str
    current: str
    groups: tuple[str, str]


P317 = Edition(RUN, PRIOR, "p316", "p317", ("confirmed", "project_only"))
P318 = Edition(
    Path(".cader/runs/p318-20261224/blind"),
    RUN / "supplement",
    "p317",
    "p318",
    ("confirmed", "office_only"),
)
P319 = Edition(
    Path(".cader/runs/p319-20261224/blind"),
    P318.folder / "supplement",
    "p318",
    "p319",
    ("clean", "degraded"),
)


def _root(edition=P317):
    from .font_pack import direct

    home = Path.cwd().resolve()
    if edition not in (P317, P318, P319):
        raise ValueError("unknown edition")
    root = home / edition.folder
    for folder in [root, *root.parents]:
        if folder == home:
            break
        if folder.is_symlink() or folder.exists() and (not direct(folder) or not folder.is_dir()):
            raise ValueError("indirect private path")
    if root.resolve() != root:
        raise ValueError("wrong private root")
    return root


def _source(sig):
    folder = PRIOR / "converted" / sig
    path = folder / "source.dxf"
    if json.loads((folder / "converted.json").read_bytes()) != {
        "source": sig,
        "dxf": base.digest(path),
    }:
        raise ValueError("unverified earlier conversion")
    return path


def _history():
    secret, seen = org._tokens()
    previous = base.load_rows(PRIOR / "benchmark/cases.jsonl")
    known = org.sources()
    locked = set()
    image, geometry = org._bank()
    for case in previous:
        row = case["row"]
        sig = row["source"]
        locked.add(base._family(Path(known[sig]["path"])))
        path = _source(sig)
        seen.update(
            org.previous._fields(org.previous._text_values(path.read_bytes()), secret)["all"]
        )
        seen.update(row["projects"] + row["units"])
        npz = PRIOR / "eligible" / sig / "profiles.npz"
        if base.digest(npz) != row["features_sha256"]:
            raise ValueError("changed prior fingerprint")
        with np.load(npz, allow_pickle=False) as f:
            image = np.vstack([image, f["image"]])
            geometry = np.vstack([geometry, f["geometry"]])
    return (
        secret,
        seen,
        {sig: r for sig, r in known.items() if base._family(Path(r["path"])) not in locked},
        (image, geometry),
    )


def _titles(doc, secret, seen):
    projects = []
    firms = []
    for word, xy, h in org._letters(doc, doc.modelspace()):
        evidence = org.evidence(word, secret, seen)
        if not evidence or h <= 0:
            continue
        (projects if evidence[0] == "project" else firms).append((evidence[1], xy, h))
    return projects, firms


def _frames(doc, projects, firms):
    if len(projects) > 100 or len(firms) > 100:
        return []
    model = doc.modelspace()
    text = np.array([tuple(e.get_placement()[1])[:2] for e in model.query("TEXT")])
    if len(text) < 10:
        return []
    copies = Counter(p[0] for p in projects)
    options = []
    for e in model.query("LWPOLYLINE"):
        if not 4 <= len(e) <= 5:
            continue
        if not e.closed and not np.allclose(e[0][:2], e[-1][:2], rtol=0, atol=1e-6):
            points = np.array([p[:2] for p in e])
            span = np.ptp(points, axis=0)
            if len(points) != 4 or min(span) <= 0:
                continue
            normal = (points - points.min(axis=0)) / span
            corners = np.rint(normal)
            if len(set(map(tuple, corners))) != 4 or np.max(abs(normal - corners)) > 0.03:
                continue
        box = bbox.extents([e], fast=True)
        if not box.has_data or box.size.y <= 0 or not 1.2 <= box.size.x / box.size.y <= 1.9:
            continue
        low, high = [np.array([p.x, p.y]) for p in (box.extmin, box.extmax)]

        def inside(point, low=low, high=high):
            return bool(np.all(low <= point) and np.all(point <= high))

        for tag, point, h in projects:
            if not inside(point) or box.size.y < 35 * h:
                continue
            units = {
                k
                for k, xy, height in firms
                if inside(xy) and 0.15 <= math.dist(xy, point) / max(h, height) <= 85
            }
            if not units and copies[tag] < 2:
                continue
            count = int(np.all((low <= text) & (text <= high), axis=1).sum())
            if count < 10:
                continue
            options.append(
                dict(
                    project=tag,
                    units=sorted(units),
                    copies=copies[tag],
                    count=count,
                    low=low.tolist(),
                    high=high.tolist(),
                )
            )
    return sorted(options, key=lambda f: (not f["units"], -f["count"], f["low"], f["high"]))


def _crop(doc, frame):
    low, high = np.array(frame["low"]), np.array(frame["high"])
    pad = (high - low) * 0.015
    model = doc.modelspace()
    cache = bbox.Cache()
    for entity in list(model):
        if entity.dxftype() in ("IMAGE", "OLE2FRAME", "PDFUNDERLAY", "DGNUNDERLAY", "DWFUNDERLAY"):
            raise ValueError("external_object")
        if entity.dxftype() in ("TEXT", "MTEXT"):
            p = entity.get_placement()[1] if entity.dxftype() == "TEXT" else entity.dxf.insert
            xy = np.array([p.x, p.y])
            if np.all(low <= xy) and np.all(xy <= high):
                continue
        elif entity.dxftype() != "VIEWPORT":
            b = bbox.extents([entity], fast=True, cache=cache)
            if (
                b.has_data
                and np.all(low - pad <= [b.extmin.x, b.extmin.y])
                and np.all([b.extmax.x, b.extmax.y] <= high + pad)
            ):
                continue
        model.delete_entity(entity)


def _render(doc, *, long=9362, short=6622):
    ctx = base.RenderContext(doc)
    records = [
        (font._style(e), ctx.resolve_font(e), e.dxf.text) for e in doc.modelspace().query("TEXT")
    ]
    before, missing = font.glyph_audit(records)
    substitution = None
    if missing:
        face, substitution = font._face(records, missing)
        ctx = font._HanContext(doc, missing, face)
    png, transform = base.render(doc, long, short, context=ctx)
    ref = org.previous._reference(doc, png, transform)
    after, problem = font.glyph_audit(font._records(doc, ctx, ref))
    if problem or not after["chinese"]:
        raise ValueError("missing_glyph")
    return png, ref, dict(before=before, after=after, substitution=substitution)


def _prepare(doc, frame, secret, seen, bank):
    _crop(doc, frame)
    projects, units = _titles(doc, secret, seen)
    if frame["project"] not in {p[0] for p in projects} or not set(frame["units"]) <= {
        u[0] for u in units
    }:
        raise ValueError("title_lost")
    png, ref, audit = _render(doc)
    pair = base.profiles(doc.modelspace(), png, frame=ref)
    if base._similar(pair, bank):
        raise ValueError("near_duplicate")
    peaks = [float(max(m @ v)) for m, v in zip(bank, pair, strict=True)]
    return png, ref, audit, pair, peaks


def stage(*, shortlist=None, supplement=False):
    level = logging.root.manager.disable
    threads = base.cv2.getNumThreads()
    try:
        logging.disable(logging.CRITICAL)
        base.cv2.setNumThreads(1)
        return _stage(shortlist, supplement)
    finally:
        logging.disable(level)
        base.cv2.setNumThreads(threads)


def _stage(shortlist, supplement):
    root = _scope(supplement)
    root.mkdir(exist_ok=True)
    if (root / "benchmark").exists():
        raise ValueError("already frozen")
    dest = root / "eligible"
    dest.mkdir(exist_ok=True)
    secret, seen, rows, bank = _history()
    candidates = []
    for p in sorted((PRIOR / "converted").glob("*/converted.json")):
        sig = p.parent.name
        if shortlist and sig not in shortlist:
            continue
        if sig not in rows:
            continue
        dxf = _source(sig)
        values = org.previous._text_values(dxf.read_bytes())
        roles = Counter(m[0] for s in values if (m := org.evidence(s, secret, seen)))
        if roles["project"] >= 2 or roles["project"] and roles["unit"]:
            candidates.append((not roles["unit"], -roles["project"], sig))
    states = Counter()
    for _, _, sig in sorted(candidates):
        folder = dest / sig
        if folder.exists():
            continue
        row = rows[sig]
        dxf = _source(sig)
        try:
            doc = base.ezdxf.readfile(dxf)
            if len(doc.modelspace()) > 45000 or any(b.block.is_xref for b in doc.blocks):
                raise ValueError("unsupported_source")
            choices = _frames(doc, *_titles(doc, secret, seen))
            if not choices:
                raise ValueError("no_frame")
            frame = choices[0]
            png, ref, audit, pair, peaks = _prepare(doc, frame, secret, seen, bank)
        except (
            ValueError,
            RuntimeError,
            TypeError,
            ArithmeticError,
            AttributeError,
            LookupError,
            base.ezdxf.DXFError,
        ) as exc:
            reason = (
                str(exc)
                if str(exc).isidentifier() and str(exc).isascii() and len(str(exc)) < 32
                else type(exc).__name__
            )
            states[reason] += 1
            print("screen", reason, flush=True)
            continue
        folder.mkdir()
        (folder / "input.png").write_bytes(png)
        base._write(folder / "reference.json", ref)
        np.savez(folder / "profiles.npz", image=pair[0], geometry=pair[1])
        base._write(
            folder / "source.json",
            dict(
                source=sig,
                family=row["family"],
                tier=row["tier"],
                parent_family=base._family(Path(row["path"])),
                dxf_sha256=base.digest(dxf),
                png_sha256=base.sha(png),
                answer_sha256=base.digest(folder / "reference.json"),
                features_sha256=base.digest(folder / "profiles.npz"),
                frame=frame,
                audit=audit,
                peaks=peaks,
            ),
        )
        print("eligible", bool(frame["units"]), frame["copies"], flush=True)
        states["eligible"] += 1
    return states


def _scope(supplement, edition=P317):
    root = _root(edition)
    if not supplement:
        return root
    sub = root / "supplement"
    if sub.is_symlink() or sub.resolve() != sub:
        raise ValueError("invalid supplement")
    return sub


def _keyset(row):
    return {row["family"], row["frame"]["project"], *row["frame"]["units"]} - {None}


def _office_group(row, supplement):
    frame = row["frame"]
    return (
        len(frame["units"]) == 1
        and bool(frame["units"][0])
        and (frame["project"] is None if supplement else bool(frame["project"]))
    )


def freeze(*, supplement=False, edition=P317):
    import shutil

    if edition == P319:
        raise ValueError("use freeze_quality to bind both quality levels together")
    root = _scope(supplement, edition)
    records = [
        (json.loads(p.read_bytes()), p.parent) for p in (root / "eligible").glob("*/source.json")
    ]
    selected = []
    used = set()
    pairs = []
    if supplement:
        records.extend(
            (json.loads(p.read_bytes()), p.parent)
            for p in (_root(edition) / "eligible").glob("*/source.json")
        )
        for case in base.load_rows(_root(edition) / "benchmark/cases.jsonl"):
            master = case["row"]
            used.update(_keyset(master))
            with np.load(
                _root(edition) / "eligible" / master["source"] / "profiles.npz", allow_pickle=False
            ) as data:
                pairs.append((data["image"], data["geometry"]))
    for row, folder in sorted(
        records,
        key=lambda r: (not r[0]["frame"]["units"], -r[0]["frame"]["copies"], r[0]["source"]),
    ):
        if edition == P318 and not _office_group(row, supplement):
            continue
        keys = _keyset(row)
        if not supplement:
            keys.add(row["parent_family"])
        if used & keys:
            continue
        if any(
            base.digest(folder / name) != row[field]
            for name, field in [
                ("input.png", "png_sha256"),
                ("reference.json", "answer_sha256"),
                ("profiles.npz", "features_sha256"),
            ]
        ):
            raise ValueError("changed candidate")
        with np.load(folder / "profiles.npz", allow_pickle=False) as data:
            pair = data["image"], data["geometry"]
        if any(base._similar(pair, i) for i in pairs):
            continue
        used.update(keys)
        pairs.append(pair)
        selected.append((row, folder))
        if len(pairs) >= MAX_CASES:
            break
    if not selected:
        raise ValueError("no independent project")
    bench = root / "benchmark"
    bench.mkdir(exist_ok=False)
    inputs = bench / "inputs"
    truth = bench / "reference"
    inputs.mkdir()
    truth.mkdir()
    with (
        (inputs / "manifest.jsonl").open("x") as public,
        (bench / "cases.jsonl").open("x") as private,
    ):
        for row, folder in selected:
            key = "B" + row["png_sha256"][:12]
            shutil.copyfile(folder / "input.png", inputs / (key + ".png"))
            shutil.copyfile(folder / "reference.json", truth / (key + ".json"))
            base.save_line(public, dict(id=key, sha256=row["png_sha256"]))
            base.save_line(
                private,
                dict(
                    id=key,
                    category="blind",
                    family=row["family"],
                    row=row,
                    answer_sha256=row["answer_sha256"],
                ),
            )
    report = dict(
        count=len(selected),
        firm_count=sum(bool(r["frame"]["units"]) for r, _ in selected),
        manifest_sha256=base.digest(inputs / "manifest.jsonl"),
        cases_sha256=base.digest(bench / "cases.jsonl"),
        baseline=base.digest(_root(edition) / "baseline/identity.json"),
        prior=base.digest(
            (_root(edition) if supplement else edition.previous) / "benchmark/summary.json"
        ),
    )
    base._write(bench / "summary.json", report)
    return report


def _snapshot(version, edition=P317):
    if version not in (edition.baseline, edition.current):
        raise ValueError("unknown version")
    root = _root(edition)
    folder = root / ("baseline" if version == edition.baseline else "current")
    src = folder / "src"
    claim = folder / "identity.json"
    state = json.loads(claim.read_bytes())
    files = {p.relative_to(src).as_posix(): base.digest(p) for p in src.rglob("*.py")}
    if (
        not files
        or files != state["files"]
        or any(base.digest(Path(path)) != sig for path, sig in state["models"].items())
    ):
        raise ValueError("different snapshot or model")
    if (
        version == edition.baseline
        and base.digest(claim)
        != json.loads((root / "benchmark/summary.json").read_bytes())["baseline"]
    ):
        raise ValueError("wrong baseline")
    return src, base.digest(claim)


def snapshot(*, edition=P317):
    import shutil

    root = _root(edition)
    folder = root / "current"
    folder.mkdir(exist_ok=False)
    src = Path("cader-mcp/src")
    files = {
        p.relative_to(src).as_posix(): base.digest(p) for p in (src / "cader_mcp").rglob("*.py")
    }
    for rel in files:
        target = folder / "src" / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src / rel, target)
    models = {
        p.as_posix(): base.digest(p)
        for p in Path(".cader/skills").rglob("*")
        if p.suffix in (".bin", ".zip", ".onnx", ".sqlite")
    }
    base._write(folder / "identity.json", dict(files=files, models=models))
    return _snapshot(edition.current, edition)[1]


def _inputs(*, supplement=False, edition=P317):
    import re

    bench = _scope(supplement, edition) / "benchmark"
    info = json.loads((bench / "summary.json").read_bytes())
    inputs = bench / "inputs"
    path = inputs / "manifest.jsonl"
    items = base.load_rows(path)
    if (
        base.digest(path) != info["manifest_sha256"]
        or not 1 <= len(items) == info["count"] <= MAX_CASES
        or len({v["id"] for v in items}) != len(items)
        or {p.name for p in inputs.iterdir()}
        != {"manifest.jsonl", *(i["id"] + ".png" for i in items)}
    ):
        raise ValueError("changed cohort")
    for item in items:
        key = item["id"]
        if (
            not re.fullmatch("B[a-f0-9]{12}", key)
            or key != "B" + item["sha256"][:12]
            or set(item) != {"id", "sha256"}
            or base.digest(inputs / (key + ".png")) != item["sha256"]
        ):
            raise ValueError("unbound PNG")
    return items, info


def run(version=None, *, supplement=False, edition=P317):
    import os
    import shutil
    import subprocess
    import sys

    if version is None:
        version = edition.baseline
    src, identity = _snapshot(version, edition)
    items, info = _inputs(supplement=supplement, edition=edition)
    root = _scope(supplement, edition)
    out = root / version
    out.mkdir(exist_ok=False)
    for sub in ("final", "ocr", "work"):
        (out / sub).mkdir()
    env = {
        k: v for k, v in os.environ.items() if "KEY" not in k.upper() and "TOKEN" not in k.upper()
    }
    env.update(PYTHONPATH=str(src), OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1")
    code = (
        "import pathlib,sys;import cader_mcp.sheet_workflow as w;"
        "pathlib.Path(w.__file__).resolve().relative_to(pathlib.Path(sys.argv[1]));"
        "w.run(pathlib.Path(sys.argv[2]),pathlib.Path(sys.argv[3]))"
    )
    for n, item in enumerate(items, 1):
        key = item["id"]
        png = root / "benchmark/inputs" / (key + ".png")
        work = out / "work" / key
        with (out / "work" / (key + ".log")).open("xb") as log:
            subprocess.run(
                [sys.executable, "-c", code, str(src), str(png), str(work)],
                env=env,
                stdout=log,
                stderr=subprocess.STDOUT,
                check=True,
                timeout=2700,
            )
        for sub in ("final", "ocr"):
            if json.loads((work / sub / (key + ".json")).read_bytes())["source"] != item:
                raise ValueError("incorrect source")
            for p in (work / sub).iterdir():
                if p.is_file():
                    target = out / sub / p.name
                    if target.exists() and base.digest(target) != base.digest(p):
                        raise ValueError("conflicting output")
                    if not target.exists():
                        shutil.copyfile(p, target)
        print("frozen", n, flush=True)
    if _snapshot(version, edition)[1] != identity or _inputs(
        supplement=supplement, edition=edition
    ) != (items, info):
        raise ValueError("changed execution context")
    outputs = {
        p.relative_to(out).as_posix(): base.digest(p)
        for sub in ("final", "ocr")
        for p in (out / sub).iterdir()
        if p.is_file()
    }
    base._write(
        out / "freeze.json",
        dict(manifest_sha256=info["manifest_sha256"], snapshot=identity, files=outputs),
    )
    return len(items)


def _verify_outputs(root, items, info, edition=P317):
    for version in (edition.baseline, edition.current):
        directory = root / version
        seal = json.loads((directory / "freeze.json").read_bytes())
        claim = (
            _root(edition)
            / ("baseline" if version == edition.baseline else "current")
            / "identity.json"
        )
        inventory = {
            p.relative_to(directory).as_posix(): base.digest(p)
            for sub in ("final", "ocr")
            for p in (directory / sub).iterdir()
            if p.is_file()
        }
        if seal != {
            "snapshot": base.digest(claim),
            "manifest_sha256": info["manifest_sha256"],
            "files": inventory,
        }:
            raise ValueError("changed or wrong output seal")
        for item in items:
            key = item["id"]
            required = {
                f"final/{key}" + s
                for s in (
                    ".dxf",
                    ".json",
                    ".cad.json",
                    ".semantic.json",
                    ".metrics.json",
                    ".graph.json",
                )
            }
            if not required | {f"ocr/{key}.json"} <= inventory.keys():
                raise ValueError("missing native output")
            for sub, suffix in (("final", ".json"), ("final", ".cad.json"), ("ocr", ".json")):
                if json.loads((directory / sub / (key + suffix)).read_bytes())["source"] != item:
                    raise ValueError("mismatched image")


def _verify_answers(root, items, info, edition=P317):
    bench = root / "benchmark"
    cases = bench / "cases.jsonl"
    history = (
        _root(edition) if root == _scope(True, edition) else edition.previous
    ) / "benchmark/summary.json"
    if (
        base.digest(cases) != info["cases_sha256"]
        or base.digest(history) != info["prior"]
        or base.digest(_root(edition) / "baseline/identity.json") != info["baseline"]
    ):
        raise ValueError("changed answers or earlier cohort")
    keys = set()
    for item, case in zip(items, base.load_rows(cases), strict=True):
        row = case["row"]
        if edition == P318 and not _office_group(row, root == _scope(True, edition)):
            raise ValueError("wrong office cohort")
        expected = bench / "reference" / (item["id"] + ".json")
        if (
            case["id"] != item["id"]
            or row["png_sha256"] != item["sha256"]
            or base.digest(expected) != row["answer_sha256"]
            or case["answer_sha256"] != row["answer_sha256"]
        ):
            raise ValueError("unbound reference")
        reference = json.loads(expected.read_bytes())
        if (
            row["audit"]["after"]["missing"]
            or reference["support"] < 0.90
            or reference["probes"] < 210
            or len(reference["labels"]) < 10
            or len(reference["segments"]) < 60
            or keys & _keyset(row)
        ):
            raise ValueError("unqualified project")
        keys.update(_keyset(row))
    return keys


def _grade(root, items, edition=P317):
    from collections import defaultdict

    from .sheet_benchmark import verify_vectors
    from .sheet_diagnostics import diagnose
    from .sheet_review import labels

    reports = {}
    earlier = {}
    for version in (edition.baseline, edition.current):
        out = root / version / "final"
        counts = defaultdict(Counter)
        details = {}
        for item in items:
            key = item["id"]
            ref = json.loads((root / "benchmark/reference" / (key + ".json")).read_bytes())
            cad = json.loads((out / (key + ".cad.json")).read_bytes())
            sheet = json.loads((out / (key + ".json")).read_bytes())
            ocr = json.loads((root / version / "ocr" / (key + ".json")).read_bytes())
            rows = [e for e in cad["entities"] if e["type"] in ("TEXT", "MTEXT")]
            _, vectors = verify_vectors((out, key, ref))
            metrics = json.loads((out / (key + ".metrics.json")).read_bytes())
            if metrics.pop("id") != key:
                raise ValueError("wrong source")
            layers = metrics.pop("layers")
            review = labels(ref, rows, sheet.get("frames", []))
            assignments = {}
            diagnostics = diagnose(ref, rows, cad["label_targets"], ocr, assignments=assignments)
            if review["oriented_matched"] != diagnostics["strict"]:
                raise ValueError("strict comparison mismatch")
            details[key] = dict(
                verify={**metrics, **vectors, **layers}, review=review, diagnostics=diagnostics
            )
            if edition in (P318, P319):
                from .corpus_holdout_frames import paired_coverage

                details[key]["coverage"] = paired_coverage(ref, ocr, assignments, earlier.get(key))
                earlier[key] = assignments
            for kind, values in details[key].items():
                counts[kind].update(values)
        reports[version] = dict(totals=dict(counts), details=details)
    return reports


def score(*, unseal=False, edition=P317):
    """Explicit post-freeze scoring. Verify both cohorts and both versions first."""
    if not unseal:
        raise ValueError("explicit unsealing required")
    groups = {
        name: (_scope(extra, edition), *_inputs(supplement=extra, edition=edition))
        for name, extra in zip(edition.groups, (False, True), strict=True)
    }
    for root, items, info in groups.values():
        if (root / "scores.json").exists():
            raise ValueError("scores already saved")
        _verify_outputs(root, items, info, edition)
    if edition in (P318, P319):
        for version in (edition.baseline, edition.current):
            _snapshot(version, edition)
    seen = set()
    for root, items, info in groups.values():
        keys = _verify_answers(root, items, info, edition)
        if edition == P319 and seen and keys != seen:
            raise ValueError("different paired sources")
        if edition != P319 and keys & seen:
            raise ValueError("duplicate project")
        seen.update(keys)
    if edition == P318:
        from .corpus_holdout_frames import verify_office_sources

        verify_office_sources(root for root, _, _ in groups.values())
    if edition == P319:
        from .corpus_holdout_quality import verify_quality

        verify_quality()
    reports = {name: _grade(root, items, edition) for name, (root, items, _) in groups.items()}
    for root, items, info in groups.values():
        _verify_outputs(root, items, info, edition)
        _verify_answers(root, items, info, edition)
    for name, (root, _, _) in groups.items():
        base._write(root / "scores.json", reports[name])
    return {
        name: {v: data["totals"] for v, data in versions.items()}
        for name, versions in reports.items()
    }
