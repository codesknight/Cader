"""Frozen external EAGLE sheet checks. No CAD writes or network access."""

import argparse
import json
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from pathlib import Path

from walrus_sheet import (
    index,
    inspect_sheet,
    library_index,
    pair_matrix,
    ports,
    read,
    require,
    resolve_library,
    sha,
    supply_names,
)

# Public project commit IDs and licensing are in README.md. PCB elements, not a signed BOM.
HOLDOUT = {
    "ina260/Adafruit INA260": (
        "49f15dcbe09648500a4bcb3fab4da1d2b9463162a39f248d0b4e47c885cc5d34",
        "70f06bf914a16d83663a3447265374dfcb3b36b3c32a25687348a96367421d3a",
    ),
    "ads/Adafruit ADS1015 ADC STEMMA QT": (
        "711dc11b21118d8e4629344a9f6037f183b348321b721bb0f74129a19570205b",
        "d635801d947229adf46931b9e150b0b8ab61cd0cb9f27adbad825bba34061add",
    ),
    "ads/Adafruit ADS1115 ADC STEMMA QT": (
        "688028449e956a43698f2611d99fe95f0387ab9215d0b29c5c39edc7fb6832e1",
        "bdbfce2bca2b78ef24887f2fa0efb9d6b124c98c7596133bd8e6dd1a309705f2",
    ),
    "ads/Adafruit_ADS1015_12Bit_I2C_ADC": (
        "4205fd4facc84f162b403c2a12c744d711f870f01162d0f29b980216faba1082",
        "baa9b78409c5117547cf28bd886bef84aa27cdfada1880b1eb251e458f9a51ed",
    ),
    "ads/Adafruit_ADS1115_16Bit_I2C_ADC": (
        "29995c25215dbe9f64f84418c988a2071af83bb6f61b3642c4edc7569aa56a09",
        "e19603443535fb9a989f4caa97034500353cf259599081b7bb3c008128a8e6fa",
    ),
}
CASES = {
    "bme/Adafruit BME280": (
        "76af03eeb6b1b9805baa656ed900d6f3a7d160bdcb2f5bcc7aab9898859148fa",
        "63b1e8a9b0b54b5bc9d352977e5ebe291e6f45c6409181c8db318636447edf64",
    ),
    "ina/Adafruit INA219 STEMMA QT": (
        "aae501499a55fb911ec5418e81642cc26a381a5ff33407b0273707c4cdc962fd",
        "2a114d101bf924a550649b8eadee45d16584debab93e88410f6f2ab86a05fb45",
    ),
    "ina/Adafruit_INA219_CurPowerMonitor": (
        "8da488ab8567b9c7a5952bb51ecea77ad4451b5ec4f4896dc41ae22c3c26888e",
        "eec94c73e8b1ea3f221c8849a6b2fb071f27d305b0f2c076d39b0e6ae34fef87",
    ),
    "ina/INA219 FeatherWing": (
        "f0c9cf1b5a1b18dfb217215f5ac85741c3e5c4468ab210ae88a9b32565f8c212",
        "5db637f78f9f3e99fcfaefe7823d662445f192654e752732c3b52f80ea2f0d83",
    ),
}


SPARKFUN = {
    "tmp102/SparkFun_TMP102_Qwiic": (
        "b626acdabc45193f6e4d06f20a42e3d62a1fcddbffb77cc1684f1728c586a7a9",
        "62d86e624fba48aeedb17dce8b57f65e84a6908773b3ea27cef41e6fa26fee1c",
    ),
    "bme680/Qwiic Environmental BME680": (
        "64699278216b2388c8fa6c35de73d295a28ba7a94403100a711e6ef61967808f",
        "d498f766479410a327810df5c45b59f029b97ffcae867a421191dd48abf1dcf5",
    ),
    "tmp117/Sparkfun_TMP117_Qwiic": (
        "5e3cf56fdfcc25a93e8df168ca9120950517c5294b5f28dfadacdc029c0724b5",
        "9196c5492020bb2594d0c5d9a7b672514d58f515563dcc4f2a4b9c7ab03ebce3",
    ),
    "q280/Qwiic_Atmospheric_Sensor": (
        "fc70cffeee1624bff6d2c877abede0673397b48d2da60f98ee96b59185dad630",
        "4b34fb80307cfd8d4008901a69409346b4d8c301a6afd522ce289ca682187e7c",
    ),
}


GENERALIZATION = {
    "clock/Adafrruit PCF8523 QT": (
        "5b5e85be4327cc10a0bf66bb2dac3d781af34b7f2cc3d465c08f340ae7a546b4",
        "a6f25e971d63bde33f12b66a94beea01f11e71e8e2e6a7a73e8dded9f094eb5b",
    ),
    "clock/Adafruit PCF8523 RTC HVSON": (
        "52be9c4f5768feb8cb6727c5f630536017ac3750d2e20d040c0a3e59f2737aeb",
        "266f83c904f0838b730547c2ac56d2603f82e1f6c1840d5e2426cebdc952d245",
    ),
    "clock/Adafruit PCF8523 RTC SOIC-8": (
        "b10ba3d6071ffb75dc2aa9968dcab071e16af7b8712a80b383332fcd49058ca8",
        "4bf70d44546e150981360a1b6846473cfa52f58762b667b834ae4ff52ea93ca7",
    ),
    "encoder/Qwiic Twist": (
        "2afd89dd49a475c41da70d2f1560173acd1cf91c5db2c142bdde63b15516a1d7",
        "dfed45e9931decad58f1f23342074318c8881930a878545e39d298638c7c0551",
    ),
    "motion/ADXL345 STEMMA QT": (
        "0e5600cbe023e6e8d5ce2a45cc83f97e7a651879c001fdcdc0c7d73f60241164",
        "1dda7529faac26f3a075fa7c4ec9e705adc9aa0ae46119f785a8f67781a3fe7e",
    ),
    "motion/Adafruit ADXL345 Triple-Axis Accelerometer": (
        "3da0b3171bd3161c7e1d4f463f654afd692fd4462fda7fce7cf705daa40e12fe",
        "099fc377c48302106172eefef08e4343f9bc2a6099cd578070c9ed283f320c2c",
    ),
    "motion/Adafruit_ADXL345": (
        "28c3e75b0f9cb06a37450ca77710c18b0bf3c37f77cf60d442450d2fca4f86c9",
        "d1b3c5443f2bd0e1519adfa11fd2cd9d5b7dcf98138964766e638288d09a751d",
    ),
}


EXTERNAL = {
    "joystick/Qwiic Joystick": (
        "208c3e6add22aab057ddc77aca1a3d92ee5d8c8e084aea271a7f68ec340ff965",
        "a17846c831faea482de2bebfd5a4d39b4f0905b54de5b96ee6fe6fb053b44f38",
    ),
    "keypad/Qwiic_keypad": (
        "c0062316e6e891d2898415903194570a32907a6b1789337758201a926f714920",
        "ad7f6dc556e79fc8fadcbb98eaa701368dc0b581de4667a1c269544cf574d71b",
    ),
    "mux/Qwiic Mux": (
        "fb55d1f66d7bce9b5c111786a819d48e8e02ce68c1bfc1bb00a2af437a010566",
        "8350fd5ebf06df616413c6243a5a113f178c8f16d6ff90236ecc33677528c931",
    ),
    "humidity/Adafruit Si7021 Original": (
        "043555c587b0cb1de6a70f2ac8c7a5d0794e853ed7f6d682181964921ba89b1f",
        "6bc8a2b55091a8d122e4c1cd4057569b5c951d24f0ca3c7726241ac233392e66",
    ),
    "humidity/Adafruit Si7021 Temperature and Humidity": (
        "80d10090b4dac7c7e7f4c4b339340cefc7ac248a37028f4ad9fca9f8ab23c985",
        "476abc769a815dcfa9a74c83414bba0fdc080299cd7b882b0002fa3db7dbaa17",
    ),
}

TRANSFER = {
    "button/Qwiic_Button": (
        "25bc8fdd93d1510385b9621aece5b182ba709d6c7d31f36d6d3152237e1ecb0d",
        "c2783580884e2a6cfbae09d2224165c3b5d5da435c00d818f0dd3c50dadfbce4",
    ),
    "relay/Qwiic_Relay": (
        "a4b8c86832512c284634a2d040d071303ced8144226c656c53ea7c227de1e56a",
        "cabba680aea74d1f0e2cb3e4524a9f695218fc105e8aeac28f6acbc7dbd519ec",
    ),
}


P364 = {
    "dac/Adafruit MCP4725 Original": (
        "fce5265e86de3e35fde8e4f4139a7503fa317b82a8248e9350d72e3375ddc570",
        "9bcb8df67a0654acab11b0ab08343ba37c7aeb0100aa8119139f83d66b65374b",
    ),
    "dac/Adafruit MCP4725 QT": (
        "7ce200684aee94edec0c215b6b99b6472f3bc915fde84049f8faa8bc896574fd",
        "01a40afc7aa2036c314f13f97608803270cc6a1aa06d7f1975aa6fd632bf4205",
    ),
    "distance/Qwiic Distance Sensor - VL53L1X": (
        "b1fbc00f11de5e5e7dfd44feace261043fc47c179a8182157090dc9147d43acc",
        "0705d900704d4ba9d78a18d0126cd4067e52c2402f01f066310bbb0960f1f456",
    ),
    "light/Adafruit TSL2591 Original": (
        "5ffd7914ed127717ecd1b59f73f8cb5dc86ec8609e7d3f8955e79d7aaf8599db",
        "49de90870a0debf7759aaedafe0dbdc518e3b70868be71c623e9fd0f623b8e54",
    ),
    "light/Adafruit TSL2591": (
        "30350ca991df3c415fc84e9f3bef4bfab7f7add85e27b672f6081ad49f91f3bb",
        "901af5730a37a347b04a6eeafeb2bc920e42c9416b4d6039e4feb474906d81ff",
    ),
    "oled/Qwiic_OLED_Breakout": (
        "c88909cd17a131c820f016075bf8ef047f0723c099f6d52c1805d9abb9f99edb",
        "8328f8dc53a1cc0501968341a3cf96b779ce1e11d0e3cb69655dda4888c33451",
    ),
    "rtc/Adafruit DS3231 RTC Breakout": (
        "06d67f4d3a582151c09e80944cc77f930e6dffdf93f356b95f9db0378fcb795b",
        "94eccdcaa3acb66e469c0b006a539d414744f3d20d641aa573c948a81c32cc66",
    ),
    "rtc/Adafruit DS3231 STEMMA QT": (
        "3f50e15a671cd79f667e0c9636669f27069dd6fbec4dd9cbcb92ddbc2a2c8a7e",
        "01c08bf96b77df0f2d026300c720540c41a7fdcb7ada94f49740bf9476c94a7d",
    ),
    "scale/Qwiic_Scale": (
        "cf0af9cd355648e56298580aaa822646dfd0b38716a44f55ebf5ee45292bf7a4",
        "5d42c75b75fe770cdee436ae9db418a850a37b304bc65e12195ecabf3f494533",
    ),
}


P365 = {
    "probe/Adafruit_MAX31855": (
        "8ff4908380ff28a4cf039bf59eaa4da2349fb42ab28e7a463e8b04e6cfaef34f",
        "7c99f8541cfa5c87127bbad822e37e5167e5bbdd1c6f303de96f9a16eaddbd51",
    ),
    "probe/Adafruit_MAX31855 v2": (
        "ee4a3b7e1662ad9be98995bd9b6d29e7b7c68b1a676033cd5eadeee1dae56511",
        "f6d78f2fafefde30ca0158e79a9ff9418baab7ee3a03571ba61d1815d04dc6d5",
    ),
    "sensor/Adafruit SHT31 Breakout": (
        "8a73ca715ba14bca76a57dca4c333dc73eae87e1213bfb1bc6c9774d626e4ad3",
        "3c7f62e74df3b687737d6e2e86026980d81d1e067e91f49a1f3d822fa5cd40df",
    ),
    "sensor/Adafruit SHT31-D STEMMA QT Breakout": (
        "caa810f64b7c554c3ee1ce536e952ef68a185bb9442d04bc0c06c626f773f4ae",
        "bf37330d46a9f6ef9a0516d99991d94d1f1447412caadaed982c892c748d6c10",
    ),
    "temperature/Adafruit MCP9808 Breakout": (
        "86f1348f6e105eb3bd5acdc84952fbb485b9b9d4882f1e2567bdb9dd51dc0d8b",
        "2ed6ac588b0bbcd22d981995c5f9434750fd8ae554fd5183d486db98a9abfc35",
    ),
    "temperature/Adafruit MCP9808 STEMMA QT": (
        "bd72035fd65c13b701682ff9983401fd11122d6ce32499222683a0d3f0de3cb7",
        "9f8553805cb39c8c9b6dbe70a0551db0d1cac0e65b0e644b2a50c74dcee2f524",
    ),
}


def reference(board):
    pcb = ET.fromstring(board).find("drawing/board")
    require(pcb is not None, "missing board")
    libraries = library_index(pcb)
    packages = {
        lib: index(lib.findall("packages/package")) for lib in libraries.values()
    }
    devices = {
        name: {"Package": e.attrib["package"], "Value": e.attrib["value"]}
        for name, e in index(pcb.findall("elements/element")).items()
    }
    pads = {}
    for net, signal in index(pcb.findall("signals/signal")).items():
        for ref in signal.findall("contactref"):
            pad = ref.attrib["element"], ref.attrib["pad"]
            require(pad[0] in devices and pad not in pads, "bad pad assignment")
            pads[pad] = net
    require(devices and pads, "empty board")
    graphics = []
    for name, e in index(pcb.findall("elements/element")).items():
        lib = resolve_library(libraries, e)
        pkg = packages[lib][e.attrib["package"]]
        shapes = [item for item in pkg if item.tag != "description"]
        # Named artwork may carry a value. Never discard pads or an electrical layer.
        silk = bool(shapes) and all(
            item.get("layer") in ("21", "22") for item in shapes
        )
        note = (
            not e.get("value")
            and {item.tag for item in shapes} == {"text", "wire"}
            and all(item.get("layer") in ("51", "52") for item in shapes)
        )
        if (silk or note) and all(
            item.tag in {"wire", "text", "rectangle", "polygon", "circle"}
            for item in shapes
        ):
            require(not any(k[0] == name for k in pads), "connected graphic")
            graphics.append(name)
    return devices, pads, graphics


def predict(sch):
    """Read placed packages and named terminals from the schematic alone."""
    scheme = ET.fromstring(sch).find("drawing/schematic")
    require(scheme is not None, "missing schematic")
    libraries = library_index(scheme)
    parts = index(scheme.findall("parts/part"))
    devices = {}
    for name, part in parts.items():
        lib = resolve_library(libraries, part)
        model = index(lib.findall("devicesets/deviceset"))[part.attrib["deviceset"]]
        device = index(model.findall("devices/device"))[part.attrib["device"]]
        if device.get("package"):
            devices[name] = {
                "Package": device.attrib["package"],
                "Value": part.get("value"),
            }
    pages = scheme.findall("sheets/sheet")
    require(len(pages) == 1, "single sheet only")
    _, physical, supply = ports(scheme, pages[0], devices)
    supply_nets = supply_names(scheme, supply)
    pads = {}
    for net, element in index(pages[0].findall("nets/net")).items():
        for ref in element.findall("segment/pinref"):
            key = tuple(ref.attrib[k] for k in ("part", "gate", "pin"))
            if key in supply:
                require(supply_nets[key] == net, "wrong supply")
                continue
            require(key in physical and physical[key], "unmapped schematic terminal")
            for pad in physical[key]:
                endpoint = key[0], pad
                require(endpoint not in pads, "repeated schematic endpoint")
                pads[endpoint] = net
    return devices, pads


def compare_prediction(prediction, devices, pads):
    expected, terminals = prediction
    return {
        "missing_devices": len(devices.keys() - expected.keys()),
        "extra_devices": len(expected.keys() - devices.keys()),
        "wrong_package": sum(
            devices[k]["Package"] != expected[k]["Package"]
            for k in expected.keys() & devices.keys()
        ),
        "missing_terminals": len(pads.keys() - terminals.keys()),
        "extra_terminals": len(terminals.keys() - pads.keys()),
        "wrong_net": sum(
            pads[k] != terminals[k] for k in terminals.keys() & pads.keys()
        ),
    }


def _frozen_inputs(folder, cases):
    for name, expected in cases.items():
        sch, board = (read(folder / (name + ext)) for ext in (".sch", ".brd"))
        require((sha(sch), sha(board)) == expected, "unfrozen input")
        yield name, sch, board


def _inventory(sch, board):
    devices, pads, graphics = reference(board)
    parts = index(ET.fromstring(sch).findall("drawing/schematic/parts/part"))
    omitted = sorted(set(graphics) - parts.keys())
    for key in omitted:
        devices.pop(key)
    return devices, pads, omitted


def inputs(folder, cases):
    """Strict iterator for callers that require every reference to be usable."""
    for name, sch, board in _frozen_inputs(folder, cases):
        yield name, sch, *_inventory(sch, board)


def review_repeated_pad(sch, board, prediction):
    """Check a duplicate contact hypothesis in memory, never supply repair inputs."""
    root = ET.fromstring(board)
    pcb = root.find("drawing/board")
    require(pcb is not None, "missing board")
    signals = index(pcb.findall("signals/signal"))
    refs = defaultdict(list)
    for net, signal in signals.items():
        for ref in signal.findall("contactref"):
            refs[ref.attrib["element"], ref.attrib["pad"]].append((net, ref))
    repeated = [pad for pad, rows in refs.items() if len(rows) > 1]
    require(len(repeated) == 1, "expected one repeated pad")
    pad = repeated[0]
    rows = refs[pad]
    net = prediction[1][pad]
    require(
        len(rows) == 2
        and all(
            name == net
            and ref.attrib == {"element": pad[0], "pad": pad[1]}
            and not len(ref)
            and not (ref.text or "").strip()
            for name, ref in rows
        ),
        "conflicting pad references",
    )
    element = index(pcb.findall("elements/element"))[pad[0]]
    library = resolve_library(library_index(pcb), element)
    package = index(library.findall("packages/package"))[element.attrib["package"]]
    physical = [
        e for e in package if e.tag in ("pad", "smd") and e.get("name") == pad[1]
    ]
    require(len(physical) == 1, "ambiguous package pad")

    # Remove only the second identical record on this temporary XML tree.
    signals[net].remove(rows[1][1])
    devices, pads, _ = _inventory(sch, ET.tostring(root))
    require(
        not any(compare_prediction(prediction, devices, pads).values()),
        "prediction mismatch",
    )
    proof, wires, segments, _ = inspect_sheet(sch, devices, pads)
    require(
        not any(proof[k] for k in ("faults", "missing", "unexpected")),
        "invalid baseline",
    )
    for _, indices, pins, entries, marks in segments:
        if pad not in pins:
            continue
        degree = Counter(p for i in indices for p in wires[i])
        require(
            len(pins) == len(entries.supplies) == 1
            and not marks
            and not entries.label_count
            and sorted(degree.values()) == [1, 1] + [2] * (len(degree) - 2)
            and {p for p, d in degree.items() if d == 1}
            == entries.supplies | {pins[pad]},
            "no isolated supply path",
        )
        return {
            "finding": "identical contact references on a single supply pad",
            "net": net,
            "pad": list(pad),
            "matched_pairs": proof["matched_pairs"],
            "repair_allowed": False,
        }
    raise ValueError("unmapped repeated pad")


def measure(folder, cases, *, predict_first=False):
    results = {}
    predictions = {}
    if predict_first:
        # Complete every schematic prediction before opening the first board.
        for name, (digest, _) in cases.items():
            sch = read(folder / (name + ".sch"))
            require(sha(sch) == digest, "unfrozen input")
            try:
                predictions[name] = predict(sch)
            except (ValueError, KeyError, ET.ParseError) as err:
                results[name] = {"status": "unsupported", "reason": str(err)}
    # Keep file integrity failures and incorrect recoveries fatal to the batch.
    for name, sch, board in _frozen_inputs(folder, cases):
        if name in results:
            continue
        try:
            devices, pads, omitted = _inventory(sch, board)
        except (ValueError, KeyError, ET.ParseError) as err:
            row = results[name] = {"status": "unsupported", "reason": str(err)}
            if predict_first and str(err) == "bad pad assignment":
                try:
                    row["reference_review"] = review_repeated_pad(
                        sch, board, predictions[name]
                    )
                except (ValueError, KeyError, ET.ParseError):
                    # The original reference still fails. No alternative evidence.
                    pass
            continue
        row = results[name] = {
            "devices": len(devices),
            "pads": len(pads),
            "board_graphics": omitted,
        }
        try:
            if predict_first:
                row["comparison"] = compare_prediction(predictions[name], devices, pads)
                require(not any(row["comparison"].values()), "prediction mismatch")
            proof = inspect_sheet(sch, devices, pads)[0]
            require(
                not any(proof[k] for k in ("faults", "missing", "unexpected")),
                "invalid baseline",
            )
        except (ValueError, KeyError, ET.ParseError) as err:
            row.update(status="unsupported", reason=str(err))
            continue
        trials = pair_matrix(sch, devices, pads)
        row.update(
            status="checked",
            baseline=proof,
            trials=trials,
            recovered=sum(t["status"] == "recovered" for t in trials),
        )
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("report", type=Path)
    batch = parser.add_mutually_exclusive_group()
    batch.add_argument("--holdout", action="store_true")
    batch.add_argument("--sparkfun", action="store_true")
    batch.add_argument("--generalization", action="store_true")
    batch.add_argument("--external", action="store_true")
    batch.add_argument("--transfer", action="store_true")
    batch.add_argument("--p364", action="store_true")
    batch.add_argument("--p365", action="store_true")
    args = parser.parse_args()
    cases = SPARKFUN if args.sparkfun else HOLDOUT if args.holdout else CASES
    if args.generalization:
        cases = GENERALIZATION
    if args.transfer:
        cases = TRANSFER
    if args.external:
        cases = EXTERNAL
    if args.p364:
        cases = P364
    if args.p365:
        cases = P365
    predict_first = (
        args.generalization or args.transfer or args.external or args.p364 or args.p365
    )
    results = measure(args.source, cases, predict_first=predict_first)
    with args.report.open("x", encoding="utf-8") as out:
        json.dump(results, out, indent=2)
    for name, row in results.items():
        print(
            name,
            row["status"],
            row.get("reason", ""),
            row.get("recovered", 0),
            len(row.get("trials", [])),
        )
