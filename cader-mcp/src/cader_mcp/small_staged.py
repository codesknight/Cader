"""Run an isolated image-to-DXF experiment. Never replace or promote the main drawing."""

import json
from pathlib import Path

from .engineering import digest, write
from .small_review import PINNED, supplements

MODEL = Path(".cader/skills/cad-small-text/single.bin")


def _replay(*args):
    from .local_trial import replay

    return replay(*args, arbitration=True)


def _verify(*args):
    from .small_guard import verify

    return verify(*args, require_local=True, require_content=True, require_arbitration=True)


def stage(folder, material, expected, review):
    raster = folder / "raster"
    inputs = raster / "inputs"
    prior = raster / "final"
    pixels = digest(folder / "pixels.png")
    key = "B" + pixels[:12]
    item = dict(id=key, sha256=pixels)
    name = key + ".dxf"
    supplements(review, 1440)
    if (
        review["source_sha256"] != expected
        or review["pixels_sha256"] != pixels
        or review["model_sha256"] != PINNED
        or review["review_only"] is not True
        or len(review["rows"]) > 1440
        or material != prior / name
        or digest(inputs / (key + ".png")) != pixels
        or json.loads((inputs / "manifest.jsonl").read_bytes()) != item
    ):
        raise ValueError("unbound trial material")
    before = digest(material)
    proposals = folder / "trial-input"
    output = folder / "small-text-trial"
    proposals.mkdir()
    output.mkdir()
    selected = proposals / (key + ".json")
    write(selected, dict(source=item, model=PINNED, rows=review["rows"], limit=1440))
    snapshot = digest(selected)
    _, added = _replay(inputs, prior, proposals, raster / "ocr", MODEL, output, item)
    trace = output / (key + ".receipt.json")
    bound = digest(trace)
    artifact = output / name
    checksum = None
    if added:
        if not artifact.is_file() or artifact.is_symlink() or not artifact.stat().st_size:
            raise ValueError("missing trial drawing")
        checksum = digest(artifact)
    checks = _verify(inputs, prior, proposals, output, item)
    receipt = json.loads(trace.read_bytes())
    if (
        digest(material) != before
        or digest(trace) != bound
        or receipt["engine"] != "content-v3"
        or receipt["source"] != item
        or receipt["added"] != added
        or receipt["observations"] != snapshot
        or digest(selected) != snapshot
        or digest(folder / "pixels.png") != pixels
        or type(added) is not int
        or not 0 <= added <= len(review["rows"])
        or type(checks["added"]) is not int
        or checks["added"] != added
        or type(checks["safe"]) is not bool
        or not isinstance(checks["issues"], list)
        or any(not isinstance(reason, str) for reason in checks["issues"])
    ):
        raise ValueError("invalid trial verification")
    report = output / "verification.json"
    write(report, checks)
    # Unsafe and empty attempts remain private diagnostics. Never identify one
    # as a candidate, even if the underlying check marks an empty trial safe.
    result = dict(status="rejected", delivery=False, printed=False, added=added)
    result["content_review_required"] = True
    decisions = receipt["arbitration"]
    result["arbitration"] = dict(
        suggested=len(decisions),
        eligible=sum(d["eligible"] is True for d in decisions.values()),
        inserted=sum(receipt["outcomes"][int(i)] == "trial" for i in decisions),
        receipt_sha256=bound,
    )
    if checks["safe"] and not checks["issues"] and not added:
        result["status"] = "empty"
    elif checks["safe"] and added > 0 and not checks["issues"]:
        if artifact.is_symlink() or digest(artifact) != checksum:
            raise ValueError("changed trial drawing")
        result.update(
            status="candidate",
            file=artifact.relative_to(folder).as_posix(),
            sha256=checksum,
            verification_sha256=digest(report),
        )
    return result
