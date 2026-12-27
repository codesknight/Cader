"""Read-only cross-page checks for a single row of numeric device sockets.

The two staggered terminal rows include polarity signs and slash-separated
strip labels. Gaps between vertical strokes may contain symbols. Nothing
here establishes continuous wiring, conductor identity or editing authority.
"""

import re
from collections import Counter, defaultdict
from itertools import pairwise
from statistics import median

from terminal_strip import DEVICE

ALIAS = re.compile(r"[A-Z]+[0-9]+/[A-Z]+[0-9]+")
NUMBER = re.compile(r"[0-9]{1,5}")


def _strokes(ring, lines, end):
    """Check the two observed vertical stroke patterns in units of socket radius."""
    x, y, r, _ = ring
    runs = sorted(
        ((min(v, z) - y) / r, (max(v, z) - y) / r, (u - x) / r, h)
        for u, v, w, z, h, _ in lines
        if abs(u - w) < 1e-6 and abs(u - x) < r * 0.2 and y + r < min(v, z) < y + 23 * r
    )
    if len(runs) not in (2, 3):
        return None
    if max(t[2] for t in runs) - min(t[2] for t in runs) > 0.05:
        return None
    if not (
        1.5 < runs[0][0] < 2.1 and 4.5 < runs[0][1] < 5.1 and 6.9 < runs[1][0] < 7.5
    ):
        return None
    if len(runs) == 3 and not (8.5 < runs[1][1] < 9.5 and 11 < runs[2][0] < 12):
        return None
    if not 0.6 < runs[-1][1] - end < 1.2:
        return None
    return [t[3] for t in runs]


def _column(ring, words, lines, rows, index):
    x, y, r, marker = ring
    labels = [
        ((u - x) / r, (v - y) / r, t, h, angle)
        for u, v, t, h, angle, _ in words
        if abs(u - x) < r
    ]
    pins = [t for t in labels if -5 < t[1] < -4 and NUMBER.fullmatch(t[2])]
    reverse = [t for t in labels if 12 < t[1] < 22 and NUMBER.fullmatch(t[2])]
    signs = [t for t in labels if 12 < t[1] < 24 and t[2] in ("+", "-")]
    if len(pins) != 1 or len(reverse) != 1 or len(signs) != 1:
        return None
    a, _, pin, ph, pa = pins[0]
    b, level, terminal, th, ta = reverse[0]
    c, sy, sign, sh, sa = signs[0]
    strip, alias, ry = rows[index % 2]
    if not (
        pa == 90
        and ta == sa == 0
        and 0 < a < 1
        and 0 < b < 1
        and -1 < c < 0
        and sign == "+-"[index % 2]
        and 1 < sy - level < 2
        and 0 < (ry - y) / r - level < 1
    ):
        return None
    strokes = _strokes(ring, lines, level)
    if not strokes:
        return None
    return dict(
        pin=pin,
        strip=strip,
        terminal=terminal,
        polarity=sign,
        marker=marker,
        pin_label=ph,
        terminal_label=th,
        sign_label=sh,
        alias=alias,
        strokes=strokes,
    )


def _bank(head, words, lines, circles, names):
    x, y, _, _, _, height = head
    rings = sorted(
        t
        for t in circles
        if 0.9 < t[2] / height < 1.15 and 3.5 < (t[1] - y) / height < 4.7
    )
    if len(rings) < 4 or len(rings) % 2:
        return []
    first, level, r, _ = rings[0]
    pitch = median(b[0] - a[0] for a, b in pairwise(rings))
    if (
        not 5 * r < first - x < 8 * r
        or not 3.5 * r < pitch < 4.7 * r
        or any(
            abs(v - level) > r * 0.05 or abs(radius - r) > r * 0.05
            for _, v, radius, _ in rings
        )
        or any(abs(b[0] - a[0] - pitch) > r * 0.05 for a, b in pairwise(rings))
    ):
        return []
    rows = []
    for u, v, t, h, angle, _ in words:
        if not (
            8 * r < first - u < 14 * r
            and 12 * r < v - level < 23 * r
            and ALIAS.fullmatch(t)
        ):
            continue
        matches = [part for part in t.split("/") if part in names]
        if angle or len(matches) != 1:
            return []
        rows.append((matches[0], h, v))
    if len(rows) != 2 or rows[0][0] != rows[1][0]:
        return []
    rows.sort(key=lambda t: t[2])
    out = []
    for i, ring in enumerate(rings):
        col = _column(ring, words, lines, rows, i)
        if not col or (
            out and any(int(col[k]) != int(out[-1][k]) + 1 for k in ("pin", "terminal"))
        ):
            return []
        out.append(col)
    return out


def _catalog(owners, words, lines, circles, names, by_text):
    """Read all device pages before comparing them with forward claims."""
    indexed = []
    for entities, field in ((words, 3), (lines, 4), (circles, 3)):
        pages = defaultdict(list)
        for e in entities:
            if e[field] in owners:
                pages[owners[e[field]]].append(e)
        indexed.append(pages)
    columns = {}
    for device, heads in by_text.items():
        if not DEVICE.fullmatch(device) or len(heads) != 1 or heads[0][4] != 0:
            continue
        head = heads[0]
        page = owners.get(head[3])
        if page is None:
            continue
        bank = _bank(head, *(p[page] for p in indexed), names)
        for col in bank:
            columns[device, col["pin"]] = dict(
                **col, device=device, heading=head[3], sheet=page
            )
    uses = Counter(t["marker"] for t in columns.values())
    shared = {d for (d, _), v in columns.items() if uses[v["marker"]] > 1}
    return {k: v for k, v in columns.items() if k[0] not in shared}


def _alternatives(results, ports, columns, by_text):
    """A whole-strip contradiction is a review hypothesis, never a repair."""
    sizes = Counter(p["strip"] for p in ports)
    devices = Counter(d for d, _ in columns)
    contested = Counter(
        tuple(t["remote"]) for t in results if t["state"] == "contested_return"
    )
    grouped = defaultdict(list)
    for t in results:
        if t["state"] != "strip_conflict" or len(t["returns"]) != 1:
            continue
        old, pin = t["remote"]
        new = t["returns"][0]
        if (
            contested[old, pin] == 1
            and len(by_text[old + "-" + pin]) == 2
            and new["device"] != old
            and new["sheet"] != t["column"]["sheet"]
            and new["terminal"] == t["column"]["terminal"]
            and pin == new["pin"]
            and new["polarity"] == t["column"]["polarity"]
            and not by_text.get(new["device"] + "-" + pin)
        ):
            grouped[t["local"][0], old, new["device"]].append(t)
    return [
        dict(strip=s, forward_device=d, reverse_device=r, positions=len(rows))
        for (s, d, r), rows in grouped.items()
        if sizes[s] == len(rows) == devices[d] == devices[r]
        and len({t["local"][1] for t in rows}) == len(rows)
        and len({t["remote"][1] for t in rows}) == len(rows)
    ]


def numeric_review(ports, owners, words, lines, circles, other_strips):
    """Report both directions without changing the observed electrical graph."""
    names = set(other_strips) | {p["strip"] for p in ports}
    by_text = defaultdict(list)
    source_labels = {}
    for w in words:
        by_text[w[2]].append(w)
        if w[4] == 90:
            source_labels[w[3]] = w[2]
    columns = _catalog(owners, words, lines, circles, names, by_text)
    lengths = Counter(p["strip"] for p in ports)
    bank_sizes = Counter(d for d, _ in columns)
    reverse = defaultdict(list)
    for col in columns.values():
        reverse[col["strip"], col["terminal"]].append(col)
    claims = defaultdict(list)
    for p in ports:
        if p["annotation"]:
            device, pin = p["annotation"]["value"].rsplit("-", 1)
            claims[device, pin].append(p)
    results = []
    for key, items in claims.items():
        col = columns.get(key)
        raw = by_text["-".join(key)]
        conflict = len(items) > 1 or len(raw) > 1
        for p in items:
            source = [p["heading"], p["number"], p["annotation"]["handle"]]
            state = "unverified"
            returns = reverse[p["strip"], p["terminal"]]
            if (
                col
                and p["sheet"] != col["sheet"]
                and all(owners.get(h) == p["sheet"] for h in source)
                and [source_labels.get(h) for h in source]
                == [p["strip"], p["terminal"], "-".join(key)]
            ):
                if any(v["sheet"] == p["sheet"] for v in returns):
                    state = "same_sheet"
                elif len(returns) > 1:
                    state = "multiple_returns"
                elif bank_sizes[key[0]] != lengths[col["strip"]]:
                    state = "incomplete_bank"
                elif p["strip"] != col["strip"]:
                    state = "strip_conflict"
                elif p["terminal"] != col["terminal"]:
                    state = "number_conflict"
                else:
                    state = "contested_return" if conflict else "reciprocal"
            results.append(
                dict(
                    local=[p["strip"], p["terminal"]],
                    remote=list(key),
                    source=source,
                    sheet=p["sheet"],
                    competing=conflict,
                    state=state,
                    column=col,
                    returns=returns,
                )
            )
    return dict(
        claims=results,
        alternatives=_alternatives(results, ports, columns, by_text),
        signoff_verified=False,
        write_authorized=False,
    )
