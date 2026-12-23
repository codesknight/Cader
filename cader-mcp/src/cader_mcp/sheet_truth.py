"""Score an external, manually assigned partition of named terminals after redraw."""

import argparse
import json
from itertools import combinations
from pathlib import Path


def score(report, truth):
    """Each terminal must refer to exactly one output port and one independent net."""
    if truth["source"] != report["source"] or not truth["terminals"]:
        raise ValueError("unbound truth")
    result = {}
    for i, net in enumerate(report["output_network"]["nets"]):
        for port in net["ports"]:
            if port in result:
                raise ValueError("repeated output port")
            result[port] = i
    seen = set()
    terminals = {}
    for entry in truth["terminals"]:
        name, port, net = entry["name"], entry["port"], entry["net"]
        if (
            not all(isinstance(s, str) and s.strip() for s in (name, port, net))
            or name in terminals
            or port in seen
            or port not in result
        ):
            raise ValueError("ambiguous or missing terminal")
        terminals[name] = (net, result[port])
        seen.add(port)
    if len(seen) < 2:
        raise ValueError("at least two terminals required")
    checks = dict(
        pairs=0, connected=0, missing=[], unexpected=[], unchecked_ports=len(result) - len(seen)
    )
    for a, b in combinations(sorted(terminals), 2):
        expected = terminals[a][0] == terminals[b][0]
        actual = terminals[a][1] == terminals[b][1]
        checks["pairs"] += 1
        checks["connected"] += int(expected)
        if expected != actual:
            checks["missing" if expected else "unexpected"].append([a, b])
    return checks


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("truth", type=Path)
    args = parser.parse_args()
    audit = score(json.loads(args.report.read_bytes()), json.loads(args.truth.read_bytes()))
    print(json.dumps({k: len(v) if isinstance(v, list) else v for k, v in audit.items()}))
    if audit["missing"] or audit["unexpected"] or audit["unchecked_ports"]:
        raise SystemExit(1)
