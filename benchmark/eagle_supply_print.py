"""Post-reveal vector evidence on the pinned Particle Boron v1.00 print.

Use particle-iot/boron bc0e56015aaea350d627b8f199ba69fc7943cad1 (CC BY-SA
4.0). Neither matching paths nor declared PCB membership can verify voltage,
readability, intent, or permission to combine two named nets.
"""

import io
from collections import Counter
from decimal import Context, localcontext

import eagle_supply_alias as alias
import eagle_supply_glyphs as glyphs
from eagle_power_publication import _GREEN, _RED, _distance, _one, _xml_point
from walrus_sheet import require, sha

SOURCE_SHA256 = alias.SOURCE_SHA256
BOARD_SHA256 = alias.BOARD_SHA256
PDF_SHA256 = "bb144f4a39cadbd9b3c026e2b3245b3f0ab14abd78f4e3a0c1bdcfb46ae1af90"
_FILES = ((SOURCE_SHA256, 857491), (BOARD_SHA256, 1407280), (PDF_SHA256, 255386))
_TOL = 0.085  # points, Euclidean distance at both ends
_SCOPE = {
    "review_only": True,
    "baseline_admitted": False,
    "alias_verified": False,
    "engineering_verified": False,
    "electrical_verified": False,
    "write_authorized": False,
    "repair_authorized": False,
}


def _edge(a, b):
    # PDF coordinates use the top-left origin. Canonicalize each axis-aligned
    # vector so neither drawing order nor endpoint order is an identity.
    require((a.real == b.real) != (a.imag == b.imag), "non-orthogonal wire")
    return (a, b) if (a.real + a.imag) < (b.real + b.imag) else (b, a)


def _mode(values):
    ranked = Counter(values).most_common(2)
    require(
        ranked and (len(ranked) == 1 or ranked[0][1] > ranked[1][1]), "ambiguous mode"
    )
    return ranked[0][0]


def _match(project, source, printed, tolerance):
    result = {}
    for wire, (a, b) in source.items():
        u, v = _edge(project(a), project(b))
        result[wire] = _one(
            i
            for i, (p, q) in printed.items()
            if abs(u - p) < tolerance and abs(v - q) < tolerance
        )
    require(len(result) == len(set(result.values())), "reused print wire")
    return result


def _register(controls, printed):
    """Fit a single scale and translation with the published axis orientation."""
    src = _mode(round(abs(a - b), 4) for a, b in controls.values())
    dst = _mode(round(abs(a - b), 4) for a, b in printed.values())
    require((src, dst) == (2.54, 2.88), "different drawing grid")
    factor = -1j * dst / src

    def rotate(z):
        return factor * z.conjugate()

    rotated = {k: _edge(rotate(a), rotate(b)) for k, (a, b) in controls.items()}
    votes = Counter()
    for a, b in rotated.values():
        delta = b - a
        for p, q in printed.values():
            if abs(q - p - delta) < 0.15:
                z = p - a
                votes[complex(round(z.real, 1), round(z.imag, 1))] += 1
    initial = _mode(votes)
    links = _match(lambda p: rotate(p) + initial, controls, printed, 0.15)
    residuals = [
        p - a
        for k, i in links.items()
        for p, a in zip(printed[i], rotated[k], strict=True)
    ]
    shift = complex(
        *(
            (max(v) + min(v)) / 2
            for v in ([z.real for z in residuals], [z.imag for z in residuals])
        )
    )
    require(
        _match(lambda p: rotate(p) + shift, controls, printed, _TOL) == links,
        "unstable registration",
    )
    return factor, initial, shift, links


def _wires(page, nets, owner, default):
    source = {}
    train = {}
    counts = Counter()
    for name, net in nets.items():
        for w in net.findall("segment/wire"):
            require(
                w.get("layer") == "91"
                and w.get("width") == "0.1524"
                and w.get("curve") is None,
                "wire style",
            )
            source[w] = (_xml_point(w, "1"), _xml_point(w, "2"))
            counts[name] += 1
            if name not in (owner, default):
                train[w] = source[w]
    green = {}
    for i, item in enumerate(page.lines):
        if item["stroking_color"] == _GREEN:
            require(_line_style(item, 0.18), "unknown green stroke")
            green[i] = _edge(*(complex(*p) for p in item["pts"]))
    require(
        len(train) == 675
        and counts[owner] == 21
        and counts[default] == 72
        and len(green) == len(source) == 768,
        "wire inventory",
    )
    fit = _register(train, green)
    factor, _, shift, anchors = fit
    # Remove all 93 other printed wires and derive the registration afresh.
    require(
        _register(train, {i: green[i] for i in anchors.values()}) == fit,
        "dependent fit",
    )

    def project(z):
        return factor * z.conjugate() + shift

    matches = _match(project, source, green, _TOL)
    require(anchors.items() <= matches.items(), "changed registration")
    return (
        project,
        green,
        matches,
        {
            "registration_wires": len(anchors),
            "explicit_wires": counts[owner],
            "default_wires": counts[default],
            "matched_wires": len(matches),
            "wire_tolerance_mpt": round(1000 * _TOL),
        },
    )


def _line_style(item, width):
    return (
        item["stroke"]
        and not item["fill"]
        and item["linewidth"] == width
        and len(item["pts"]) == 2
        and [a[0] for a in item["path"]] == ["m", "l"]
    )


def _label(net, project, green, matches):
    segment = _one(s for s in net.findall("segment") if s.find("label") is not None)
    tag = _one(segment.findall("label"))
    require(
        set(tag.attrib) == {"x", "y", "layer", "size"}
        and tag.get("size") == "1.778"
        and tag.get("layer") == "95"
        and not tag.text,
        "unsupported label",
    )
    point = alias.xml._point(tag)
    wire = _one(
        w
        for w in segment.findall("wire")
        if alias.xml._on(point, alias.xml._point(w, "1"), alias.xml._point(w, "2"))
    )
    at = project(_xml_point(tag))
    require(
        _one(i for i, e in green.items() if _distance(at, e) < _TOL) == matches[wire],
        "detached label",
    )
    return at


def _symbol(sch, part, key, instance):
    lib, model = alias._model(alias.sheet.library_index(sch), part)
    gate = alias.sheet.index(model.findall("gates/gate"))[key[1]]
    symbol = alias.sheet.index(lib.findall("symbols/symbol"))[gate.attrib["symbol"]]
    pin = _one(symbol.findall("pin"))
    text = _one(symbol.findall("text"))
    value = _one(instance.findall("attribute"))
    require(
        pin.get("name") == key[2]
        and pin.get("rot") == "R90"
        and pin.get("length") == "short"
        and _xml_point(pin) == -2.54j
        and text.get("size") == "1.778"
        and text.get("rot") == "R90"
        and _xml_point(text) == -2.54 - 5.08j
        and set(instance.attrib) == {"part", "gate", "x", "y", "smashed"}
        and set(value.attrib) == {"name", "x", "y", "size", "layer", "rot"}
        and value.get("size") == "1.778"
        and value.get("rot") == "R180"
        and abs(_xml_point(value) - _xml_point(instance) - (2.54 + 2.54j)) < 1e-6,
        "different marker geometry",
    )
    wings = symbol.findall("wire")
    require(
        len(wings) == 2
        and all(
            w.get("width") == "0.254"
            and w.get("layer") == "94"
            and w.get("curve") is None
            for w in wings
        )
        and {frozenset((_xml_point(w, "1"), _xml_point(w, "2"))) for w in wings}
        == {frozenset((0, x - 1.905j)) for x in (-1.27, 1.27)},
        "different supply outline",
    )


def _supply(center, rotation, red, green, allowed):
    """Check the two red wings, short red lead and one same-segment green end."""
    turn = {"R0": 1, "R270": 1j}[rotation]
    markers = [(e, item) for e, item in red if _distance(center, e) < _TOL]
    require(len(markers) == 3, "extra marker")
    origins = [_one(p for p in e if abs(p - center) < _TOL) for e, _ in markers]
    require(max(abs(p - origins[0]) for p in origins) < 1e-6, "split supply symbol")
    for offset, width in ((2.16 - 1.44j, 0.3), (2.16 + 1.44j, 0.3), (2.88, 0.18)):
        end = center + turn * offset
        item = _one(item for e, item in markers if min(abs(q - end) for q in e) < _TOL)
        require(_line_style(item, width), "different supply stroke")
    tip = center + turn * 2.88
    i = _one(i for i, e in green.items() if _distance(tip, e) < _TOL)
    end = _one(p for edge, _ in markers for p in edge if abs(p - tip) < _TOL)
    require(
        i in allowed and min(abs(p - end) for p in green[i]) < 1e-6,
        "wrong signal endpoint",
    )
    return len(markers), i


def _measure(source, page):
    devices, _, _, (key, owner, default) = alias._source(source)
    sch = alias.xml._document(source, "schematic")
    sheet = _one(sch.findall("sheets/sheet"))
    nets = alias.sheet.index(sheet.findall("nets/net"))
    parts = alias.sheet.index(sch.findall("parts/part"))
    part, instance, _, _ = alias._markers(sch, key, owner)
    _symbol(sch, part, key, instance)
    project, green, matches, counts = _wires(page, nets, owner, default)
    explicit = _label(nets[owner], project, green, matches)
    library = _label(nets[default], project, green, matches)
    red = [
        (tuple(complex(*p) for p in e["pts"]), e)
        for e in page.lines
        if e["stroking_color"] == _RED
    ]
    # _source has already checked equivalence across library revisions. Bind
    # the corresponding actual pinrefs to their own non-overridden instances.
    _, physical, supply = alias.sheet.ports(sch, sheet, devices)
    refs, _, _ = alias._assignments(nets, physical, supply)
    peers = [
        p
        for p in supply
        if p != key
        and p[1:] == key[1:]
        and all(
            parts[p[0]].get(k) == part.get(k)
            for k in ("library", "deviceset", "device")
        )
    ]
    require(len(peers) == 17, "unexpected controls")
    controls = []
    used = set()
    for who in (key, *peers):
        net, seg = refs[who]
        inst = _one(
            i
            for i in sheet.findall("instances/instance")
            if (i.get("part"), i.get("gate")) == who[:2]
        )
        at = project(_xml_point(inst))
        rot = inst.get("rot", "R0")
        if who != key:
            require(
                net == default and not len(inst) and inst.get("smashed") is None,
                "changed default instance",
            )
            controls.append((at, rot))
            if rot == "MR0":
                continue
        strokes, idx = _supply(
            at, rot, red, green, {matches[w] for w in seg.findall("wire")}
        )
        require(idx not in used, "shared lead")
        used.add(idx)
        if who == key:
            counts.update(symbol_strokes=strokes, symbol_wire_ends=1)
    require(len({p for p, _ in controls}) == 17, "reused control")
    return {
        **counts,
        **glyphs.measure(
            page, project(_xml_point(instance)), explicit, library, controls
        ),
    }


def inspect(schematic: bytes, board: bytes, pdf: bytes) -> dict:
    """Only vector observations. The existing wrong-supply refusal still applies."""
    try:
        for raw, (pin, length) in zip((schematic, board, pdf), _FILES, strict=True):
            require(
                type(raw) is bytes and len(raw) == length and sha(raw) == pin,
                "unregistered triplet",
            )
        baseline = alias.inspect(schematic, board)
        require(
            baseline.get("status") == "counted"
            and baseline["baseline"] == "wrong_supply"
            and baseline["indistinguishable_variants"] == 4
            and baseline["same_symbol_controls"] == 17
            and baseline["conflicting_references"] == 1
            and all(baseline[k] is flag for k, flag in _SCOPE.items()),
            "old refusal changed",
        )
        import pdfplumber

        with localcontext(Context(prec=96)), pdfplumber.open(io.BytesIO(pdf)) as book:
            page = _one(book.pages)
            require(
                (page.width, page.height, page.rotation) == (612, 792, 0)
                and not page.chars,
                "unexpected print",
            )
            return {
                **_measure(schematic, page),
                **_SCOPE,
                "print_legibility_verified": False,
                "whole_page_verified": False,
            }
    except Exception:  # noqa: BLE001 - never return private XML or reader failures
        raise ValueError("unverified supply print") from None
