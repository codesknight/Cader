"""P3.1 local multi-scale samples and leave-one-project-family-out evaluation."""

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from .drawing_priors import Matcher, load_prior


def render(edges, size, step):
    a = step * np.pi / 4
    c, s = np.cos(a), np.sin(a)
    xy = np.asarray(edges) @ np.array([[c, s], [s, -c]])
    span = np.ptp(xy.reshape(-1, 2), axis=0)
    xy = (xy - xy.min((0, 1)) - span / 2) * size / span.max() + 56
    im = Image.new("L", (112, 112))
    draw = ImageDraw.Draw(im)
    for segment in xy.round().astype(int):
        draw.line(segment.flatten().tolist(), fill=1, width=1 if size <= 32 else 2)
    return np.asarray(im)


def prepare(root, index, cache, folder, out):
    from .compile_drawing_priors import build
    from .corpus_benchmark import checked, load_rows
    from .corpus_layers import audited, vectors

    model = build(index, cache, folder, True)
    pool = {m["id"]: (m, r) for m, r in audited(index, cache, folder)}
    sheets = {s["id"]: s for s in load_rows(folder / "layers/sheets.jsonl")}
    rows = load_rows(folder / "dataset/symbols.jsonl")
    out.mkdir(parents=True, exist_ok=False)
    by_source = defaultdict(list)
    origins = []
    for i, row in enumerate(rows):
        all_families = set()
        registered = set()
        for example in row["examples"]:
            key = example["source"]
            family = pool[key][0]["family"]
            all_families.add(family)
            if (example["support"] or 0) >= 0.9:
                registered.add(family)
                by_source[key].append((i, example["block"]["range"]))
        origins.append(dict(families=sorted(all_families), registered=sorted(registered)))
    sizes = [24, 48, 84]
    samples = np.array(
        [[[render(t["edges"], s, k) for k in range(8)] for s in sizes] for t in model["templates"]]
    )
    np.savez_compressed(out / "views.npz", ink=samples, sizes=sizes, degrees=np.arange(8) * 45)
    cases = []
    for key, records in by_source.items():
        meta, row = pool[key]
        with Image.open(BytesIO(checked(root.resolve(), row, "png"))) as image:
            gray = np.asarray(image.convert("L"))
        scale, x, y = sheets[key]["transform"]
        lines = np.asarray(vectors(folder, meta)["lines"]) * [scale, -scale] + [x, y]
        for index, (start, end) in records:
            points = lines[start:end].reshape(-1, 2)
            a, b = points.min(0).round().astype(int) - 4
            c, d = points.max(0).round().astype(int) + 5
            if (
                a < 0
                or b < 0
                or c > gray.shape[1]
                or d > gray.shape[0]
                or max(c - a, d - b) > 480
                or min(c - a, d - b) < 16
            ):
                continue
            crop = gray[b:d, a:c]
            Image.fromarray(crop).save(out / f"{len(cases)}.png")
            cases.append(
                dict(
                    template=index,
                    family=meta["family"],
                    sha256=hashlib.sha256(crop.tobytes()).hexdigest(),
                )
            )
    (out / "manifest.json").write_text(
        json.dumps(dict(templates=model["templates"], origins=origins, cases=cases)),
        encoding="utf-8",
    )
    print(
        json.dumps(
            dict(
                views=int(np.prod(samples.shape[:3])),
                cases=len(cases),
                families=len(set(f for o in origins for f in o["families"])),
            )
        )
    )


def held_out(templates, origins, family):
    result = []
    for t, o in zip(templates, origins, strict=True):
        if set(o["families"]) - {family}:
            basis = "registered" if set(o["registered"]) - {family} else "vector"
            result.append(dict(t, basis=basis))
    return result


def attached(ink):
    """Synthetic horizontal lead from the nearest leftmost stroke to the edge."""
    y, x = np.nonzero(ink)
    row = int(y[x.argmin()])
    copy = ink.copy()
    copy[row, : x.min()] = 1
    return copy


def evaluate(folder):
    model, _ = load_prior()
    manifest = json.loads((folder / "manifest.json").read_bytes())
    templates = manifest["templates"]
    if model["version"] != 2 or templates != model["templates"]:
        raise ValueError("wrong asset")
    groups = defaultdict(list)
    for i, case in enumerate(manifest["cases"]):
        groups[case["family"]].append((i, case))
    totals = Counter(families=len(groups))
    full = Matcher(model)
    old = Matcher(
        dict(model, version=1, templates=[t for t in templates if t["basis"] == "registered"])
    )
    proposals = []
    for family, cases in groups.items():
        training = held_out(templates, manifest["origins"], family)
        fold = dict(model, templates=training)
        matcher = Matcher(fold)
        fold_id = hashlib.sha256(
            json.dumps(fold, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
        baseline = Matcher(
            dict(model, version=1, templates=[t for t in training if t["basis"] == "registered"])
        )
        found = False
        for i, case in cases:
            with Image.open(folder / f"{i}.png") as crop:
                raw = np.asarray(crop)
            if hashlib.sha256(raw.tobytes()).hexdigest() != case["sha256"]:
                raise ValueError("changed crop")
            target = templates[case["template"]]
            shared = any(t["edges"] == target["edges"] for t in training)
            totals["crops"] += 1
            totals["shared"] += shared
            for key, m in [
                ("p3_full", old),
                ("full", full),
                ("p3_holdout", baseline),
                ("holdout", matcher),
            ]:
                hint = m.match(raw < 166, (0, 0))
                if not hint:
                    continue
                totals[key + "_returned"] += 1
                if hint["category"] != target["category"]:
                    totals[key + "_conflicts"] += 1
                    continue
                totals[key + "_category"] += 1
                totals[key + "_shapes"] += int(bool(hint["shapes"]))
                if key == "holdout":
                    found = True
                    totals["unseen_prototype_hits"] += int(not shared)
                    totals["unseen_prototype_shapes"] += int(not shared and bool(hint["shapes"]))
                    if hint["shapes"]:
                        proposals.append(
                            dict(case=i, shared=shared, hint=dict(hint, asset_sha256=fold_id))
                        )
        totals["families_with_hit"] += int(found)
    views = np.load(folder / "views.npz", allow_pickle=False)["ink"]
    for i, images in enumerate(views):
        for ink in images.reshape(-1, 112, 112):
            for name, image in [("rendered", ink), ("attached", attached(ink))]:
                totals[name] += 1
                hint = full.match(image, (0, 0))
                if hint:
                    totals[name + "_returned"] += 1
                    totals[name + "_correct"] += hint["category"] == templates[i]["category"]
    (folder / "holdout-proposals.json").write_text(json.dumps(proposals), encoding="utf-8")
    print(json.dumps(totals, indent=2))


def preflight(folder, output):
    """Feed the same cases to the real TS proposal compiler and Python support worker."""
    import subprocess

    import cv2

    from .source_geometry_fidelity import geometry_fidelity

    output.mkdir(parents=True, exist_ok=False)
    manifest = json.loads((folder / "manifest.json").read_bytes())
    records = json.loads((folder / "holdout-proposals.json").read_bytes())
    jobs = []
    for i, record in enumerate(records):
        case = record["case"]
        if type(case) is not int or not 0 <= case < len(manifest["cases"]):
            raise ValueError("invalid case")
        with Image.open(folder / f"{case}.png") as image:
            crop = np.asarray(image)
        if hashlib.sha256(crop.tobytes()).hexdigest() != manifest["cases"][case]["sha256"]:
            raise ValueError("changed crop")
        h, w = crop.shape
        # Reserve the required image margin outside the unchanged query.
        raw = cv2.imencode(".png", np.pad(crop, 16, constant_values=255))[1].tobytes()
        (output / f"{i}.png").write_bytes(raw)
        hint = record["hint"]
        shapes = list(hint["lead_shapes"])
        for place in [hint, *hint["copies"]]:
            place["bounds"] = [n + 16 for n in place["bounds"]]
            shapes.extend(place["shapes"])
        for shape in shapes:
            for key in ("start", "end", "center"):
                if key in shape:
                    shape[key] = [round(n + 16, 3) for n in shape[key]]
        source = dict(sha256=hashlib.sha256(raw).hexdigest(), width=w + 32, height=h + 32)
        jobs.append(dict(source=source, bounds=[16, 16, w + 16, h + 16], hint=hint))
    process = subprocess.run(
        ["node", "benchmark/compile-symbol-transfer.mjs"],
        input=json.dumps(jobs),
        text=True,
        stdout=subprocess.PIPE,
        check=True,
    )
    totals = Counter(cases=len(jobs))
    compiled = json.loads(process.stdout)
    combined = [
        dict(
            req=dict(
                source=j["source"], bounds=j["bounds"], items=p["combined"], ports=[], outside=[]
            ),
            hint=j["hint"],
        )
        for j, p in zip(jobs, compiled, strict=True)
    ]
    (output / "paths.json").write_text(json.dumps(combined), encoding="utf-8")
    supported = []
    for i, (job, paths) in enumerate(zip(jobs, compiled, strict=True)):
        for mode in ("body", "combined"):
            req = dict(
                source=job["source"], bounds=job["bounds"], items=paths[mode], ports=[], outside=[]
            )
            report = geometry_fidelity(output / f"{i}.png", req)
            if report["geometry_supported"]:
                totals[mode] += 1
                if mode == "combined":
                    kind = "shared" if records[i]["shared"] else "novel"
                    totals[kind] += 1
                    supported.append(dict(i=i, kind=kind, req=req, hint=job["hint"]))
    (output / "supported.json").write_text(json.dumps(supported), encoding="utf-8")
    print(json.dumps(totals))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--prepare", nargs=4, type=Path, metavar=("ROOT", "INDEX", "CACHE", "P2"))
    modes.add_argument("--preflight", type=Path)
    args = parser.parse_args()
    if args.prepare:
        prepare(*args.prepare, args.folder)
    elif args.preflight:
        preflight(args.folder, args.preflight)
    else:
        evaluate(args.folder)
