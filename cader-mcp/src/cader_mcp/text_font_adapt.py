"""Transfer measured font widths and plot drift, then refine a verified page print.

The second pass keeps font, runs, spelling and orientation fixed. Neither pass
authorizes a write. Proposals must pass local replay and a new whole-page proof.
"""

import json
from dataclasses import dataclass
from itertools import product

import cv2
import numpy as np

from .sheet_fidelity import similarity


def profiles(entries, pilot):
    """Pool a source plate's measured height and width by eligible physical face."""
    metrics = {}
    for code in (2, 4, 5, 6):
        values = [
            (m["scale"], m["factor"]) for group in pilot.values() for m in group.get(str(code), [])
        ]
        if len(values) < 3:
            continue
        if not all(type(v) in (int, float) and 0 < v <= 10 for row in values for v in row):
            raise ValueError("invalid pilot measurement")
        h, w = np.median(values, axis=0)
        metrics[code] = [code, float(np.clip(h, 0.84, 1.15)), float(np.clip(w, 0.57, 1.29))]
    result = {}
    for entry in entries:
        i = entry["window"]
        word = entry["label"]["value"]
        if i in result or not 2 <= len(word) <= 8 or not word.isalnum():
            raise ValueError("invalid or duplicate font target")
        result[i] = [
            values.copy() for code, values in metrics.items() if code == 2 or word.isascii()
        ]
        if not result[i]:
            raise ValueError("missing pilot face")
    return result


@dataclass(frozen=True)
class Registration:
    """Neutral plot drift and the separately applied, previously verified print window."""

    size: tuple[int, int]
    measured: tuple[float, float, float]
    applied: tuple[float, float, float]

    def __post_init__(self):
        if (
            len(self.size) != 2
            or any(type(v) is not int or not 32 <= v <= 32000 for v in self.size)
            or self.size[0] * self.size[1] > 64_000_000
        ):
            raise ValueError("unsupported print size")
        for vector in (self.measured, self.applied):
            if (
                len(vector) != 3
                or not all(type(v) in (int, float) and abs(v) <= 10 for v in vector)
                or abs(vector[2]) > 0.002
            ):
                raise ValueError("invalid print drift")

    @classmethod
    def from_report(cls, size, calibration):
        estimate = calibration.get("measured")
        if (
            not isinstance(estimate, list)
            or type(calibration.get("controls")) is not int
            or calibration["controls"] < 12
            or type(calibration.get("accepted")) is not bool
        ):
            raise ValueError("insufficient print controls")
        applied = calibration.get("proposed") if calibration["accepted"] else [0, 0, 0]
        if not isinstance(applied, list):
            raise ValueError("missing print window")
        return cls(tuple(size), tuple(estimate), tuple(applied))

    def drift(self, point):
        """First-order plot displacement at a location in image coordinates."""
        if len(point) != 2 or not all(
            type(v) in (int, float) and 0 <= v <= limit
            for v, limit in zip(point, self.size, strict=True)
        ):
            raise ValueError("location outside print")
        return (
            np.asarray(self.measured[:2])
            + (np.asarray(point) - np.asarray(self.size) / 2) * self.measured[2]
        )


def phase(donor, page, site, target):
    """Convert upright specimen bearings into the actual page's registration.

    The legacy specimen search already adds the target window at the specimen's
    site. Subtract this duplication at the page position.
    A measured neutral offset is useful even on pages where global correction
    was rejected. It never becomes the applied window itself.
    """
    offset = page.drift(target) - donor.drift(site)
    delta = (np.asarray(target) - np.asarray(page.size) / 2) - (
        np.asarray(site) - np.asarray(donor.size) / 2
    )
    return tuple(float(v) for v in offset - delta * page.applied[2])


def _baseline(folder, key):
    from .sheet_layout_audit import receipt

    result = receipt(folder, key)
    file = folder / "final/acceptance" / key / "native/report.json"
    reg = Registration.from_report(
        result[0].shape[::-1], json.loads(file.read_bytes())["calibration"]
    )
    return result, reg


def transfer(entries, profiles, target, donor, batch_file, native):
    """Choose measured layouts before seeing a target-specific trial print.

    Target and donor are (baseline directory, sheet id) pairs. The donor supplies
    neutral-page drift at the same size as the calibration plate. Never consult
    reference labels or move the existing drawing.
    """
    import shutil
    from pathlib import Path
    from tempfile import TemporaryDirectory

    from .corpus_audit import digest
    from .sheet_feedback import raster
    from .sheet_live import verify_entities
    from .small_replay import read
    from .text_atlas import bold
    from .text_glyph_prediction import SIZE, rate, weighted

    reference = _baseline(*donor)[1]
    if reference.size != SIZE:
        raise ValueError("wrong donor dimensions")
    (ink, prior, plan, _), page = _baseline(*target)
    samples = list(weighted(entries, profiles))
    labels = [row for row, _ in samples]
    report = read(native / "report.json")
    if (
        not labels
        or not report["ok"]
        or report["verified_entities"] != len(labels)
        or read(batch_file) != {"entities": labels}
        or digest(batch_file) != report["batch_sha256"]
        or digest(native / "result.dwg") != report["dwg_sha256"]
        or len({e["window"] for e in entries}) != len(entries)
    ):
        raise ValueError("unbound specimen batch")
    verify_entities(native, labels, layout=True)
    with TemporaryDirectory(dir=native.parent) as temporary:
        folder = Path(temporary)
        shutil.copyfile(native / "proof.pdf", folder / "proof.pdf")
        plate = raster(folder, "proof", SIZE)
    winners = {}
    for _, code in samples:
        entry = entries[code[0]]
        label = entry["label"]
        if label.get("rotation", 0) != 0:
            continue
        x, y, r, b = entry["box"]
        if (
            not 3 <= x < r <= ink.shape[1] - 3
            or not 3 <= y < b <= ink.shape[0] - 3
            or entry["index"] < len(plan["label_targets"])
        ):
            raise ValueError("unbound cell")
        anchor = label["at"]
        disp = phase(reference, page, code[5:7], (anchor[0], -anchor[1]))
        window = entry["window"]
        for rank, params, score, old, _ in rate(
            entry, ink, prior, page.applied, plate, code, weighted_face=True
        ):
            if not rank[0] or (window in winners and rank <= winners[window][0]):
                continue
            offsets = [
                round(4 * (start - d)) / 4 for start, d in zip(params[-2:], disp, strict=True)
            ]
            if max(map(abs, offsets)) > 3:
                continue
            args = params[:-2] + offsets
            new = dict(entry, bold=args, label=bold(label, *args))
            winners[window] = (
                rank,
                new,
                dict(window=window, phase=disp, before=old, expected=score),
            )
    return [winners[k][1] for k in sorted(winners)], [winners[k][2] for k in sorted(winners)]


def _translate(glyph, dx, dy):
    """Reject a clipped candidate. The final two-pixel gate never grows."""
    x, y, w, h = cv2.boundingRect(glyph)
    height, width = glyph.shape
    if not w or not (0 <= x + dx <= width - w and 0 <= y + dy <= height - h):
        return
    moved = np.zeros_like(glyph)
    moved[y + dy : y + h + dy, x + dx : x + w + dx] = glyph[y : y + h, x : x + w]
    return moved


def _search(source, before, proof, axes, offset):
    """Exclude shared frame pixels and require gains in both print scores."""
    if any(not m.any() for m in (source, before, proof)):
        return
    # A retained table edge often lies inside the halo around an isolated label.
    # It must not contribute to the translated mask or disappear in the estimate.
    fixed = before & proof
    fixed[2:-2, 2:-2] = 0
    glyph = proof & (1 - fixed)
    ref = source[2:-2, 2:-2]
    if not ref.any() or not 0.58 <= glyph.sum() / ref.sum() <= 1.55:
        return
    old, current = similarity(source, before), similarity(source, proof)
    best = None
    for dx, dy in product(range(-2, 3), repeat=2):
        if (not dx and not dy) or max(abs(offset[0] + dx), abs(offset[1] + dy)) > 3:
            continue
        moved = _translate(glyph, dx, dy)
        if moved is None:
            continue
        estimate = moved | fixed
        if (axes & before & (1 - estimate)).any():
            continue
        soft, exact = similarity(source, estimate)
        if (
            soft < max(0.9, old[0])
            or exact < max(0.58, old[1] + 0.01)
            or soft + exact <= sum(current) + 0.005
        ):
            continue
        score = 2 * soft + exact - 0.001 * (abs(dx) + abs(dy))
        if best is None or score > best[0]:
            best = (
                score,
                dx,
                dy,
                dict(
                    before=old,
                    actual=current,
                    expected=(soft, exact),
                    mass=float(glyph.sum() / ref.sum()),
                    shift=[dx, dy],
                ),
            )
    return best


def _move(entry, dx, dy):
    """Record the same adjustment on the row and the independently replayed trials."""
    field = "bold" if "bold" in entry else "atlas"
    args = list(entry[field])
    args[-2] += dx
    args[-1] += dy
    x, y = entry["label"]["at"]
    return dict(entry, **{field: args}, label=dict(entry["label"], at=[x + dx, y - dy]))


def adapt(baseline, experiment, reopened, item):
    """Fit only failed, isolated print cells. Always replay & reprint the resulting subset."""
    from .local_proof import measure
    from .sheet_layout_audit import receipt
    from .sheet_spotter import isolate_rules

    key = item["id"]
    first = receipt(baseline, key)
    second = receipt(reopened, key)
    if second[3].get("frozen") != first[3]:
        raise ValueError("missing parent proof")
    local = measure(first, second, experiment, item)
    if local["existing_changes"] or local["outside"]:
        raise ValueError("unrelated plot changes")
    check = json.loads((experiment / (key + ".verified.json")).read_bytes())
    preview = check.get("round_cap_preview") and check["issues"] == ["outside"]
    if not preview and (not check["safe"] or check["issues"]):
        raise ValueError("unverified geometry")
    entries = json.loads((experiment / (key + ".text.json")).read_bytes())["recovery"]["coexist"][
        "accepted"
    ]
    source, old = first[:2]
    axes = source - isolate_rules(source)
    proof = second[1]
    picks = []
    diagnostics = []
    for stats, entry in zip(local["rows"], entries, strict=True):
        if stats["keep"] or stats["lost"] or stats["spill"]:
            continue
        if ("atlas" in entry) == ("bold" in entry):
            continue
        x, y, r, b = entry["box"]
        area = np.s_[y - 2 : b + 2, x - 2 : r + 2]
        params = entry["bold"] if "bold" in entry else entry["atlas"]
        if {"rotation": 0, **entry["label"]} != second[2]["entities"][entry["index"]]:
            raise ValueError("changed measured layout")
        choice = _search(source[area], old[area], proof[area], axes[area], params[-2:])
        if choice is not None:
            _, dx, dy, report = choice
            picks.append(_move(entry, dx, dy))
            diagnostics.append(dict(window=entry["window"], **report))
    return picks, diagnostics
