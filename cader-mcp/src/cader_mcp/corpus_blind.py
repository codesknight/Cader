"""Local held-out project selection, independent rasterization and immutable manifests."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
from collections import Counter, defaultdict
from pathlib import Path

import cv2
import ezdxf
import numpy as np
from ezdxf.addons.drawing import Frontend, RenderContext, config, recorder
from PIL import Image

from .corpus_benchmark import digest, load_rows, projected, raster, reference, save_line, vector

RUN = Path(".cader/runs/p313-20261223/blind")
NEW_RUN = Path(".cader/runs/p314-20261224/blind")
ORG_RUN = Path(".cader/runs/p315-20261224/blind")
P0 = Path(".cader/runs/corpus-p0-20261222T073446304712Z")
P1 = Path(".cader/runs/corpus-p1-20261222")
P2 = Path(".cader/runs/corpus-p2-20261222")
LIMIT = 10
IMAGE_LIMIT = 0.93
GEOMETRY_LIMIT = 0.96


def sha(data):
    return hashlib.sha256(data).hexdigest()


def _series(path):
    return re.sub(r"[\W\d_]+", "", path.stem).casefold()


def _family(path, depth=4):
    # DWG projects span multiple subfolders. Raw DXFs live in two product series.
    parts = path.parts[:depth] if path.suffix.lower() == ".dwg" else path.parent.parts
    return sha("/".join(parts).casefold().encode())


def _fresh(records, previous, *, depth=4):
    """Reject a digest if any of its source aliases crosses an old project boundary."""
    used = {d for r in previous for d in (r.get("dwg_sha256"), r.get("dxf_sha256")) if d}
    paths = [Path(p) for row in previous for p in row["originals"]]
    old_dirs = {str(p.parent).casefold() for p in paths}
    projects = {_family(p, depth) for p in paths}
    names = {_series(p) for p in paths if len(_series(p)) >= 6}
    stems = {p.stem.casefold() for p in paths}
    sources = defaultdict(list)
    for record in records:
        sources[record["sha256"]].append(record)
    for signature, aliases in sources.items():
        if not re.fullmatch(r"[0-9a-f]{64}", signature) or signature in used:
            continue
        candidates = [Path(row["path"]) for row in aliases]
        groups = {_family(p, depth) for p in candidates}
        if len(groups) != 1 or groups & projects:
            continue
        if any(
            str(p.parent).casefold() in old_dirs
            or _series(p) in names
            or p.stem.casefold() in stems
            or p.is_absolute()
            or ".." in p.parts
            or len(p.parts) < depth + 1
            or p.suffix.lower() not in (".dwg", ".dxf")
            for p in candidates
        ):
            continue
        yield dict(min(aliases, key=lambda a: a["path"]), family=next(iter(groups)))


def queue(p0=P0, p1=P1, p2=P2):
    records = load_rows(p0 / "sources.jsonl")
    rows = load_rows(p0 / "candidate.jsonl")
    held = {r["key"] for r in load_rows(p1 / "benchmark/holdout.jsonl")}
    train = {r["key"] for r in load_rows(p2 / "inventory.jsonl")}
    claimed = held | train
    if held & train or any(row["key"] not in claimed for row in rows):
        raise ValueError("unexpected P1/P2 overlap or unused staged pool")
    previous = rows + load_rows(p0 / "duplicate.jsonl") + load_rows(p0 / "quarantine.jsonl")
    grouped = defaultdict(list)
    for row in _fresh(records, previous):
        if not 20_000 <= row["bytes"] <= 8 * 1024**2:
            continue
        grouped[row["family"]].append(row)
    for group in grouped.values():
        group.sort(
            key=lambda r: (
                not bool(re.search("接线|电气|原理|配电|回路|控制|系统图", Path(r["path"]).stem)),
                sha(("P313-" + r["sha256"]).encode()),
            )
        )
    # Fixed order independent of OCR, reference contents and any model output.
    return sorted(
        (dict(row, rank=n) for group in grouped.values() for n, row in enumerate(group)),
        key=lambda r: (r["rank"], r["family"]),
    )


def render(doc, long=9362, short=6622, margin=64, *, context=None, projection=None):
    """Independent ezdxf frontend with subpath-aware monochrome raster output."""
    settings = config.Configuration(
        image_policy=config.ImagePolicy.IGNORE,
        proxy_graphic_policy=config.ProxyGraphicPolicy.IGNORE,
        hatching_timeout=2.0,
    )
    model = doc.modelspace()
    if any(b.block.is_xref for b in doc.blocks):
        raise ValueError("external_reference")
    if any(
        e.dxftype() in {"IMAGE", "PDFUNDERLAY", "DWFUNDERLAY", "DGNUNDERLAY", "OLE2FRAME"}
        for e in model
    ):
        raise ValueError("external_object")
    backend = recorder.Recorder()
    Frontend(
        context if context is not None else RenderContext(doc), backend, config=settings
    ).draw_layout(model)
    bounds = backend.player().bbox()
    if not bounds.has_data:
        raise ValueError("empty")
    low, high = np.asarray(bounds.extmin), np.asarray(bounds.extmax)
    extent = high - low
    if not np.isfinite(extent).all() or min(extent) <= 0:
        raise ValueError("invalid_extent")
    width, height = (long, short) if extent[0] >= extent[1] else (short, long)
    if not 0 < 2 * margin < short <= long or width * height > 64_000_000:
        raise ValueError("invalid_canvas")
    scale = float(np.min((np.array([width, height]) - 1 - 2 * margin) / extent))
    factors = np.array([scale, -scale])
    origin = (np.array([width, height]) - 1 - (low + high) * factors) / 2
    if projection is not None:
        width, height = projection["pixels"]
        scale, x0, y0 = projection["transform"]
        if (
            not all(type(n) is int and 0 < n <= long for n in (width, height))
            or width * height > 64_000_000
            or not np.isfinite([scale, x0, y0]).all()
            or scale <= 0
        ):
            raise ValueError("invalid_fixed_projection")
        factors = np.array([scale, -scale])
        origin = np.array([x0, y0])
    pixels = np.zeros((height, width), np.uint8)

    def xy(vertices):
        data = np.asarray(vertices, dtype=float) * factors + origin
        if not np.isfinite(data).all() or np.abs(data).max() > long * 2:
            raise ValueError("out_of_frame")
        return np.rint(data).astype(np.int32)

    def paths(curves):
        return [
            xy(list(s.flattening(0.25 / scale))) for p in curves for s in p.sub_paths() if len(s)
        ]

    for item in backend.records:
        if isinstance(item, recorder.PointsRecord):
            points = xy(item.points.np_vertices())
            if len(points) > 2:
                cv2.fillPoly(pixels, [points], 255, lineType=cv2.LINE_AA)
            elif len(points):
                cv2.line(pixels, points[0], points[-1], 255, 2, cv2.LINE_AA)
        elif isinstance(item, recorder.PathRecord):
            cv2.polylines(pixels, paths([item.path]), False, 255, 2, cv2.LINE_AA)
        elif isinstance(item, recorder.SolidLinesRecord):
            if not len(item.lines.np_vertices()):
                continue
            lines = xy(item.lines.np_vertices()).reshape((-1, 2, 2))
            cv2.polylines(pixels, list(lines), False, 255, 2, cv2.LINE_AA)
        elif isinstance(item, recorder.FilledPathsRecord):
            cv2.fillPoly(pixels, paths(item.paths), 255, lineType=cv2.LINE_AA)
        else:
            raise ValueError("unsupported_record")
    ok, png = cv2.imencode(".png", cv2.bitwise_not(pixels))
    if not ok:
        raise ValueError("png_write_failed")
    return png.tobytes(), [scale, *origin.tolist()]


def profiles(model, png, *, frame=None):
    thumb = raster(png).reduce(8).resize((48, 48), Image.Resampling.BOX)
    points = []
    for e in model:
        if e.dxftype() == "LINE":
            points.extend((list(e.dxf.start)[:2], list(e.dxf.end)[:2]))
        elif e.dxftype() == "LWPOLYLINE":
            points.extend(p[:2] for p in e)
        elif e.dxf.hasattr("insert"):
            points.append(list(e.dxf.insert)[:2])
        elif e.dxf.hasattr("center"):
            points.append(list(e.dxf.center)[:2])
    if not points:
        raise ValueError("missing_points")
    if frame is not None:
        # A cropped frame may contain visible blocks whose insertion base is off sheet.
        xy = projected(points, frame["transform"])
        keep = np.all((xy >= 0) & (xy < frame["pixels"]), axis=1)
        if keep.mean() < 0.99:
            raise ValueError("outside_frame")
        points = np.asarray(points)[keep]
        frame["off_sheet_points"] = int((~keep).sum())
    return vector(np.asarray(thumb)), vector(np.histogram2d(*np.asarray(points).T, bins=48)[0])


def inspect(path):
    doc = ezdxf.readfile(path)
    model = doc.modelspace()
    types = Counter(e.dxftype() for e in model)
    if (
        not 250 <= len(model) <= 9000
        or types["TEXT"] < 30
        or types["LINE"] + types["LWPOLYLINE"] < 100
    ):
        raise ValueError("minimum_content")
    if any(len(layout) for layout in doc.layouts if layout.name != "Model"):
        raise ValueError("paper_space")
    png, transform = render(doc)
    ref = reference(doc, dict(types=types), png, "blind")
    corners = np.array([[0, 0], ref["pixels"]])
    old = ref["transform"]
    error = np.abs(projected((corners - old[1:]) / [old[0], -old[0]], transform) - corners).max()
    if error > 4:
        raise ValueError("projection_drift")
    ref.update(transform=transform, registration_delta=float(error))
    return png, ref, profiles(model, png)


def _local(path, run=RUN):
    from .sheet_font_inventory import direct

    base = Path.cwd().resolve()
    if run not in (
        RUN,
        NEW_RUN,
        NEW_RUN / "degraded",
        ORG_RUN,
        ORG_RUN / "degraded",
        ORG_RUN / "font-diagnostic",
    ):
        raise ValueError("unknown blind run")
    expected = base / run
    path = path.absolute()
    if not path.is_relative_to(expected) or path.resolve() != path:
        raise ValueError("not a private blind path")
    for folder in [path, *path.parents]:
        if folder == base:
            break
        if folder.is_symlink() or folder.exists() and not direct(folder):
            raise ValueError("indirect blind path")
    return path


def _original(root, row):
    from .sheet_font_inventory import direct

    path = root / row["path"]
    if (
        not root.is_absolute()
        or not path.resolve(strict=True).is_relative_to(root.resolve())
        or not direct(path)
        or not path.is_file()
        or path.stat().st_size != row["bytes"]
        or digest(path) != row["sha256"]
    ):
        raise ValueError("changed or indirect source")
    return path


def _convert(source, row, console, run=RUN):
    if not re.fullmatch(r"[0-9a-f]{64}", row["sha256"]):
        raise ValueError("invalid drawing hash")
    raw = source.read_bytes()
    sig = row["sha256"]
    if sha(raw) != sig or raw[:6] not in {
        b"AC1014",
        b"AC1015",
        b"AC1018",
        b"AC1021",
        b"AC1024",
        b"AC1027",
        b"AC1032",
    }:
        raise ValueError("unsupported source")
    folder = _local(run / "converted" / sig, run)
    if not str(folder).isascii() or any(c in str(folder) for c in '"\n\r'):
        raise ValueError("unsupported workspace")
    folder.mkdir(parents=True, exist_ok=False)
    original = folder / "source.dwg"
    script = folder / "export.scr"
    target = folder / "source.dxf"
    with original.open("xb") as out:
        out.write(raw)
    commands = f'_.DXFOUT\n"{target.as_posix()}"\n16\n_.QUIT\n_Y\n'
    with script.open("x", encoding="ascii") as stream:
        stream.write(commands)
    with (folder / "console.log").open("xb") as log:
        result = subprocess.run(
            [str(console), "/i", str(original), "/s", str(script)],
            cwd=folder,
            stdout=log,
            stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NO_WINDOW,
            timeout=90,
            check=False,
        )
    if (
        result.returncode
        or not target.is_file()
        or not 128 <= target.stat().st_size <= 64 * 1024**2
        or digest(source) != sig
        or digest(original) != sig
    ):
        raise ValueError("unverified conversion")
    with (folder / "converted.json").open("x") as out:
        json.dump(dict(source=sig, dxf=digest(target)), out)


def convert_batch(manifest, *, authorize=False):
    if not authorize:
        raise ValueError("explicit authorization required")
    run = next(
        (
            base
            for base in (NEW_RUN, ORG_RUN)
            if manifest.absolute().is_relative_to(base.absolute())
        ),
        RUN,
    )
    path = _local(manifest, run)
    if not path.is_file() or path.suffix != ".json" or path.stat().st_size > 32768:
        raise ValueError("invalid manifest")
    specs = json.loads(path.read_bytes())
    root = Path(specs["root"])
    if not root.is_absolute() or str(root).startswith(("\\\\", "//")) or ".." in root.parts:
        raise ValueError("local source folder required")
    signatures = specs["drawings"]
    if (
        not isinstance(signatures, list)
        or not 1 <= len(signatures) <= 40
        or len(set(signatures)) != len(signatures)
    ):
        raise ValueError("invalid batch")
    if run == ORG_RUN:
        from .corpus_organizations import sources

        if (run / "benchmark").exists():
            raise ValueError("frozen benchmark")
        allowed = sources()
    else:
        allowed = {r["sha256"]: r for r in queue() if Path(r["path"]).suffix.lower() == ".dwg"}
    if run == NEW_RUN:
        from .corpus_projects import _selected_sources

        if (run / "benchmark").exists() or not set(signatures) <= _selected_sources().keys():
            raise ValueError("old or frozen candidate")
    jobs = [(_original(root, allowed[sig]), allowed[sig]) for sig in signatures]
    from .dwg_fonts import console_path

    console = console_path()
    states = Counter()
    for source, row in jobs:
        try:
            _convert(source, row, console, run)
            states["converted"] += 1
        except (ValueError, OSError, subprocess.SubprocessError) as exc:
            states[type(exc).__name__] += 1
        print(json.dumps(states), flush=True)
    return states


def _source_dxf(root, row):
    source = _original(root, row)
    if source.suffix.lower() == ".dxf":
        return source
    stage = _local(RUN / "converted" / row["sha256"])
    file = stage / "source.dxf"
    receipt = json.loads((stage / "converted.json").read_bytes())
    if receipt != {"source": row["sha256"], "dxf": digest(file)}:
        raise ValueError("changed converted drawing")
    return file


def _similar(pair, bank):
    image, geometry = pair
    images, points = bank
    return bool(
        np.any(images @ image >= IMAGE_LIMIT) or np.any(points @ geometry >= GEOMETRY_LIMIT)
    )


def _write(path, row):
    with path.open("x", encoding="utf8") as out:
        json.dump(row, out, allow_nan=False)


def _stage(folder, row, file, bank):
    png, ref, pair = inspect(file)
    if _similar(pair, bank):
        raise ValueError("old_similarity")
    folder.mkdir(exist_ok=False)
    (folder / "input.png").write_bytes(png)
    _write(folder / "reference.json", ref)
    np.savez(folder / "profiles.npz", image=pair[0], geometry=pair[1])
    _write(
        folder / "source.json",
        dict(
            source=row["sha256"],
            family=row["family"],
            dxf_sha256=digest(file),
            png_sha256=sha(png),
            answer_sha256=digest(folder / "reference.json"),
            features_sha256=digest(folder / "profiles.npz"),
        ),
    )


def stage(root):
    """Admit inputs before inference. Only source data, registration and similarity are read."""
    import logging

    logging.disable(logging.CRITICAL)
    cv2.setNumThreads(1)
    folder = _local(RUN / "staged")
    if (RUN / "benchmark").exists():
        raise ValueError("benchmark already sealed")
    folder.mkdir(parents=True, exist_ok=True)
    rows = queue()
    with np.load(P1 / "features.npz", allow_pickle=False) as features:
        if features["index"].item() != digest(P0 / "candidate.jsonl"):
            raise ValueError("changed fingerprints")
        bank = features["images"], features["geometry"]
    summary = Counter()
    for row in rows:
        sig = row["sha256"]
        raw = row["path"].lower().endswith(".dxf")
        if raw and row["rank"] >= 4:
            continue
        if not raw and not (RUN / "converted" / sig / "converted.json").is_file():
            continue
        target = _local(folder / sig)
        rejected = folder / (sig + ".json")
        if (target / "source.json").is_file() or rejected.exists():
            continue
        file = _source_dxf(root, row)
        try:
            _stage(target, row, file, bank)
            status = "accepted"
        except (
            ValueError,
            ezdxf.DXFError,
            LookupError,
            ArithmeticError,
            TypeError,
            RuntimeError,
        ) as exc:
            status = str(exc) if re.fullmatch("[a-z_]{1,40}", str(exc)) else type(exc).__name__
            _write(rejected, dict(status=status))
        summary[status] += 1
        print(json.dumps(summary), flush=True)
    return summary


def _admitted(rows, folder, *, project_key=None):
    groups = set()
    names = set()
    signatures = set()
    features = []
    for row in rows:
        target = folder / row["sha256"]
        family = project_key(row) if project_key else row["family"]
        if not (target / "source.json").exists() or family in groups:
            continue
        data = json.loads((target / "source.json").read_bytes())
        name = _series(Path(row["path"]))
        if (
            (len(name) >= 6 and name in names)
            or data["png_sha256"] in signatures
            or data["dxf_sha256"] in signatures
        ):
            continue
        if (
            data["source"] != row["sha256"]
            or data["family"] != row["family"]
            or digest(target / "input.png") != data["png_sha256"]
            or digest(target / "reference.json") != data["answer_sha256"]
            or digest(target / "profiles.npz") != data["features_sha256"]
        ):
            raise ValueError("changed staged candidate")
        with np.load(target / "profiles.npz", allow_pickle=False) as p:
            pair = p["image"], p["geometry"]
        if any(_similar(pair, other) for other in features):
            continue
        groups.add(family)
        names.add(name)
        signatures.update([data["png_sha256"], data["dxf_sha256"]])
        features.append(pair)
        yield row, data, target
        if len(groups) >= LIMIT:
            break


def freeze(root):
    """Write-once answer and input manifests. No model calls or OCR-dependent selection."""
    rows = queue()
    accepted = list(_admitted(rows, _local(RUN / "staged")))
    if not accepted:
        raise ValueError("empty blind set")
    target = _local(RUN / "benchmark")
    target.mkdir(exist_ok=False)
    inputs = target / "inputs"
    truth = target / "reference"
    inputs.mkdir()
    truth.mkdir()
    old_hashes = {
        r.get(k)
        for file in ("candidate", "duplicate", "quarantine")
        for r in load_rows(P0 / (file + ".jsonl"))
        for k in ("dxf_sha256", "dwg_sha256", "png_sha256")
    }
    with (
        (inputs / "manifest.jsonl").open("x") as public,
        (target / "cases.jsonl").open("x") as private,
    ):
        for row, data, folder in accepted:
            if (
                digest(_source_dxf(root, row)) != data["dxf_sha256"]
                or {data["source"], data["dxf_sha256"], data["png_sha256"]} & old_hashes
            ):
                raise ValueError("changed or reused drawing")
            key = "B" + data["png_sha256"][:12]
            with (inputs / (key + ".png")).open("xb") as out:
                out.write((folder / "input.png").read_bytes())
            with (truth / (key + ".json")).open("xb") as out:
                out.write((folder / "reference.json").read_bytes())
            save_line(public, dict(id=key, sha256=data["png_sha256"]))
            save_line(
                private,
                dict(
                    id=key,
                    category="blind",
                    family=row["family"],
                    row=data,
                    answer_sha256=data["answer_sha256"],
                ),
            )
    report = dict(
        count=len(accepted),
        cases_sha256=digest(target / "cases.jsonl"),
        manifest_sha256=digest(inputs / "manifest.jsonl"),
        p0=digest(P0 / "sources.jsonl"),
        p1=digest(P1 / "features.npz"),
        p2=digest(P2 / "inventory.jsonl"),
        image_limit=IMAGE_LIMIT,
        geometric_limit=GEOMETRY_LIMIT,
    )
    _write(target / "summary.json", report)
    return report


def _versions(root):
    if root.absolute().is_relative_to(ORG_RUN.absolute()):
        return ("p314", "p315")
    return (
        ("p313", "p314") if root.absolute().is_relative_to(NEW_RUN.absolute()) else ("p312", "p313")
    )


def baseline(version="p312", *, snapshot=None, run=RUN):
    """Run the selected image workflow using PNGs only, retaining geometry and OCR."""
    import os
    import sys
    from concurrent.futures import ThreadPoolExecutor

    versions = _versions(run)
    if version not in versions or (version == versions[0] and snapshot is not None):
        raise ValueError("invalid benchmark version")
    snap = (
        {"p314": ORG_RUN, "p313": NEW_RUN, "p312": RUN}[version].parent
        / "baseline"
        / "cader-mcp"
        / "src"
        if version == versions[0]
        else (Path(snapshot) if snapshot else Path("cader-mcp/src"))
    )
    snap = snap.resolve(strict=True)
    if (
        not snap.is_relative_to(Path.cwd().resolve())
        or not (snap / "cader_mcp/sheet_workflow.py").is_file()
    ):
        raise ValueError("wrong baseline snapshot")
    inputs = _local(run / "benchmark/inputs", run)
    report = json.loads((inputs.parent / "summary.json").read_bytes())
    manifest = inputs / "manifest.jsonl"
    items = load_rows(manifest)
    if (
        digest(manifest) != report["manifest_sha256"]
        or not 1 <= len(items) == report["count"] <= LIMIT
    ):
        raise ValueError("changed frozen inputs")
    output = _local(run / version, run)
    output.mkdir(exist_ok=False)
    for sub in ("final", "ocr", "work"):
        (output / sub).mkdir()
    env = {
        k: v for k, v in os.environ.items() if "KEY" not in k.upper() and "TOKEN" not in k.upper()
    }
    env.update(PYTHONPATH=str(snap), OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1")
    command = (
        "import pathlib,sys; import cader_mcp.sheet_workflow as w; "
        "pathlib.Path(w.__file__).resolve().relative_to(pathlib.Path(sys.argv[1])); "
        "w.run(pathlib.Path(sys.argv[2]),pathlib.Path(sys.argv[3]))"
    )

    def predict(item):
        key = item["id"]
        if (
            set(item) != {"id", "sha256"}
            or not re.fullmatch(r"B[a-f0-9]{12}", key)
            or key != "B" + item["sha256"][:12]
        ):
            raise ValueError("invalid input ID")
        source = inputs / (key + ".png")
        if digest(source) != item["sha256"]:
            raise ValueError("changed PNG")
        work = output / "work" / key
        with (output / "work" / (key + ".log")).open("xb") as log:
            subprocess.run(
                [sys.executable, "-c", command, str(snap), str(source), str(work)],
                env=env,
                stdout=log,
                stderr=subprocess.STDOUT,
                check=True,
                timeout=2700,
            )
        for sub in ("final", "ocr"):
            data = json.loads((work / sub / (key + ".json")).read_bytes())
            if data["source"] != item:
                raise ValueError("stale baseline output")
        if not (work / "final" / (key + ".dxf")).is_file():
            raise ValueError("missing DXF")
        return work

    with ThreadPoolExecutor(max_workers=1 if "p315" in versions else 2) as pool:
        for n, work in enumerate(pool.map(predict, items), 1):
            for sub in ("final", "ocr"):
                for file in (work / sub).iterdir():
                    if not file.is_file():
                        continue
                    target = output / sub / file.name
                    if target.exists() and digest(target) == digest(file):
                        continue
                    with target.open("xb") as out:
                        out.write(file.read_bytes())
            print("baseline frozen", n, flush=True)
    inventory = {
        p.relative_to(output).as_posix(): digest(p)
        for sub in ("final", "ocr")
        for p in (output / sub).iterdir()
        if p.is_file()
    }
    _write(
        output / "freeze.json",
        dict(
            manifest_sha256=report["manifest_sha256"],
            files=inventory,
            snapshot={f.name: digest(f) for f in (snap / "cader_mcp").glob("*.py")},
        ),
    )


def _verify_outputs(root, items, manifest_digest):
    """Do not open any answers until both inference runs are independently sealed."""
    for version in _versions(root):
        folder = root / version
        seal = json.loads((folder / "freeze.json").read_bytes())
        if seal["manifest_sha256"] != manifest_digest:
            raise ValueError("unbound blind output")
        inventory = {
            p.relative_to(folder).as_posix(): digest(p)
            for sub in ("final", "ocr")
            for p in (folder / sub).iterdir()
            if p.is_file()
        }
        if inventory != seal["files"]:
            raise ValueError("changed frozen output")
        for item in items:
            key = item["id"]
            if not re.fullmatch("B[0-9a-f]{12}", key) or key != "B" + item["sha256"][:12]:
                raise ValueError("invalid blind sheet")
            required = {
                f"final/{key}" + ext
                for ext in (
                    ".dxf",
                    ".json",
                    ".cad.json",
                    ".metrics.json",
                    ".semantic.json",
                    ".graph.json",
                )
            }
            required.add(f"ocr/{key}.json")
            if not required <= inventory.keys():
                raise ValueError("incomplete frozen output")
            for sub, suffix in (("final", ".cad.json"), ("final", ".json"), ("ocr", ".json")):
                if json.loads((folder / sub / (key + suffix)).read_bytes())["source"] != item:
                    raise ValueError("wrong input")


def _verify_membership(root):
    bench = root / "benchmark"
    manifest = bench / "inputs/manifest.jsonl"
    items = load_rows(manifest)
    summary = json.loads((bench / "summary.json").read_bytes())
    if (
        not 1 <= len(items) == summary["count"] <= LIMIT
        or digest(manifest) != summary["manifest_sha256"]
        or len({i["id"] for i in items}) != len(items)
    ):
        raise ValueError("changed cohort")
    _verify_outputs(root, items, summary["manifest_sha256"])
    cases = load_rows(bench / "cases.jsonl")
    if (
        digest(bench / "cases.jsonl") != summary["cases_sha256"]
        or len({c["family"] for c in cases}) != len(items)
        or {p.name for p in (bench / "inputs").iterdir()}
        != {"manifest.jsonl", *(i["id"] + ".png" for i in items)}
    ):
        raise ValueError("changed blind membership")
    for case, item in zip(cases, items, strict=True):
        name = item["id"] + ".json"
        if (
            case["id"] != item["id"]
            or case["category"] != "blind"
            or case["row"]["png_sha256"] != item["sha256"]
            or digest(bench / "inputs" / (item["id"] + ".png")) != item["sha256"]
            or digest(bench / "reference" / name) != case["answer_sha256"]
        ):
            raise ValueError("changed frozen artifact")
        ref = json.loads((bench / "reference" / name).read_bytes())
        if (
            not ref["support"] >= 0.90
            or ref["probes"] < 210
            or not 0 <= ref["registration_delta"] <= 4
            or len(ref["labels"]) < 10
            or len(ref["segments"]) < 60
            or any(
                not 0 <= k < len(ref["segments"])
                for group in ref["symbol_groups"]
                for instance in group
                for k in instance
            )
        ):
            raise ValueError("invalid blind reference")
    return items


def score(*, unseal=False, run=RUN):
    """Use P1's scoring functions without changing its fixed 50-case membership guard."""
    if not unseal:
        raise ValueError("explicit unsealing required")
    from .sheet_benchmark import verify_vectors
    from .sheet_diagnostics import diagnose
    from .sheet_review import labels

    root = _local(run, run)
    items = _verify_membership(root)
    totals = {}
    reports = {}
    for version in _versions(root):
        out = root / version / "final"
        details = {}
        counts = defaultdict(Counter)
        for item in items:
            key = item["id"]
            ref = json.loads((root / "benchmark/reference" / (key + ".json")).read_bytes())
            cad = json.loads((out / (key + ".cad.json")).read_bytes())
            sheet = json.loads((out / (key + ".json")).read_bytes())
            proposals = json.loads((root / version / "ocr" / (key + ".json")).read_bytes())
            rows = [e for e in cad["entities"] if e["type"] in ("TEXT", "MTEXT")]
            _, vectors = verify_vectors((out, key, ref))
            metrics = json.loads((out / (key + ".metrics.json")).read_bytes())
            if metrics.pop("id") != key:
                raise ValueError("wrong blind metrics")
            layers = metrics.pop("layers")
            review = labels(ref, rows, sheet.get("frames", []))
            diag = diagnose(ref, rows, cad["label_targets"], proposals)
            if diag["strict"] != review["oriented_matched"]:
                raise ValueError("inconsistent strict scores")
            details[key] = dict(
                verify={**metrics, **vectors, **layers}, review=review, diagnostics=diag
            )
            for name, result in details[key].items():
                counts[name].update(result)
        totals[version] = dict(counts)
        reports[version] = dict(totals=totals[version], details=details)
    if _verify_membership(root) != items:
        raise ValueError("cohort changed during scoring")
    _write(root / "scores.json", reports)
    return totals


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--authorize-write", action="store_true")
    args = parser.parse_args()
    try:
        states = convert_batch(args.manifest, authorize=args.authorize_write)
    except (OSError, ValueError, KeyError, TypeError):
        parser.error("invalid private manifest, snapshot or source")
    if states.total() != states["converted"]:
        raise SystemExit("some conversions incomplete; inspect private receipts")


if __name__ == "__main__":
    main()
