"""Read-only reverse terminal numbers on two-bank device diagrams.

Explicit numbers and a spare label supply channel context only. They are
not evidence of the electrical state of the second terminal or a wire ID.
"""

from collections import Counter, defaultdict
from itertools import pairwise
from statistics import median

from terminal_strip import primitives


def _sheet(owners, handles):
    sheets = {owners.get(h) for h in handles}
    return next(iter(sheets)) if len(sheets) == 1 else None


def _fields(pins, labels, owners):
    """Look outwards from each bank at the channel's own column on its sheet."""
    groups = defaultdict(list)
    for p in pins:
        groups[p["device"]].append(p)
    fields = defaultdict(list)
    for x, y, text, h, angle, _ in labels:
        if h in owners:
            fields[owners[h]].append((x, y, text, h, angle))
    readings = {}
    for group in groups.values():
        page = _sheet(
            owners, [p[k] for p in group for k in ("heading", "marker", "label")]
        )
        if page is None or len({p["heading"] for p in group}) != 1:
            continue
        split = median(p["center"][1] for p in group)
        for sign in (-1, 1):
            bank = sorted(
                (p for p in group if sign * (p["center"][1] - split) > 0),
                key=lambda p: p["center"][0],
            )
            if len(bank) < 3 or len(bank) * 2 != len(group):
                continue
            pitches = [b["center"][0] - a["center"][0] for a, b in pairwise(bank)]
            pitch = median(pitches)
            if pitch <= 0 or any(abs(v - pitch) > 0.05 * pitch for v in pitches):
                continue
            if (
                max(p["center"][1] for p in bank) - min(p["center"][1] for p in bank)
                > 0.05 * pitch
            ):
                continue
            for position, p in enumerate(bank):
                u, v = p["center"]

                column = [
                    (sign * (y - v) / pitch, text, h, angle)
                    for x, y, text, h, angle in fields[page]
                    if abs(x - u) < 0.49 * pitch
                ]
                digits = sorted(
                    (d, t, h)
                    for d, t, h, a in column
                    if a == 0 and 1 < d < 3.5 and t.isascii() and t.isdigit()
                )
                region = [
                    (t, h, a)
                    for x, y, t, h, a in fields[page]
                    if 3.5 * pitch < sign * (y - v) < 6 * pitch
                    and abs(x - u) < 0.35 * pitch
                ]
                spare = (
                    region[0][1]
                    if len(region) == 1
                    and region[0][0] == "备用"
                    and region[0][2] == 90
                    else None
                )
                indices = [
                    (t, h)
                    for d, t, h, a in column
                    if a == 90 and 0.2 < d < 1 and t.isascii() and t.isdigit()
                ]
                readings[p["device"], p["pin"]] = dict(
                    digits=digits,
                    spare=spare,
                    indices=indices,
                    location=(sign, position),
                    x=u,
                    pitch=pitch,
                )
    return readings


def _intervals(row, columns, bank, index_uses):
    """Audit runs between explicit references. A run is not a net or a pin map.

    The two rows of vertical indices interleave, whereas explicit references
    traverse the lower row first. Both orders must hold independently. The
    unnumbered final socket of each bank is excluded, never used as a fallback.
    """
    order = sorted(bank, key=lambda k: bank[k]["location"])
    n = len(order) // 2
    if n < 3 or [bank[k]["location"] for k in order] != [
        (sign, j) for sign in (-1, 1) for j in range(n)
    ]:
        return None
    for k in (order[n - 1], order[-1]):
        if bank[k]["indices"] or bank[k]["digits"]:
            return None
    lower, upper = order[: n - 1], order[n:-1]
    if list(columns) != lower + upper or columns[lower[0]][0] != row[0]["terminal"]:
        return None
    # Accept aligned rows and an upper row staggered to the left. Do not pair
    # two independent regular rows simply because their counts happen to fit.
    pitch = bank[lower[0]]["pitch"]
    offsets = [
        (bank[a]["x"] - bank[b]["x"]) / pitch
        for a, b in zip(order[:n], order[n:], strict=True)
    ]
    if (
        min(offsets) < -0.05
        or max(offsets) > 0.55
        or max(offsets) - min(offsets) > 0.05
    ):
        return None
    sequence = []
    for pair in zip(upper, lower, strict=True):
        for k in pair:
            labels = bank[k]["indices"]
            if len(labels) != 1:
                return None
            text, h = labels[0]
            if len(text) > 6 or index_uses[h] != 1:
                return None
            sequence.append(int(text))
    if any(b != a + 1 for a, b in pairwise(sequence)):
        return None

    starts = [j for j, p in enumerate(row) if not p["issues"]]
    spans = []
    for k, (start, stop) in zip(columns, pairwise([*starts, len(row)]), strict=True):
        _, fields, _ = columns[k]
        run = [p["terminal"] for p in row[start:stop]]
        printed = [t for _, t, _ in fields]
        index, handle = bank[k]["indices"][0]
        spans.append(
            dict(
                remote=k,
                index=index,
                index_label=handle,
                terminals=run,
                numbers=[p["number"] for p in row[start:stop]],
                printed=printed,
                labels=[h for _, _, h in fields],
                width_delta=len(printed) - len(run),
                first_matches=printed[0] == run[0],
                agrees=printed == run,
            )
        )
    last = spans[-1]
    isolated = (
        all(v["agrees"] for v in spans[:-1])
        and last["printed"] == last["terminals"][:-1]
    )
    return dict(
        strip=row[0]["strip"],
        spans=spans,
        isolated_tail=row[-1]["terminal"] if isolated else None,
    )


def _context(report, owners, readings, bundles):
    """Check both ends of an explicit reference before considering the next cell."""
    by_port = defaultdict(list)
    devices = defaultdict(set)
    strips = defaultdict(set)
    for e in report["edges"]:
        strip, _ = e["local"]
        device, _ = e["remote"]
        by_port[tuple(e["local"])].append(e)
        devices[strip].add(device)
        strips[device].add(strip)
    attached = defaultdict(list)
    for t in bundles:
        attached[tuple(t["local"])].append(t)
    uses = Counter(h for rec in readings.values() for _, _, h in rec["digits"])
    index_uses = Counter(h for rec in readings.values() for _, h in rec["indices"])
    spare_counts = Counter(rec["spare"] for rec in readings.values() if rec["spare"])
    claims = Counter(
        (dev, num) for (dev, _), rec in readings.items() for _, num, _ in rec["digits"]
    )
    rows = defaultdict(list)
    for p in report["ports"]:
        rows[p["strip"]].append(p)
    candidates = []
    review = []
    strip_numbers = []
    intervals = []
    primary = 0
    for strip, row in rows.items():
        row.sort(key=lambda t: t["bounds"][0])
        page = _sheet(owners, [p[k] for p in row for k in ("heading", "number")])
        if (
            page is None
            or len(devices[strip]) != 1
            or len({p["heading"] for p in row}) != 1
            or any(
                int(b["terminal"]) != int(a["terminal"]) + 1
                or abs(a["bounds"][2] - b["bounds"][0]) > 1e-6
                for a, b in pairwise(row)
            )
        ):
            continue
        columns = {}
        for j, p in enumerate(row):
            key = strip, p["terminal"]
            if len(by_port[key]) != 1 or p["issues"] or not p["reference_handles"]:
                continue
            edge = by_port[key][0]
            source = [p["heading"], p["number"], *p["reference_handles"]]
            if edge["evidence"][:-3] != source or _sheet(owners, source) != page:
                continue
            remote = tuple(edge["remote"])
            pin = report["pins"].get(p["reference"])
            if (
                not pin
                or remote != (pin["device"], pin["pin"])
                or len(strips[remote[0]]) != 1
            ):
                continue
            target = [pin[k] for k in ("heading", "label", "marker")]
            other = _sheet(owners, target)
            if edge["evidence"][-3:] != target or other is None or other == page:
                continue
            data = readings.get(remote)
            if not data:
                continue
            digits = data["digits"]
            issue = None
            if len(digits) not in (1, 2) or any(
                uses[h] != 1 or owners.get(h) != other for _, _, h in digits
            ):
                issue = "ambiguous_column"
                review.append(dict(local=key, reason=issue, fields=digits))
                continue
            if len(digits) == 1 or digits[1][0] - digits[0][0] >= 0.4:
                columns[remote] = (p["terminal"], digits, other)
            if digits[0][1] != p["terminal"]:
                issue = "primary_mismatch"
            else:
                primary += 1
                if len(digits) == 1:
                    continue
                if (
                    j + 1 == len(row)
                    or digits[1][1] != row[j + 1]["terminal"]
                    or digits[1][0] - digits[0][0] < 0.4
                    or row[j + 1]["issues"] != ["unlabelled"]
                ):
                    issue = "secondary_mismatch"
                elif any(claims[remote[0], num] != 1 for _, num, _ in digits):
                    issue = "competing_number"
            if issue:
                review.append(dict(local=key, reason=issue, fields=digits))
                continue
            peer = row[j + 1]
            name = strip, peer["terminal"]
            a, b = attached[key], attached[name]
            same_bar = None
            if len(a) == len(b) == 1:
                same_bar = a[0]["evidence"][2] == b[0]["evidence"][2]
            spare = data["spare"]
            if spare and (owners.get(spare) != other or spare_counts[spare] != 1):
                spare = None
            candidates.append(
                dict(
                    local=name,
                    number=peer["number"],
                    pin_edge=edge,
                    source_sheet=page,
                    pin_sheet=other,
                    primary_label=digits[0][2],
                    secondary_label=digits[1][2],
                    spare_label=spare,
                    spare_with_bundle=bool(spare and (a or b)),
                    same_bar=same_bar,
                    connection_state="unknown",
                    core=None,
                )
            )
        # Count even conflicting numbers. Do not classify a missing number
        # when an explicit reference or a whole column failed extraction.
        device = next(iter(devices[strip]))
        required = {k for k, v in readings.items() if k[0] == device and v["digits"]}
        pages = {v[2] for v in columns.values()}
        if (
            len(pages) != 1
            or set(columns) != required
            or len(columns) != sum(not p["issues"] for p in row)
            or any(p["issues"] and p["issues"] != ["unlabelled"] for p in row)
        ):
            continue
        keys = {p["terminal"] for p in row}
        bank = {k: v for k, v in readings.items() if k[0] == device}
        audit = _intervals(row, columns, bank, index_uses)
        if audit:
            intervals.append(audit)
        found = Counter(n for _, fields, _ in columns.values() for _, n, _ in fields)
        strip_numbers.append(
            dict(
                strip=strip,
                heading=row[0]["heading"],
                source_sheet=page,
                pin_sheet=next(iter(pages)),
                positions=len(row),
                fields=found.total(),
                absent=sorted(keys - found.keys()),
                repeated=sorted(n for n, count in found.items() if count > 1),
                outside=sorted(found.keys() - keys),
                mismatches=[
                    dict(local=(strip, n), remote=k, printed=f[0][1], label=f[0][2])
                    for k, (n, f, _) in columns.items()
                    if f[0][1] != n
                ],
            )
        )
    return dict(
        primary_matches=primary,
        strip_numbers=strip_numbers,
        intervals=intervals,
        candidates=candidates,
        review=review,
        signoff_verified=False,
        write_authorized=False,
    )


def channel_context(doc, report, layout, bundles):
    owners = layout["owners"]
    readings = _fields(report["pins"].values(), primitives(doc)[0], owners)
    return _context(report, owners, readings, bundles)
