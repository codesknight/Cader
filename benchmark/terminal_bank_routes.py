"""Read-only terminal strip addresses and two-sided annotation evidence.

Scope: horizontal paired rows with a vertical strip heading, vertical local
references below, and device-pin labels above. No inferred electrical edges.
"""

import re
from collections import Counter, defaultdict
from itertools import pairwise
from statistics import median

from terminal_banks import collect, inspect_banks
from terminal_strip import norm, primitives

_STRIP = r"(?:XT|TB|X)[0-9]+"
_ADDRESS = re.compile(rf"({_STRIP})-([0-9]+)")
_PIN = re.compile(r"([A-Z]+[0-9]+)-([A-Z0-9][A-Z0-9.+-]*)")


def _indexed(banks, centers, labels):
    for row in banks["rows"]:
        if row["kind"] != "paired":
            continue
        contacts = row["contacts"]
        if not all(re.fullmatch("[0-9]+", q["label"]) for q in contacts):
            continue
        row_points = [
            sorted((centers[k] for k in q["circles"]), key=lambda c: c[1])
            for q in contacts
        ]
        xs = [p[0][0] for p in row_points]
        pitch = median(b - a for a, b in pairwise(xs))
        bottom, top = row_points[0]
        headings = [
            v
            for v in labels
            if xs[0] - 2 * pitch < v["x"] < xs[0]
            and bottom[1] < v["y"] < top[1]
            and re.fullmatch(_STRIP, v["value"])
        ]
        if len(headings) != 1:
            continue
        heading = headings[0]
        for contact, points in zip(contacts, row_points, strict=True):
            low, high = points
            stems = dict(zip(contact["circles"], contact["stems"], strict=True))
            yield dict(
                port=(heading["value"], contact["label"]),
                heading=heading["handle"],
                number=contact["text"],
                low=low,
                high=high,
                pitch=pitch,
                bottom=stems[low[3]],
                top=stems[high[3]],
            )


def _local(port, labels, lower):
    x, y, r, _ = port["low" if lower else "high"]
    matches = []
    for v in labels:
        if abs(v["x"] - x) >= 0.5 * port["pitch"]:
            continue
        offset = (y - v["y"] if lower else v["y"] - y) / r
        if not (4 < offset < 20 if lower else 6 < offset < 12):
            continue
        match = (_ADDRESS if lower else _PIN).fullmatch(v["value"])
        if match and (lower or not re.fullmatch(_STRIP, match[1])):
            matches.append((match.groups(), v["handle"]))
    return matches


def review_routes(doc):
    """Reject duplicate identities and retain unpaired or competing evidence."""
    _, lines, circles = primitives(doc)
    banks = inspect_banks(doc, lines, circles, norm)
    labels = [v for v in collect(doc, norm, grid=True)[0] if v["quarter"] == 1]
    points = {v[3]: v for v in circles}
    rows = list(_indexed(banks, points, labels))
    counts = Counter(v["port"] for v in rows)
    headings = defaultdict(set)
    for v in rows:
        headings[v["port"][0]].add(v["heading"])
    ports = {
        v["port"]: v
        for v in rows
        if counts[v["port"]] == 1 and len(headings[v["port"][0]]) == 1
    }
    lower = {k: _local(v, labels, True) for k, v in ports.items()}
    upper = {k: _local(v, labels, False) for k, v in ports.items()}
    usage = Counter(
        h for group in (lower, upper) for choices in group.values() for _, h in choices
    )
    incoming = Counter(t for choices in lower.values() for t, _ in choices)
    remote = defaultdict(list)
    for v in labels:
        key = _ADDRESS.fullmatch(v["value"])
        if key and v["handle"] not in usage:
            remote[key.groups()].append(v)
    references = []
    pins = []
    for k, v in sorted(ports.items()):
        for target, h in lower[k]:
            reverse = lower.get(target, [])
            if target not in ports or k[0] == target[0]:
                status = "unresolved"
            elif (
                len(lower[k]) != 1
                or usage[h] != 1
                or len(v["bottom"]) != 1
                or incoming[target] != 1
                or incoming[k] > 1
                or len(reverse) > 1
            ):
                status = "ambiguous"
            elif not reverse or reverse[0][0] != k:
                status = "not_reciprocal"
            elif usage[reverse[0][1]] != 1 or len(ports[target]["bottom"]) != 1:
                status = "ambiguous"
            else:
                status = "reciprocal"
            references.append(dict(local=k, target=target, text=h, status=status))
        for (device, pin), h in upper[k]:
            entry = dict(local=k, device=device, pin=pin, text=h, status="ambiguous")
            pins.append(entry)
            if (
                len(upper[k]) != 1
                or usage[h] != 1
                or len(v["top"]) != 1
                or len(remote[k]) != 1
            ):
                continue
            ref = remote[k][0]
            # Pick the geometric column first. Never search by expected pin value.
            candidates = [
                t
                for t in labels
                if -1 < (t["x"] - ref["x"]) / ref["height"] < 0
                and 4 < abs(t["y"] - ref["y"]) / ref["height"] < 13
                and not _ADDRESS.fullmatch(t["value"])
            ]
            if len(candidates) != 1:
                continue
            peer = candidates[0]
            entry.update(
                remote_reference=ref["handle"],
                remote_label=peer["handle"],
                status="pin_agrees" if peer["value"] == pin else "pin_conflict",
            )
    shared = Counter(v.get("remote_label") for v in pins)
    identities = Counter((v["device"], v["pin"]) for v in pins)
    mutual = {ref["local"]: ref for ref in references if ref["status"] == "reciprocal"}
    paths = []
    for v in pins:
        if "remote_label" in v and (
            shared[v["remote_label"]] > 1 or usage[v["remote_label"]]
        ):
            v["status"] = "ambiguous"
        v["occurrences"] = identities[v["device"], v["pin"]]
        src = v["local"]
        if v["status"] != "pin_agrees" or v["occurrences"] != 1 or src not in mutual:
            continue
        dst = mutual[src]["target"]
        if dst not in mutual or mutual[dst]["target"] != src:
            continue
        paths.append(
            dict(
                device=v["device"],
                pin=v["pin"],
                local=src,
                peer=dst,
                labels=[
                    v["text"],
                    v["remote_reference"],
                    v["remote_label"],
                    mutual[src]["text"],
                    mutual[dst]["text"],
                ],
                core=None,
            )
        )
    return dict(
        ports=[
            dict(
                local=k,
                heading=v["heading"],
                number=v["number"],
                circles=[v["low"][3], v["high"][3]],
            )
            for k, v in sorted(ports.items())
        ],
        rejected_positions=len(rows) - len(ports),
        references=references,
        pin_claims=pins,
        annotation_paths=paths,
        scope="paired_row_annotations",
        device_identity_verified=False,
        core_connectivity_verified=False,
        signoff_verified=False,
        write_authorized=False,
    )
