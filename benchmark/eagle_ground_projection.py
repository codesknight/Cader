"""Compare anonymous four-arm observations to one registered post-reveal grade.

The host must bind the six Export instances via _collect and _verified_cycle.
Only trial three has a native edit and rollback. Trials one and two use
numeric projections made locally from their separately damaged XML.
Device LINE tips serve only as geometric controls.
"""

from collections import Counter
from math import cos, inf, nextafter, radians, sin

import eagle_display_inventory as inventory
import eagle_ground_trial as trial
import eagle_native_arms as arms
import eagle_native_contacts as contacts
import eagle_sheet_cycle as cycle
import walrus_sheet as sheet
from cader_mcp.native_dimstyle import _require

__all__ = ["inspect"]

# Fixed calibration from the registered third trial, zero-based expanded
# DEVICE LINE tip order only. This exception applies to one observed
# corner and has no bearing on WIRE selection or general CAD rounding.
_CORNER = 1677


def _version(item):
    row = next(iter(cycle.reexport.wire.checked_rows(item.native, None)))
    return cycle.reexport._header(row)[:-1]  # timers vary on repeat exports


def _readbacks(exports):
    _require(type(exports) is tuple and len(exports) == 6)
    for item in exports:
        cycle._export(item)
    start, first, fixed, second, undo, reference = exports
    saved = start, reference, fixed, undo
    _require(
        first.dwg == start.dwg
        and second.dwg == fixed.dwg
        and len({e.dwg_sha256 for e in saved}) == 4
        and len({e.native_sha256 for e in exports}) == 6
        and all(e.survey == start.survey for e in exports)
    )
    cycle._versions(saved)
    # The host binds the order within each same-DWG pair by recorded
    # hashes. Neither geometry nor drawing timers establish that order.
    _require(_version(start) == _version(first) and _version(fixed) == _version(second))
    # Finish anonymous detection for every read before consulting any
    # XML trial, endpoint delta or expected candidate.
    results = []
    for item in exports:
        raw = contacts.extract(item.native, native_sha256=item.native_sha256)
        results.append((raw, arms._evaluate(*raw)))
    return results


def _point(node, suffix=""):
    return tuple(map(float, sheet.xy(node, suffix)))


def _lines(symbol):
    for node in symbol:
        if node.tag == "wire" and "curve" not in node.attrib:
            yield _point(node, "1"), _point(node, "2")
        elif node.tag == "pin" and node.get("length") != "point":
            length = {"short": 2.54, "middle": 5.08}[node.attrib["length"]]
            dx, dy = {"R0": (1, 0), "R90": (0, 1), "R180": (-1, 0), "R270": (0, -1)}[
                node.get("rot", "R0")
            ]
            x, y = _point(node)
            yield (x, y), (x + length * dx, y + length * dy)


def _corner(inst, lines):
    # The first two straight strokes of this unrotated insert meet at one
    # vertex. One representable step in local X survives translation.
    (_, tip), (other, _) = lines[:2]
    x, _ = tip
    origin, _ = _point(inst)
    _require(
        inst.get("rot", "R0") == "R0"
        and tip == other
        and origin + nextafter(x, -inf) == nextafter(origin + x, -inf)
    )


def _project(raw):
    # XML order, including repeated symbol lines and both coincident NET
    # circles. Derive the insert transform without using the DXF reader.
    doc = sheet.ET.fromstring(raw).find("drawing/schematic")
    page = doc.find("sheets/sheet")
    wires = tuple(
        (_point(n, "1"), _point(n, "2")) for n in page.findall("nets/net/segment/wire")
    )
    marks = tuple(map(_point, page.findall("nets/net/segment/junction")))
    ends = []
    calibrated = False
    for inst, _, symbol in inventory._placed(doc, page):
        x0, y0 = _point(inst)
        turn = inst.get("rot", "R0")
        sign = -1 if turn.startswith("M") else 1
        angle = radians(int(turn.split("R")[1]) * sign % 360)
        c, s = cos(angle), sin(angle)
        lines = tuple(_lines(symbol))
        if len(ends) + 1 == _CORNER:
            _corner(inst, lines)
            calibrated = True
        for line in lines:
            for x, y in line:
                ends.append((x0 + (sign * x * c - y * s), y0 + (sign * x * s + y * c)))
    _require(
        calibrated
        and len(wires) == 325
        and len(ends) == 2266
        and Counter(Counter(marks).values()) == {1: 83, 2: 1}
    )
    return wires, tuple(ends), marks


def _devices(expected, actual):
    # The registered native block conversions change just one expanded
    # corner, the end of one line and start of the next, one X step down.
    # There is no tolerance on wires, marks or differences across exports.
    i, j = (k for k, p in enumerate(zip(expected, actual, strict=True)) if p[0] != p[1])
    x, y = expected[i]
    _require(
        i == _CORNER
        and i % 2 == 1
        and j == i + 1
        and expected[j] == expected[i]
        and expected.count(expected[i]) == actual.count(actual[i]) == 2
        and actual[i] == actual[j] == (nextafter(x, -inf), y)
    )


def _match(before, after, observation, count):
    report, (site,) = observation
    _require(
        report["status"] == "candidate"
        and report["center_records"] == count
        and report["marker_identity_unique"] is (count == 1)
    )
    changed = {
        (i, j)
        for i, (a, b) in enumerate(zip(before, after, strict=True))
        for j in (0, 1)
        if a[j] != b[j]
    }
    _require(
        len(changed) == len({i for i, _ in changed}) == len(site.heads) == 4
        and changed == set(site.heads)
    )
    edits = {}
    for k, (i, j) in enumerate(site.heads):
        axis = k // 2
        tip, tail = before[i][j], before[i][1 - j]
        center = site.center
        _require(
            after[i][j] == center
            and tail[1 - axis] == tip[1 - axis] == center[1 - axis]
            and (
                tail[axis] < tip[axis] < center[axis]
                if k % 2 == 0
                else tail[axis] > tip[axis] > center[axis]
            )
        )
        edits[i] = "xy"[axis] + str(j + 1), tip[axis], center[axis]
    return edits


def _native(reads, original, damaged):
    clean, ends, marks = original
    _require(damaged[1:] == original[1:])
    actual = reads[0][0][1]
    _devices(ends, actual)
    for raw, _ in reads:
        _require(raw[1:] == (actual, marks))
    # Start vs independent original, edit vs reopened result, and inverse
    # vs its own input. Traverse rollback in the damage-to-clean direction.
    for bad, good in ((0, 5), (1, 2), (4, 3)):
        (before, _, _), obs = reads[bad]
        (after, _, _), (report, sites) = reads[good]
        _require(before == damaged[0] and after == clean)
        _require(report["status"] == "no_candidate" and not sites)
        _match(before, after, obs, 1)


def _synthetic(source, original, damaged, case, records):
    geometry = _project(damaged)
    observed = arms._evaluate(*geometry)
    proposed, edits, report = trial.scope._scope(damaged)
    _require(
        geometry[1:] == original[1:]
        and proposed == source
        and report == case["damaged_only"]
        and report["center_records"] == records
    )
    expected = {
        i: (field, float(old), float(new)) for i, (field, old, new) in edits.items()
    }
    _require(_match(geometry[0], original[0], observed, records) == expected)


def inspect(source: bytes, board: bytes, exports: tuple) -> dict:
    """Read-only controls in start, pre/post fix, pre/post undo, reference order."""
    try:
        with trial.registered.tree._validation():
            reads = _readbacks(exports)
            grade = trial.inspect(source, board)
            _require(
                grade["status"] == "post_reveal_only"
                and grade["review_only"] is True
                and grade["native_cycle_verified"] is grade["write_authorized"] is False
            )
            first, second, third = trial.cohort._rebuild(source)
            original = _project(source)
            _native(reads, original, _project(third))
            counts = [1, 2]
            for raw, case, n in zip(
                (first, second), grade["cases"], counts, strict=True
            ):
                _synthetic(source, original, raw, case, n)
            return {
                "grade": grade,
                "native_controls": {
                    "readbacks": 6,
                    "positive": 3,
                    "negative": 3,
                    "matched_endpoints": 4,
                    "wires": 325,
                    "synthetic_cases": 2,
                    "synthetic_center_records": counts,
                    "ground_native_cycle_verified": False,
                    "review_only": True,
                    "write_authorized": False,
                },
            }
    except Exception:  # noqa: BLE001 - never expose raw host, stage or entity details
        raise ValueError("unverified supply projection") from None
