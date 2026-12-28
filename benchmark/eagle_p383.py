"""Offline replay of 23 paired editions from 12 additional CC BY-SA 4.0 projects.

Use ROOTS at their pinned commits. Copy REPOSITORY/STEM.{sch,brd} from
hardware/ (Watterott) or the subdirectories below (NorthernWidget).
The four files are checked separately against the first run, in order.
"""

import argparse
import json
from collections import Counter
from math import isfinite
from pathlib import Path

import eagle_blind as blind
import walrus_sheet as sheet
from walrus_sheet import require, sha

SUBDIRECTORIES = {
    "Haar_HardMount": "Hardware",
    "Haar": "Hardware/legacy",
    "BusBreakout_I2C": "BusBreakout_I2C",
    "BusBreakout_I2C_Mini": "BusBreakout_I2C_Mini",
    "RS485_Breakout": "RS485_Breakout",
    "Switched_I2C": "Switched_I2C",
    "5v_LP_Test_Control": "Hardware/5V_LP_Test",
    "5v_LP_Test_Mod": "Hardware/5V_LP_Test",
    "Okapi": "Hardware",
    "LiDAR_Lite_Interface_HardSwitch": "Hardware",
    "LiDAR_Lite_Interface": "Hardware/UntestedDesigns/Basic",
    "LiDAR_Lite_Interface_CAN": "Hardware/UntestedDesigns/HandSolder",
}
ROOTS = {
    "watterott/WingFly-Shield": "48de7c40961679301e7848b2c6cc07ef18c3673e",
    "watterott/GLCD-Shield": "845f94f4e66f09d581e9072cb0a4b94c5ac5bd0d",
    "watterott/S65-Shield": "44dcb4cdf43b06ce064d883f2c0b92bb99f4dab2",
    "watterott/TOS100-Shield": "84bd2d763405ca38a9785621f13cdd1a7c1f0a02",
    "watterott/RPi-DPI-HAT": "04708e0d29a323959c5974bfad1ba647a91ea13e",
    "watterott/Robo-Badge": "5cd5952e1d620822b65d208229b6f4f841f77ac7",
    "watterott/CAM-M8Q-Breakout": "8a38b3b679b355d963e4c16aeb7896612da2d831",
    "watterott/RTC-Breakout": "e9f17b988057728e8e2653a6a655e735d7cf1f29",
    "NorthernWidget/Project-Haar": "dd93a1eb60395d5a828cc5d1aa93cd9ae974a78c",
    "NorthernWidget/Project-Ophiura": "22472bdbec16f6a1d1442d082b865374e9548757",
    "NorthernWidget/Project-Okapi": "8e5b954f0c3295413c85cbf03562c7d2e06e8ffd",
    "NorthernWidget/Project-Apis": "59de93ba02979bbf57ca68f667877f71b069d9c3",
}
P383 = {
    "WingFly-Shield/WingFly-Shield_v10": (
        "b923f92486d52c402d793f7398650f0bfc574f825e586221cffef28a1815f433",
        "36991c8cddef23ecd33bcc8d6a8c7f2f324d2a50e4a0279bbf33d03a1200b29d",
    ),
    "GLCD-Shield/GLCD-Shield_v10": (
        "66a26cdbe6398cc28db43e11b7f2fcc0e60876855f3c041729b6652f7f338a84",
        "97f8c47751ec3f82bab6ba473a1d2067ecc7099f5d437913b5a0fa31359023a4",
    ),
    "S65-Shield/S65-Shield_v11": (
        "458a1c31ff8cfb5816efa39fc9e1db3bf5ea165ed75a65cd53917190216d16f9",
        "eee082d6bdd89a0357a65ff501dfc157e63030a64a51f7f36d7f8b1c5775e66b",
    ),
    "S65-Shield/S65-Shield_v12": (
        "55039139b9b98dd9fc2e13ae08b4a0080021c039510ced4e48d1b089698f08b3",
        "0b1f7b0dbc67ce2a61b1385bc729235ec78504466c1c53c692acee3dae4720fb",
    ),
    "TOS100-Shield/TOS100-Shield_v16": (
        "a765c8f4d24beb2cbad12ba4a4b815a0153861e60cdec544e9139294537031f1",
        "c27a071f68e2ba8d0b25a218a98d475b20bc76cd47c24e563213413f844d8e2a",
    ),
    "RPi-DPI-HAT/RPi-DPI-HAT_v10": (
        "27aef2fbbcc5271781eb5f0dbbfe2a58f1eb422823f635134e8f364278c7496d",
        "d69b6c3be91b29d046bf726eb20b3aeac85fb287d2f44deaf31e46d54af61fdf",
    ),
    "Robo-Badge/Robo-Badge_v10": (
        "577244603525e7a280427bfdadd954b32d99f7f0f469f3a43aaf43acdd057880",
        "05e111c5d0a9718cc92cd0f68aca46f1b4d74634e226d69371c2298093afefcc",
    ),
    "CAM-M8Q-Breakout/CAM-M8Q-Breakout_v10": (
        "66b9329aa59d2cb571554dce0ba44b13367ed67ffb0e0a06d6075bd2b5f0c510",
        "b870956f93f8485ad73beecba1a6905e9cebe3e81aacbb0fc816548840f51dcd",
    ),
    "CAM-M8Q-Breakout/CAM-M8Q-Breakout_v11": (
        "151270e577646cff1a6f2100e2db22eccbf01c0d99d35ae09fd9e4c960de047f",
        "3e6efa0c270112e6322844d57e37f8e8dd00b52240f0de5f647130d0d73d5a27",
    ),
    "CAM-M8Q-Breakout/CAM-M8Q-Breakout_v12": (
        "13054907a0ce5e926aa02988c658575988fa51ffa81de0acd4ac5ea8d9f7e723",
        "9158b0a6d04c4c0929ea415bcf179b43a3b4bec77e2b4c4ba99ee96992ba853c",
    ),
    "RTC-Breakout/RV8523-RTC-Breakout_v10": (
        "f868c85f9b9f18235d65b4926138b1c52acb4e7cb3291dc762c92cc913769e4d",
        "1d850b9d7d5f69a63dcb29a4d273bfd895f70ac8a60970ddbaeb6339dea56851",
    ),
    "Project-Haar/Haar_HardMount": (
        "8ddd2f2be139340a7c1dd37fd990840d89835e07565698a3020c9ca1eb2d7ffe",
        "8d692c54ded79bcb1324b20dd4a8bdb26f02a39b92a9834632a9e85c38906f1b",
    ),
    "Project-Haar/Haar": (
        "74a6e09ce5fa6d5414c15438f7f444ebf6b56208e442248b4c7535fab60e4c24",
        "1de8fe1b55856748b2b838f01501fb063a49851d1749b3d1c9473bc4edc2c45a",
    ),
    "Project-Ophiura/BusBreakout_I2C": (
        "dfbb72bfb743e3af25aa874e1fd86005eb0605e1e72c23bce4be8956a1d35dff",
        "292727d89097b2610a71c091fbad6f708bd781121af14bd66b1ae25ce30d09bf",
    ),
    "Project-Ophiura/BusBreakout_I2C_Mini": (
        "b0b97a1146ef82c7278a89d90aec0d486b95017fd5f3b351646d9a95ec1f31cc",
        "409fc9464863ed500b2db783fa759309f23ce7ec78d969e630285f651b49e725",
    ),
    "Project-Ophiura/RS485_Breakout": (
        "a5b566ef5d5d3a0890753ec922147cee93159f5c140de16f72261c32ce4e1dbd",
        "03dee931724f0acf3f8a617b61068ff50e5f1cf1656c58561f2a2e390880ea08",
    ),
    "Project-Ophiura/Switched_I2C": (
        "697c95e8215702f1e3f5cbbdab4b41a185581954004bc53489be32b9189f8f5f",
        "1c0514fdde0b07e9bac6f0b3e218a5732b226b4b054e4276fa91c45f18e0d246",
    ),
    "Project-Okapi/5v_LP_Test_Control": (
        "965a381ed07379b9bd17b948bdde895d888e2d36f7e984427a1454c7a92e925c",
        "8ad2330579b9915d24700bc3be7d583acff73bad3f54babc5687a6dda77c29ed",
    ),
    "Project-Okapi/5v_LP_Test_Mod": (
        "7e071ff331ffa1096449d9fd3cbc63a6225d6ee7aac8741c1eead136052ae673",
        "58f48dd2b88837578fc19ce4a210290ab30455c54d5f60fc66c0c09b613297ef",
    ),
    "Project-Okapi/Okapi": (
        "6ef03a495a84f57b3f3852085f8a4f83c66c3eb9f2c4036b11cd095d04645a5b",
        "918268b6b6750826988f74192e5b985067bb6ccdd12815560808d8f24740d8e1",
    ),
    "Project-Apis/LiDAR_Lite_Interface_HardSwitch": (
        "304907931599c4cc5cd113cd5a6b992912e1957e9b917f6c03d61a8db8d3598e",
        "79eef2feead989a2c165609201f0bb80b43363dfe1c21079303c5845a931d760",
    ),
    "Project-Apis/LiDAR_Lite_Interface": (
        "a87f3b7aadc93ea259985e9671bf83392144869b926b377704e0133d7fb66bf1",
        "becb52eabe1356ea476eb9e07ffccbebf283dd11840afdb45faaefd24a7cdf9f",
    ),
    "Project-Apis/LiDAR_Lite_Interface_CAN": (
        "31515fcf4399980d8e755beb4abc8415b94d991fe417affb74d7d70b2241d58b",
        "bba3987e32585266bf7b6c04f5f5a6365e69bd59a64f793074c845750831ac6a",
    ),
}
FIRST = {
    "predictions": "baaf7da695741190f9a420b0a621ae997eea54ee7a0bfe72434bf0db27db90b2",
    "results": "3d121e09e818c82920a42b6a832a52e71bc9ccd9c15bf7e75ee64b384ce843d3",
    "audit": "a49ce8499e2d8a1a30d95cfea4149d4b6a89c3bf17f3b8c16cc42fde5913e044",
    "fanout": "2f88a58513a3150e6bec7a5d7fda1b0d58ae346d5f7f3af7263cc9960ce8e2b9",
}
CAM11 = "CAM-M8Q-Breakout/CAM-M8Q-Breakout_v11"
CAM12 = "CAM-M8Q-Breakout/CAM-M8Q-Breakout_v12"
DUPLICATES = {CAM12: CAM11}


def _verify(output, name):
    data = (output / (name + ".json")).read_bytes().replace(b"\r\n", b"\n")
    require(sha(data) == FIRST[name], "different P3.83 first round " + name)


def outcomes(results):
    # Count each identical mutation only once, even if several solvers succeed.
    counts = Counter()
    seen = set()
    for row in results.values():
        for trial in row["trials"]:
            digest = trial["digest"]
            require(digest not in seen and row["admitted"], "unexpected trial")
            seen.add(digest)
            base, test = trial["baseline"], trial["status"]
            require({base, test} <= {"recovered", "refused"}, "unscored trial")
            counts[
                ("neither", "experiments_only", "baseline_only", "both")[
                    2 * (base == "recovered") + (test == "recovered")
                ]
            ] += 1
    return dict(counts)


def measure(folder, output):
    baseline, trials = blind.frozen_round(folder, output, P383, DUPLICATES, _verify)
    rows = {}
    for scope, skip in (("editions", {}), ("distinct_layouts", DUPLICATES)):
        rows[scope] = {
            "baseline": blind.lands.totals(
                {k: v for k, v in baseline.items() if k not in skip}
            ),
            "matched_trials": outcomes(
                {k: v for k, v in trials.items() if k not in skip}
            ),
        }
    return rows


def supply_spacing(text):
    """Check the observed SHX rectangles, without claiming ink overlap."""
    require(set(text) == {"before", "undo", "fixed", "clean"}, "missing supply print")
    measurements = []
    for _, notes in text.values():
        labels = []
        for name in ("VCC-VIO", "VCCIO"):
            candidates = []
            for value, x1, y1, x2, y2 in notes.elements():
                if value != name:
                    continue
                require(
                    all(isfinite(n) for n in (x1, y1, x2, y2)),
                    "invalid annotation rectangle",
                )
                if abs(y2 - y1) < abs(x2 - x1):
                    candidates.append(
                        (min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2))
                    )
            require(len(candidates) == 1, "ambiguous supply caption")
            labels.append(candidates[0])
        a, b = labels
        require(
            a[0] < b[0] < a[2] < b[2] and a[1] == b[1] < a[3] == b[3],
            "different supply spacing",
        )
        measurements.append((a, b))
    require(len(set(measurements)) == 1, "supply captions moved")
    return {
        "affected_prints": len(measurements),
        "width_pt": a[2] - b[0],
        "height_pt": a[3] - a[1],
        "review_only": True,
    }


def partitions(restored, pads):
    """Infer arm membership from the six two-arm trials. Check all 16 subsets."""
    require(set(restored) == set(range(16)), "incomplete controls")
    groups = []
    for i in (1, 2, 4, 8):
        # Each two-arm trial joins the two sets of pads on those arms.
        participants = [
            {pin for pair in restored[i | j] for pin in pair}
            for j in (1, 2, 4, 8)
            if j != i
        ]
        groups.append(set.intersection(*participants))
    affected = set.union(*groups)
    require(
        len(affected) == 5 and sorted(map(len, groups)) == [1, 1, 1, 2],
        "ambiguous arm attribution",
    )
    signals = {pads[pad] for pad in affected if pad in pads}
    require(
        len(signals) == 1
        and {p for p, net in pads.items() if net in signals} == affected,
        "different PCB signal",
    )
    for mask, observed in restored.items():
        expected = {
            tuple(sorted((a, b)))
            for i, left in enumerate(groups)
            if mask >> i & 1
            for j, right in enumerate(groups)
            if i < j and mask >> j & 1
            for a in left
            for b in right
        }
        require(observed == expected, "partial repair disagrees with arm membership")
    return groups


def supply_evidence(folder, name, trial):
    damaged, clean, devices, pads, edits, before, _ = trial
    _, source, board = next(blind.boards._frozen_inputs(folder, {name: P383[name]}))
    require(source == clean and len(edits) == 4, "wrong supply trial")
    mapping = blind.lands.audit(source, board)
    observations = blind.contacts.inspect(damaged, devices, pads)
    require(
        observations["status"] == "counted"
        and observations["areas"]
        == {
            "proposed": {},
            "incident": {"other_net_unmarked_interior": 1},
            "branch": {},
            "external_supply": {},
        }
        and observations["external_supply_segments"] == 2
        and not observations["contact_check_passed"],
        "different supply contact",
    )
    gaps = set(before["missing"])
    restored = {}
    for mask in range(16):
        selected = {k: v for i, (k, v) in enumerate(edits.items()) if mask >> i & 1}
        raw = sheet.patch(damaged, selected) if selected else damaged
        state = sheet.inspect_sheet(raw, devices, pads)[0]
        missing = set(state["missing"])
        require(
            not state["unexpected"]
            and missing <= gaps
            and state["matched_pairs"] + len(missing) == state["expected_pairs"] == 326
            and (not missing)
            == (not state["faults"])
            == (raw == source)
            == (mask == 15),
            "invalid partial supply repair",
        )
        restored[mask] = gaps - missing
    arms = partitions(restored, pads)
    return {
        "connected_pads": mapping["connected_pads"],
        "pads_by_arm": list(map(len, arms)),
        "incident_unmarked_crossings": observations["areas"]["incident"][
            "other_net_unmarked_interior"
        ],
        "external_supply_segments": observations["external_supply_segments"],
        "evaluated_subsets": len(restored),
        "complete_subsets": sum(v == gaps for v in restored.values()),
        "best_partial_missing": min(
            len(gaps - v) for i, v in restored.items() if i != 15
        ),
        "review_only": True,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(json.dumps(measure(args.source, args.output), indent=2))
