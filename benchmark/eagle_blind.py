"""Offline P3.78 first-round replay on 28 EAGLE releases from nine projects.

Watterott (hardware/) and NorthernWidget (repository root), CC BY-SA 4.0.
Place each pair in REPOSITORY/STEM.{sch,brd} under the input directory.
No drawing, permission or network access is provided by this benchmark.
"""

import argparse
import json
from collections import Counter
from pathlib import Path

import eagle_branches as branches
import eagle_crossings as contacts
import eagle_fanout as fanout
import eagle_holdout as boards
import eagle_lands as lands
import eagle_p369 as layouts
import eagle_p372 as remote
import eagle_p377 as dual
import eagle_supply_review as supply
import walrus_sheet as sheet
from walrus_sheet import require, sha

# Enrollment 549788491407307243d937078c8a293c771b1fc12dfb126a4d6ef9394f7cfe95
# Input lock c1db4cda46d13c14b0224d65420841cedb8936fd16c811326460bc756eea911f
REVISIONS = {
    "watterott/Wattuino": "4ec06df138cdc0670193cbf62341faccf135b4b3",
    "watterott/FabScan-Shield": "98462201277275e1984864bb9fe643d1af214db9",
    "watterott/LoRa-Bee": "e520d4ac8d24058840262bbb1070fae3bd5c81a2",
    "watterott/LAN-Bee": "81730129cb8da52ea8226668e0fca6adb2e14f4f",
    "watterott/CO2-Ampel": "74d2114c5f10070467c8033bf9d1b68115a52ff3",
    "watterott/mSD-Shield": "57ef8c9512950f529e5364ea2c1e124f7b81a964",
    "watterott/RedFly-Shield": "8780bdff55749634d0986f1b4b9a291d4b94ac51",
    "watterott/WiFi-Bee": "5a6460290980a5244a1a92749b680d529280a13f",
    "NorthernWidget/LiIon-18650-Parallel": "086cb9886aee4af425870db21e3a99d8936cf53d",
}
P378 = {
    "Wattuino/Wattuino-Nanite841_v10": (
        "f627fffb2076eb5c599b3a692ea9da976202b3f0e03116e3eba9997298845232",
        "20b88d17320773c49cd5811a50fa70cd1552dfebed9437160b410ec622f32ae8",
    ),
    "Wattuino/Wattuino-Nanite841_v11": (
        "879f7df8b96f415f1aed1bcccaf77df63600193d16281795c0127f205e7eb608",
        "e8e3e712816981afab9e44f2c75913a4a0b4cff29119089b5a46c6857864581c",
    ),
    "Wattuino/Wattuino-Nanite85_v10": (
        "0c4e5212ccecf2fd04ff8d01c6d0eebb66f00296ccc823c6de0b7fdec1b4771e",
        "3075778dc4e4b9fd38f81e9e76610f100f6db3410247208693e51d3360f5d49f",
    ),
    "Wattuino/Wattuino-Nanite85_v11": (
        "efada190a6f4b8d259d3f94e704ce822f4ede5a9156b19d5dd64aba285051996",
        "c6789d3c2d21d6f73e3410f356cddf90985cad2e273e43ef6a820aa360a8432b",
    ),
    "Wattuino/Wattuino-Pro-Mini-PB_v10": (
        "35b8ebd463ae9f12ecadc959b41dfdc8248df67d6f67e82f8694ee06b248c17a",
        "62bd93aeac50b6c7b8e7fe9145c2d8c0fafbec0e2f56a0ee909cdfcf5d11fb37",
    ),
    "FabScan-Shield/FabScan-Shield_v10": (
        "28ca516ab9d55f06fb440a31a1fea45e280d4bb333cff228d07fe5112d28f922",
        "9ad83494f2a1b4620db68af84258d666707c322d8a94a21af04f8827e6529b04",
    ),
    "FabScan-Shield/FabScan-Shield_v11": (
        "00e5b97a65240008e4a1e8302c420928c7571fd1fa9ee561d568a62a1db36841",
        "cc23ce5d5df1fff4971829bef9c1718bd9037317b1372f70dbc6996bdca4b501",
    ),
    "LoRa-Bee/LoRa-Bee_v10": (
        "67485b90b8869e62b37e64a36e1f52c6fe1f45e90a2be0f4df8154755e27497b",
        "60a1945c5266c185c33021d5145b5421ce0faab8efcca104f14564c44f4b37bc",
    ),
    "LoRa-Bee/LoRa-Bee_v11": (
        "bdecc271d226e54e8a6070e0f3184660b44e276a2422e6069f7ebfcc8b0313c9",
        "3894e60a7266b5a12f9ed370525c4e30e46abfbf6bd788e04f35d6c9b7332044",
    ),
    "LoRa-Bee/LoRa-Bee_v12": (
        "d53ebcee4c1749ef5a1ebf15eec6cd2c7d618694883f8a6eaacf3f695bdd9bf2",
        "5da5900ea3e66335de45e2d9f1df60047f05fbab08d3503b3779c9fb3e004332",
    ),
    "LAN-Bee/LAN-Bee_v10": (
        "bffecce162c954872f75b720ae9970de5e9516c082beb2538ff3d0df3953f56a",
        "58a507b18b52007adc396df521226cfb9ba8efbf955d51fe84dea5985558db41",
    ),
    "LAN-Bee/LAN-Bee_v11": (
        "28bccbaf16d17a294453b9e83e2bdcdc8c50e6eb38068aff473be220077e11df",
        "baf11cfa74f2415f411967f833b67469ca2b2ef87a864399899cfad480f43c2f",
    ),
    "LAN-Bee/LAN-Bee_v12": (
        "05b489f43c1f5b73416cccafb3182cd9b3f74eeacb57c0407820a3cb60b58a17",
        "8af202efa8d8998d80fbd873eb23e7514e7f10ea1188c5d0daba7bf231fb61e4",
    ),
    "CO2-Ampel/CO2-Ampel-Pro_v12": (
        "5c7c0f75ce9d5696a89fa325c7fd2df2d56b739a4aab9df2528c465e90605679",
        "65b8f39b0ded7bc76404938e06fa616c47ffc30e78c09417a55bd5f60806a28c",
    ),
    "CO2-Ampel/CO2-Ampel_v10": (
        "aa1d92e96b5736f37fee161b38772ea1726e88419bda6b14db9940f1108217ab",
        "e43cddb0c793f95f2f667462f8a12285aa0ada70d65d2f88b0941b3e14c0ad4c",
    ),
    "CO2-Ampel/CO2-Ampel_v11": (
        "8c68800031a3586ed4c34b831534d5a4a3f67db3752573c976c3b12a6db11b21",
        "19ce91434e48ca33401e18f87c3028f5f85626892022b055069b5c20925caf63",
    ),
    "mSD-Shield/mSD-Shield-Mega_v10": (
        "730d0ffe9ecd492852587255f99291bdf072fb9ad739945fb8557d4d2c1fb831",
        "9bbe3aa6e2fbb2bdab031f4bfcb279ae27a33655c509e943887efa8b51c888de",
    ),
    "mSD-Shield/mSD-Shield-Mega_v11": (
        "04d6ac1213a56dcdf1c01da2898e302bcd73bd299b8e1f83a8541a20f33d6004",
        "c48e08c556c84e1955c7d67a56cec2701b7ae6d4d869f39066d3b31f5fc15087",
    ),
    "mSD-Shield/mSD-Shield-Mega_v12": (
        "9ae3d8681c81b3e2ba3473c760f1701b4d07afcb50b8951a89ee40b7ed6d8c27",
        "0df05485a9246927fd3f49233ca5658677f7d4f3f87e517bb93536330a7b8650",
    ),
    "mSD-Shield/mSD-Shield_v10": (
        "f922df87d5a72bfb311854cad40d23d3fa87169854d256e254c9c175b8a06545",
        "afdf411a84455e2433c01a677aeff399989c6111b10930a75c9745ff2c54cfdb",
    ),
    "mSD-Shield/mSD-Shield_v11": (
        "9b632b9f2aded68e66aa5f6b50263f682e4df5125bd73959aaa2ed78e5dbcf3f",
        "e7ceb9bfe40921833aaa2d4ebd7e1a5c195cf7b81839b21ba1344e1888a34d41",
    ),
    "RedFly-Shield/RedFly-Shield_v11": (
        "90f2068534fc64cdadfbebb34879e80c2e8e776acaf01773f2b94be1bfaf784b",
        "c7a2a7f9fae94c15d950b3a850e939d364c617a0df69b919df6f0a5f7c47b33a",
    ),
    "RedFly-Shield/RedFly-Shield_v12": (
        "0bb56b48f8bd34bb06956248d184055c8063088c90ae771ad9b581d53bf59fdf",
        "8c681606158335e7f053af1d3ed664265e1712441352126ba3ab05f684d124c8",
    ),
    "RedFly-Shield/RedFly-Shield_v13": (
        "b26c6de02d3af6e46f6877fd8bcfdbd5ec18430c69f9dfa747bfad500d04ac95",
        "7ed5b806650695cf691f0d6b3f007122abfcc132f2f803276a1cde28bb9b3a65",
    ),
    "RedFly-Shield/RedFly-Shield_v14": (
        "4f4c957fc5c7cf78ca742c8bb6cab43e775cf04ddc6af3fc2441c3c867e948bb",
        "a04ec7eabad77fef24889c2f06c6731172e699ac1867428a1a9749779ec5de6a",
    ),
    "WiFi-Bee/WiFi-Bee_v10": (
        "6d92693cbe895bc8144b9680692fc26363ee07741eb3679c3867a5a8d0a7bcfa",
        "c3d7a919735202bd54096799e27d5cca69a2ec49bf61b6383dd36dd1cf45468a",
    ),
    "WiFi-Bee/WiFi-Bee_v11": (
        "7b13915c4dc604df07d1883093054d1947a906148a72dc7982c5ddc2908f360f",
        "fffb5c26bdcb1144596f8667510c07720b634d3574eb93226991137aa97f1845",
    ),
    "LiIon-18650-Parallel/batt18650parallel": (
        "d61c46747c93aab0dfff9dd78d57db9384b8ead545a522561525262d9a221089",
        "d55debd811ecf32b1efb8479cd77b803fe640946325f0b5cb251c074e2156c0a",
    ),
}
DUPLICATES = {
    "LAN-Bee/LAN-Bee_v11": "LAN-Bee/LAN-Bee_v10",
    "WiFi-Bee/WiFi-Bee_v11": "WiFi-Bee/WiFi-Bee_v10",
}
FIRST = {
    "predictions": "0069813d8a935daa61b48b05a21102583c75125a8e3ef7d98a321ac5eed47271",
    "results": "bde7e94fc392cdbb62aad1bb15de45ecb69d30285ca13832dbdd720eccda6532",
    "audit": "33facb14290eeed10ca4b2d6fc880f258dd0f9f8bfe9fbb0fc201846e69588e5",
    "fanout": "ac9b5cfc4f45dac4cc8045bf40fff2a57147c0587261a8c82538aed09cb501f5",
}


def _dual(damaged, board):
    result, info = dual.evaluate(damaged, board)
    if result is None:
        raise ValueError(info["reason"])
    return result


def _grade(method, damaged, board, source, changes):
    """The reference and mutation record are available only to the grader."""
    try:
        result = method(damaged, board)
    except (ValueError, KeyError, sheet.ET.ParseError, ArithmeticError) as error:
        return {"status": "refused", "reason": str(error)}
    fixed, edits = result[:2]
    expected = {i: (attr, b, a) for i, (attr, a, b) in changes.items()}
    if edits != expected or fixed != source or sheet.patch(fixed, changes) != damaged:
        raise AssertionError("incorrect repair")
    return {"status": "recovered", "edits": len(edits)}


def _trials(source, board, row):
    devices, pads, _ = boards._inventory(source, board)
    snapshot = sheet.inspect_sheet(source, devices, pads)
    crosses = contacts.crosses.bare_crosses(snapshot)
    methods = {
        "supply": supply.simulate,
        "fanout": fanout.simulate,
        "remote": remote.simulate,
        "branches": branches.simulate,
        "dual": _dual,
    }
    trials = []
    for (_, arms), ref in zip(crosses, row["natural"], strict=True):
        options = contacts.multi._shortfalls(source, devices, pads)
        changes = contacts.multi._injection([{"arms": arms}], options)
        require(len(changes) == 4, "incomplete mutation")
        damaged = sheet.patch(source, changes)
        require(sha(damaged) == ref["digest"], "different trial")
        results = {
            key: _grade(method, damaged, board, source, changes)
            for key, method in methods.items()
        }
        recovered = any(r["status"] == "recovered" for r in results.values())
        trials.append(
            {
                "digest": ref["digest"],
                "baseline": ref["recovery"],
                "methods": results,
                "status": "recovered" if recovered else "refused",
            }
        )
    return trials


def _verify(output, name):
    data = (output / (name + ".json")).read_bytes().replace(b"\r\n", b"\n")
    require(sha(data) == FIRST[name], "different first round " + name)


def frozen_round(folder, output, cases, duplicates, verify):
    require(layouts.distinct(folder, cases) == duplicates, "layout overlap changed")
    baseline = lands.measure(folder, cases, output)
    for name in ("predictions", "results", "audit"):
        verify(output, name)
    results = {}
    for key, source, board in boards._frozen_inputs(folder, cases):
        row = baseline[key]
        trials = _trials(source, board, row) if row["admitted"] else []
        results[key] = {"admitted": row["admitted"], "trials": trials}
    with (output / "fanout.json").open("x", encoding="utf8", newline="\n") as stream:
        json.dump(results, stream, indent=2)
    verify(output, "fanout")
    return baseline, results


def measure(folder, output):
    baseline, results = frozen_round(folder, output, P378, DUPLICATES, _verify)
    trials = [t for row in results.values() for t in row["trials"]]
    return {
        "first": lands.totals(baseline),
        "distinct_layouts": lands.totals(
            {k: v for k, v in baseline.items() if k not in DUPLICATES}
        ),
        "experiments": dict(Counter(t["status"] for t in trials)),
        "per_method": {
            name: dict(Counter(t["methods"][name]["status"] for t in trials))
            for name in trials[0]["methods"]
        }
        if trials
        else {},
    }


# Post-reveal experiment. This separate, guarded trial never moves either of the
# two coincident markers that the natural four-arm benchmark could not resolve.
WATT = "Wattuino/Wattuino-Nanite841_v10"
EXAMPLES = {"p378-20": WATT}
DAMAGE = {WATT: "1a7b90c449309996e73698fd8d901b0e723a72ae0b17307a6ca7d040e74e485d"}


class InsufficientTargets(ValueError):
    """No eligible set of four tee ends on this drawing."""


def independent(source, devices, pads):
    """Choose four distinct three-arm locations, cycling through sorted nets."""
    proof, wires, _, points = sheet.inspect_sheet(source, devices, pads)
    require(
        not any(proof[k] for k in ("faults", "missing", "unexpected")),
        "unverified source",
    )
    marks = Counter(
        sheet.xy(m)
        for m in sheet.ET.fromstring(source).findall(
            "drawing/schematic/sheets/sheet/nets/net/segment/junction"
        )
    )
    degree = Counter(p for wire in wires for p in wire)
    options = sheet.shortfalls(source, devices, pads)
    chosen, seen = {}, set()
    for j in range(max(map(len, options.values()), default=0)):
        for _, items in sorted(options.items()):
            if len(items) <= j:
                continue
            idx, edit = items[j]
            tip = wires[idx][int(edit[0][1]) - 1]
            if (
                tip in seen
                or idx in chosen
                or marks[tip] != 1
                or degree[tip] != 3
                or tip in points
            ):
                continue
            chosen[idx] = edit
            seen.add(tip)
            if len(chosen) == 4:
                return chosen
    raise InsufficientTargets("insufficient non-overlapping three-arm targets")


def _lead_trial(source, board):
    mapping = lands.audit(source, board)
    devices, pads, _ = boards._inventory(source, board)
    require(
        not any(
            boards.compare_prediction(boards.predict(source), devices, pads).values()
        ),
        "reference mismatch",
    )
    changes = independent(source, devices, pads)
    damaged = sheet.patch(source, changes)
    # Localize from the damaged sheet and independently read board data.
    fixed, edits, before, after = sheet.repair(damaged, devices, pads, sheet.D("0.6"))
    require(
        len(edits) == 4
        and before["missing"]
        and not before["unexpected"]
        and after["matched_pairs"] == before["matched_pairs"] + len(before["missing"])
        and fixed == source
        and edits == {i: (field, b, a) for i, (field, a, b) in changes.items()}
        and sheet.patch(fixed, changes) == damaged
        and lands.audit(fixed, board) == mapping,
        "independent lead replay failed",
    )
    return damaged, fixed, devices, pads, edits, before, after


def replay(folder, key):
    name = EXAMPLES[key]
    _, source, board = next(boards._frozen_inputs(folder, {name: P378[name]}))
    trial = _lead_trial(source, board)
    before, after = trial[-2:]
    require(
        sha(trial[0]) == DAMAGE[name]
        and len(before["faults"]) == 4
        and len(before["missing"]) == 26
        and after["matched_pairs"] == 114,
        "unexpected damage",
    )
    return trial


def independent_review(folder, output):
    """Run one post-reveal challenge per admitted layout, keeping all exclusions."""
    for name in FIRST:
        _verify(output, name)
    baseline = json.loads((output / "audit.json").read_bytes())
    rows = {}
    for key, source, board in boards._frozen_inputs(folder, P378):
        if key in DUPLICATES or not baseline[key]["admitted"]:
            continue
        try:
            damaged, _, _, _, _, before, after = _lead_trial(source, board)
        except InsufficientTargets:
            rows[key] = {"status": "insufficient_targets"}
        else:
            rows[key] = {
                "status": "recovered",
                "damaged": sha(damaged),
                "faults": len(before["faults"]),
                "restored": len(before["missing"]),
                "pairs": after["matched_pairs"],
            }
    with (output / "independent.json").open(
        "x", encoding="utf8", newline="\n"
    ) as stream:
        json.dump(rows, stream, indent=2)
    return dict(Counter(row["status"] for row in rows.values()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--independent",
        action="store_true",
        help="also run a separate post-reveal tee challenge",
    )
    args = parser.parse_args()
    results = measure(args.folder, args.output)
    if args.independent:
        results["post_reveal"] = independent_review(args.folder, args.output)
    print(json.dumps(results, indent=2))
