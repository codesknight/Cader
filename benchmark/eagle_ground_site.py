"""Post-reveal local controls for four P390 residuals. No edits or rescoring.

Use TOS100-Shield v16 (watterott/TOS100-Shield, CC BY-SA 4.0, revision
84bd2d763405ca38a9785621f13cdd1a7c1f0a02). Pin order comes from XML alone.
"""

import io
import xml.etree.ElementTree as ET
from decimal import Context, localcontext
from itertools import permutations

import eagle_ground_glyphs as glyphs
import eagle_power_publication as vector
from eagle_power_pages import _libraries, _named
from eagle_power_publication import _match, _one, _xml_point
from walrus_sheet import require

SOURCE_SHA256 = vector.SOURCE_SHA256
BOARD_SHA256 = vector.BOARD_SHA256
PDF_SHA256 = vector.PDF_SHA256

_KEYS = ("R8", "R10", "R12", "R14")
_BASE = {
    "schematic_wires": 204,
    "registration_wires": 90,
    "matched_wires": 171,
    "unmatched_source_wires": 33,
    "unmatched_printed_wires": 33,
    "unmatched_ground_wires": 4,
}


def _parts(scheme, sheet):
    libraries = _libraries(scheme)

    def lookup(key):
        item = _named(scheme, "parts/part", key)
        inst = _one(
            e for e in sheet.findall("instances/instance") if e.get("part") == key
        )
        lib = libraries[item.attrib["library"], item.get("library_urn")]
        model = _named(lib, "devicesets/deviceset", item.attrib["deviceset"])
        gate = _named(model, "gates/gate", inst.attrib["gate"])
        return (
            inst,
            item.get("value"),
            _named(lib, "symbols/symbol", gate.attrib["symbol"]),
        )

    return lookup


def _body(symbol, turn=1):
    edges = {}
    for i, w in enumerate(symbol.findall("wire")):
        require(w.get("layer") == "94" and "curve" not in w.attrib, "symbol edge")
        width = {"0.1524": 0.48, "0.2032": 0.66, "0.254": 0.78}[w.attrib["width"]]
        edges[i, width] = tuple(turn * _xml_point(w, k) for k in ("1", "2"))
    require(edges, "missing symbol")
    return edges


def _controls(part):
    _, _, resistor = part("R6")
    _, _, supply = part("GND1")
    points = {}
    for key in ("R1", "R2", "R3", "R4", "R6", "R18", "GND1", "GND11", *_KEYS):
        inst, value, symbol = part(key)
        expected = "R90" if key in ("R3", "R4", "R6", *_KEYS) else "R0"
        require(
            inst.get("rot", "R0") == expected
            and inst.get("smashed", "no") == "no"
            and symbol is (supply if key.startswith("GND") else resistor),
            "control placement",
        )
        if key == "R1" or key == "R6" or key in _KEYS:
            require(value == ("10" if key == "R1" else "1k"), "unexpected resistor")
        points[key] = _xml_point(inst)
    for sym, layer, token, at in (
        (resistor, "95", ">NAME", -2.54 + 1.5875j),
        (resistor, "96", ">VALUE", -2.54 - 3.175j),
        (supply, "96", ">VALUE", -2.54 - 2.54j),
    ):
        text = _one(t for t in sym.findall("text") if t.get("layer") == layer)
        require(
            text.text == token
            and _xml_point(text) == at
            and text.get("size") == "1.778"
            and text.get("rot", "R0") == "R0",
            "text offset",
        )
    for number, x, angle in (("1", -5.08, "R0"), ("2", 5.08, "R180")):
        pin = _named(resistor, "pin", number)
        require(
            _xml_point(pin) == x
            and pin.get("rot", "R0") == angle
            and pin.get("length") == "short"
            and pin.get("visible") == "off"
            and pin.get("direction") == "pas"
            and pin.get("swaplevel") == "1",
            "hidden interchangeable pins",
        )
    zigzag = _body(resistor, 1j)
    # A half-turn leaves all body strokes and both lead locations unchanged.
    require(
        len(zigzag) == 9
        and all(w == 0.66 for _, w in zigzag)
        and {frozenset(e) for e in zigzag.values()}
        == {frozenset((-x, -y)) for x, y in zigzag.values()},
        "expected symmetric resistor",
    )
    return points, zigzag


def _drawn(fit, red, shape, center):
    lines, widths = red
    matches = _match(
        fit, {k: (a + center, b + center) for k, (a, b) in shape.items()}, lines
    )
    return {m[0] for (_, w), m in matches.items() if widths[m[0]] == w}


def _red_sites(fit, red, controls, zigzag, supply):
    # Anchor the horizontal letter/number templates and the two ground
    # references to visible bodies and leads before extracting any strokes.
    horizontal = {k: (a / 1j, b / 1j) for k, (a, b) in zigzag.items()}
    horizontal.update({(s, 0.48): (s * 5.08, s * 2.54) for s in (-1, 1)})
    bar = supply | {("stem", 0.48): (0, 2.54j)}
    used = set()
    for key in ("R1", "R2", "R18", "GND1", "GND11"):
        template = bar if key.startswith("GND") else horizontal
        ids = _drawn(fit, red, template, controls[key])
        require(
            len(ids) == len(template) and ids.isdisjoint(used), "missing template body"
        )
        used.update(ids)
    # Search the full red layer on the post-reveal 1.27 mm translation grid.
    # Infer candidates from one facet, require all nine facets and both leads.
    facet = sum(zigzag[0, 0.66]) / 2
    starts = set()
    for edge, width in zip(*red, strict=True):
        if width != 0.66:
            continue
        mid = sum(edge) / 2
        q = (mid - fit.offset) / (fit.direction * fit.scale) - facet
        center = complex(*(round(round(v / 1.27) * 1.27, 4) for v in (q.real, q.imag)))
        if abs(fit(center + facet) - mid) <= vector._TOL:
            starts.add(center)
    leads = {(sign, 0.48): (sign * 5.08j, sign * 2.54j) for sign in (-1, 1)}
    all_sites = set()
    for q in starts:
        ids = _drawn(fit, red, zigzag | leads, q)
        if len(ids) == 11:
            require(ids.isdisjoint(used), "shared resistor geometry")
            all_sites.add(q)
            used.update(ids)
    stable = {controls[k] for k in ("R3", "R4", "R6")}
    require(
        len(all_sites) == 7
        and len(stable) == 3
        and stable < all_sites
        and all(controls[k] not in all_sites for k in _KEYS),
        "changed resistor sites",
    )
    return all_sites, all_sites - stable


def _register(sheet, page):
    rows, _ = vector._wires(sheet)
    # Refit without even proposing the four opposite leads as training wires.
    train = {
        i: e
        for i, (e, ard, ground, seg) in enumerate(rows)
        if not ard
        and not ground
        and all(r.get("part") not in _KEYS for r in seg.findall("pinref"))
    }
    green = [
        vector._line(page, e)
        for e in page.lines
        if e["stroking_color"] == vector._GREEN
    ]
    require(len(rows) == len(green) == 204 and len(train) == 115, "training inventory")
    fit, registration = vector._register(train, green)
    matched = _match(fit, {i: r[0] for i, r in enumerate(rows)}, green)
    require(
        len(registration) == 90
        and registration.items() <= matched.items()
        and len(matched) == 171,
        "original registration",
    )
    return fit, rows, green, matched, train


def _pair(q):
    return {"1": (q - 5.08j, q - 7.62j), "2": (q + 5.08j, q + 7.62j)}


def _references(scheme, sheet, pcb, rows, matched, part, controls):
    """Verify the actual pad assignments independently of the printed leads."""
    names = {
        seg: n.attrib["name"]
        for n in sheet.findall("nets/net")
        for seg in n.findall("segment")
    }
    refs, opposites = set(), {}
    for key in _KEYS:
        for number, edge in _pair(controls[key]).items():
            identity, _, anchor, _ = vector.power._site(scheme, pcb, key, number)
            i, r = _one(
                (i, r)
                for i, (_, _, _, seg) in enumerate(rows)
                for r in seg.findall("pinref")
                if (r.get("part"), r.get("pin")) == (key, number)
            )
            raw, _, ground, segment = rows[i]
            require(
                i not in matched
                and ground == (number == "1")
                and identity == (key, r.get("gate"), number)
                and sorted(e.tag for e in segment) == ["pinref", "pinref", "wire"]
                and abs(complex(*anchor) - edge[0]) < 1e-6
                and all(min(abs(p - q) for q in raw) < 1e-6 for p in edge),
                "changed source segment",
            )
            signals = [
                n.get("name")
                for n in pcb.findall("signals/signal")
                for cr in n.findall("contactref")
                if (cr.get("element"), cr.get("pad")) == (key, number)
            ]
            require(signals == [names[segment]], "different net")
            refs.add((key, number))
            other = _one(v for v in segment.findall("pinref") if v is not r)
            inst, _, sym = part(other.attrib["part"])
            pin = _named(sym, "pin", other.attrib["pin"])
            require(
                inst.get("gate") == other.get("gate")
                and inst.get("rot", "R0") == "R0"
                and pin.get("length") == "short"
                and pin.get("rot") == ("R270" if ground else "R90")
                and _xml_point(pin) == (2.54j if ground else -5.08j)
                and abs(_xml_point(inst) + _xml_point(pin) - edge[1]) < 1e-6,
                "other terminal",
            )
            if ground:
                require(
                    sym is part("GND1")[2]
                    and pin.get("direction") == "sup"
                    and pin.get("name") == "GND",
                    "missing ground symbol",
                )
            else:
                opposites[key] = _body(sym)
    return opposites, len(refs)


def _constraint(fit, red, candidates, chosen, ground, opposites):
    for q in candidates:
        require(
            len(_drawn(fit, red, ground, q - 10.16j)) == len(ground),
            "missing ground bar",
        )
    allowed = {
        k: {
            q
            for q in candidates
            if len(_drawn(fit, red, shape, q + 12.7j)) == len(shape)
        }
        for k, shape in opposites.items()
    }
    orders = [
        dict(zip(_KEYS, order, strict=True)) for order in permutations(candidates)
    ]
    possible = [d for d in orders if all(q in allowed[k] for k, q in d.items())]
    require(
        len(possible) == 6
        and chosen in possible
        and len(allowed["R8"]) == 1
        and all(len(allowed[k]) == 3 for k in _KEYS if k != "R8"),
        "unexpected ambiguity",
    )
    return {"site_permutations": len(orders), "body_assignments": len(possible)}


def _held_out(page, fit, red, green, matched, chosen, train):
    dots = [
        vector._center(e)
        for e in page.curves
        if e["stroking_color"] == vector._GREEN and e["fill"]
    ]
    require(len(dots) == 37, "junction inventory")
    expected = {(k, n): e for k, q in chosen.items() for n, e in _pair(q).items()}
    observed = _match(fit, expected, green)
    reserved = {m[0] for m in matched.values()}
    require(
        len(observed) == 8 and all(m[0] not in reserved for m in observed.values()),
        "held-out pairs",
    )
    # A posteriori exclusion control. The measured transform must also be
    # obtained if the eight printed targets are removed from the pool entirely.
    remove = {m[0] for m in observed.values()}
    independent, registered = vector._register(
        train, [edge for i, edge in enumerate(green) if i not in remove]
    )
    require(independent == fit and len(registered) == 90, "target-dependent fit")
    stems = [line for line, w in zip(*red, strict=True) if w == 0.48]
    seen = set()
    for (_, n), (j, pairs) in observed.items():
        sign = -1 if n == "1" else 1
        # Both ends can look valid despite a foreign wire or dot in the middle.
        require(
            all(i == j or not glyphs._near(green[j], e) for i, e in enumerate(green))
            and all(vector._distance(dot, green[j]) > vector._TOL for dot in dots),
            "unresolved crossing",
        )
        for end, (pt, printed) in enumerate(pairs):
            idx = _one(
                i
                for i, e in enumerate(stems)
                if vector._distance(printed, e) <= vector._TOL
            )
            tip = pt + sign * (1 if end else -1) * 2.54j
            require(
                idx not in seen and _match(fit, {0: (pt, tip)}, [stems[idx]]),
                "wrong lead",
            )
            seen.add(idx)
    return {
        "conditional_ground_wires": sum(n == "1" for _, n in observed),
        "conditional_opposite_wires": sum(n == "2" for _, n in observed),
    }


def _measure(scheme, pcb, page):
    sheet = _one(scheme.findall("sheets/sheet"))
    fit, rows, green, matched, train = _register(sheet, page)
    red_items = [e for e in page.lines if e["stroking_color"] == vector._RED]
    red = (
        [vector._line(page, e) for e in red_items],
        [round(e["linewidth"], 6) for e in red_items],
    )
    part = _parts(scheme, sheet)
    controls, zigzag = _controls(part)
    ground = _body(part("GND1")[2])
    marks, candidates = _red_sites(fit, red, controls, zigzag, ground)
    chosen, letters = glyphs.identify(page, fit, controls, marks, candidates, _KEYS)
    for key, q in chosen.items():
        shift = (q - controls[key]) / 1.27
        require(
            abs(shift - round(shift.real)) < 1e-6 and round(shift.real) > 0,
            "unexpected displacement",
        )
    opposite, count = _references(scheme, sheet, pcb, rows, matched, part, controls)
    ambiguity = _constraint(fit, red, candidates, chosen, ground, opposite)
    return {
        "vertical_resistors": len(marks),
        "fixed_resistors": len(marks - candidates),
        "shifted_sites": len(chosen),
        "half_turn_symmetric": True,
        "board_contactrefs": count,
        **letters,
        **ambiguity,
        **_held_out(page, fit, red, green, matched, chosen, train),
    }


def inspect(schematic: bytes, board: bytes, pdf: bytes) -> dict:
    """Preserve all original mismatches. Emit only conditional aggregate evidence."""
    try:
        # The P390 entry checks all three lengths and digests before parsing,
        # the original refusal, both PDF pages and the unrelated board-only pin.
        baseline = vector.inspect(schematic, board, pdf)
        require(
            _BASE.items() <= baseline.items()
            and baseline["review_only"] is True
            and all(
                baseline[k] is False
                for k in (
                    "whole_sheet_verified",
                    "physical_continuity_verified",
                    "pour_verified",
                    "write_authorized",
                )
            ),
            "baseline changed",
        )
        import pdfplumber

        scheme = ET.fromstring(schematic).find("drawing/schematic")
        pcb = ET.fromstring(board).find("drawing/board")
        with localcontext(Context(prec=40)), pdfplumber.open(io.BytesIO(pdf)) as book:
            first, _ = book.pages
            result = _measure(scheme, pcb, first)
        return {
            **{key: baseline[key] for key in _BASE},
            **result,
            "conditional": True,
            "printed_pin_order_verified": False,
            "whole_sheet_verified": False,
            "physical_continuity_verified": False,
            "pour_verified": False,
            "write_authorized": False,
            "review_only": True,
        }
    except Exception:  # noqa: BLE001 - redact parsing and reader errors
        raise ValueError("unverified ground sites") from None
