"""Compare explicit cable end attributes across sheets with external registers.

One revision of one drawing set per call. Network names are project-wide.
The covered scope is the declared point-to-point cables, not local jumpers.
"""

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


def observe(doc):
    found = []
    rejected = 0
    for block in doc.modelspace().query("INSERT"):
        attrs = defaultdict(list)
        for a in block.attribs:
            attrs[a.dxf.tag.upper()].append(a)
        if not ("CABLE" in attrs or "CORE" in attrs):
            continue
        if (
            block.mcount != 1
            or not visible(doc, block)
            or block.dxf.insert.z != 0
            or any(len(attrs[k]) != 1 for k in TAGS)
        ):
            rejected += 1
            continue
        values = [attrs[k][0] for k in TAGS]
        if any(
            not visible(doc, a)
            or a.dxf.flags & 1
            or a.has_embedded_mtext_entity
            or a.dxf.insert.z != 0
            or not a.dxf.text
            or not a.dxf.text.isprintable()
            or a.dxf.text.strip() != a.dxf.text
            for a in values
        ):
            rejected += 1
            continue
        cable, core, device, terminal = [a.dxf.text for a in values]
        found.append(
            dict(
                wire=(cable, core),
                port=(device, terminal),
                insert=block.dxf.handle,
                labels=[a.dxf.handle for a in values],
            )
        )
    return found, rejected


def compare(scope, sheets, cores):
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
        ends, bad = observe(doc)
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
