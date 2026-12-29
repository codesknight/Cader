"""Synthetic native-shaped streams. No corpus files, CAD, or dispatch."""

import importlib
import json
import math
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
from io import BytesIO
from pathlib import Path

import pytest


@pytest.fixture(scope="module")
def api():
    pytest.importorskip("ezdxf")
    with pytest.MonkeyPatch.context() as patch:
        patch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
        yield importlib.import_module("eagle_sheet_revision")


def _sha(data):
    return sha256(data).hexdigest()


def _pretty(value):
    return (json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n").encode()


def _streams(api):
    """Synthesize the counts and native owner conventions directly in memory."""
    import ezdxf
    from ezdxf.lldxf import types

    from cader_mcp.native_snapshot_bytes import _encoded
    from cader_mcp.native_truncation import _rows

    doc = ezdxf.new("R2018", units=4)
    doc.layers.add("WIRE")
    space = doc.modelspace()
    refs = {}
    for i in range(176):
        block = doc.blocks.new(f"UNIT{i}")
        for j in range(8 if i else 31):
            block.add_line((j, 0), (j, 1))
        ref = space.add_blockref(block.name, (i, 0))
        ref.add_attrib("ID", "X", (i, 0), dxfattribs={"flags": 1})
        refs[block.name] = ref.dxf.handle

    center = (-2.5, 5.25, 0.0)
    segments = [
        ((-2.246, 5.25), (1, 5.25)),
        ((-8, 5.25), (-2.754, 5.25)),
        ((-2.5, 5.65), (-2.5, 11)),
        ((-2.5, 1), (-2.5, 4.85)),
    ]
    moves = []
    for j in range(758):
        points = segments[j] if j < 4 else ((j, 0), (j, 1))
        wire = space.add_line(*points, dxfattribs={"layer": "WIRE" if j < 325 else "0"})
        if j < 4:
            axis, side = divmod(j, 2)
            before = tuple(map(tuple, (wire.dxf.start, wire.dxf.end)))
            after = list(before)
            after[side] = center
            moves.append(api.delta._Move(wire.dxf.handle, before, tuple(after), side, axis))

    stream = BytesIO()
    doc.write(stream, fmt="bin")
    data = stream.getvalue()
    rows = list(_rows(data))
    for i, row in enumerate(rows):
        if row[:2] == [(0, "TABLE"), (2, "DIMSTYLE")]:
            row.append((71, 0))
        elif row[:2] == [(0, "TABLE"), (2, "BLOCK_RECORD")]:
            row[5] = (70, len(refs))
        elif row[0][1] == "BLOCK_RECORD" and row[5][1] in refs:
            row[7:7] = [(102, "{BLKREFS"), (331, refs[row[5][1]]), (102, "}")]
        elif row[0][1] == "ATTRIB":
            row[2] = (330, rows[i - 1][1][1])
            row[12:] = [(280, 0), (2, "ID"), (70, 1), (280, 0)]
    rows[-1:-1] = [[(0, "SECTION"), (2, "ACDSDATA"), (70, 2), (71, 8)], [(0, "ENDSEC")]]

    def encode():
        return data[:22] + b"".join(_encoded(row, types) for row in rows)

    first = encode()
    lines = {r[1][1]: r for r in rows if r[0] == (0, "LINE")}
    for m in moves:
        code = 10 * (1 + m.axis) + m.side
        line = lines[m.handle]
        line[line.index((code, m.before[m.side][m.axis]))] = (code, center[m.axis])
    return tuple(moves), first, encode()


def _drawing(api, raw):
    return api.Drawing.load(api.binary_tags_loader(raw, errors="strict"))


def _trial(api, moves, first, last, previous=None):
    from cader_mcp import native_dwg_edit as cli
    from cader_mcp import native_revision as edit

    # Generate the artifacts with the production in-memory serializers.
    # Never call save_revision, publish or any AutoCAD command.
    a, b = _drawing(api, first), _drawing(api, last)
    undo = previous is not None
    proposal = [
        {
            "handle": m.handle,
            "expected": [[x, y, 0] for x, y, _ in m.before],
            "endpoint": {("start", "end")[m.side]: [*m.after[m.side][:2], 0]},
        }
        for m in moves
    ]
    if undo:
        source, result = previous["result_dwg_sha256"], _sha(b"undo")
        plan = previous["rollback"]
        ops = json.loads(plan)["edits"]
    else:
        source, result = _sha(b"before"), _sha(b"after")
        ops = api.pair.replay.projection.bind_endpoints(a, proposal)
        plan = _pretty({"sha256": source, "edits": ops})
    targets, scope = edit.targets_for(a, ops)
    prior, rest = cli._seal(a, scope)
    final, others = cli._seal(b, scope)
    assert rest == others and prior != final
    inverse = edit.apply(targets, ops)
    rollback = edit.Revision(scope, prior, rest, inverse, None)._plan(result)
    count, commands = cli._commands(b, ops)
    revision = {
        "before": prior[1],
        "after": final[1],
        "scoped_entities": count,
        "unchanged_entities": rest[0],
        "unchanged_sha256": rest[1],
        "synthetic_defpoints": False,
        "reexported_font_names": 0,
        "inverse_checked": True,
        "rollback_verified": undo,
        "rollback": {"file": "rollback.json", "sha256": _sha(rollback)},
    }
    return {
        "moves": moves,
        "proposal": proposal,
        "movement_digest": _sha(_pretty(proposal)),
        "before": first,
        "after": last,
        "before_sha256": _sha(first),
        "after_sha256": _sha(last),
        "source_dwg_sha256": source,
        "result_dwg_sha256": result,
        "plan": plan,
        "plan_sha256": _sha(plan),
        "rollback": rollback,
        "commands": commands.encode("ascii"),
        "revision": revision,
        "undo": undo,
    }


@pytest.fixture(scope="module")
def trials(api):
    moves, first, last = _streams(api)
    forward = _trial(api, moves, first, last)
    return forward, _trial(api, moves, last, first, forward)


def _decline(api, inputs):
    with pytest.raises(ValueError, match="^unverified sheet revision$") as caught:
        api.inspect(**inputs)
    assert caught.value.__suppress_context__


@pytest.mark.parametrize("undo", [False, True])
def test_binary_readbacks_and_exact_production_payloads(api, trials, undo):
    args = deepcopy(trials[undo])
    assert api.inspect(**args) == {
        "undo": undo,
        "changed_endpoints": 4,
        "command_fields": 48,
        "checked_coordinates": 12,
        "entities": 2541,
        "unchanged_entities": 2537,
        "unchanged_wires": 321,
        "inverse_verified": True,
        "review_only": True,
        "complete_database": False,
        "engineering_verified": False,
        "write_authorized": False,
    }
    assert args == trials[undo]


def test_nearby_stale_value_disappears_when_rebound(api, trials):
    args = deepcopy(trials[0])
    point = args["proposal"][-1]["expected"][0]
    point[0] = math.nextafter(point[0], math.inf)
    args["movement_digest"] = _sha(_pretty(args["proposal"]))
    doc = _drawing(api, args["before"])
    bound = api.pair.replay.projection.bind_endpoints(doc, args["proposal"])
    assert _pretty(bound) == _pretty(json.loads(args["plan"])["edits"])
    _decline(api, args)


def test_reversible_one_step_error_and_command_blind_spot(api, trials):
    from cader_mcp import native_dwg_edit as cli
    from cader_mcp import native_revision as edit

    args = deepcopy(trials[0])
    payload = json.loads(args["plan"])
    ops = payload["edits"]
    point = ops[-1]["endpoint"]["end"]
    point[1] = math.nextafter(point[1], math.inf)
    left = _drawing(api, args["before"])
    right = _drawing(api, args["after"])
    # The command generator consumes the reopened candidate, not the plan's goal.
    assert cli._commands(right, ops)[1].encode() == args["commands"]
    targets, scope = edit.targets_for(left, ops)
    original = cli._seal(left, scope)
    inverse = edit.apply(targets, ops)
    changed, rest = cli._seal(left, scope)
    assert rest == original[1] and changed != cli._seal(right, scope)[0]
    edit.apply(targets, inverse)
    assert cli._seal(left, scope) == original
    args["plan"] = _pretty(payload)
    args["plan_sha256"] = _sha(args["plan"])
    _decline(api, args)


@pytest.mark.parametrize(
    "fault", ["extra", "omit", "duplicate", "order", "wrong_side", "target", "z", "negative_zero"]
)
def test_unbound_plan_before_rounding(api, trials, fault):
    args = deepcopy(trials[0])
    proposal = args["proposal"]
    first = proposal[0]
    match fault:
        case "extra":
            first["private"] = "do not disclose"
        case "omit":
            proposal.pop()
        case "duplicate":
            proposal[2] = first
        case "order":
            proposal.reverse()
        case "wrong_side":
            first["endpoint"] = {"end": first["endpoint"]["start"]}
        case "target":
            p = first["endpoint"]["start"]
            p[0] = math.nextafter(p[0], math.inf)
        case "z":
            first["expected"][1][2] = 0.0
        case "negative_zero":
            first["endpoint"]["start"][2] = -0.0
    args["movement_digest"] = _sha(_pretty(proposal))
    _decline(api, args)


@pytest.mark.parametrize(
    "fault",
    ["bool", "axis", "duplicate", "reversed", "infinite", "shifted", "opposite", "marker"],
)
def test_independent_motion_domain(api, trials, fault):
    moves = list(trials[0]["moves"])
    first = moves[0]
    changes = {
        "bool": replace(first, side=False),
        "axis": replace(first, axis=2),
        "duplicate": moves[1],
        "reversed": first.reverse(),
        "infinite": replace(first, before=((math.inf, 5.25, 0.0), first.before[1])),
        "shifted": replace(first, before=((-2.245, 5.25, 0.0), first.before[1])),
        "opposite": replace(first, after=(first.after[0], (1.1, 5.25, 0.0))),
        "marker": replace(first, handle="A\nLINE"),
    }
    moves[0] = changes[fault]
    with pytest.raises(ValueError):
        api._check_moves(tuple(moves))


@pytest.mark.parametrize(
    "fault",
    [
        "trailing",
        "truncated",
        "mode",
        "identity",
        "type",
        "order",
        "carry",
        "exponent",
        "prefix",
        "crlf",
        "step",
        "nonascii",
        "bound",
        "nul",
        "integer_overflow",
    ],
)
def test_command_fields_require_a_unique_exact_encoding(api, trials, fault):
    args = trials[0]
    fields = args["commands"].decode().split("\n")
    match fault:
        case "trailing":
            fields.append("")
        case "truncated":
            fields.pop()
        case "mode":
            fields[2] = "last"
        case "identity":
            fields[0] = fields[12]
        case "type":
            fields[1] = "POINT"
        case "order":
            fields[:24] = fields[12:24] + fields[:12]
        case "carry":
            fields[3] = str(int(fields[3]) - 1)
            fields[4] = str(int(fields[4]) + (1 << 26))
        case "exponent":
            fields[11] = "-1"  # 0 * 2^-1 is still numerically zero.
        case "prefix":
            fields[6] = "+0"
        case "crlf":
            fields[1] += "\r"
        case "step":
            fields[7] = str(int(fields[7]) + 1)
        case "nonascii":
            fields[6] = "０"
        case "bound":
            fields[3] = "0" * 4097
        case "nul":
            fields[5] += "\0"
        case "integer_overflow":
            fields[3] = str(1 << 31)
    _decline(api, args | {"commands": "\n".join(fields).encode()})


@pytest.mark.parametrize("undo", [False, True])
@pytest.mark.parametrize(
    "fault",
    [
        "plan",
        "rollback",
        "target",
        "whitespace",
        "restore",
        "duplicate",
        "fields",
        "bool",
        "receipt",
        "scope",
        "signed_zero",
        "int_z",
        "fingerprint",
        "direction",
    ],
)
def test_receipt_check_is_independent_of_caller_digests(api, trials, fault, undo):
    data = deepcopy(trials[undo])
    moves = data["moves"]
    if undo:
        moves = tuple(m.reverse() for m in moves)
    rev = data["revision"]
    seals = rev["before"], rev["after"], rev["unchanged_sha256"]
    plan, rollback = data["plan"], data["rollback"]
    match fault:
        case "plan":
            plan = plan.replace(data["source_dwg_sha256"].encode(), b"0" * 64)
        case "rollback":
            rollback += b"\n"
        case "target":
            rollback = rollback.replace(data["result_dwg_sha256"].encode(), b"1" * 64)
        case "whitespace":
            plan += b" "
        case "restore":
            rollback = rollback.replace(rev["before"].encode(), rev["after"].encode())
        case "duplicate":
            plan = b'{"edits":[],' + plan[1:]
        case "fields":
            rev["extra"] = False
        case "bool":
            rev["inverse_checked"] = 1
        case "receipt":
            rev["rollback"]["file"] = "../rollback.json"
        case "scope":
            rev["scoped_entities"] = 4.0
        case "signed_zero":
            rollback = rollback.replace(b",0.0]", b",-0.0]", 1)
        case "int_z":
            rollback = rollback.replace(b",0.0]", b",0]", 1)
        case "fingerprint":
            rev["unchanged_sha256"] = rev["before"]
        case "direction":
            rev["rollback_verified"] = not undo
    rev["rollback"]["sha256"] = _sha(rollback)
    with pytest.raises(ValueError):
        api._receipt(
            moves,
            seals,
            data["source_dwg_sha256"],
            data["result_dwg_sha256"],
            plan,
            rollback,
            rev,
            undo,
        )


@pytest.mark.parametrize(
    "field",
    [
        "before_sha256",
        "after_sha256",
        "movement_digest",
        "plan_sha256",
        "source_dwg_sha256",
        "result_dwg_sha256",
        "undo",
    ],
)
def test_distinct_digest_roles_and_bool(api, trials, field):
    value = 0 if field == "undo" else trials[0]["before_sha256"]
    if field == "before_sha256":
        value = _sha(b"not the source")
    _decline(api, trials[0] | {field: value})


def test_unrelated_wire_drift_rejected_with_renewed_binary_hash(api, trials):
    from ezdxf.lldxf import types

    from cader_mcp.native_snapshot_bytes import _encoded
    from cader_mcp.native_truncation import _rows

    data = trials[0]["after"]
    rows = list(_rows(data))
    row = [r for r in rows if r[0] == (0, "LINE") and (8, "WIRE") in r][-1]
    row[6] = (10, math.nextafter(row[6][1], math.inf))
    bad = data[:22] + b"".join(_encoded(r, types) for r in rows)
    _decline(api, trials[0] | {"after": bad, "after_sha256": _sha(bad)})
