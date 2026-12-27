"""Offline intake for one DWG sheet and two normalized external registers.

File identity and coverage checks cannot attest provenance or approve a drawing.
Reports deliberately omit filenames, identifiers and source rows.
"""

import argparse
import csv
import hashlib
import io
import json
import unicodedata
from pathlib import Path

SCOPE = ["project", "drawing", "revision", "sheet"]
DEVICE = SCOPE + ["device", "terminal", "kind"]
NETWORK = SCOPE + ["device", "terminal", "state", "net"]
CORES = SCOPE + [
    "cable",
    "core",
    "from_device",
    "from_terminal",
    "to_device",
    "to_terminal",
]


def read_frozen(path, expected, drawing=False):
    if path.is_symlink() or not path.is_file():
        raise ValueError("regular input file required")
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        if drawing:
            if not stream.read(6).startswith(b"AC10"):
                raise ValueError("invalid DWG header")
            stream.seek(0)
            for block in iter(lambda: stream.read(1 << 20), b""):
                digest.update(block)
            data = None
        else:
            data = stream.read()
            digest.update(data)
    if digest.hexdigest() != expected:
        raise ValueError("input digest mismatch")
    return data


def table(raw, header, scope):
    rows = csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    if next(rows, None) != header:
        raise ValueError("unexpected register header")
    records = {}
    names = {}
    kinds = {}
    for number, row in enumerate(rows, start=2):
        if len(row) != len(header) or row[:4] != list(scope):
            raise ValueError(f"scope or column mismatch at record {number}")
        for key, value in zip(header, row, strict=True):
            if (
                (not value and key != "net")
                or not value.isprintable()
                or value.strip() != value
            ):
                raise ValueError(f"invalid field at record {number}")
            if key in {"device", "terminal", "net", "cable", "core"}:
                alias = (
                    key,
                    row[4] if key in ("terminal", "core") else "",
                    unicodedata.normalize("NFKC", value).casefold(),
                )
                if names.setdefault(alias, value) != value:
                    raise ValueError(f"ambiguous identifier at record {number}")
        endpoint = row[4], row[5]
        if endpoint in records:
            raise ValueError(f"duplicate endpoint at record {number}")
        if header == NETWORK:
            state, net = row[6:]
            if state not in ("connected", "unconnected") or bool(net) != (
                state == "connected"
            ):
                raise ValueError(f"invalid terminal state at record {number}")
        elif header == DEVICE and kinds.setdefault(row[4], row[6]) != row[6]:
            raise ValueError(f"inconsistent device type at record {number}")
        records[endpoint] = row[6:]
    if not records:
        raise ValueError("empty register")
    return records


def check_cores(cores, devices, network):
    """Validate point-to-point conductors without assuming every net uses a cable."""
    covered = set()
    for index, (a, b, c, d) in enumerate(cores.values(), 2):
        start, end = (a, b), (c, d)
        if start == end or any(
            p not in devices or p not in network for p in (start, end)
        ):
            raise ValueError(f"unknown or repeated core endpoint at record {index}")
        if network[start][0] != "connected" or network[start] != network[end]:
            raise ValueError(f"core and network disagree at record {index}")
        covered.update((start, end))
    return dict(
        cables=len({k for k, _ in cores}),
        cores=len(cores),
        core_endpoints=len(covered),
        connected_without_core=sum(
            state == "connected" and key not in covered
            for key, (state, _) in network.items()
        ),
    )


def assess(drawing, *, scope=None, devices=None, network=None, cores=None):
    read_frozen(*drawing, drawing=True)
    report = {
        "drawing_sha256": drawing[1],
        "missing": [],
        "coverage_complete": False,
        "signoff_verified": False,
        "engineering_verified": False,
        "write_authorized": False,
    }
    if not scope or len(scope) != 4 or not all(scope):
        report["missing"].append("scope")
    tables = {}
    for role, evidence, header in (
        ("devices", devices, DEVICE),
        ("network", network, NETWORK),
    ):
        if evidence is None:
            report["missing"].append(role)
            continue
        data = read_frozen(*evidence)
        report[role + "_sha256"] = evidence[1]
        if "scope" not in report["missing"]:
            tables[role] = table(data, header, scope)
    if cores is not None:
        raw = read_frozen(*cores)
        report["cores_sha256"] = cores[1]
        if not report["missing"]:
            report.update(
                check_cores(
                    table(raw, CORES, scope), tables["devices"], tables["network"]
                )
            )
    if not report["missing"]:
        inventory = tables["devices"].keys()
        terminals = tables["network"].keys()
        report.update(
            devices=len({d for d, _ in inventory}),
            terminals=len(inventory),
            absent_from_network=len(inventory - terminals),
            absent_from_devices=len(terminals - inventory),
            unconnected=sum(not net for _, net in tables["network"].values()),
            coverage_complete=inventory == terminals,
        )
    report["status"] = (
        "needs_independent_review" if report["coverage_complete"] else "incomplete"
    )
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--scope", nargs=4, metavar=tuple(SCOPE))
    for option in ("drawing", "devices", "network", "cores"):
        parser.add_argument(
            "--" + option,
            nargs=2,
            required=option == "drawing",
            metavar=("FILE", "SHA256"),
        )
    args = parser.parse_args()

    def evidence(item):
        return (Path(item[0]), item[1]) if item else None

    result = assess(
        evidence(args.drawing),
        scope=args.scope,
        devices=evidence(args.devices),
        network=evidence(args.network),
        cores=evidence(args.cores),
    )
    with args.output.open("x", encoding="utf8") as out:
        json.dump(result, out, indent=2)
