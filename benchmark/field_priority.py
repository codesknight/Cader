"""Plan isolated pair checks for local cable and pin hypotheses. No drawing writes."""

from functools import cache
from itertools import combinations

from terminal_partitions import review, review_pairs


def _routes(terminal, field, enabled):
    indexes = []
    contacts = set(terminal["contacts"])
    for i, route in enumerate(terminal[field]):
        options = route["requires"]
        if not isinstance(options, list) or not options:
            raise ValueError("unbound route condition")
        for path in options:
            if (
                not isinstance(path, list)
                or any(not isinstance(line, str) for line in path)
                or len(set(path)) != len(path)
                or not set(path) <= contacts
            ):
                raise ValueError("unbound route condition")
        if any(set(path) <= enabled for path in options):
            indexes.append(i)
    return tuple(indexes)


def _targets(terminals, settings):
    choices = set()
    for active in settings:
        enabled = set(active)
        choices.add(
            tuple(
                (_routes(t, "cables", enabled), _routes(t, "pins", enabled))
                for t in terminals
            )
        )
    if len(choices) != 1:
        raise ValueError("isolated tests cannot distinguish the routes")
    return choices.pop()


def _order(rows, ids, *, presence):
    """Minimize total queries over distinct classes, then worst depth and row ID."""
    signatures = [
        tuple(all(pair) for pair in paths) if presence else paths for _, paths in rows
    ]

    @cache
    def best(remaining):
        if len({signatures[i] for i in remaining}) == 1:
            return 0, 0, None
        options = []
        for j, number in enumerate(ids):
            yes = tuple(i for i in remaining if rows[i][0][j])
            no = tuple(i for i in remaining if not rows[i][0][j])
            if not yes or not no:
                continue
            a, d, left = best(no)
            b, e, right = best(yes)
            options.append((len(remaining) + a + b, 1 + max(d, e), number, left, right))
        if not options:
            raise ValueError("indistinguishable classes")
        count, depth, number, left, right = min(options)
        return count, depth, {"check": number, "open": left, "connected": right}

    def distinguishes(columns):
        # Every answer pattern on this subset must imply just one outcome.
        outcomes = {}
        for (answers, _), signature in zip(rows, signatures, strict=True):
            pattern = tuple(answers[j] for j in columns)
            if outcomes.setdefault(pattern, signature) != signature:
                return False
        return True

    count, depth, tree = best(tuple(range(len(rows))))
    for size in range(len(ids) + 1):
        fixed = [
            [ids[j] for j in cols]
            for cols in combinations(range(len(ids)), size)
            if distinguishes(cols)
        ]
        if fixed:
            return {
                "minimum_fixed_sets": fixed,
                "decision": tree,
                "total_queries": count,
                "worst_queries": depth,
            }
    raise ValueError("no discriminating checks")


def prioritize(project, frozen, targets, *, offset=0):
    """Bind a single component to its frozen pair form and disclose only local indexes.

    Targets are local terminal keys in caller order. Cable and pin indexes refer to
    each terminal's own candidate list. The pair row offset is for adjoining forms.
    A leaf resolves only the listed route question. No answer confirms a core.
    """
    keys = []
    for v in targets:
        if not isinstance(v, (tuple, list)) or len(v) != 2:
            raise ValueError("expected a local terminal pair")
        keys.append(tuple(v))
    if not keys or len(set(keys)) != len(keys) or type(offset) is not int or offset < 0:
        raise ValueError("invalid targets or offset")
    report = review(project)
    checked = review_pairs(report, frozen)
    if checked["conflicts"]:
        raise ValueError("contradictory observations")
    entries = {tuple(t["local"]): t for t in project["contact_review"]["terminals"]}
    for i, part in enumerate(report["components"]):
        ids = list(range(offset + 1, offset + 1 + len(part.get("checks", []))))
        offset += len(ids)
        if not set(keys) <= set(part["origins"]):
            continue
        if part["status"] != "conditional":
            raise ValueError("unresolved component")
        terminals = [entries[k] for k in keys]
        matches = next(
            (m["matching"] for m in checked["results"] if m["component"] == i),
            range(len(part["classes"])),
        )
        rows = []
        for j in matches:
            variant = part["classes"][j]
            rows.append((variant["answers"], _targets(terminals, variant["settings"])))
        rows.sort()
        return {
            "review_sha256": checked["review_sha256"],
            "observation_sha256": checked["observation_sha256"],
            "check_rows": ids,
            "branches": [
                {
                    "answers": answers,
                    "targets": [
                        {"cables": list(cables), "pins": list(pins)}
                        for cables, pins in paths
                    ],
                }
                for answers, paths in rows
            ],
            "joint_presence": _order(rows, ids, presence=True),
            "candidate_sets": _order(rows, ids, presence=False),
            "signoff_verified": False,
            "core_connectivity_verified": False,
            "engineering_verified": False,
            "write_authorized": False,
        }
    raise ValueError("targets must share one local component")
