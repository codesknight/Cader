"""Reproduce the P3.69 Watterott four-arm holdout on local EAGLE files.

Each upstream Watterott repository documents CC BY-SA 4.0 in its README.md.
For each P369 key REPOSITORY/STEM, keep both .sch and .brd under this key,
from https://github.com/watterott/REPOSITORY/tree/REVISION/hardware.
No drawings are included. SHA-256 values follow schematic, then board order.
"""

import argparse
import json
import xml.etree.ElementTree as ET
from decimal import Decimal
from pathlib import Path

import eagle_lands as lands
from walrus_sheet import read, require, sha

# Repositories are the project families. One had no pair below the read limit.
REVISIONS = {
    "USB-Isolator": "8d353ce07dfefb73923ab744cf303b34a125a7c8",
    "CANdiy-Shield": "dfb510d6aec1f4a90e8656ec233e026f06b97331",
    "Robot-Controller": "460be854119afed17f6c3ea328f8a8fef32ff0ab",
    "Motor-Shield": "db279e33ec104c8b6bcdb6788445ab3523a46458",
    "SilentStepStick": "098b7518b0de31e6a12fda78c68ae2666b81fbb6",
    "Breadboard-Power-Supply": "9bf2ad40cb8f68afdb0eaab84b31b7382fc57361",
    "Level-Shifter": "aa8dfeb2c28711c1f9270067298873cb375cc844",
    "XBee-USB-Adapter": "fe059d6e341861cc2cecceca60a8a3e9f526d19e",
    "CP2102N-Breakout": "5ee5a8a3bf90f1b67c816f5c41f6d24b259d0ba0",
    "ACS72X-Breakout": "24d2077f0662e291db3d725c7b8904a7de4526c6",
    "RPi-UNO-HAT": "799036381c560f4f66787d92a741a02741d2d863",
    "RPi-FabScan-HAT": "a88d2a9cd92ab1b2e5ae5bd004b68311d860972b",
}

# Every paired revision within the 2 MiB per-file limit, in registered order.
P369 = {
    "USB-Isolator/USB-Isolator_v10": (
        "dc60d65facd9e177246bfe9c13f6202d74914bd062336961cf5f8a2076d67cdb",
        "3c7ee047253f2299093f1bcff23087ad667fb5fc0f15fb0c84c0640c3ff1a8df",
    ),
    "USB-Isolator/USB-Isolator_v11": (
        "960c98c0b8471102435997688eff7db6cf0265c5116fa1078d4742eb0ed08992",
        "d5813ca79b955f9279e12b3165f9bf820a39f24384ebe4619b4973e10af5709f",
    ),
    "CANdiy-Shield/CANdiy-FD-Shield_v11": (
        "e95e71b8a60b5e2dbc0fa70c24ff4e0bb85411a9c360f85546caabe3b2fa185f",
        "6ab935a66ac4194daeeece38db82a62ade2f9aaec73065515aab5807ed340c85",
    ),
    "CANdiy-Shield/CANdiy-Shield_v12": (
        "6235c12b1fd8d9a1546820e9b1c861a8cd5b02267bc1c54a9bd7f4b65f98cf35",
        "1af6d3a7b1a9a957c5dd0c7eae08a37233e29d7211245e15fc3bfa22797f3985",
    ),
    "CANdiy-Shield/CANdiy-Shield_v13": (
        "3fb4797a9bd3514fae918a8c70d60821177252ed451d56b90fd52b553b199a1b",
        "158c6ee081b39bace1e81ff5cb2baa7b88efcb6245b53e162977b8bb66e6af0b",
    ),
    "CANdiy-Shield/CANdiy-Shield_v20": (
        "d251067ca8abb448915696ba1a611af763fb0c48c18a9eaae02ef6415e993f51",
        "25f670abc581d0c3f1455bff298e6ff0d36e30ffd361ecb1e9ad094f3623969b",
    ),
    "CANdiy-Shield/CANdiy-Shield_v21": (
        "f413d37b3b54965b662e3eb3384d71cdeba38e54b4766c67684e68e49f8253d7",
        "defccce7593c032af88b606b4ab7ea32ab4f7f3a99ce024679f12fcaad1367fb",
    ),
    "Robot-Controller/Robot-Controller_v11": (
        "e4df713a6e12a7cd745c594451653ac50bbb6247344660169e2c2d98ea8e614c",
        "398791fae68227ac4d19949b6b165abf2b1cb5f9554efce668fc5fee8a9d8fde",
    ),
    "Motor-Shield/Motor-Shield_v10": (
        "f0566717607c41ad915b01ed025be38a07276a5a443779e2c84ba99e36bd8572",
        "95a17671c07ca186a3a2c8bebd95495e4762233db3cd98445a148eb2b5430c04",
    ),
    "Motor-Shield/Motor-Shield_v11": (
        "f0566717607c41ad915b01ed025be38a07276a5a443779e2c84ba99e36bd8572",
        "723c70977332ec1913a191f32a4e402c605f8a7baccb5f35ee2e87de96873e68",
    ),
    "SilentStepStick/SilentStepStick-TMC2100_v10": (
        "3c27ef1586755f306e9f69f344056c1b704bd6e56f430ef5d2b874d7d5eb7e6b",
        "efb092e91f001000a43cac57f7c6808a8633dd0b86c1a9514202e4f0c00f92ec",
    ),
    "SilentStepStick/SilentStepStick-TMC2100_v11": (
        "87ee0ad417c891b2876abdc445d0b5c05776e252bee5998a4fed13199d7b37e1",
        "da33536092d9b9620fde5f7bf551f3a4493d451af41319fc12fd80a46cbfd5c1",
    ),
    "SilentStepStick/SilentStepStick-TMC2100_v12": (
        "3e662d4a6b2e4e3f4db353432223cc00af5fc2fa5b19ab1f3fa847e6eaa24903",
        "e66bcb78e25978e987673df742640a98fb425429d5266110c2fb5e0ea51f825a",
    ),
    "SilentStepStick/SilentStepStick-TMC2100_v12_5V": (
        "bc7272ea9508f969bf92dfdbf5ec04c48b8312f69aba07d4a166e30f57366709",
        "b149efdbbba0f55074d22aec92998fb6b2f08294502fb063abd0cec5d4fe6fb3",
    ),
    "SilentStepStick/SilentStepStick-TMC2100_v13": (
        "64270b7ebb189d3225ea73a9c9532818c2ad95d25ce75cfbeafe8f4dd2776b77",
        "3290bc6925d7023f0a109ec6352fe407c2c480c69690262e8cc0cdc7d235f370",
    ),
    "SilentStepStick/SilentStepStick-TMC2100_v13_5V": (
        "02c6a1e92141da6013b5e425f6f1f5277b3077fd5de9452aaff453349f399cd6",
        "bca0d48b1ba4699e5ac24a1e35da0b449a3d8a7cdc883f6480658f5289593f19",
    ),
    "SilentStepStick/SilentStepStick-TMC2100_v20": (
        "5ffb238cc2b9260260815cc1e97388bade71187ef0c4b98e35674ac17498883d",
        "9245b66b166a0ed7d3a72777730192e913a3497d38461c6aea2097f715f802a5",
    ),
    "SilentStepStick/SilentStepStick-TMC2100_v20_5V": (
        "e1a87c061e109ceb7ac1907937a903edc24e359fc292ee0ba14bd34156819825",
        "40d486086e02c7c031f0efce1da98069473540ad509d49fd2b20673f58c7768a",
    ),
    "SilentStepStick/SilentStepStick-TMC2130_v10": (
        "9d2003b2a940335a38f188cb9d3a44f0ae6ef5d7d76bfc25469480ff43657913",
        "91eca5eea1de798f8d13bbb7dd0736282d75e6231392dafff9051bb95f00927d",
    ),
    "SilentStepStick/SilentStepStick-TMC2130_v11": (
        "1a90b47aaa6c7970a8a1f740e93815cbdebd9310208afbb9b46665cadb98eeff",
        "2d2a1025406d367476d3978f5b6a897c00677c4d7cc5839fe07038e502391871",
    ),
    "SilentStepStick/SilentStepStick-TMC2130_v20": (
        "e5c088c251888f5c0ca393a2b16d7f71c631ea4e6bedba5b3200a6d92ba6a9ae",
        "80ddb578bc7387cd2d1f842601de01129063a48027f678e83ecf66bf4f5635dc",
    ),
    "SilentStepStick/SilentStepStick-TMC2208_v10": (
        "9c4d66eeb94052b68759adb53f899ecdea0e4836786e375091692f5f69ef0b40",
        "c0e4bef515a153e97b7b3a22118251b88d8b56a19a90a8c0472de317c204c18f",
    ),
    "SilentStepStick/SilentStepStick-TMC2208_v11": (
        "5f51047c00b77cca1aa75dceaeb4aab8b773fd2f835587b30508eb245777f617",
        "3710c3c877f26c750df6b89cd44ac9d2222a7cd716755c93b0e78db2ee647726",
    ),
    "SilentStepStick/SilentStepStick-TMC2208_v12": (
        "7200c79dae70d7951ea60e8d1476bbf26213a282387e15e87477efa60faea67a",
        "858aa24f8e7bd93a24f05871e5c6ada230c45913e2213ce09bb33984fdb5ec1f",
    ),
    "SilentStepStick/SilentStepStick-TMC2208_v13": (
        "dc0b023bd527c97165210850df501ab1c08d69cdfbc2492bf3ba082bd57b0bbf",
        "c7be275914cfbf254b3b7d963b6b9be295f00e2d36c4baa752840fc97e5562f0",
    ),
    "SilentStepStick/SilentStepStick-TMC2208_v20": (
        "fc5fe71921a5d544c19575549483415bcd766a26434bebad100d9a5a651c2bb1",
        "5ee37aa49dc5bfeba4fed9b5b1da91deb70ff20fe26143a2e3e5e6063f4bb6ba",
    ),
    "SilentStepStick/SilentStepStick-TMC2209_v20": (
        "1490124687296d415ca0c08f511816dde3b4062827f91ff17cbd75bea8a0b289",
        "f38962e4ffdbf5a78e0af8cec959a07292a39dc50c8acc12db933ff420e07e7a",
    ),
    "SilentStepStick/SilentStepStick-TMC5160_v13": (
        "09a0beb059e256acef489ac3e62d49d1134cf13ba4203acbef73cb76c8612911",
        "972605635ce76ebe77fcbba40a78637397dde3be35163d85cb157204561c8954",
    ),
    "SilentStepStick/SilentStepStick-TMC5160_v14": (
        "de8fc7d443a779e6efe6ab553926710396cd706ced39c539c7bd00ccf0c64def",
        "19256b016e19aec7f06190d48ffbb20a3c70cc21f26444aaecbb94cd1907c4da",
    ),
    "SilentStepStick/SilentStepStick-TMC5160_v15": (
        "f4e0150e17bd43a5ec1522bebb4c527a6c35fdc59dba59a23f87dea120405b1a",
        "237c7599e12d72591cc7b1bf56c244f4811e5b99b2484b7f65954bf28dd9b0aa",
    ),
    "SilentStepStick/StepStick-Protector_v10": (
        "87fd0bac7ee5f4c9c8b0335466ce540e52a31deb3b0eb35273af5244a88d2a66",
        "66ed4b8a341965233b8634843bcf037e3a5631679bb8e0b1626c501fbadaf990",
    ),
    "SilentStepStick/StepStick-Protector_v11": (
        "4913f31d85f2b388cbde9d8b261cbd90db8843091bcfece558427c6ac6b29876",
        "b1f17e265bd120a540869dc32be9083594179922b7195ad247ca8e0d91f6c80e",
    ),
    "SilentStepStick/StepStick-Protector_v20": (
        "909aa5a74272a83aaa7b980d559744860953a4fd6e22eecb5066003a62223ab1",
        "24ab97f6aa8d6ff8e5745737f96ea152ed7e3a8d856a3403088b8841783f4ae9",
    ),
    "SilentStepStick/StepStick-Tester_v10": (
        "1bce9e6997c51b07732f6f00f55393fbed2fc11b004d19ca56ff449b57b84d30",
        "6b5514f4b7f12817cbb8692bc15501a5e7771dfb77f51c5ceebb7f3df3665054",
    ),
    "Breadboard-Power-Supply/BreadBoard-Power-Supply_v10": (
        "2860b275a4d1bb6eed402e0a2f87a10ed237919216d0d5c971066bcb79df299b",
        "e27a0a825a9eb4a1cda627f5c09a80d6e90a7053ec7481f88d0531ee09626674",
    ),
    "Level-Shifter/Level-Shifter-4_v11": (
        "cce819870b90a6dea5a7f562c9b678d61dc24c966fcefe19eb9ccf22478eabce",
        "54d09c194ebaf06f2a4c024b4e9620ed1b9e2da992a090f908606ee3099dd10e",
    ),
    "Level-Shifter/Level-Shifter-6_v10": (
        "c7ff3df232810fdd56604a613e55e63985ea47ffc9b9fb45d8305ff9241045cb",
        "bdf0d023848ec396edf8e4124e2be9ee0aa05e5301bd174bf4bfb7fe3096aa47",
    ),
    "Level-Shifter/Level-Shifter-74244_v10": (
        "e03c0aaf63c74ffc25adb8df0946da5d0476e8b9a28fedc0225b1d09961a9eec",
        "edc28c1ad3ef953f7f6509c6327242fe1c06a8b98241d0bb20cd80eb022dc719",
    ),
    "XBee-USB-Adapter/XBee-Adapter_v10": (
        "2fa4a56419dc4326e64f4406d75b88979c18c1fff553a20160784cd93fe01c2c",
        "6380245874d3d01517fe8a8611810491b028bab4b4abd9a4753c31d652fbbf65",
    ),
    "XBee-USB-Adapter/XBee-Adapter_v11": (
        "f4191d3b358cf900eeef6c685f70f720151d5f9b1f6dc49b3c91ddfadf0d4f7d",
        "c8b4042f6ccbc6a2b2a32e1eeba5d746fbe812d5ba4147ed3a41a234fb64f31e",
    ),
    "CP2102N-Breakout/CP2102N-Breakout_v10": (
        "8c0f24f12cae97b7b8f61401ac3dcde2728a43111c3c7e1b278cd0f6c6de5fb1",
        "11ff23df69a38201c22857bf3d2e3449789f4825b98930f34781f16ca450811c",
    ),
    "CP2102N-Breakout/CP2102N-Breakout_v11": (
        "ec0d21d157bf341b690e497e85b231095d3c43ace18bbbd3d62e271c54bfc7d7",
        "5e2b229268bd3085f427b9afc6b3c3b65391e6769d80f60e820c6097a9aa09a6",
    ),
    "ACS72X-Breakout/ACS72X-Breakout_v10": (
        "9ea90d040ab70675a42fb16f30ee95a1536b75e4e07db89bbfd62d97782059f7",
        "e7a2f59af528ff23a3e31aa72496ac01de463e64a3b82b3d9c05b29ddcf9a82d",
    ),
    "ACS72X-Breakout/ACS72x-Breakout_v11": (
        "4ed33bf9a05af6744164958d03bb003b82b052fa7b6c571416df94ff497e8740",
        "2e97ab7ee64d587dbc9f6de1bd65632b50e5ce387a30b87a8d723bbfa720552d",
    ),
    "RPi-UNO-HAT/RPi-UNO-HAT_v10": (
        "25afb2619fb14eec92cc63e1eedb466a304652201c85bc4a71d401d3cf50d0ec",
        "e05fafae3922694fbfb98df51931cf9534231dbace8d5770a26d98c62b3569c8",
    ),
    "RPi-UNO-HAT/RPi-UNO-HAT_v11": (
        "b07b81628b3ee677ade1f9757d9492787cd692de674f0273bf3a4af47ed55957",
        "849f8f1882e0f6e5f212d8381baae4dbc5a7eab5b8d6d480462102fd780ba968",
    ),
}


def _shape(data):
    """Compare endpoint pairs up to order, direction and whole-drawing translation."""
    try:
        doc = ET.fromstring(data)
    except ET.ParseError:
        return None
    edges = []
    for wire in doc.findall("drawing/schematic/sheets/sheet/nets/net/segment/wire"):
        edge = [
            tuple(Decimal(wire.attrib[c + side]) for c in "xy") for side in ("1", "2")
        ]
        edges.append(sorted(edge))
    if not edges:
        return None
    left = min(x for edge in edges for x, _ in edge)
    low = min(y for edge in edges for _, y in edge)
    return tuple(sorted(tuple((x - left, y - low) for x, y in e) for e in edges))


def distinct(folder, cases):
    """Keep the first release for a repeated line layout, retaining all raw results."""
    by_shape, duplicates = {}, {}
    for key, (expected, _) in cases.items():
        source = read(folder / (key + ".sch"))
        require(sha(source) == expected, "unfrozen input")
        shape = _shape(source)
        if shape is None:
            continue
        first = by_shape.setdefault(shape, key)
        require(first.split("/")[0] == key.split("/")[0], "cross-project overlap")
        if first != key:
            duplicates[key] = first
    return duplicates


def run(folder, output):
    duplicates = distinct(folder, P369)
    rows = lands.measure(folder, P369, output)
    summary = {
        "all": lands.totals(rows),
        "distinct": lands.totals(
            {k: v for k, v in rows.items() if k not in duplicates}
        ),
        "repeated_layouts": duplicates,
    }
    with (output / "summary.json").open("x", encoding="utf8") as stream:
        json.dump(summary, stream, indent=2)
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path, help="fresh results directory")
    args = parser.parse_args()
    print(json.dumps(run(args.source, args.output), indent=2))
