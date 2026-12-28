"""Replay the three size-excluded Watterott revisions without changing ordinary readers.

https://github.com/watterott/RPi-FabScan-HAT/tree/a88d2a9cd92ab1b2e5ae5bd004b68311d860972b/hardware
CC BY-SA 4.0 per the README at that revision. Supply local .sch and .brd
files under RPi-FabScan-HAT/. No files are fetched by this benchmark.
"""

import argparse
import hashlib
import json
from pathlib import Path

import eagle_crossings as contacts
import eagle_four_arm as crosses
import eagle_holdout as boards
import eagle_lands as lands
import walrus_sheet as sheet
from walrus_sheet import require, sha

# Registration 9d5c469424cf2ffe5c1e3975f6ff6cca61634a3b00e57a4e456caef8945497c8.
# In each pair, the schematic precedes the board. Byte count, Git blob ID, SHA-256.
P371 = {
    "RPi-FabScan-HAT/RPi-FabScan-HAT_v10": (
        (
            275725,
            "de494300f065909ba45179e7b9d172fde634d700",
            "7f19901097a9ad3b48a3192926596b0f6c1aabca337a4f4cdc053a8aae009cc2",
        ),
        (
            2826686,
            "ab66fc3911795dbfb28646164c8be81ca57e4d52",
            "b8f072cefc2851cb3b5775fa964c125b289dea507729f17b990514586da961ea",
        ),
    ),
    "RPi-FabScan-HAT/RPi-FabScan-HAT_v11": (
        (
            294509,
            "74f84c55a945f12641755c4b1f2c378331a8d9dc",
            "72c7c9bead4ec1082f8a5a5eb639951238d0757eb6d655aa1f1ff9561523a3ec",
        ),
        (
            2835434,
            "fb33590477441ad83c977ce9e9ba7c63249594d8",
            "de3b96cf341078144776848e44644b9c7f5482aaeefe8a9ac1cf3bb090453a21",
        ),
    ),
    "RPi-FabScan-HAT/RPi-FabScan-HAT_v12": (
        (
            339917,
            "70fcb39958b9e1a66175b9c475ac98b329c9cb4b",
            "bfd2a788abd4ee841f0dc58a3884e6788bd1e1616a00d7cba379f26c0ab1cf8a",
        ),
        (
            2851126,
            "42671d342e2eb69d50914622cc1b2d097f9b3b14",
            "e829d2c1ffa00965ff0678fc0119c572357bee16161edb4f734f40eb737e3dcd",
        ),
    ),
}

# Original Windows output, including CRLF. v12 repeats the v11 line layout.
FIRST = {
    "predictions": "d04f01b31c6132b9edf297a4c6a6bacf0bdb218a91d62a3a3eee82d49f7d08e0",
    "results": "c983c357cf9be3f50f190ac9b5437754967896fdc58e757f3c2e424c53e7ed2f",
    "audit": "4a3894516dae9669af976c9a3359fe0ffd7db3060b7e3fe5936bffbde41c3248",
}


def read_locked(folder, key, suffix):
    """The additional MiB applies only to three exact PCB blobs in this module."""
    require(key in P371 and suffix in (".sch", ".brd"), "unregistered input")
    pcb = suffix == ".brd"
    size, oid, digest = P371[key][int(pcb)]
    require(0 < size < (3 if pcb else 2) * 2**20, "unexpected size limit")
    path = folder.absolute() / (key + suffix)
    require(
        path.resolve(strict=True) == path and path.is_file() and not path.is_symlink(),
        "invalid local path",
    )
    stat = path.stat()
    require(stat.st_nlink == 1 and stat.st_size == size, "invalid input size or link")
    with path.open("rb") as stream:
        data = stream.read(size + 1)
    require(len(data) == size and sha(data) == digest, "unfrozen input")
    require(
        hashlib.sha1(
            f"blob {size}\0".encode() + data, usedforsecurity=False
        ).hexdigest()
        == oid,
        "unexpected Git blob",
    )
    require(b"<!ENTITY" not in data and b"<![CDATA" not in data, "unexpected XML")
    return data


def _save(output, name, value):
    raw = json.dumps(value, indent=2).replace("\n", "\r\n").encode()
    with (output / (name + ".json")).open("xb") as stream:
        stream.write(raw)
    require(sha(raw) == FIRST[name], "different first-round " + name)


def measure(folder, output):
    """Use the original predictors and scorers. Any changed result fails replay."""
    output.mkdir(parents=True, exist_ok=False)
    predictions = {}
    for key in P371:
        devices, pads = boards.predict(read_locked(folder, key, ".sch"))
        predictions[key] = devices, sorted(pads.items())
    _save(output, "predictions", {"predicted": predictions, "failed": {}})
    results, reports = {}, {}
    for key in P371:
        source = read_locked(folder, key, ".sch")
        board = read_locked(folder, key, ".brd")
        devices, pads, _ = boards._inventory(source, board)
        guessed, terminals = predictions[key]
        difference = boards.compare_prediction(
            (guessed, dict(terminals)), devices, pads
        )
        require(not any(difference.values()), "reference disagreement")
        results[key] = row = crosses._score(source, devices, pads)
        mapping = lands.audit(source, board)
        snapshot = sheet.inspect_sheet(source, devices, pads)
        trials = contacts._trials(source, devices, pads, snapshot, False)
        reports[key] = {
            "baseline": row["status"],
            "mapping": mapping,
            "admitted": row["status"] == "checked" and mapping["status"] == "matched",
            "natural": [
                {"recovery": trial["status"], **observed}
                for trial, observed in zip(row["natural"], trials, strict=True)
            ],
            "derived": row["derived"]["status"],
        }
    _save(output, "results", results)
    _save(output, "audit", reports)
    return reports


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path, help="fresh output directory")
    args = parser.parse_args()
    print(lands.totals(measure(args.source, args.output)))
