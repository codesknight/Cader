"""Frozen external EAGLE sheet checks. No CAD writes or network access."""

import argparse
import json
import xml.etree.ElementTree as ET
from pathlib import Path

from walrus_sheet import (
    index,
    inspect_sheet,
    library_index,
    pair_matrix,
    read,
    require,
    resolve_library,
    sha,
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


def reference(board):
    pcb = ET.fromstring(board).find("drawing/board")
    libraries = library_index(pcb)
    packages = {
        lib: index(lib.findall("packages/package")) for lib in libraries.values()
    }
    devices = {
        name: dict(Package=e.attrib["package"], Value=e.attrib["value"])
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
        if silk and all(
            item.tag in {"wire", "text", "rectangle", "polygon", "circle"}
            for item in shapes
        ):
            require(not any(k[0] == name for k in pads), "connected graphic")
            graphics.append(name)
    return devices, pads, graphics


def inputs(folder, cases):
    for name, expected in cases.items():
        sch, board = (read(folder / (name + ext)) for ext in (".sch", ".brd"))
        require((sha(sch), sha(board)) == expected, "unfrozen input")
        devices, pads, graphics = reference(board)
        parts = index(ET.fromstring(sch).findall("drawing/schematic/parts/part"))
        omitted = sorted(set(graphics) - parts.keys())
        for key in omitted:
            devices.pop(key)
        yield name, sch, devices, pads, omitted


def measure(folder, cases):
    results = {}
    for name, sch, devices, pads, omitted in inputs(folder, cases):
        row = results[name] = dict(
            devices=len(devices), pads=len(pads), board_graphics=omitted
        )
        try:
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
    args = parser.parse_args()
    cases = SPARKFUN if args.sparkfun else HOLDOUT if args.holdout else CASES
    results = measure(args.source, cases)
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
