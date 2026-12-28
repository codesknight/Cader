"""Compare explicit cable end attributes across sheets with external registers.

One revision of one drawing set per call. Network names are project-wide.
The covered scope is the declared point-to-point cables, not local jumpers.
"""

import re
from collections import Counter, defaultdict
from hashlib import sha256
from unicodedata import normalize

import ezdxf
from field_evidence import DEVICE, NETWORK, read_frozen, table
from terminal_banks import visible

# The fourth column identifies the source sheet. Cable/core is unique per set.
CROSS_CORE = [
    "project",
    "drawing",
    "revision",
    "sheet",
    "cable",
    "core",
    "from_device",
    "from_terminal",
    "to_sheet",
    "to_device",
    "to_terminal",
]
TAGS = ("CABLE", "CORE", "DEVICE", "TERMINAL")


def _schemas(profiles):
    schemas = {}
    for name, aliases in profiles.items():
        if set(aliases) != set(TAGS) or not all(
            isinstance(v, str) and v and v.isprintable() and v.strip() == v
            for v in (name, *aliases.values())
        ):
            raise ValueError("invalid block profile")
        tags = tuple(aliases[k].upper() for k in TAGS)
        if (
            len(set(tags)) != len(TAGS)
            or any(t in TAGS and t != k for k, t in zip(TAGS, tags, strict=True))
            or name.upper() in schemas
        ):
            raise ValueError("ambiguous block profile")
        schemas[name.upper()] = tags
    return schemas


def _instances(doc, expand):
    """Walk placed instances, never combine tags from different levels."""
    remaining = 100_000

    def walk(layout, path, names, valid):
        nonlocal remaining
        for block in layout.query("INSERT"):
            remaining -= 1
            name = block.dxf.name.upper()
            if remaining < 0 or len(path) >= 16 or name in names:
                raise ValueError("unsafe insert expansion")
            current = (*path, block.dxf.handle)
            usable = (
                valid
                and block.mcount == 1
                and visible(doc, block)
                and block.dxf.insert.z == 0
            )
            yield block, current, usable
            if expand:
                nested = block.block()
                if (
                    nested is None
                    or nested.block.is_xref
                    or nested.block.is_xref_overlay
                ):
                    raise ValueError("unresolved insert definition")
                yield from walk(nested, current, names | {name}, usable)

    yield from walk(doc.modelspace(), (), set(), True)


def _readable(doc, attr):
    return (
        visible(doc, attr)
        and not attr.dxf.flags & 1
        and not attr.has_embedded_mtext_entity
        and attr.dxf.insert.z == 0
        and attr.dxf.text
        and attr.dxf.text.isprintable()
        and attr.dxf.text.strip() == attr.dxf.text
    )


def device_candidates(doc, *, tags=("TAG1", "TAG2", "DEVICE", "位号")):
    """Inventory placement evidence. A repeated label is not a device count."""
    allowed = {key.upper() for key in tags}
    claims = []
    rejected = 0
    for block, path, usable in _instances(doc, True):
        attrs = [a for a in block.attribs if a.dxf.tag.upper() in allowed]
        if not attrs:
            continue
        if not usable or len(attrs) != 1 or not _readable(doc, attrs[0]):
            rejected += 1
            continue
        attr = attrs[0]
        value = attr.dxf.text
        if re.fullmatch(r"[A-Za-z]{1,6}[0-9]{1,6}(?:[.-][0-9]+)?", value):
            claims.append(dict(path=path, label=attr.dxf.handle, value=value))
    counts = Counter(c["value"].upper() for c in claims)
    for c in claims:
        c["occurrences"] = counts[c["value"].upper()]
    return dict(
        claims=claims,
        rejected=rejected,
        device_identity_verified=False,
        write_authorized=False,
    )


def observe(doc, *, profiles=None):
    """Opt into nested instances and explicit per-block tag names via profiles."""
    schemas = _schemas(profiles or {})
    found = []
    rejected = 0
    for block, path, usable in _instances(doc, profiles is not None):
        attrs = defaultdict(list)
        for a in block.attribs:
            attrs[a.dxf.tag.upper()].append(a)
        name = block.dxf.name.upper()
        tags = schemas.get(name, TAGS)
        if name not in schemas and not ("CABLE" in attrs or "CORE" in attrs):
            continue
        if (
            not usable
            or any(k in attrs and k not in tags for k in TAGS)
            or any(len(attrs[k]) != 1 for k in tags)
        ):
            rejected += 1
            continue
        values = [attrs[k][0] for k in tags]
        if not all(_readable(doc, a) for a in values):
            rejected += 1
            continue
        cable, core, device, terminal = [a.dxf.text for a in values]
        found.append(
            dict(
                wire=(cable, core),
                port=(device, terminal),
                insert=block.dxf.handle,
                labels=[a.dxf.handle for a in values],
                **({"path": path, "tags": tags} if profiles is not None else {}),
            )
        )
    return found, rejected


def compare(scope, sheets, cores, *, profiles=None):
    """Each sheet supplies frozen (path, sha256) entries dxf, devices and network.

    cores maps each source sheet to its frozen CROSS_CORE table. Compare exact
    physical endpoint pairs, including swaps within an otherwise correct net.
    """
    if (
        len(scope) != 3
        or not all(scope)
        or len(sheets) < 2
        or not cores
        or not cores.keys() <= sheets.keys()
    ):
        raise ValueError("expected one scoped multi-sheet cable set")
    if len({normalize("NFKC", s).casefold() for s in sheets}) != len(sheets) or not all(
        sheets
    ):
        raise ValueError("ambiguous sheet")
    network = {}
    expected = {}
    observed = defaultdict(list)
    digests = set()
    rejected = 0

    def unique(item):
        path, digest = item
        if digest in digests:
            raise ValueError("reused sheet or register")
        digests.add(digest)
        return read_frozen(path, digest)

    for sheet, inputs in sheets.items():
        current = (*scope, sheet)
        devices = table(unique(inputs["devices"]), DEVICE, current)
        states = table(unique(inputs["network"]), NETWORK, current)
        if devices.keys() != states.keys():
            raise ValueError("terminal inventory mismatch")
        network.update({(sheet, *p): tuple(v) for p, v in states.items()})
        path, digest = inputs["dxf"]
        if path.suffix.lower() != ".dxf":
            raise ValueError("expected DXF")
        unique(inputs["dxf"])
        doc = ezdxf.readfile(path)
        if sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError("sheet changed during read")
        ends, bad = observe(doc, profiles=profiles)
        rejected += bad
        for record in ends:
            observed[record["wire"]].append(dict(sheet=sheet, **record))
    aliases = {}
    for sheet, item in cores.items():
        rows = table(unique(item), CROSS_CORE, (*scope, sheet))
        for wire, (dev, pin, remote, other, end) in rows.items():
            for name in (wire[:1], wire):
                folded = tuple(normalize("NFKC", v).casefold() for v in name)
                if aliases.setdefault(folded, name) != name:
                    raise ValueError("ambiguous cable or core identifier")
            if wire in expected or remote == sheet:
                raise ValueError("duplicate or non-cross-sheet core")
            a, b = (sheet, dev, pin), (remote, other, end)
            if (
                a not in network
                or b not in network
                or network[a][0] != "connected"
                or network[a] != network[b]
            ):
                raise ValueError("declared core endpoints disagree with network")
            expected[wire] = frozenset((a, b))
    counts = Counter()
    traces = []
    for wire in sorted(expected.keys() | observed.keys()):
        ends = observed[wire]
        ports = [(e["sheet"], *e["port"]) for e in ends]
        if wire not in expected:
            status = "unexpected"
        elif len(ports) > 2 or len(set(ports)) != len(ports):
            status = "ambiguous"
        elif any(p not in network for p in ports):
            status = "unknown_terminal"
        elif len(ports) < 2:
            status = "incomplete"
        elif set(ports) == expected[wire]:
            status = "match"
        elif all(network[p] == network[next(iter(expected[wire]))] for p in ports):
            status = "same_net_wrong_terminal"
        else:
            status = "net_mismatch"
        counts[status] += 1
        traces.append(
            dict(
                wire=wire,
                status=status,
                observed=ends,
                expected=sorted(expected.get(wire, ())),
            )
        )
    return dict(
        declared=len(expected),
        rejected_blocks=rejected,
        counts=dict(counts),
        traces=traces,
        inputs=sorted(digests),
        scoped_match=not rejected and counts["match"] == len(traces) > 0,
        signoff_verified=False,
        engineering_verified=False,
        write_authorized=False,
    )
