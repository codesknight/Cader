"""Score a frozen four-arm exercise without giving the observer its answer.

The host must commit the source and board identities independently, run
predict with a fresh isolated observer per input, and freeze its result
before opening the board. A digest binds bytes, not the history of a run.
No paths or geometry from a prediction are executed by the grader.
"""

import json
import re
from collections import Counter
from decimal import Decimal

import eagle_five_tree as tree
import eagle_four_arm as four
import eagle_holdout as boards
import eagle_lands as lands
import walrus_sheet as sheet
from walrus_sheet import require

__all__ = ["grade", "predict"]

_DIGEST = re.compile("[a-f0-9]{64}")
_LIMIT = 1 << 21
_PROTOCOL = "cader.four-arm.v1"


def _canonical(value):
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode()


def _input(blob):
    require(type(blob) is bytes and 0 < len(blob) < _LIMIT, "invalid input")


def _xml(blob, kind):
    text = blob.decode("utf-8-sig")
    require(
        "\0" not in text
        and "<!ENTITY" not in text.upper()
        and "<![CDATA" not in text
        and text.count("<") <= 60000,
        "unsupported XML",
    )
    root = sheet.ET.fromstring(text)
    require(
        root.tag == "eagle" and len(root.findall("drawing/" + kind)) == 1, "not EAGLE"
    )
    return root


def _baseline(source):
    phase = "unsupported"
    try:
        with tree._validation():
            root = _xml(source, "schematic")
            phase = "pages"
            require(len(root.findall("drawing/schematic/sheets/sheet")) == 1, phase)
            phase = "mapping"
            prediction = boards.predict(source)
            phase = "topology"
            snapshot = sheet.inspect_sheet(source, *prediction)
            phase = "dirty"
            require(
                not any(snapshot[0][k] for k in ("missing", "unexpected", "faults")),
                phase,
            )
            return "clean", snapshot
    except ValueError:
        return phase, None


def _inject(source, wires, arms):
    # Fixed cardinal offsets registered independently of the observer.
    offsets = tuple(map(Decimal, ("0.301", "0.337", "0.373", "0.409")))
    edits = {}
    i, side = arms[0]
    center = wires[i][side]
    for i, side in arms:
        base = wires[i][1 - side]
        axis = int(center[0] == base[0])
        positive = base[axis] > center[axis]
        delta = offsets[2 * axis + positive]
        if abs(base[axis] - center[axis]) <= delta:
            return "short", None
        target = center[axis] + (delta if positive else -delta)
        edits[i] = (
            "xy"[axis] + str(side + 1),
            str(center[axis]),
            format(target.normalize(), "f"),
        )
    try:
        with tree._validation():
            require(len(edits) == 4, "four distinct wires")
            damaged = sheet.patch(source, edits)
            inverse = {j: (k, b, a) for j, (k, a, b) in edits.items()}
            require(sheet.patch(damaged, inverse) == source, "unsupported spelling")
            pos = list(sheet.WIRE.finditer(damaged))[arms[0][0]].start()
            x, y = center
            step = Decimal("0.1")
            line = f'<wire x1="{x - step}" y1="{y}" x2="{x + step}" y2="{y}" width="0.1" layer="91"/>\n'
            intrusion = damaged[:pos] + line.encode() + damaged[pos:]
            _input(intrusion)
            return "ready", (damaged, intrusion, inverse)
    except ValueError:
        return "syntax", None


def _digest(value):
    return type(value) is str and _DIGEST.fullmatch(value) is not None


def _response(blob, observer):
    digest = sheet.sha(blob)
    try:
        response = observer(blob)
        require(
            type(response) is dict and response["sample"] == digest, "different sample"
        )
        state = response["status"]
        require(
            type(state) is str and state in ("refused", "error", "proposed"),
            "bad outcome",
        )
        expected = {"sample", "status"}
        if state == "proposed":
            expected.update(("candidate", "edits"))
            require(
                all(_digest(response[k]) for k in ("candidate", "edits")),
                "bad commitments",
            )
        require(
            set(response) == expected and type(response["sample"]) is str, "bad fields"
        )
        return response.copy()
    except Exception:  # noqa: BLE001 - keep timeouts and invalid responses in the denominator
        return {"sample": digest, "status": "error"}


def _collect(source, observer):
    phase, snapshot = _baseline(source)
    result = {
        "protocol": _PROTOCOL,
        "baseline": phase,
        "original": _response(source, observer),
        "sites": [],
    }
    targets = []
    if snapshot is not None:
        for _, arms in four.bare_crosses(snapshot):
            status, case = _inject(source, snapshot[1], arms)
            site = {"injection": status}
            if case is not None:
                damaged, blocked, inverse = case
                site.update(
                    damage=_response(damaged, observer),
                    blocked=_response(blocked, observer),
                )
                targets.append(sheet.sha(_canonical(sorted(inverse.items()))))
            result["sites"].append(site)
    return _canonical(result), targets


def predict(source: bytes, observer) -> bytes:
    """Return a private canonical receipt. The observer gets just one XML per call."""
    try:
        with tree._validation():
            _input(source)
            require(callable(observer), "no observer")
            return _collect(source, observer)[0]
    except Exception:  # noqa: BLE001 - suppress private exception details
        raise ValueError("unverified prediction") from None


def _board(source, board):
    try:
        with tree._validation():
            _xml(source, "schematic")
            _xml(board, "board")
            prediction = boards.predict(source)
            devices, pads, _ = boards._inventory(source, board)
            if any(boards.compare_prediction(prediction, devices, pads).values()):
                return "mismatch"
            require(
                lands.audit(source, board)["status"] == "matched", "independent map"
            )
            return "matched"
    except ValueError:
        return "unsupported"


def _score(source, board, sealed):
    obs = json.loads(sealed.decode("ascii"))
    ready = [s for s in obs["sites"] if s["injection"] == "ready"]
    sequence = [obs["original"]] + [s[k] for s in ready for k in ("damage", "blocked")]
    records = iter(sequence)
    recreated, targets = _collect(source, lambda _: next(records))
    require(recreated == sealed and next(records, None) is None, "different challenge")
    source_hash = sheet.sha(source)
    outcomes = Counter()
    for site, h in zip(ready, targets, strict=True):
        answer = site["damage"]
        state = answer["status"]
        if state == "proposed":
            state = (
                "exact"
                if answer["candidate"] == source_hash and answer["edits"] == h
                else "wrong"
            )
        outcomes[state] += 1
    negatives = Counter(s["blocked"]["status"] for s in ready)
    board_state = _board(source, board)
    return {
        "baseline": obs["baseline"],
        "original": obs["original"]["status"],
        "board": board_state,
        "sites": len(obs["sites"]),
        "ready": len(ready),
        "short": sum(s["injection"] == "short" for s in obs["sites"]),
        "syntax": sum(s["injection"] == "syntax" for s in obs["sites"]),
        "exact": outcomes["exact"],
        "wrong": outcomes["wrong"],
        "refused": outcomes["refused"],
        "errors": outcomes["error"],
        "blocked_proposals": negatives["proposed"],
        "blocked_errors": negatives["error"],
        "exact_with_board_map": outcomes["exact"] if board_state == "matched" else 0,
        "review_only": True,
        "physical_continuity_verified": False,
        "write_authorized": False,
        "engineering_verified": False,
    }


def grade(
    source: bytes, board: bytes, sealed: bytes, *, expected: tuple[str, str, str]
) -> dict:
    """Recreate all samples and controls. Pins are source, board, sealed receipt."""
    try:
        with tree._validation():
            require(
                type(expected) is tuple and len(expected) == len(set(expected)) == 3,
                "independent pins",
            )
            for blob, digest in zip((source, board, sealed), expected, strict=True):
                _input(blob)
                require(_digest(digest) and sheet.sha(blob) == digest, "unbound input")
            return _score(source, board, sealed)
    except Exception:  # noqa: BLE001 - no partial results or source identifiers
        raise ValueError("unverified branch trial") from None
