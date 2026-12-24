"""P315 source screening and independent test preparation. No images leave the computer."""

from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from . import corpus_blind as base
from . import corpus_projects as previous

RUN = base.ORG_RUN
EARLIER = (base.RUN, base.NEW_RUN)


def sources():
    docs, seen = previous._prior()
    used = {r["row"]["source"] for r in base.load_rows(base.NEW_RUN / "benchmark/cases.jsonl")}
    attempted = {
        value
        for run in EARLIER
        for file in run.glob("batch*.json")
        for value in json.loads(file.read_bytes())["drawings"]
    }
    seen.extend(
        dict(dwg_sha256=r["sha256"], originals=[r["path"]]) for r in docs if r["sha256"] in used
    )
    protected = used | {
        c["row"]["source"] for c in base.load_rows(base.RUN / "benchmark/cases.jsonl")
    }
    locked = {base._family(Path(r["path"])) for r in docs if r["sha256"] in protected}
    blocked = {r["sha256"] for r in docs if base._family(Path(r["path"])) in locked}
    valid = {}
    for depth in (4, 5):
        for row in base._fresh(docs, seen, depth=depth):
            identity = row["sha256"]
            if (
                Path(row["path"]).suffix.lower() == ".dwg"
                and identity not in attempted
                and identity not in blocked
                and 70_000 <= row["bytes"] <= 8 * 1024**2
            ):
                valid.setdefault(identity, dict(row, tier=depth))
    return valid


def schedule(root, tier=4):
    """Rank untouched DWGs before extraction. Rotate across directories."""
    by_path = defaultdict(list)
    for row in sources().values():
        if row["tier"] != tier:
            continue
        path = Path(row["path"])
        if re.search("目录|材料清单|封面|预算|投标|备份", path.stem):
            continue
        by_path[path.parent].append(row)

    def priority(row):
        return (
            not bool(
                re.search(
                    "图纸|电气|配电|施工|工程|线路|照明|电站|控制|系统|原理", Path(row["path"]).stem
                )
            ),
            abs(row["bytes"] - 900000),
            base.sha(("P315-" + row["sha256"]).encode()),
        )

    selected = defaultdict(list)
    for group in by_path.values():
        for n, row in enumerate(sorted(group, key=priority)):
            selected[row["family"]].append((n, priority(row), row))
    return [
        row
        for _, _, _, row in sorted(
            (n, priority(row) if tier == 5 else (), row["family"], row)
            for group in selected.values()
            for n, (_, _, row) in enumerate(sorted(group, key=lambda v: v[:2]))
        )
    ]


def plan(root, number, size=40, tier=4):
    folder = base._local(RUN, RUN)
    if not 1 <= size <= 40 or not 1 <= number <= 10 or (folder / "benchmark").exists():
        raise ValueError("invalid plan")
    folder.mkdir(parents=True, exist_ok=True)
    queued = {
        value
        for f in folder.glob("batch*.json")
        for value in json.loads(f.read_bytes())["drawings"]
    }
    selected = []
    for row in schedule(root, tier):
        if row["sha256"] in queued:
            continue
        with (root / row["path"]).open("rb") as file:
            if file.read(6) not in (
                b"AC1014",
                b"AC1015",
                b"AC1018",
                b"AC1021",
                b"AC1024",
                b"AC1027",
                b"AC1032",
            ):
                continue
        selected.append(row)
        if len(selected) == size:
            break
    if not selected:
        raise ValueError("no eligible sources")
    base._write(
        folder / f"batch{number}.json",
        dict(root=str(root), drawings=[r["sha256"] for r in selected]),
    )
    return dict(drawings=len(selected), families=len({r["family"] for r in selected}))


def history():
    directory = base._local(RUN, RUN)
    original = base.NEW_RUN
    index = original / "titles.json"
    manifest = json.loads((original / "benchmark/summary.json").read_bytes())
    if base.digest(index) != manifest["titles_sha256"]:
        raise ValueError("changed source screen")
    secret = (original / "metadata.key").read_bytes()
    prior = json.loads(index.read_bytes())
    tokens = set(prior["tokens"]["all"])
    receipts = list((original / "converted").glob("*/converted.json"))
    for receipt in receipts:
        dxf = (receipt.parent / "source.dxf").read_bytes()
        if base.sha(dxf) != json.loads(receipt.read_bytes())["dxf"]:
            raise ValueError("changed earlier DXF")
        tokens.update(previous._fields(previous._text_values(dxf), secret)["all"])
    base._write(
        directory / "titles.json",
        dict(all=sorted(tokens), older=prior["counts"]["documents"], additional=len(receipts)),
    )


def _tokens():
    return (base.NEW_RUN / "metadata.key").read_bytes(), set(
        json.loads((RUN / "titles.json").read_bytes())["all"]
    )


FIRM = re.compile(
    r"[\u4e00-\u9fffa-z0-9]{2,25}(?:设计|规划|勘察)[\u4e00-\u9fff]{0,10}(?:公司|中心|院|所|集团)$"
)
PROJECT = re.compile(
    r"[\u4e00-\u9fffa-z0-9]{3,32}(?:工程|项目|配电站|变电站|住宅楼|综合楼|小区|办公楼|大厦|供电所|厂区|厂房)$"
)
NOISE = re.compile(
    r"本项目|本工程|设计说明|编号|图纸|工程量|规范|依据|详见|施工图|电气设计|设计要求|^工程名称$|^项目名称$"
)


def evidence(value, secret, previous_fields):
    text = previous._normalize(value)
    if not 7 <= len(text) <= 38 or NOISE.search(text):
        return
    if FIRM.fullmatch(text):
        kind = "unit"
        key = re.sub(r"(?:股份)?有限公司$|有限责任公司$", "", text)
        for suffix in ("有限公司", "有限责任公司", "股份有限公司", "公司"):
            if previous._identity(secret, key + suffix) in previous_fields:
                return
    elif PROJECT.fullmatch(text):
        kind = "project"
        key = text
    else:
        return
    identity = previous._identity(secret, key)
    if identity not in previous_fields and previous._identity(secret, text) not in previous_fields:
        return kind, identity


def _letters(doc, layout):
    """Walk only instantiated visible annotations. Never accept unused block definitions."""
    from ezdxf.math import Matrix44

    layers = {layer.dxf.name for layer in doc.layers if layer.is_on() and not layer.is_frozen()}
    budget = 100_000

    def walk(space, matrix, ancestors):
        nonlocal budget
        for entity in space:
            budget -= 1
            if budget < 0 or len(ancestors) > 8:
                raise ValueError("complexity")
            a = entity.dxf
            if a.layer not in layers or a.get("invisible", 0):
                continue
            if entity.dxftype() == "INSERT":
                if a.name in ancestors or not entity.block() or entity.mcount != 1:
                    continue
                yield from walk(entity.attribs, matrix, ancestors)
                yield from walk(entity.block(), entity.matrix44() @ matrix, (*ancestors, a.name))
            elif entity.dxftype() in ("TEXT", "MTEXT", "ATTRIB"):
                if entity.dxftype() == "ATTRIB" and entity.is_invisible:
                    continue
                height = a.char_height if entity.dxftype() == "MTEXT" else a.height
                anchor = a.insert if entity.dxftype() == "MTEXT" else entity.get_placement()[1]
                p = matrix.transform(anchor)
                h = matrix.transform_direction((0, height, 0)).magnitude
                yield a.text, (p.x, p.y), h

    yield from walk(layout, Matrix44(), ())


def _pair(values, secret, seen):
    import math

    table = defaultdict(list)
    for value, where, height in values:
        match = evidence(value, secret, seen)
        if match and height > 0:
            table[match[0]].append((match[1], where, height))
    if len(table["unit"]) * len(table["project"]) > 50000:
        raise ValueError("too_many_title_fields")
    found = []
    for unit, u, hu in table["unit"]:
        for project, v, hv in table["project"]:
            distance = math.dist(u, v) / max(hu, hv)
            if 0.15 <= distance <= 85:
                found.append((distance, unit, project, u, v, max(hu, hv)))
    return sorted(found)


def screen():
    import logging

    logging.disable(logging.CRITICAL)
    dest = base._local(RUN / "evidence", RUN)
    dest.mkdir(exist_ok=True)
    secret, seen = _tokens()
    counts = Counter()
    for receipt in sorted((RUN / "converted").glob("*/converted.json")):
        target = dest / (receipt.parent.name + ".json")
        if target.exists():
            continue
        source = receipt.parent / "source.dxf"
        raw = source.read_bytes()
        if base.sha(raw) != json.loads(receipt.read_bytes())["dxf"]:
            raise ValueError("changed conversion")
        roles = {m[0] for v in previous._text_values(raw) if (m := evidence(v, secret, seen))}
        state = "no_pair"
        choices = []
        if roles == {"unit", "project"}:
            state = "invisible"
            try:
                doc = base.ezdxf.readfile(source)
                for index, layout in enumerate(doc.layouts):
                    candidates = _pair(_letters(doc, layout), secret, seen)
                    for distance, unit, project, u, v, h in candidates[:8]:
                        choices.append(
                            dict(
                                layout=index,
                                unit=unit,
                                project=project,
                                u=u,
                                v=v,
                                h=h,
                                distance=distance,
                                paper=layout.name != "Model",
                            )
                        )
                    if choices:
                        state = "candidate"
            except (
                ValueError,
                base.ezdxf.DXFError,
                LookupError,
                ArithmeticError,
                TypeError,
                RuntimeError,
                AttributeError,
            ) as exc:
                state = type(exc).__name__
                choices = []
        counts[state] += 1
        base._write(target, dict(roles=sorted(roles), status=state, choices=choices))
    return counts


def _bank():
    import numpy as np

    image, point = previous._pictures()
    extra = []
    for case in base.load_rows(base.NEW_RUN / "benchmark/cases.jsonl"):
        record = case["row"]
        path = base.NEW_RUN / "eligible" / record["source"] / "profiles.npz"
        if base.digest(path) != record["features_sha256"]:
            raise ValueError("changed historical fingerprints")
        with np.load(path, allow_pickle=False) as profiles:
            extra.append((profiles["image"], profiles["geometry"]))
    return (np.vstack([image, *[x[0] for x in extra]]), np.vstack([point, *[x[1] for x in extra]]))


def _crop(doc, info):
    """Look for a closed paper frame physically enclosing both observed title labels."""
    from ezdxf import bbox

    model = doc.modelspace()
    choices = []
    for e in model.query("LWPOLYLINE"):
        if not 4 <= len(e) <= 5 or not (e.closed or tuple(e[0][:2]) == tuple(e[-1][:2])):
            continue
        box = bbox.extents([e], fast=True)
        if not box.has_data or min(box.size.x, box.size.y) < 35 * info["h"]:
            continue
        ratio = max(box.size.x, box.size.y) / min(box.size.x, box.size.y)
        if not 1.2 <= ratio <= 1.9:
            continue
        if all(
            box.extmin.x <= x < box.extmax.x and box.extmin.y <= y < box.extmax.y
            for x, y in (info["u"], info["v"])
        ):
            choices.append(box)
    if not choices:
        return False
    box = min(choices, key=lambda r: r.size.x * r.size.y)

    def inside(v):
        return (
            box.extmin.x - 1e-4 <= v.x <= box.extmax.x + 1e-4
            and box.extmin.y - 1e-4 <= v.y <= box.extmax.y + 1e-4
        )

    cache = bbox.Cache()
    for e in list(model):
        if e.dxftype() == "TEXT" and inside(e.get_placement()[1]):
            continue
        extent = bbox.extents([e], fast=True, cache=cache)
        if not extent.has_data or not inside(extent.extmin) or not inside(extent.extmax):
            model.delete_entity(e)
    return True


def _drop_embedded(layout):
    """Keep a separate vector-only cohort. Never open or export an OLE payload."""
    objects = list(layout.query("OLE2FRAME"))
    for entity in objects:
        layout.delete_entity(entity)
    return len(objects)


def _read_frame(dxf, info, secret, seen, bank, *, crop=True):
    import numpy as np

    doc = base.ezdxf.readfile(dxf)
    layout = list(doc.layouts)[info["layout"]]
    mode = "model"
    if info["paper"]:
        previous._page(doc, layout)
        mode = "paper_layer"
    if len(doc.modelspace()) > 45000 or any(b.block.is_xref for b in doc.blocks):
        raise ValueError("unsupported_source")
    if _drop_embedded(doc.modelspace()):
        mode += "_vector_only"
    if crop and _crop(doc, info):
        mode += "_frame"
    pairs = _pair(_letters(doc, doc.modelspace()), secret, seen)
    if not any(
        unit == info["unit"] and project == info["project"] for _, unit, project, *_ in pairs
    ):
        if mode.endswith("_frame"):
            return _read_frame(dxf, info, secret, seen, bank, crop=False)
        raise ValueError("unconfirmed_crop")
    png, transform = base.render(doc)
    try:
        ref = previous._reference(doc, png, transform)
    except ValueError as exc:
        if mode.endswith("_frame") and str(exc) == "few_entities":
            return _read_frame(dxf, info, secret, seen, bank, crop=False)
        raise
    x, y = base.projected([info["u"], info["v"]], transform).T
    if (
        np.min(x) < 0
        or np.max(x) >= ref["pixels"][0]
        or np.min(y) < 0
        or np.max(y) >= ref["pixels"][1]
    ):
        raise ValueError("outside_title")
    if transform[0] * info["h"] < 8:
        raise ValueError("unreadable_title")
    # As in the earlier blind set, crop-bounds rules only govern actual crops.
    # A full layout keeps all block bases for the unfiltered historical comparison.
    profiles = base.profiles(doc.modelspace(), png, frame=ref if mode.endswith("_frame") else None)
    if base._similar(profiles, bank):
        raise ValueError("near_duplicate")
    return mode, png, ref, profiles, sorted({v[1] for v in pairs}), sorted({v[2] for v in pairs})


def admit():
    import logging

    import numpy as np

    logging.disable(logging.CRITICAL)
    base.cv2.setNumThreads(1)
    output = base._local(RUN / "eligible", RUN)
    if (RUN / "benchmark").exists():
        raise ValueError("already frozen")
    output.mkdir(exist_ok=True)
    source = sources()
    secret, seen = _tokens()
    bank = _bank()
    states = Counter()
    for record in sorted((RUN / "evidence").glob("*.json")):
        choices = json.loads(record.read_bytes())["choices"]
        target = output / record.stem
        if not choices or target.exists():
            continue
        dxf = RUN / "converted" / record.stem / "source.dxf"
        row = source[record.stem]
        checksum = base.digest(dxf)
        if json.loads((dxf.parent / "converted.json").read_bytes()) != {
            "source": record.stem,
            "dxf": checksum,
        }:
            raise ValueError("unbound DXF")
        info = choices[0]
        try:
            mode, png, ref, features, units, jobs = _read_frame(dxf, info, secret, seen, bank)
        except (
            ValueError,
            base.ezdxf.DXFError,
            LookupError,
            ArithmeticError,
            TypeError,
            RuntimeError,
            AttributeError,
        ) as exc:
            state = str(exc) if re.fullmatch("[a-z_]{1,40}", str(exc)) else type(exc).__name__
            states[state] += 1
            continue
        target.mkdir(exist_ok=False)
        (target / "input.png").write_bytes(png)
        base._write(target / "reference.json", ref)
        np.savez(target / "profiles.npz", image=features[0], geometry=features[1])
        base._write(
            target / "source.json",
            dict(
                source=record.stem,
                family=row["family"],
                tier=row["tier"],
                dxf_sha256=checksum,
                png_sha256=base.sha(png),
                mode=mode,
                units=units,
                projects=jobs,
                answer_sha256=base.digest(target / "reference.json"),
                features_sha256=base.digest(target / "profiles.npz"),
            ),
        )
        states["admitted"] += 1
    return states


def freeze(root):
    import itertools

    rows = sorted(sources().values(), key=lambda r: (r["tier"], r["sha256"]))
    selected = []
    used = set()
    for row, meta, folder in base._admitted(rows, RUN / "eligible"):
        names = set(itertools.chain(meta["units"], meta["projects"]))
        if not names or names & used:
            continue
        used.update(names)
        selected.append((row, meta, folder))
    report = previous._freeze_chosen(root, selected, RUN, base.NEW_RUN)
    base._write(
        RUN / "cohorts.json",
        dict(
            manifest=report["manifest_sha256"],
            tiers=Counter(meta["tier"] for _, meta, _ in selected),
            modes=Counter(meta["mode"] for _, meta, _ in selected),
        ),
    )
    previous.freeze_stress(RUN)
    return report


def _snapshot():
    folder = RUN.parent / "current" / "cader-mcp"
    identity = json.loads((folder / "identity.json").read_bytes())
    recorded = identity["files"]
    actual = {
        p.relative_to(folder / "src").as_posix(): base.digest(p)
        for p in (folder / "src").rglob("*.py")
    }
    if actual != recorded or not actual:
        raise ValueError("changed source snapshot")
    model = Path(".cader/skills/cad-character-ocr/characters.bin")
    if base.digest(model) != identity["model"]:
        raise ValueError("changed OCR model")
    return folder / "src", identity["model"]


def _baseline_snapshot():
    folder = RUN.parent / "baseline"
    info = json.loads((folder / "identity.json").read_bytes())
    src = folder / "cader-mcp" / "src"
    inventory = {p.relative_to(folder).as_posix(): base.digest(p) for p in src.rglob("*.py")}
    if (
        info["revision"] != "1304d8ef5308491f4857bebe798034b451058bb1"
        or not inventory
        or inventory != info["files"]
    ):
        raise ValueError("wrong P314 baseline")
    return src


def _verify_code():
    """Verify all four receipts before the scoring code can open reference labels."""
    for version, src in (("p314", _baseline_snapshot()), ("p315", _snapshot()[0])):
        expected = {p.name: base.digest(p) for p in (src / "cader_mcp").glob("*.py")}
        for variant in (RUN, RUN / "degraded"):
            receipt = json.loads((variant / version / "freeze.json").read_bytes())
            if not expected or receipt["snapshot"] != expected:
                raise ValueError("unbound code snapshot")


def run(version="p314", *, degraded=False):
    if version == "p314":
        _baseline_snapshot()
        snapshot = None
    elif version == "p315":
        snapshot, identity = _snapshot()
    else:
        raise ValueError("unknown version")
    directory = RUN / "degraded" if degraded else RUN
    base.baseline(version, snapshot=snapshot, run=directory)
    if version == "p315":
        if _snapshot()[1] != identity:
            raise ValueError("model changed during redraw")
        base._write(directory / version / "model.json", dict(sha256=identity))


def score(*, unseal=False):
    if not unseal:
        raise ValueError("explicit unsealing required")
    expected = json.loads((RUN.parent / "current/cader-mcp/identity.json").read_bytes())["model"]
    for variant in (RUN, RUN / "degraded"):
        if json.loads((variant / "p315/model.json").read_bytes()) != {"sha256": expected}:
            raise ValueError("unbound OCR model")
    _verify_code()
    return previous.score(unseal=unseal, run=RUN)
