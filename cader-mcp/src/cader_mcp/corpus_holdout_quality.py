"""Aligned clean/degraded sheets, with one independent source per pair."""

import json
import shutil

import cv2
import numpy as np

from . import corpus_blind as base

QUALITY = "0.6-area-jpeg72-cubic"


def degrade(raw):
    """Enforce a deterministic loss of effective resolution with identical anchor coordinates."""
    image = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_GRAYSCALE)
    if image is None or min(image.shape) < 32:
        raise ValueError("invalid clean raster")
    height, width = image.shape
    small = cv2.resize(
        image, (round(width * 0.6), round(height * 0.6)), interpolation=cv2.INTER_AREA
    )
    ok, jpeg = cv2.imencode(".jpg", small, [cv2.IMWRITE_JPEG_QUALITY, 72])
    if not ok:
        raise ValueError("failed quality conversion")
    restored = cv2.resize(cv2.imdecode(jpeg, 0), (width, height), interpolation=cv2.INTER_CUBIC)
    ok, png = cv2.imencode(".png", restored)
    if not ok or np.array_equal(image, restored):
        raise ValueError("missing paired perturbation")
    return png.tobytes()


def _inventory(root):
    lock = root / "source-freeze.json"
    claim = json.loads(lock.read_bytes())
    files = {
        p.relative_to(root).as_posix(): base.digest(p)
        for p in (root / "eligible").glob("*/*")
        if p.is_file()
    }
    if files != claim["files"] or claim["quality"] != QUALITY:
        raise ValueError("changed source inventory")
    return base.digest(lock)


def freeze_quality():
    from . import corpus_holdout as h

    main = h._root(h.P319)
    lock = _inventory(main)
    selected = []
    seen = set()
    pairs = []
    for file in sorted((main / "eligible").glob("*/source.json")):
        row = json.loads(file.read_bytes())
        source = file.parent
        keys = h._keyset(row)
        if (
            not (row["frame"]["units"] or row["frame"]["project"])
            or row["source"] != source.name
            or keys & seen
            or base.digest(source / "input.png") != row["png_sha256"]
            or base.digest(source / "reference.json") != row["answer_sha256"]
            or base.digest(source / "profiles.npz") != row["features_sha256"]
        ):
            raise ValueError("wrong or duplicate source")
        with np.load(source / "profiles.npz", allow_pickle=False) as data:
            pair = data["image"], data["geometry"]
        if any(base._similar(pair, prior) for prior in pairs):
            raise ValueError("similar sources")
        pairs.append(pair)
        seen.update(keys)
        selected.append((source, row))
    if not 1 <= len(selected) <= h.MAX_CASES:
        raise ValueError("quality count")
    groups = []
    for supplement in (False, True):
        root = h._scope(supplement, h.P319)
        bench = root / "benchmark"
        bench.mkdir(parents=True, exist_ok=False)
        inputs = bench / "inputs"
        truth = bench / "reference"
        inputs.mkdir()
        truth.mkdir()
        with (
            (inputs / "manifest.jsonl").open("x") as public,
            (bench / "cases.jsonl").open("x") as private,
        ):
            for source, row in selected:
                png = (source / "input.png").read_bytes()
                if supplement:
                    png = degrade(png)
                sig = base.sha(png)
                key = "B" + sig[:12]
                (inputs / (key + ".png")).write_bytes(png)
                shutil.copyfile(source / "reference.json", truth / (key + ".json"))
                base.save_line(public, dict(id=key, sha256=sig))
                base.save_line(
                    private,
                    dict(
                        id=key,
                        category="blind",
                        family=row["family"],
                        row=dict(row, png_sha256=sig, clean_sha256=row["png_sha256"]),
                        answer_sha256=row["answer_sha256"],
                    ),
                )
        report = dict(
            count=len(selected),
            manifest_sha256=base.digest(inputs / "manifest.jsonl"),
            cases_sha256=base.digest(bench / "cases.jsonl"),
            baseline=base.digest(main / "baseline/identity.json"),
            prior=base.digest((main if supplement else h.P319.previous) / "benchmark/summary.json"),
            inventory=lock,
            quality=QUALITY if supplement else "clean",
        )
        base._write(bench / "summary.json", report)
        groups.append(report)
    return groups


def _verify_pair(clean, degraded, clean_png, degraded_png):
    a, b = clean["row"], degraded["row"]
    if (
        a != {**b, "png_sha256": b["clean_sha256"]}
        or a["clean_sha256"] != base.sha(clean_png)
        or b["png_sha256"] != base.sha(degraded_png)
        or degraded_png != degrade(clean_png)
        or clean["answer_sha256"] != degraded["answer_sha256"]
    ):
        raise ValueError("invalid image quality pairing")


def _check_frame(doc, row, secret, seen):
    from . import corpus_holdout as h
    from .corpus_holdout_frames import office_frames

    frame = row["frame"]
    projects, units = h._titles(doc, secret, seen)
    if frame.get("border") == "full":
        if len(units) < 3 or {k for k, _, _ in units} != set(frame["units"]) or frame["project"]:
            raise ValueError("missing repeated office evidence")
        return
    choices = office_frames(doc, projects, units) or h._frames(doc, projects, units)
    if frame not in choices:
        raise ValueError("changed title evidence")
    h._crop(doc, frame)
    projects, units = h._titles(doc, secret, seen)
    if not set(frame["units"]) <= {k for k, _, _ in units} or (
        frame["project"] and frame["project"] not in {k for k, _, _ in projects}
    ):
        raise ValueError("title no longer visible")


def verify_quality():
    """Post-freeze check. Only the two perturbations of one source may share truth."""
    from . import corpus_holdout as h
    from .corpus_holdout_frames import office_history

    main = h._root(h.P319)
    extra = h._scope(True, h.P319)
    lock = _inventory(main)
    cases = []
    for root, quality in ((main, "clean"), (extra, QUALITY)):
        info = json.loads((root / "benchmark/summary.json").read_bytes())
        if info["inventory"] != lock or info["quality"] != quality:
            raise ValueError("changed paired cohort")
        cases.append(base.load_rows(root / "benchmark/cases.jsonl"))
    secret, seen, sources, (images, geometry) = office_history(include_p318=True)
    for a, b in zip(*cases, strict=True):
        _verify_pair(
            a,
            b,
            (main / "benchmark/inputs" / (a["id"] + ".png")).read_bytes(),
            (extra / "benchmark/inputs" / (b["id"] + ".png")).read_bytes(),
        )
        row = a["row"]
        sig = row["source"]
        if sig not in sources or sources[sig]["family"] != row["family"] or h._keyset(row) & seen:
            raise ValueError("reused historical source")
        dxf = h._source(sig)
        folder = main / "eligible" / sig
        profile = folder / "profiles.npz"
        candidate = json.loads((folder / "source.json").read_bytes())
        if (
            row != {**candidate, "clean_sha256": candidate["png_sha256"]}
            or base.digest(profile) != row["features_sha256"]
            or base.digest(dxf) != row["dxf_sha256"]
        ):
            raise ValueError("changed source record")
        with np.load(profile, allow_pickle=False) as data:
            pair = data["image"], data["geometry"]
            if base._similar(pair, (images, geometry)):
                raise ValueError("near duplicate")
            images = np.vstack((images, pair[0]))
            geometry = np.vstack((geometry, pair[1]))
        doc = base.ezdxf.readfile(dxf)
        if any(b.block.is_xref for b in doc.blocks):
            raise ValueError("unexpected external reference")
        _check_frame(doc, row, secret, seen)
        seen.update(h._keyset(row))
