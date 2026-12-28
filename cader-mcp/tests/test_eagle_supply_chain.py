"""Independent EAGLE XML fixtures for terminal supply chains and duplicate references."""

import importlib
from pathlib import Path

import pytest


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_holdout"), importlib.import_module("walrus_sheet")


def schematic():
    def device(name, pins, package=""):
        symbol = "".join(
            f'<pin name="{pin}" x="{x}" y="0" direction="{"pas" if package else "sup"}"/>'
            for pin, x in pins
        )
        contacts = "".join(f'<connect gate="g" pin="{p}" pad="{p}"/>' for p, _ in pins)
        variant = f'package="{package}"' if package else ""
        return (
            f'<symbol name="{name}">{symbol}</symbol>',
            f'<deviceset name="{name}"><gates><gate name="g" symbol="{name}"/></gates>'
            f'<devices><device name="" {variant}><connects>{contacts if package else ""}'
            "</connects></device></devices></deviceset>",
        )

    models = [
        device("bank", [("a", 0), ("b", 5), ("c", 10)], "K"),
        device("peer", [("d", 0)], "J"),
        device("earth", [("N", 0)]),
    ]
    parts = {"A": ("bank", 0), "B": ("peer", 30), "S": ("earth", 15), "T": ("earth", 35)}
    inventory = "".join(
        f'<part name="{k}" library="L" deviceset="{v}" device=""/>' for k, (v, _) in parts.items()
    )
    return f"""<eagle><drawing><schematic><libraries><library name="L">
<symbols>{"".join(s for s, _ in models)}</symbols>
<devicesets>{"".join(d for _, d in models)}</devicesets></library></libraries>
<parts>{inventory}</parts>
<sheets><sheet><instances>
{"".join(f'<instance part="{k}" gate="g" x="{x}" y="0"/>' for k, (_, x) in parts.items())}
</instances><nets><net name="N"><segment>
{"".join(f'<pinref part="A" gate="g" pin="{k}"/>' for k in "abc")}
<pinref part="S" gate="g" pin="N"/>
<junction x="0" y="0"/><junction x="5" y="0"/><junction x="10" y="0"/>
<wire x1="0" y1="0" x2="5" y2="0" layer="91"/>
<wire x1="10" y1="0" x2="5" y2="0" layer="91"/>
<wire x1="10" y1="0" x2="15" y2="0" layer="91"/>
</segment><segment>
<pinref part="B" gate="g" pin="d"/><pinref part="T" gate="g" pin="N"/>
<wire x1="30" y1="0" x2="35" y2="0" layer="91"/>
</segment></net></nets></sheet></sheets></schematic></drawing></eagle>""".encode()


def damaged():
    return (
        schematic()
        .replace(b'x1="0"', b'x1="0.4"')
        .replace(b'x1="10" y1="0" x2="5"', b'x1="10" y1="0" x2="5.4"')
    )


def test_marked_end_and_adjacent_break_match_exact_inverse(api):
    holdout, sheet = api
    data = damaged()
    devices, pads = holdout.predict(data)
    fixed, changes, before, after = sheet.repair(data, devices, pads, sheet.D("0.6"))
    assert changes == {0: ("x1", "0.4", "0"), 1: ("x2", "5.4", "5")}
    assert fixed == schematic() and before["missing"] and after["matched_pairs"] == 6


@pytest.mark.parametrize(
    "old,new",
    [
        (b'<junction x="0" y="0"/>', b""),
        (b'<junction x="5" y="0"/>', b'<junction x="5" y="0"/>' * 2),
        (b'<junction x="10" y="0"/>', b""),
        (b'x1="0.4"', b'x1="0.61"'),
        (b'<pinref part="S" gate="g" pin="N"/>', b'<label x="15" y="0"/>'),
        (b"<segment>", b'<segment><label x="8" y="0"/>'),
        (
            b'<wire x1="30" y1="0" x2="35"',
            b'<wire x1="30" y1="0" x2="32" y2="0" layer="91"/><wire x1="32" y1="0" x2="35"',
        ),
        (b'<symbol name="bank">', b'<symbol name="bank"><pin name="X" x="7" y="0"/>'),
        (b'<symbol name="bank">', b'<symbol name="bank"><pin name="X" x="15" y="0"/>'),
        (b"</net>", b'<segment><wire x1="8" y1="-5" x2="8" y2="5" layer="91"/></segment></net>'),
    ],
)
def test_chain_cannot_rely_on_an_ambiguous_or_missing_witness(api, old, new):
    holdout, sheet = api
    data = damaged().replace(old, new)
    assert data != damaged()
    devices, pads = holdout.predict(data)
    with pytest.raises(ValueError):
        sheet.repair(data, devices, pads, sheet.D("0.6"))


def repeated_board():
    return b"""<eagle><drawing><board><libraries><library name="L"><packages>
<package name="K"><pad name="a"/><pad name="b"/><pad name="c"/></package>
<package name="J"><smd name="d"/></package></packages></library></libraries>
<elements><element name="A" package="K" library="L" value=""/>
<element name="B" package="J" library="L" value=""/></elements>
<signals><signal name="N"><contactref element="A" pad="a"/><contactref element="A" pad="b"/>
<contactref element="A" pad="c"/><contactref element="B" pad="d"/>
<contactref element="B" pad="d"/></signal></signals></board></drawing></eagle>"""


@pytest.mark.parametrize(
    "change",
    ["identical", "foreign_net", "extra_field", "twice_physical", "third_ref", "damaged"],
)
def test_repeated_pad_remains_unsupported_and_never_triggers_repair(api, tmp_path, change):
    holdout, sheet = api
    sch = damaged() if change == "damaged" else schematic()
    pcb = repeated_board()
    ref = b'<contactref element="B" pad="d"/>'
    if change == "foreign_net":
        pcb = pcb.replace(ref, ref + b'</signal><signal name="M">', 1)
    elif change == "extra_field":
        pcb = pcb.replace(ref, b'<contactref element="B" pad="d" route="any"/>', 1)
    elif change == "twice_physical":
        pcb = pcb.replace(b'<smd name="d"/>', b'<smd name="d"/><pad name="d"/>')
    elif change == "third_ref":
        pcb = pcb.replace(ref, ref * 2, 1)
    (tmp_path / "case.sch").write_bytes(sch)
    (tmp_path / "case.brd").write_bytes(pcb)
    cases = {"case": (sheet.sha(sch), sheet.sha(pcb))}
    with pytest.raises(ValueError, match="bad pad assignment"):
        list(holdout.inputs(tmp_path, cases))
    row = holdout.measure(tmp_path, cases, predict_first=True)["case"]
    assert row["status"] == "unsupported" and row["reason"] == "bad pad assignment"
    assert "trials" not in row and "recovered" not in row
    assert (tmp_path / "case.brd").read_bytes() == pcb
    if change == "identical":
        review = row["reference_review"]
        assert review["pad"] == ["B", "d"] and review["matched_pairs"] == 6
        assert review["repair_allowed"] is False
    else:
        assert "reference_review" not in row
