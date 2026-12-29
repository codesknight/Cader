"""Post-reveal position evidence for one previously refused, multi-sheet pair.

Use uClouds_002 and uClouds_PCB_MAP from jhjlim/AsmallerClouds at
0c076fbbaf58add3205aad5e1864e80aedb8e17d (CC BY-SA 3.0). Neither the
assembly map nor a wire endpoint establishes electrical continuity.
"""

import io
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from decimal import Context, localcontext
from itertools import product
from math import gcd, isqrt

import eagle_power_pages as pages
from eagle_power_contacts import _point
from walrus_sheet import require, sha

SOURCE_SHA256, BOARD_SHA256 = pages.P391["AsmallerClouds/uClouds_002"]
PDF_SHA256 = "63a7587d8f759414440caeb28f22c088c7734ea6dbc741e9acdae4f7425ce6b5"
_FILES = ((SOURCE_SHA256, 1631181), (BOARD_SHA256, 382251), (PDF_SHA256, 57924))

# Integer picometres times a common denominator. _point accepts fewer than
# 10^16 pm per axis. Rounding 1/sqrt(2) down adds < 4*10^16 scaled units
# in the Euclidean norm of a rotated vector, including the integer sqrt.
_S = 10**24
_C = isqrt(_S**2 // 2)
_ERR = 4 * 10**16
_TOL = 6250  # twice the observed 3125 pm step of this board's wire endpoints


def _pm(node, suffix=""):
    return tuple(int(n * 10**9) for n in _point(node, suffix))


def _vector(point, turns, mirror):
    x, y = point
    if turns % 2:
        x, y = (x - y) * _C, (x + y) * _C
    else:
        x, y = x * _S, y * _S
    for _ in range(turns // 2):
        x, y = -y, x
    return (-x if mirror else x), y


def _offset(end, vector):
    return end[0] * _S - vector[0], end[1] * _S - vector[1]


def _recover(local, refs, ends):
    """Do not use the declared placement, the target or any repeated net."""
    multiplicity = Counter(refs.values())
    nets = {k: n for k, n in refs.items() if multiplicity[n] == 1}
    seed = min(nets, key=lambda k: (len(ends[nets[k]]), int(k)))
    require(len(nets) == 38 and len(ends[nets[seed]]) == 4, "control networks")
    scores, winners = [], []
    for turns, mirror in product(range(8), (False, True)):
        vectors = {k: _vector(local[k], turns, mirror) for k in nets}
        for layer, q in ends[nets[seed]]:
            a, b = _offset(q, vectors[seed])
            # Necessary for any single translation consistent with both
            # endpoints. Allow independent rounding of each rotated vector.
            hits = {}
            for k, net in nets.items():
                choices = []
                for side, xy in ends[net]:
                    if side == layer:
                        u, v = _offset(xy, vectors[k])
                        if max(abs(u - a), abs(v - b)) <= 2 * (_TOL * _S + _ERR):
                            choices.append(xy)
                if choices:
                    hits[k] = choices
            scores.append(len(hits))
            if len(hits) == len(nets):
                require(all(len(v) == 1 for v in hits.values()), "ambiguous endpoints")
                winners.append(
                    (turns, mirror, layer, {k: v[0] for k, v in hits.items()})
                )
    (winner,) = winners
    return winner, {
        "independent_nets": len(nets),
        "pose_candidates": len(scores),
        "pose_matches": len(winners),
        "best_alternative": sorted(scores)[-2],
    }


def _verify(chip, local, refs, ends):
    (turns, mirror, layer, anchors), result = _recover(local, refs, ends)
    # Only now check the XML placement and all controls, including rails.
    require(
        (turns, mirror, layer) == (7, True, "16") and chip.get("rot") == "MR315",
        "placement conflict",
    )
    x, y = _pm(chip)
    hits, errors = {}, []
    for k, net in refs.items():
        u, v = _vector(local[k], turns, mirror)
        for side, q in ends[net]:
            a, b = _offset(q, (u, v))
            d = isqrt((x * _S - a) ** 2 + (y * _S - b) ** 2)
            require(abs(d - _TOL * _S) > _ERR, "threshold uncertainty")
            if d < _TOL * _S:
                require(side == layer and k not in hits, "ambiguous centre")
                hits[k] = q
                errors.append((d + _ERR + _S - 1) // _S)
    missing = refs.keys() - hits.keys()
    require(
        anchors.items() <= hits.items()
        and len(hits) == len(set(hits.values())) == 43
        and len(missing) == 4
        and all(refs[k] == "GND" for k in missing),
        "reference mismatch",
    )
    return {
        **result,
        "reference_pads": len(refs),
        "endpoint_hits": len(hits),
        "endpoint_nets": len({refs[k] for k in hits}),
        "ground_without_endpoint": len(missing),
        "layer": int(layer),
        "tolerance_pm": _TOL,
        "max_error_pm": max(errors),
    }


def _references(pcb):
    refs, ends, step = {}, defaultdict(set), 0
    for sig in pcb.findall("signals/signal"):
        name = sig.attrib["name"]
        for ref in sig.findall("contactref"):
            if ref.attrib["element"] == "IC5":
                k = ref.attrib["pad"]
                require(k not in refs, "duplicate contact")
                if k == "1":
                    require(name == "VBAT" and len(sig) == 1, "different target")
                refs[k] = name
        for wire in sig.findall("wire"):
            layer = wire.attrib["layer"]
            require(layer in ("1", "16"), "unsupported route")
            for suffix in ("1", "2"):
                q = _pm(wire, suffix)
                step = gcd(step, *q)
                ends[name].add((layer, q))
    require(step * 2 == _TOL and len(refs) == 48, "route inventory")
    del refs["1"]
    return refs, ends


def _measure(schematic, board, pdf):
    import pdfplumber
    from eagle_pad_map import measure

    old = pages.inspect(schematic, board)
    require(
        old["mapping"] == {"status": "refused", "reason": "expected one sheet"}
        and old["status"] == "power_discrepancy"
        and old["counts"]["single_reference"] == old["counts"]["board_only"] == 1
        and old["details"][0]["non_orthogonal_board_rotation"]
        and not old["pages"]["board_geometry_verified"]
        # The old comparison requires every explicitly referenced net to
        # have a board contact. Confirm the one extra is the held-out site.
        and ET.fromstring(schematic).find(".//net[@name='VBAT']") is None,
        "baseline changed",
    )
    drawing = ET.fromstring(board).find("drawing")
    pcb = drawing.find("board")
    layers = {
        v.attrib["number"]: v.attrib["name"]
        for v in drawing.findall("layers/layer")
        if int(v.attrib["number"]) <= 16 and v.get("active") == "yes"
    }
    require(layers == {"1": "Top", "16": "Bottom"}, "unexpected copper layers")
    chip = pages._named(pcb, "elements/element", "IC5")
    lib = pages._libraries(pcb)[chip.attrib["library"], chip.get("library_urn")]
    package = pages._named(lib, "packages/package", chip.attrib["package"])
    pads = {k: v for (k,), v in pages._index(package.findall("smd")).items()}
    require(
        set(pads) == {str(i) for i in range(1, 65)}
        and all(v.get("layer") == "1" for v in pads.values())
        and pads["1"].get("rot") == "R270",
        "unexpected package",
    )
    local = {k: _pm(v) for k, v in pads.items() if k != "1"}
    route = _verify(chip, local, *_references(pcb))
    with pdfplumber.open(io.BytesIO(pdf)) as book:
        (page,) = book.pages
        require(
            (page.width, page.height, page.rotation) == (595.2756, 841.8898, 0),
            "unexpected map",
        )
        return {**route, **measure(page, pcb, chip, package, pads)}


def inspect(schematic: bytes, board: bytes, pdf: bytes) -> dict:
    """Only the registered triplet can supply evidence. Never emit local data."""
    try:
        for data, (digest, size) in zip((schematic, board, pdf), _FILES, strict=True):
            require(
                type(data) is bytes and len(data) == size and sha(data) == digest,
                "unregistered",
            )
        with localcontext(Context(prec=40)):
            result = _measure(schematic, board, pdf)
        return {
            **result,
            "target_position_supported": True,
            "review_only": True,
            "board_geometry_verified": False,
            "physical_continuity_verified": False,
            "pour_verified": False,
            "write_authorized": False,
        }
    except Exception:  # noqa: BLE001 - never expose parser or backend errors
        raise ValueError("unverified pad position") from None
