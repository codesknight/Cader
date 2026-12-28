"""RPi-independent EAGLE holdout replay and separately scored Mic crossing review.

Source revisions are pinned below. Watterott and NorthernWidget license their
designs under CC BY-SA 4.0, OpenEnergyMonitor EmonGLCD under CC BY-SA 3.0.
Keep each paired .sch/.brd in REPOSITORY/STEM. Upstream Watterott and
EmonGLCD paths use hardware/, TLog uses ALog-TLog/, others are at root.
This offline benchmark neither fetches files nor authorizes writes to a CAD drawing.
"""

import argparse
import hashlib
import json
from collections import Counter
from itertools import combinations
from pathlib import Path
from unittest.mock import patch

import eagle_crossings as contacts
import eagle_fanout as fanout
import eagle_holdout as boards
import eagle_lands as lands
import eagle_p369 as layout
import eagle_supply_review as crossing
import walrus_sheet as sheet
from walrus_sheet import require, sha

# Registration b8b3c9dd56605ee530753e57e934d3a746eb00e05a4e9b9a68dd39a70eb97b56.
# All file hashes precede scoring. Two different products share a line
# layout across repositories and are quarantined in their entirety.
REVISIONS = {
    "watterott/FTDI-Breakout": "86ce7939a1b7d252021bcfc53cc53d4c1670b415",
    "watterott/LTR329ALS01-Breakout": "990392294406c6877ef8e11cb8ae475c2548e592",
    "watterott/VEML7700-Breakout": "9eefeb69a5a71d41a8d4ffbe28d2513e083e8690",
    "watterott/ESP-WROOM-Breakout": "6b74a6b2059dfe07ad7cffe218b56f6b72a37913",
    "watterott/Mic-Breakout": "5b1333cee8991a8b8d82509470124f5abcb0c225",
    "watterott/BlueFly-Shield": "b23493fcc79c164705964f3491b1a25553db3573",
    "watterott/HDC1080-Breakout": "dbc55968f4874616d228c51e8edc429a1202cfb3",
    "watterott/ATWINC1500-Breakout": "dbe34e59900ee5451f334af4ecef13c6b1e35be9",
    "watterott/WS2812-Ring": "04584c68faa9cfea214edb3e4c1d72d32f955e68",
    "watterott/RPi-Display": "cfaa0ba1c45d2493d1c1b6d4ec2a68555bffa40e",
    "watterott/RPi-ShieldBridge": "af9d7bcbd05a8ca040a0f837c0760651f2f8d45e",
    "NorthernWidget/ALog-Shield": "80a9fd0600956d8c45d8a10ca74e7fa88fb3bdc8",
    "NorthernWidget/Inclinometer-breakout-SCA100T": "42b801c036f53a520f7366ea455c15cbc7ac7a9b",
    "NorthernWidget/Instrumentation-Amp": "f09308237eeda12bee9bad7baa14e2813b27042c",
    "NorthernWidget/AtlasShield": "4aa976d2bc5e2619d7b658c1c91e513b0b4de94d",
    "NorthernWidget/TLog": "97192397d49d3478f13ca2d3eb9fdcab8e5b4d8f",
    "openenergymonitor/EmonGLCD": "46f3bed13c985f6bf6c2196b961827461f5cece0",
}
P372 = {
    "FTDI-Breakout/FTDI-Breakout_v20": (
        "138019284d870cf455a7f4a6f95a938ff66415a9fe1f1a9a72c59addf6de8f67",
        "49d44d18213b8ce101cd59b2c8d603ef0f41173c3a8ca29c27507983edad08f9",
    ),
    "FTDI-Breakout/FTDI-Breakout_v21": (
        "9ba8a9b50dfd50ef92657d35f8a0a0a7c7a25b0b19ea47a759d465d2a75c1c40",
        "935295ef534e2ea775e0f06714fa51f7c3a474561d34f34c5556809647db3545",
    ),
    "FTDI-Breakout/FTDI-Breakout_v30": (
        "f453e2950e6af9b0dc24a1762cab1d6a20a8a3128ba55e2d6cdb222f8d932649",
        "9e0fe6ed18c0b3e87cce96176cd0ac83224a1d6f931efc597a0e39d83808847d",
    ),
    "LTR329ALS01-Breakout/LTR-329ALS-01-Breakout_v10": (
        "8257b6d571e7ad6a5f74badc537ddbc0e0ccd0eaabd1f2e892477fcd07a1be90",
        "b792a35c2ced92ff212e19480ba5729c7591492bf4757ee51687acbd2609e70d",
    ),
    "VEML7700-Breakout/VEML7700-Breakout_v10": (
        "64aad1a6cc6a0fe3b9580e700bb3c5066ba94a9d3ca105be81194746033953d8",
        "b8908bff7164d80f5454841ed6ddb40c762976aea02d6de57bf022335d7afe45",
    ),
    "ESP-WROOM-Breakout/ESP-WROOM02-Breakout_v10": (
        "89cba9d91e129d9a3f8e18912fc301f02ecddb66e33c001b4e3c0c6cb238fcfd",
        "b827b0a8f526aaf0531d2624088774ae16268286f62de6c3f79938e9d72543f1",
    ),
    "ESP-WROOM-Breakout/ESP-WROOM02-Breakout_v11": (
        "2153cb34d59754df80121c860593b5fec19df1ef6db540da91548d05567b5e8c",
        "b09bbf6a678da72115751a550d2315190b648b4eae0e630535faf6a6ff516157",
    ),
    "ESP-WROOM-Breakout/ESP-WROOM32-Breakout_v10": (
        "371b0e7e46e8b9b2e5213ecd02486a3eb51deccc3a6645def2329c5eef8e09d8",
        "05964ae6f8bca4330045269ce3b3c5d84145cb1c67907093c0c246a174dcb26c",
    ),
    "ESP-WROOM-Breakout/ESP-WROOM32-Breakout_v11": (
        "9d7cb7ff6cca226f182b3af9b90e5e32fdd458940104cd9060c8f7ba915a738a",
        "7c7828dda155e463349c9e120cd46546d55749b3808d3ee2b262da18cb22a5b3",
    ),
    "ESP-WROOM-Breakout/ESP-WROOM32-Breakout_v12": (
        "efba42073c8cc0126e8cfffa8cc073b4c1588a3c2a6c171e1fc3599c000d17ba",
        "d6f13871090c37fabf7bc9e1129d6148d945a891ec1aa18d06c53a85589fc847",
    ),
    "ESP-WROOM-Breakout/ESP-WROOM32-Breakout_v13": (
        "230ed04c6dfb3aef36d11b495948886c50a7cb67e070c601b281c42228f64ab4",
        "c7f0b6860a43cf4c8fdabab25e19010171a9bb668b33ccb62a8ae0c18641e619",
    ),
    "Mic-Breakout/Mic-Breakout_v10": (
        "0357e9f12da9900c4455ecb5470c5fa0501f5b9ea64976953e4eccbe119b5528",
        "944679ed1e2dedaead2377e4df108888cc46f05b8df5176065f7f93fcccf6b9a",
    ),
    "Mic-Breakout/Mic-Breakout_v11": (
        "f424397b43601988c3dd2bb155f537981a058c22f357fbefe4ff8e034ab202b2",
        "6c4f55b04c7f815085f555eda0c59f6af692a0e4d12318b94b4d0dcacffe5045",
    ),
    "Mic-Breakout/Mic-Breakout_v13": (
        "ccd5a7db7929eec31711d95c0c45aea6e6d96f4c7cd1e8d420e95a0dfbe3216f",
        "26fb7ebde45bad837c04da6cbac9feadf162e06ac5482cdcf75bff085d502231",
    ),
    "BlueFly-Shield/BlueFly-Shield_v10": (
        "9a8553611b874073b9ee2643b9658beee87c35c4b8912db8dd16982f23191165",
        "edfe65ba66aaa7ef0f161d653226218d5786c57fddf87a1a2580046de3eb1a10",
    ),
    "HDC1080-Breakout/HDC1080-Breakout_v10": (
        "82fcc6227fc78dfb163b6555f00d3ba989d840b10d399c3545838229f0429c76",
        "85424db1ded5593b76e8708f580c57227f523137f159952e82ccb7c1bded5096",
    ),
    "ATWINC1500-Breakout/ATWINC1500-Breakout_v10": (
        "87afa05a02102fee429837529004c54f9f8ba390e29a68dc3a139daf8904bd62",
        "dee03278ad98efa2546102f288184c17e92c523c48428345e0949105d8e0a7b6",
    ),
    "WS2812-Ring/WS2812-Ring_v10": (
        "082b310de80fa616594b26c38777490225b4b0a30727bfa072cf04a9dc09377f",
        "5e97df64c0457e496d6f2aac089191c035c7f261c44942536e41d79268429416",
    ),
    "RPi-Display/RPi-Display_Bplus_v10": (
        "07351ff70b4ce1a0ef8f2121fefc454385bf148ef68e979ddfaca1200d4a85aa",
        "94d4273cda9856022abf928107d59313b6977e942282fc89343a5c6f2bf253f5",
    ),
    "RPi-Display/RPi-Display_Bplus_v11": (
        "345dbb3d0e3c170ee9ae4733d8545b5f7577f5a2c7438c87ddb47d02d1f5e019",
        "960160ff8361e1a59884189666396aade421fd6583af9db2979196b9da95f115",
    ),
    "RPi-Display/RPi-Display_v10": (
        "a608aa15ed5c4ef4664a2c5ba967c024e9be5b6af80d69b655a765494220ffba",
        "d76dc93352cf0a6c7eab9d801a222240ebc7c3a68008c145b36c04a663d4dfa6",
    ),
    "RPi-ShieldBridge/RPi-ShieldBridge_v10": (
        "f74b9b43bf16101d9b877b9da189a41ba49150ef35ef59d75e4ee3d7751be093",
        "deedaeea1bb43b7a8882523ad09029f4d88c95073c9157f55c1a3b478a776b34",
    ),
    "RPi-ShieldBridge/RPi-ShieldBridge_v11": (
        "6cdcbca1e268bae878949a17a1c268e7293b31b9686f3fce33f1857fd13d3411",
        "3a1fda83d449b130adeb13928c349f1266fc57681ba1142dd10bafb9290d3392",
    ),
    "ALog-Shield/ALog-Shield": (
        "2ee9c6fac80650dab09e7454b0891a2394929d5cfee7adb51764243b59e53bea",
        "a4f6d3279fb920f1c003fd6ae6686007a7e0604bace39591edf99ce1154d5617",
    ),
    "Inclinometer-breakout-SCA100T/inclinometer-breakout-SCA100T": (
        "b992d6694019c603ce01da7986e696eb7066a69ab0b98565f3ae5011b5cacd06",
        "f1853122b09e4977b43ed837bb6b6c1ab64024b40ef3409c2e87555eb7fe9b2c",
    ),
    "Instrumentation-Amp/CMP3_Amp": (
        "8d4ee02d974594b3b664fe97156e1063f539dfe525997cf3fe5396281a06b342",
        "c82649fcb5faebb7e852c3e07f0299988608b48cf8bd3b0b5cc0868a11761a4e",
    ),
    "Instrumentation-Amp/InstrumentationAmp": (
        "3adec1b9fdd9cd1b9662f7fb9a8576f07309993a4f33112ff7ac7b4f065e68ae",
        "bc43a450ac5fcfea1c790874770390c3b61ab7a469650cadd79c40fd2252d505",
    ),
    "AtlasShield/AtlasShield": (
        "3f5df9a0dbef8a1b5aae745efd6ea044d5b009f4a0d205e68ebaf525eff4fdfc",
        "774361e5cdc0fdffcfebc84fbe5dbafe0364f26632eac5b4d7e9f4b5b5159145",
    ),
    "TLog/Logger_v2": (
        "e35f4aa9e50bf98d6120304ceb73f460dc90b7097d919db7dde00f16156d79cc",
        "e11c29e483f0fede5c6a147f31b5a2d976c46e6914a9c57a8016ba7b00f00f8c",
    ),
    "TLog/TLog": (
        "e1eb2a8ad4cedf9dd48766ceff12bbd50bd8d9a299159c583a3d2ddfa1a18f10",
        "698c6c8cd6c1fc0919d05afd6fa7474f3a2433f7e3c2265bc78a8042057acde4",
    ),
    "TLog/TLog_HighSpeedADC": (
        "cccd608e1948bc16a621ef50bdb15c6ecf1ed0c0972eff0baceaf34e83e22e75",
        "a54a38a259d2a12d64faee0a99bb2ad95cf846127622c23fdd39812608bc6101",
    ),
    "TLog/TLog_TopBat": (
        "b4938cf80d1da3388dbb6b1376bbf255b4ef961b391e4857543d8ce1438177fe",
        "969b2efc3bf45bfc3d60761cb55c1085635b8f691511e80aa8ed22da5b08b684",
    ),
    "EmonGLCD/emonGLCD_V1.3": (
        "fe852c68b0753e6e350278172ff1ff8b39c9d83512071681624999fe5a750c1e",
        "cdefcd8f5311620a57f1655d2248e1fce331e0b95295eda46cc2059acefc0737",
    ),
    "EmonGLCD/emonGLCD_V1.4": (
        "75d7be0b01d3ef934f891f22913cf938f6b264ec18b1c83f753669caaa8ba9cc",
        "abe12cb630e0d8dc5bbf6613af98ea020034b5844547663b5d2e04d39d3396fd",
    ),
    "EmonGLCD/emonGLCD_V1.5": (
        "424631232df70660b432c0a8f10f11960a07b0cf7941c6e1112082e05f010a7f",
        "1732b407d8191b7e8a5ae70ab9a6585661fb1e075c072adae27565502791eef8",
    ),
}
EXCLUDED = ("LTR329ALS01-Breakout", "VEML7700-Breakout")
DUPLICATES = {
    "ESP-WROOM-Breakout/ESP-WROOM32-Breakout_v13": "ESP-WROOM-Breakout/ESP-WROOM32-Breakout_v12",
    "EmonGLCD/emonGLCD_V1.5": "EmonGLCD/emonGLCD_V1.4",
}
FIRST = {
    "audit": "e57305de8321476e894326668fb9a386996a376b7e3f0400582d63a8734359c1",
    "fanout": "2e29e40179d76ecc5a60268bfcd0a64ae0f9c4efa0b8afd5f330c7705ba6cf92",
    "predictions": "e13bacb55f156bcf90cde781d22778e1c29189e7024c63225391b160d945c867",
    "results": "cda7f59de0c7b4b1474fded1d5aa08031ffc1086dd4475548ddfc552014a8932",
}
LARGE = "ALog-Shield/ALog-Shield"
BLOB = "0401969707551d3ed489340af37ba7264071a141"
MIC = "Mic-Breakout/Mic-Breakout_v"
DAMAGE = {
    MIC + "10": "92354096f2ea78e165232e72043c51ccf0e9400bf6f5c98d84b12999961988b1",
    MIC + "11": "954b2bb661e24b4c7c1a9776ce4ccc58ee624564157a04721e5d9fcdc78a5f03",
    MIC + "13": "dbb81e9a555e2c0370e4ee059dd838036b44182ef438fd0ad596bdfcf6cc87a0",
}
EXAMPLES = {"p372-15": MIC + "10", "p372-16": MIC + "13"}


def _large(path):
    """Bound the extra 16,178 bytes to one schematic at one revision."""
    absolute = path.absolute()
    size = 2113330
    require(
        absolute.resolve(strict=True) == absolute
        and path.is_file()
        and not path.is_symlink(),
        "invalid local path",
    )
    stat = path.stat()
    require(
        stat.st_nlink == 1 and stat.st_size == size < 3 * 2**20, "invalid size or link"
    )
    with path.open("rb") as stream:
        data = stream.read(size + 1)
    require(
        len(data) == size and sha(data) == P372[LARGE][0], "unfrozen large schematic"
    )
    require(
        hashlib.sha1(
            f"blob {size}\0".encode() + data, usedforsecurity=False
        ).hexdigest()
        == BLOB,
        "unexpected Git blob",
    )
    require(b"<!ENTITY" not in data and b"<![CDATA" not in data, "unexpected XML")
    return data


def _witness(wires, segments, selected, points, pads, heads):
    contact = crossing._existing(wires, segments, selected, points, pads, heads)
    require(len(contact) == 1, "expected one existing crossing")
    ((_, other, _, _),) = contact
    net, ids, pins, entries, marks = next(s for s in segments if other in s[1])
    degree = Counter(p for i in ids for p in wires[i])
    require(
        not entries
        and entries.verified
        and entries.distinct_pins
        and len(pins) == len({x[0] for x in pins}) == 4
        and {p for p, n in pads.items() if n == net} == pins.keys()
        and len(ids) == 6
        and sorted(degree.values()) == [1, 1, 1, 1, 2, 3, 3]
        and {p for p, n in degree.items() if n == 1} == set(pins.values())
        and {p for p, n in degree.items() if n == 3} == marks == set(wires[other]),
        "unverified foreign branch",
    )
    for i, j in combinations(ids, 2):
        a, b = wires[i], wires[j]
        if not sheet.intersects(a, b):
            continue
        common = set(a) & set(b)
        require(
            len(common) == 1
            and not any(sheet.contains(a, p) for p in set(b) - common)
            and not any(sheet.contains(b, p) for p in set(a) - common),
            "overlapping foreign conductors",
        )
    return contact


def simulate(damaged, board):
    """Test a single established interior crossing on four direct, distinct pins."""
    mapping = lands.audit(damaged, board)
    devices, pads, _ = boards._inventory(damaged, board)
    require(
        not any(
            boards.compare_prediction(boards.predict(damaged), devices, pads).values()
        ),
        "reference disagreement",
    )
    before, wires, segments, points = sheet.inspect_sheet(damaged, devices, pads)
    require(
        len(before["faults"]) == 1
        and len(before["missing"]) == 6
        and not before["unexpected"],
        "expected four isolated pins",
    )
    selected = before["faults"][0]["segment"]
    net, ids, pins, entries, marks = segment = segments[selected]
    require(
        not entries
        and entries.verified
        and entries.distinct_pins
        and entries.single_mark
        and entries.four_pad_net
        and len(marks) == 1
        and len(ids) == len(pins) == len({x[0] for x in pins}) == 4
        and {p for p, n in pads.items() if n == net} == pins.keys(),
        "unverified direct leads",
    )
    (spot,) = marks
    found = list(sheet.candidates(wires, segment, points, crossing.LIMIT))
    require(
        spot not in points
        and len(found) == 4
        and {i for i, *_ in found} == set(ids)
        and all(dest == spot for *_, dest in found)
        and found == list(contacts._approaches(wires, segment, spot))
        and len(sheet.components(wires, ids)) == 4,
        "ambiguous approaches",
    )
    arms = [(wires[i][1 - side], wires[i][side]) for i, side, _, _ in found]
    sheet.validate_joint(arms, spot, crossing.LIMIT, count=4)
    schematic = sheet.ET.fromstring(damaged).find("drawing/schematic")
    locations, _, _ = sheet.ports(schematic, schematic.find("sheets/sheet"), devices)
    counts = Counter(locations.values())
    require(
        {p for p, _ in arms} == set(pins.values())
        and all(counts[p] == 1 for p, _ in arms),
        "ambiguous anchor",
    )
    foreign = {
        p
        for k, (_, _, _, ports, dots) in enumerate(segments)
        if k != selected
        for p in ports | dots
    }
    changes = {}
    for (i, side, axis, _), (end, tip) in zip(found, arms, strict=True):
        require(
            not any(sheet.contains((end, spot), p) for p in (points - {end}) | foreign),
            "obstructed span",
        )
        require(
            not any(
                j != i and sheet.intersects((tip, spot), w) for j, w in enumerate(wires)
            ),
            "obstructed gap",
        )
        changes[i] = ("xy"[axis] + str(side + 1), str(tip[axis]), str(spot[axis]))
    existing = _witness(wires, segments, selected, points, pads, set(ids))
    fixed = sheet.patch(damaged, changes)
    after, wires, segments, points = sheet.inspect_sheet(fixed, devices, pads)
    require(
        not any(after[k] for k in ("faults", "missing", "unexpected"))
        and lands.audit(fixed, board) == mapping,
        "incomplete recovery",
    )
    require(
        _witness(wires, segments, selected, points, pads, set(ids)) == existing,
        "changed crossing",
    )
    require(
        sheet.patch(fixed, {i: (k, b, a) for i, (k, a, b) in changes.items()})
        == damaged,
        "inverse failed",
    )
    return fixed, changes, before, after


def _trial(folder, name):
    source, board = (sheet.read(folder / (name + ext)) for ext in (".sch", ".brd"))
    require((sha(source), sha(board)) == P372[name], "unfrozen input")
    devices, pads, _ = boards._inventory(source, board)
    snapshot = sheet.inspect_sheet(source, devices, pads)
    _, (_, arms) = list(contacts.crosses.bare_crosses(snapshot))
    injection = contacts.multi._injection(
        [{"arms": arms}], contacts.multi._shortfalls(source, devices, pads)
    )
    damaged = sheet.patch(source, injection)
    require(sha(damaged) == DAMAGE[name], "different trial")
    fixed, edits, before, after = simulate(damaged, board)
    expected = {i: (attr, b, a) for i, (attr, a, b) in injection.items()}
    if fixed != source or edits != expected or sheet.patch(fixed, injection) != damaged:
        raise AssertionError("incorrect repair")
    return damaged, fixed, devices, pads, edits, before, after


def replay(folder, key):
    return _trial(folder, EXAMPLES[key])


def _parallel(folder, cases, baseline):
    """Reproduce the independent P3.71 arm before the subsequent crossing review."""
    results = {}
    for key, source, board in boards._frozen_inputs(folder, cases):
        row = baseline[key]
        trials = []
        results[key] = {"admitted": row["admitted"], "trials": trials}
        if not row["admitted"]:
            continue
        devices, pads, _ = boards._inventory(source, board)
        snapshot = sheet.inspect_sheet(source, devices, pads)
        options = contacts.multi._shortfalls(source, devices, pads)
        for (_, arms), ref in zip(
            contacts.crosses.bare_crosses(snapshot), row["natural"], strict=True
        ):
            changes = contacts.multi._injection([{"arms": arms}], options)
            damaged = sheet.patch(source, changes)
            require(sha(damaged) == ref["digest"], "different trial")
            trial = {"digest": ref["digest"], "baseline": ref["recovery"]}
            try:
                fixed, edits, stats = fanout.simulate(damaged, board)
            except (ValueError, KeyError, sheet.ET.ParseError) as exc:
                trial.update(status="refused", reason=str(exc))
            else:
                expected = {i: (attr, b, a) for i, (attr, a, b) in changes.items()}
                if (
                    fixed != source
                    or edits != expected
                    or sheet.patch(fixed, changes) != damaged
                ):
                    raise AssertionError("incorrect repair")
                trial.update(status="recovered", edits=len(edits), **stats)
            trials.append(trial)
    return results


def measure(folder, output):
    original = sheet.read

    def scoped(path):
        return _large(path) if path == folder / (LARGE + ".sch") else original(path)

    selected = {k: v for k, v in P372.items() if k.split("/")[0] not in EXCLUDED}
    excluded = []
    for key, pair in P372.items():
        if key in selected:
            continue
        raw = original(folder / (key + ".sch"))
        require(sha(raw) == pair[0], "unfrozen input")
        excluded.append(layout._shape(raw))
    require(
        len(excluded) == 2 and excluded[0] and excluded[0] == excluded[1],
        "different overlap",
    )
    # These two aliases are local to this offline replay and restored even on error.
    with patch.object(sheet, "read", scoped), patch.object(boards, "read", scoped):
        baseline = lands.measure(folder, selected, output)
        for key in P372.keys() - selected.keys():
            require(
                sha(original(folder / (key + ".brd"))) == P372[key][1], "unfrozen input"
            )
        arm = _parallel(folder, selected, baseline)
    with (output / "fanout.json").open("x", encoding="utf8", newline="\n") as stream:
        json.dump(arm, stream, indent=2)
    for name, digest in FIRST.items():
        data = (output / (name + ".json")).read_bytes()
        require(
            sha(data.replace(b"\r\n", b"\n")) == digest, "different first round " + name
        )
    summary = {
        "first": lands.totals(baseline),
        "first_layouts": lands.totals(
            {k: v for k, v in baseline.items() if k not in DUPLICATES}
        ),
        "first_fanout": dict(
            Counter(t["status"] for r in arm.values() for t in r["trials"])
        ),
        "post_reveal": [],
    }
    for name, digest in DAMAGE.items():
        *_, edits, before, after = _trial(folder, name)
        summary["post_reveal"].append(
            {
                "digest": digest,
                "changes": len(edits),
                "missed": len(before["missing"]),
                "matched": after["matched_pairs"],
                "write_authorized": False,
                "engineering_verified": False,
            }
        )
    with (output / "summary.json").open("x", encoding="utf8") as stream:
        json.dump(summary, stream, indent=2)
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path, help="fresh output directory")
    args = parser.parse_args()
    print(json.dumps(measure(args.source, args.output), indent=2))
