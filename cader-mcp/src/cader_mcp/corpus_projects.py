"""Offline project metadata checks and a sealed raster holdout for P314."""

from __future__ import annotations

import hashlib
import hmac
import json
import re
import secrets
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

from . import corpus_blind as base

RUN = base.NEW_RUN
OLD = base.RUN
P0 = base.P0
P1 = base.P1
UNIT = re.compile(r"设计.{0,13}(?:院|公司|所|中心)|勘察.{0,10}院")
PROJECT = re.compile(
    r"工程|项目|变电站|厂房|公寓|小区|大厦|综合楼|住宅楼|配电房|开闭所|厂区|车间|办公楼"
)
PREFIX = re.compile(
    r"^(?:工程名称|项目名称|设计单位|设计院名称|建设项目|建设单位|委托单位|子项名称|图名|工程名)"
)
FORMAT = re.compile(r"\\[fFHQWACT][^;]*;|\\[PLlOo]|%%[uUoO]|[{}]")
UNICODE = re.compile(r"\\U\+([0-9A-Fa-f]{4})")


def _normalize(text):
    text = UNICODE.sub(lambda m: chr(int(m[1], 16)), text)
    text = FORMAT.sub("", text)
    text = re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", text)).casefold()
    return PREFIX.sub("", text)


def _identity(secret, value):
    return hmac.new(secret, value.encode("utf8", "replace"), hashlib.sha256).hexdigest()


def _text_values(raw):
    """Conservative historical exclusion scan over ASCII DXF text records."""
    if raw.startswith(b"AutoCAD Binary DXF"):
        raise ValueError("binary DXF requires separate screening")
    header = raw[:4096]
    unicode_dxf = any(version in header for version in (b"AC1021", b"AC1024", b"AC1027", b"AC1032"))
    codec = "utf8" if unicode_dxf else "gbk"
    line = b"\r\n" if b"\r\n" in header else b"\n"
    marker = b"\n  0" + line
    if marker not in raw:
        marker = b"\n0" + line
    for block in raw.split(marker):
        if not block.startswith((b"TEXT", b"MTEXT", b"ATTRIB", b"ATTDEF")):
            continue
        fields = block.splitlines()
        if fields[0] not in (b"TEXT", b"MTEXT", b"ATTRIB", b"ATTDEF"):
            continue
        chunks = [
            value
            for k, value in zip(fields[1::2], fields[2::2], strict=False)
            if k.strip() in (b"1", b"3")
        ]
        if chunks:
            yield b"".join(chunks).decode(codec, errors="replace")


def _fields(values, secret):
    result = defaultdict(set)
    for text in values:
        value = _normalize(text)
        if not 5 <= len(value) <= 80:
            continue
        digest = _identity(secret, value)
        result["all"].add(digest)
        if UNIT.search(value):
            result["unit"].add(digest)
        if PROJECT.search(value):
            result["project"].add(digest)
    return result


def _prior():
    used = [
        r
        for file in ("candidate", "duplicate", "quarantine")
        for r in base.load_rows(P0 / (file + ".jsonl"))
    ]
    selected = base.load_rows(OLD / "benchmark/cases.jsonl")
    docs = base.load_rows(P0 / "sources.jsonl")
    taken = {r["row"]["source"] for r in selected}
    prior = used + [
        dict(dwg_sha256=r["sha256"], originals=[r["path"]]) for r in docs if r["sha256"] in taken
    ]
    return docs, prior


def history(root):
    """Store only private equality tokens for the earlier source text."""
    folder = base._local(RUN, RUN)
    folder.mkdir(parents=True, exist_ok=True)
    key = folder / "metadata.key"
    if not key.exists():
        with key.open("xb") as handle:
            handle.write(secrets.token_bytes(32))
    secret = key.read_bytes()
    _, rows = _prior()
    paths = {
        r["dxf_sha256"]: root / r["paths"]["dxf"][0] for r in rows if r.get("paths", {}).get("dxf")
    }
    for f in (OLD / "converted").glob("*/converted.json"):
        meta = json.loads(f.read_bytes())
        paths[meta["dxf"]] = f.parent / "source.dxf"
    for path in (OLD / "staged").glob("*/source.json"):
        data = json.loads(path.read_bytes())
        if data["dxf_sha256"] == data["source"]:
            for r in rows:
                if r["dwg_sha256"] == data["source"]:
                    paths[data["source"]] = root / r["originals"][0]
    tokens = defaultdict(set)
    counts = Counter()
    for sig, file in paths.items():
        data = file.read_bytes()
        if base.sha(data) != sig:
            raise ValueError("changed historical source")
        info = _fields(_text_values(data), secret)
        for k, v in info.items():
            tokens[k].update(v)
            counts[k] += int(bool(v))
        counts["documents"] += 1
    base._write(
        folder / "titles.json",
        dict(tokens={k: sorted(v) for k, v in tokens.items()}, counts=counts),
    )
    return counts


def _selected_sources():
    docs, prior = _prior()
    dead = {
        key for file in OLD.glob("batch*.json") for key in json.loads(file.read_bytes())["drawings"]
    }
    return {r["sha256"]: r for r in base._fresh(docs, prior) if r["sha256"] not in dead}


def _pictures():
    import numpy as np

    with np.load(P1 / "features.npz", allow_pickle=False) as data:
        if data["index"].item() != base.digest(P0 / "candidate.jsonl"):
            raise ValueError("changed P0 fingerprints")
        images = list(data["images"])
        points = list(data["geometry"])
    for folder in (OLD / "staged").glob("*/profiles.npz"):
        with np.load(folder, allow_pickle=False) as data:
            images.append(data["image"])
            points.append(data["geometry"])
    return np.array(images), np.array(points)


def stage(root):
    """Only source registration and duplicate screening. No OCR or inference."""
    import logging

    logging.disable(logging.CRITICAL)
    base.cv2.setNumThreads(1)
    if (RUN / "benchmark").exists():
        raise ValueError("already frozen")
    output = base._local(RUN / "staged", RUN)
    output.mkdir(parents=True, exist_ok=True)
    sources = _selected_sources()
    bank = _pictures()
    results = Counter()
    for receipt in sorted((RUN / "converted").glob("*/converted.json")):
        sig = receipt.parent.name
        if (output / sig / "source.json").exists() or (output / (sig + ".json")).exists():
            continue
        row = sources[sig]
        base._original(root, row)
        file = receipt.parent / "source.dxf"
        meta = json.loads(receipt.read_bytes())
        if meta != {"source": sig, "dxf": base.digest(file)}:
            raise ValueError("changed conversion")
        try:
            base._stage(output / sig, row, file, bank)
            state = "admissible"
        except (
            ValueError,
            base.ezdxf.DXFError,
            LookupError,
            ArithmeticError,
            TypeError,
            RuntimeError,
        ) as exc:
            state = str(exc) if re.fullmatch("[a-z_]{1,40}", str(exc)) else type(exc).__name__
            base._write(output / (sig + ".json"), dict(status=state))
        results[state] += 1
    return results


FIRM = re.compile(
    r"[\u4e00-\u9fff]{2,18}设计(?:咨询|研究)?(?:院|所|公司|有限公司|院有限公司|院工程有限公司)"
)
JOB = re.compile(r"[\u4e00-\u9fff0-9a-z]{3,25}(?:工程|项目|变电站|住宅楼)")
FORBID = re.compile("编号|说明|依据|设计图|图纸|合同|注意|规范|要求|本工程|本项目|施工图|工程量")


def _evidence(values, secret, seen):
    units = set()
    projects = set()
    for text in values:
        value = _normalize(text)
        token = _identity(secret, value)
        if len(value) < 7 or token in seen or FORBID.search(value):
            continue
        if FIRM.fullmatch(value):
            units.add(token)
        elif JOB.fullmatch(value):
            projects.add(token)
    return units, projects


def _visible(doc, layout):
    from ezdxf.disassemble import recursive_decompose

    layers = {layer.dxf.name for layer in doc.layers if layer.is_on() and not layer.is_frozen()}
    entities = [e for e in layout if e.dxf.layer in layers and not e.dxf.get("invisible", 0)]
    for e in recursive_decompose(entities):
        if (
            e.dxftype() in ("TEXT", "MTEXT", "ATTRIB")
            and e.dxf.layer in layers
            and not e.dxf.get("invisible", 0)
        ):
            yield e


def _page(doc, layout):
    """Export only actual paper-space primitives. No virtual viewport contents."""
    model = doc.modelspace()
    model.delete_all_entities()
    for e in list(layout):
        if e.dxftype() != "VIEWPORT":
            layout.move_to_layout(e, model)


def _frame(doc, firm, secret):
    import math

    from ezdxf import bbox
    from ezdxf.math import Matrix44

    model = doc.modelspace()
    stamps = [e for e in model.query("TEXT") if _identity(secret, _normalize(e.dxf.text)) == firm]
    if len(stamps) < 3:
        return "model"
    stamp = stamps[0]
    origin = stamp.dxf.insert
    matrix = Matrix44.chain(
        Matrix44.translate(-origin.x, -origin.y, 0),
        Matrix44.z_rotate(-math.radians(stamp.dxf.rotation)),
    )
    for e in list(model):
        try:
            e.transform(matrix)
        except (ValueError, NotImplementedError):
            raise ValueError("nontransformable_entity") from None
    frames = [bbox.extents([e]) for e in model.query("LWPOLYLINE") if 4 <= len(e) <= 5]
    frames = [
        s
        for s in frames
        if s.has_data
        and s.extmin.x < 0 < s.extmax.x
        and s.extmin.y < 0 < s.extmax.y
        and 1.39 < s.size.x / s.size.y < 1.44
    ]
    if not frames:
        raise ValueError("missing_frame")
    frame = max(frames, key=lambda s: s.size.x)
    # Use the second repeated sheet following the cover and introductory pages.
    left = frame.extmin.x + 2 * frame.size.x
    bottom = frame.extmin.y
    cache = bbox.Cache()
    slack = min(frame.size.x, frame.size.y) * 0.0002
    for e in list(model):
        # The default display font can extend past a CAD title cell. Selection uses
        # the original anchor, leaving the measured text intact for rendering.
        if e.dxftype() == "TEXT":
            anchor = e.get_placement()[1]
            if (
                left <= anchor.x < left + frame.size.x
                and bottom <= anchor.y < bottom + frame.size.y
            ):
                continue
        bb = bbox.extents([e], fast=True, cache=cache)
        if (
            not bb.has_data
            or bb.extmin.x < left - slack
            or bb.extmax.x > left + frame.size.x + slack
            or bb.extmin.y < bottom - slack
            or bb.extmax.y > bottom + frame.size.y + slack
        ):
            model.delete_entity(e)
    return "rotated_frame"


def _reference(doc, png, transform):
    import numpy as np

    from .corpus_benchmark import pieces, projected

    layers = {layer.dxf.name for layer in doc.layers if layer.is_on() and not layer.is_frozen()}
    model = doc.modelspace()
    ink = np.asarray(base.raster(png))
    h, w = ink.shape
    labels = []
    segments = []
    for e in model:
        if e.dxf.layer not in layers or e.dxf.get("invisible", 0):
            continue
        segments.extend(pieces(e))
        if e.dxftype() == "TEXT" and e.dxf.text.strip():
            align, anchor, _ = e.get_placement()
            x, y = projected(list(anchor)[:2], transform)
            if 0 <= x < w and 0 <= y < h and e.dxf.height * transform[0] >= 10:
                labels.append(
                    dict(
                        value=e.dxf.text,
                        anchor=list(anchor)[:2],
                        height=e.dxf.height,
                        rotation=e.dxf.rotation % 360,
                        alignment=align.name,
                    )
                )
    if len(segments) < 60 or len(labels) < 10:
        raise ValueError("few_entities")
    xy = projected(segments, transform)
    keep = np.linalg.norm(xy[:, 0] - xy[:, 1], axis=1) >= 15
    xy = xy[keep]
    samples = xy[:, 0:1] + np.diff(xy, axis=1) * np.linspace(0.12, 0.88, 7)[None, :, None]
    x, y = np.rint(samples).astype(int).transpose(2, 0, 1)
    hit = np.zeros_like(x, dtype=bool)
    for offset in range(-3, 4):
        hit |= ink[y.clip(0, h - 1), (x + offset).clip(0, w - 1)] > 100
        hit |= ink[(y + offset).clip(0, h - 1), x.clip(0, w - 1)] > 100
    hit &= (x >= 0) & (x < w) & (y >= 0) & (y < h)
    selected = np.asarray(segments)[keep][hit.all(axis=1)]
    if len(selected) < 60 or hit[1::2].size < 210 or hit[1::2].mean() < 0.90:
        raise ValueError("insufficient_support")
    return dict(
        labels=labels,
        segments=selected.tolist(),
        symbol_groups=[],
        pixels=[w, h],
        transform=transform,
        support=float(hit[1::2].mean()),
        probes=hit[1::2].size,
        projection="exact",
        registration_delta=0,
    )


def match_sources():
    import logging

    import numpy as np

    logging.disable(logging.CRITICAL)
    base.cv2.setNumThreads(1)
    if (RUN / "benchmark").exists():
        raise ValueError("already frozen")
    secret = (RUN / "metadata.key").read_bytes()
    seen = set(json.loads((RUN / "titles.json").read_bytes())["tokens"]["all"])
    sources = _selected_sources()
    out = base._local(RUN / "eligible", RUN)
    out.mkdir(exist_ok=True)
    bank = _pictures()
    statuses = Counter()
    for path in sorted((RUN / "converted").glob("*/converted.json")):
        folder = path.parent
        target = out / folder.name
        if (target / "source.json").is_file():
            continue
        row = sources[folder.name]
        file = folder / "source.dxf"
        if json.loads(path.read_bytes()) != {"source": folder.name, "dxf": base.digest(file)}:
            raise ValueError("changed DXF")
        if not all(_evidence(_text_values(file.read_bytes()), secret, seen)):
            statuses["no_new_pair"] += 1
            continue
        try:
            doc = base.ezdxf.readfile(file)
            for layout in doc.layouts:
                units, jobs = _evidence((e.dxf.text for e in _visible(doc, layout)), secret, seen)
                if units and jobs:
                    break
            else:
                raise ValueError("not_instantiated")
            if layout.name != "Model":
                _page(doc, layout)
                mode = "paper_layer"
            else:
                mode = _frame(doc, sorted(units)[0], secret)
            units, jobs = _evidence(
                (e.dxf.text for e in _visible(doc, doc.modelspace())), secret, seen
            )
            if not units or not jobs:
                raise ValueError("unconfirmed_crop")
            png, transform = base.render(doc)
            ref = _reference(doc, png, transform)
            pair = base.profiles(
                doc.modelspace(), png, frame=ref if mode == "rotated_frame" else None
            )
            if base._similar(pair, bank):
                raise ValueError("old_similarity")
            target.mkdir(exist_ok=False)
            (target / "input.png").write_bytes(png)
            base._write(target / "reference.json", ref)
            np.savez(target / "profiles.npz", image=pair[0], geometry=pair[1])
            base._write(
                target / "source.json",
                dict(
                    source=row["sha256"],
                    family=row["family"],
                    dxf_sha256=base.digest(file),
                    png_sha256=base.sha(png),
                    mode=mode,
                    units=sorted(units),
                    projects=sorted(jobs),
                    answer_sha256=base.digest(target / "reference.json"),
                    features_sha256=base.digest(target / "profiles.npz"),
                ),
            )
            statuses[mode] += 1
        except (
            ValueError,
            base.ezdxf.DXFError,
            LookupError,
            ArithmeticError,
            TypeError,
            RuntimeError,
        ) as exc:
            statuses[
                str(exc) if re.fullmatch("[a-z_]{1,40}", str(exc)) else type(exc).__name__
            ] += 1
    return statuses


def _project_key(row):
    return base.sha(Path(row["path"]).parent.as_posix().casefold().encode())


def _choose(rows):
    units = set()
    jobs = set()
    for row, data, folder in base._admitted(rows, RUN / "eligible", project_key=_project_key):
        if units.intersection(data["units"]) or jobs.intersection(data["projects"]):
            continue
        units.update(data["units"])
        jobs.update(data["projects"])
        yield row, data, folder


def freeze(root):
    choices = list(_choose([v for _, v in sorted(_selected_sources().items())]))
    return _freeze_chosen(root, choices, RUN, OLD)


def _freeze_chosen(root, choices, run, prior):
    if not choices:
        raise ValueError("no independent sources")
    bench = base._local(run / "benchmark", run)
    bench.mkdir(exist_ok=False)
    inputs = bench / "inputs"
    truth = bench / "reference"
    inputs.mkdir()
    truth.mkdir()
    with (
        (inputs / "manifest.jsonl").open("x") as public,
        (bench / "cases.jsonl").open("x") as private,
    ):
        for row, data, folder in choices:
            base._original(root, row)
            key = "B" + data["png_sha256"][:12]
            with (inputs / (key + ".png")).open("xb") as out:
                out.write((folder / "input.png").read_bytes())
            with (truth / (key + ".json")).open("xb") as out:
                out.write((folder / "reference.json").read_bytes())
            base.save_line(public, dict(id=key, sha256=data["png_sha256"]))
            base.save_line(
                private,
                dict(
                    id=key,
                    category="blind",
                    family=_project_key(row),
                    row=data,
                    answer_sha256=data["answer_sha256"],
                ),
            )
    report = dict(
        count=len(choices),
        cases_sha256=base.digest(bench / "cases.jsonl"),
        manifest_sha256=base.digest(inputs / "manifest.jsonl"),
        titles_sha256=base.digest(run / "titles.json"),
        prior_sha256=base.digest(prior / "benchmark/summary.json"),
    )
    base._write(bench / "summary.json", report)
    return report


def run(version="p313", *, snapshot=None, degraded=False):
    if version == "p313":
        folder = RUN.parent / "baseline"
        data = json.loads((folder / "identity.json").read_bytes())
        if not data["revision"].startswith("0b1628b") or any(
            base.digest(folder / k) != v for k, v in data["files"].items()
        ):
            raise ValueError("P313 snapshot changed")
    if version == "p314" and snapshot is None:
        snapshot = RUN.parent / "current" / "cader-mcp" / "src"
    return base.baseline(version, snapshot=snapshot, run=RUN / "degraded" if degraded else RUN)


def score(*, unseal=False, run=RUN):
    if not unseal:
        raise ValueError("explicit unsealing required")
    roots = {"clean": run, "degraded": run / "degraded"}
    for root in roots.values():
        manifest = root / "benchmark/inputs/manifest.jsonl"
        base._verify_outputs(root, base.load_rows(manifest), base.digest(manifest))
    for root in roots.values():
        base._verify_membership(root)
    return {name: base.score(unseal=True, run=root) for name, root in roots.items()}


def degrade(png):
    """A registered readability stress case. Preserve page dimensions and origin."""
    import cv2
    import numpy as np

    gray = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_GRAYSCALE)
    if gray is None or gray.size > 64_000_000 or min(gray.shape) < 8:
        raise ValueError("invalid source pixels")
    h, w = gray.shape
    small = cv2.resize(gray, (round(w * 0.60), round(h * 0.60)), interpolation=cv2.INTER_AREA)
    ok, jpeg = cv2.imencode(".jpg", small, [cv2.IMWRITE_JPEG_QUALITY, 65])
    if not ok:
        raise ValueError("JPEG encoding failed")
    result = cv2.resize(cv2.imdecode(jpeg, 0), (w, h), interpolation=cv2.INTER_LINEAR)
    ok, data = cv2.imencode(".png", result)
    if not ok:
        raise ValueError("PNG encoding failed")
    return data.tobytes()


def freeze_stress(run=RUN):
    clean = run / "benchmark"
    info = json.loads((clean / "summary.json").read_bytes())
    if (
        base.digest(clean / "cases.jsonl") != info["cases_sha256"]
        or base.digest(clean / "inputs/manifest.jsonl") != info["manifest_sha256"]
    ):
        raise ValueError("changed clear source")
    bench = base._local(run / "degraded/benchmark", run)
    bench.mkdir(parents=True, exist_ok=False)
    inputs = bench / "inputs"
    truth = bench / "reference"
    inputs.mkdir()
    truth.mkdir()
    items = base.load_rows(clean / "inputs/manifest.jsonl")
    with (
        (inputs / "manifest.jsonl").open("x") as public,
        (bench / "cases.jsonl").open("x") as private,
    ):
        for case, item in zip(base.load_rows(clean / "cases.jsonl"), items, strict=True):
            old = case["id"]
            data = (clean / "inputs" / (old + ".png")).read_bytes()
            keydata = (clean / "reference" / (old + ".json")).read_bytes()
            if (
                item != {"id": old, "sha256": base.sha(data)}
                or base.sha(keydata) != case["answer_sha256"]
            ):
                raise ValueError("changed source")
            png = degrade(data)
            sig = base.sha(png)
            key = "B" + sig[:12]
            with (inputs / (key + ".png")).open("xb") as out:
                out.write(png)
            with (truth / (key + ".json")).open("xb") as out:
                out.write(keydata)
            case["id"] = key
            case["row"].update(clean=old, png_sha256=sig)
            base.save_line(private, case)
            base.save_line(public, dict(id=key, sha256=sig))
    base._write(
        bench / "summary.json",
        dict(
            count=len(items),
            cases_sha256=base.digest(bench / "cases.jsonl"),
            manifest_sha256=base.digest(inputs / "manifest.jsonl"),
            source_manifest=info["manifest_sha256"],
            scale=0.6,
            jpeg_quality=65,
        ),
    )
