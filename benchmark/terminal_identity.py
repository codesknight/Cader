"""Cross-check directory order against numbered device and strip headings.

No page is reassigned. A naming convention can locate a related diagram,
but cannot resolve a conductor, sign off a connection or authorize editing.
"""

import re
from collections import Counter, defaultdict

from terminal_exterior import inspect_exterior
from terminal_grid import standalone_band

LABEL = re.compile(r"[A-Z]+")
HEADING = re.compile(r"([A-Z]+)(-?)([0-9]{1,6})")


def _headings(report, single):
    """Require a structural witness, not just text matching a row prefix."""
    heads = defaultdict(set)
    for p in report["ports"] + single["ports"]:
        heads[p["heading"]].add(("strip", p["strip"]))
    for p in report["pins"].values():
        heads[p["heading"]].add(("device", p["device"]))
    for claim in single["numeric_review"]["claims"]:
        for v in [claim["column"], *claim["returns"]]:
            if v:
                heads[v["heading"]].add(("device", v["device"]))
    return heads


def _check_group(group, labels, by_page, by_prefix, prefixes, witnessed):
    sheets = group["sheets"]
    matches = [v for v in labels if set(v["sheets"]).intersection(sheets)]
    result = dict(title_sheet=group["title_sheet"], sheets=sheets, supported=False)
    if len(matches) != 1 or not set(matches[0]["sheets"]).issubset(sheets):
        return dict(result, reason="row_label")
    row = matches[0]
    prefix = row["prefix"]
    result["row_label"] = row["handle"]
    if not LABEL.fullmatch(prefix) or prefixes[prefix] != 1:
        return dict(result, reason="ambiguous_prefix")
    entries = []
    roles = set()
    heights = []
    for sheet in sheets:
        current = by_page[sheet]
        if not current:
            return dict(result, reason="missing_heading")
        if any(p["prefix"] != prefix for p in current):
            return dict(result, reason="different_family")
        for p in current:
            role = p["role"]
            if (
                not role
                or witnessed.get(p["handle"]) != {(role, p["name"])}
                or (role == "device" and len(current) != 1)
            ):
                return dict(result, reason="unsupported_heading")
            roles.add(role)
            heights.append(p["height"])
        entries.extend(sorted(current, key=lambda p: p["ordinal"]))
    if (
        len(roles) != 1
        or len(entries) != len(by_prefix[prefix])
        or max(heights) - min(heights) > 0.01 * min(heights)
    ):
        return dict(result, reason="inconsistent_family")
    result["headings"] = [p["handle"] for p in entries]
    result["by_sheet"] = {
        h: [p["handle"] for p in sorted(by_page[h], key=lambda p: p["ordinal"])]
        for h in sheets
    }
    result["role"] = next(iter(roles))
    # The observation concerns page order. Do not infer an order of sockets
    # within a sheet containing several independently numbered strips.
    if any(p["ordinal"] != j for j, p in enumerate(entries, start=1)):
        return dict(result, reason="number_sequence")
    return dict(result, supported=True)


def _families(groups, row_labels, words, owners, witnessed):
    names = {h: t for _, _, t, h, _, _ in words}
    labels = [dict(v, prefix=names.get(v["handle"], "")) for v in row_labels]
    prefixes = Counter(v["prefix"] for v in labels)
    by_page = defaultdict(list)
    by_prefix = defaultdict(list)
    for _, _, name, h, angle, height in words:
        match = HEADING.fullmatch(name)
        if not match or (match[1] not in prefixes and h not in witnessed):
            continue
        role = None
        if not match[3].startswith("0"):
            if match[2] and angle == 0:
                role = "device"
            elif not match[2] and angle == 90:
                role = "strip"
        item = dict(
            handle=h,
            prefix=match[1],
            ordinal=int(match[3]),
            role=role,
            height=height,
            name=name,
        )
        by_prefix[match[1]].append(item)
        by_page[owners.get(h)].append(item)
    missing = {
        owners.get(h) for h in witnessed if not HEADING.fullmatch(names.get(h, ""))
    }
    results = []
    for g in groups:
        result = _check_group(g, labels, by_page, by_prefix, prefixes, witnessed)
        if missing.intersection(g["sheets"]):
            result.update(supported=False, reason="incomplete_heading")
        results.append(result)
    return results


def _pairings(groups, names):
    """Test the single leading letter convention across at least two families."""
    families = defaultdict(dict)
    for g in groups:
        if g["supported"]:
            families[g["role"]][names[g["row_label"]]] = g["headings"]
    pairs = []
    for prefix, strips in families["strip"].items():
        devices = families["device"].get(prefix[1:])
        if devices and len(devices) == len(strips):
            pairs.append((prefix, strips, devices))
    if len(pairs) < 2 or len({p[0] for p, _, _ in pairs}) != 1:
        return {}
    return {s: d for _, ss, dd in pairs for s, d in zip(ss, dd, strict=True)}


def _references(edges, claims, pairs, names, owners):
    result = []
    devices = set(pairs.values())
    for kind, items in (("explicit", edges), ("numeric", claims)):
        for j, e in enumerate(items):
            if kind == "explicit":
                source = e["evidence"][:-3]
                target = e["evidence"][-3:]
                if len(target) != 3 or names.get(target[1]) != e["remote"][1]:
                    continue
            else:
                source = e["source"]
                col = e["column"]
                if (
                    not col
                    or names.get(col["pin_label"]) != e["remote"][1]
                    or col["pin"] != e["remote"][1]
                    or col["device"] != e["remote"][0]
                    or owners.get(col["heading"]) != col["sheet"]
                ):
                    continue
                target = [col["heading"], col["marker"], col["pin_label"]]
            if len(source) < 3 or len(target) != 3:
                continue
            a, b = source[0], target[0]
            wanted = pairs.get(a)
            if (
                not wanted
                or b not in devices
                or names[a] != e["local"][0]
                or names[b] != e["remote"][0]
                or owners[a] == owners[b]
                or names.get(source[1]) != e["local"][1]
                or any(names.get(h) != "-".join(e["remote"]) for h in source[2:])
                or any(owners.get(h) != owners[a] for h in source)
                or any(owners.get(h) != owners[b] for h in target)
            ):
                continue
            check = dict(
                kind=kind,
                reference=j,
                source=a,
                source_fields=source,
                target_fields=target,
                observed=b,
                expected=wanted,
                agrees=b == wanted,
            )
            if kind == "numeric" and len(e["returns"]) == 1:
                back = e["returns"][0]
                check["reverse_agrees"] = (
                    back["heading"] == wanted
                    and back["sheet"] == owners[wanted]
                    and back["device"] == names[wanted]
                    and [back["strip"], back["terminal"]] == list(e["local"])
                    and back["pin"] == e["remote"][1]
                    and names.get(back["pin_label"]) == back["pin"]
                    and names.get(back["terminal_label"]) == back["terminal"]
                    and all(
                        owners.get(back[k]) == owners[wanted]
                        for k in (
                            "marker",
                            "pin_label",
                            "terminal_label",
                            "alias",
                            "sign_label",
                        )
                    )
                )
            result.append(check)
    return result


def _standalone(rows, report, words, lines, owners):
    """A direct title can corroborate one unnumbered strip, never its ordinal."""
    occurrences = Counter(h for row in rows for h in row["sheets"])
    found = []
    for row in rows:
        page = row["title_sheet"]
        if (
            row.get("reason") != "missing_heading"
            or row["sheets"] != [page]
            or occurrences[page] != 1
        ):
            continue
        ports = standalone_band(report, words, lines, owners, page, row["row_label"])
        if not ports:
            continue
        heading = ports[0]["heading"]
        del row["reason"]
        row.update(
            supported=True,
            role="standalone_strip",
            headings=[heading],
            by_sheet={page: [heading]},
        )
        found.extend(ports)
    return found


def page_identity(
    doc, layout, catalog, report, single, continuity, words, *, lines=None
):
    """Use only established panel owners and previously extracted graph evidence."""
    owners = layout["owners"]
    groups = catalog["files"].get("wiring", {}).get("groups", [])
    labels = inspect_exterior(doc, layout)["row_labels"] if groups else []
    rows = _families(groups, labels, words, owners, _headings(report, single))
    standalone = (
        _standalone(rows, report, words, lines, owners) if lines is not None else []
    )
    names = {h: t for _, _, t, h, _, _ in words}
    pairs = _pairings(rows, names)
    matches = _references(
        report["edges"], single["numeric_review"]["claims"], pairs, names, owners
    )
    ports = {t["number"]: t for t in report["ports"]}
    context = []
    for j, t in enumerate(continuity["terminals"]):
        p = ports[t["number"]]
        h = p["heading"]
        if (
            h in pairs
            and owners.get(t["number"]) == owners[h]
            and names.get(t["number"]) == p["terminal"]
            and (names[h], p["terminal"]) == tuple(t["local"])
        ):
            context.append(
                dict(
                    terminal=j,
                    strip_heading=h,
                    device_heading=pairs[h],
                    strip_sheet=owners[h],
                    device_sheet=owners[pairs[h]],
                    connection_state="unknown",
                )
            )
    return dict(
        groups=rows,
        standalone_ports=standalone,
        pairs=[dict(strip=a, device=b) for a, b in pairs.items()],
        references=matches,
        unlabelled_context=context,
        signoff_verified=False,
        write_authorized=False,
    )
