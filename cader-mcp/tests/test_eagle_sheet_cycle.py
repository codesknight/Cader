"""Six linked export receipts. Synthetic containers do not constitute CAD evidence."""

import importlib
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def api(monkeypatch):
    pytest.importorskip("ezdxf")
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_sheet_cycle")


def sha(b):
    return sha256(b).hexdigest()


def export(api, index, timer=0, survey=b"survey"):
    blob = f"AC1032/source/{index}".encode()
    data = f"native/{index}/{timer}".encode()
    info = {
        "source": sha(blob),
        "dxf": sha(data),
        "survey": sha(survey),
        "original_unchanged": True,
        "native_top_level": {"INSERT": 176, "TEXT": 340, "LINE": 333, "CIRCLE": 85},
        "database": {
            "layouts": 2,
            "block_records": 178,
            "layers": 8,
            "styles": 1,
            "entities": 2541,
            "labels": 724,
            "types": {
                "LINE": 1466,
                "TEXT": 548,
                "CIRCLE": 95,
                "ATTRIB": 176,
                "INSERT": 176,
                "LWPOLYLINE": 16,
                "POINT": 4,
                "SOLID": 60,
            },
        },
    }
    return api.Export(
        blob,
        sha(blob),
        data,
        sha(data),
        survey,
        {"source": sha(blob), "operation": "DXFOUT", "target": "database.dxf"},
        info,
    )


def edit(api, undo):
    before, after = (2, 3) if undo else (0, 2)
    a, b = export(api, before, 1), export(api, after)
    plan, rollback = (b"undo", b"again") if undo else (b"do", b"undo")
    dispatch = {
        "source": a.dwg_sha256,
        "target": "result.dwg",
        "operation": "DIRECT_EDIT",
        "edits": sha(b"commands"),
        "expected": sha(b"drawing"),
        "scope": 4,
    }
    state = {
        "source": a.dwg_sha256,
        "dwg": b.dwg_sha256,
        "dxf": b.native_sha256,
        "checked": 2541,
        "editable_geometry": 2481,
        "labels": 724,
        "excluded_viewports": 0,
        "reopened": True,
        "original_unchanged": True,
        "omitted_ttf_files": 0,
        "revision": {
            "before": "1" if undo else "0",
            "after": "0" if undo else "1",
            "unchanged_sha256": "rest",
            "inverse_checked": True,
            "rollback_verified": undo,
            "rollback": {"file": "rollback.json", "sha256": sha(rollback)},
        },
    }
    return api.Edit(a, b, plan, sha(plan), rollback, b"commands", b"drawing", dispatch, state)


@pytest.fixture
def frames(api):
    return export(api, 0), export(api, 1), edit(api, False), edit(api, True)


def test_synthetic_containers_only(api, frames):
    api._bind(*frames)
    a, b, f, u = frames
    assert a.native != f.before.native and u.before.native != f.after.native
    assert "commands" not in repr(f) and "AC1032" not in repr(a)
    with pytest.raises(ValueError, match="^unverified six-terminal revision cycle$"):
        api.inspect(
            b"x",
            b"y",
            None,
            None,
            start=a,
            reference=b,
            fixed=f,
            undo=u,
            movement_digest="unregistered",
            a=None,
            b=None,
            font=b"",
            font_sha256="bad",
        )


@pytest.mark.parametrize("position", range(4))
@pytest.mark.parametrize("field", ["dwg", "native", "survey", "dwg_sha256", "native_sha256"])
def test_payload_not_bound(api, frames, position, field):
    args = list(frames)
    item = args[position]
    wrapped = position > 1
    fake = replace(
        item.after if wrapped else item, **{field: "0" * 64 if field.endswith("sha256") else b"new"}
    )
    args[position] = replace(item, after=fake) if wrapped else fake
    with pytest.raises(ValueError):
        api._bind(*args)


@pytest.mark.parametrize("field", ["plan", "rollback", "commands", "staged", "plan_sha256"])
@pytest.mark.parametrize("pos", [2, 3])
def test_payload_tamper(api, frames, field, pos):
    args = list(frames)
    args[pos] = replace(args[pos], **{field: b"changed"})
    with pytest.raises(ValueError):
        api._bind(*args)


@pytest.mark.parametrize(
    ("obj", "key", "value"),
    [
        ("read", "operation", "DIRECT_EDIT"),
        ("read", "target", "other.dxf"),
        ("read", "source", "0" * 64),
        ("read", "unknown", True),
        ("receipt", "original_unchanged", 1),
        ("receipt", "reopened", False),
        ("receipt", "checked", 2541.0),
        ("receipt", "excluded_viewports", False),
        ("receipt", "labels", 723),
        ("receipt", "dwg", "stale"),
        ("dispatch", "operation", "SAVEAS"),
        ("dispatch", "scope", 4.0),
        ("dispatch", "expected", "mismatch"),
        ("dispatch", "edits", "replacement"),
        ("revision", "before", "0"),
        ("revision", "after", "1"),
        ("revision", "unchanged_sha256", "new"),
        ("revision", "rollback_verified", 1),
        ("revision", "inverse_checked", False),
        ("source", "original_unchanged", False),
        ("source", "dxf", "other"),
        ("source", "extra", None),
        ("source", "database", {}),
        ("source", "native_top_level", {}),
    ],
)
def test_inconsistent_receipt(api, frames, obj, key, value):
    u = frames[-1]
    obj = {
        "read": u.before.dispatch,
        "source": u.after.receipt,
        "receipt": u.receipt,
        "dispatch": u.dispatch,
        "revision": u.receipt["revision"],
    }[obj]
    obj[key] = value
    with pytest.raises(ValueError):
        api._bind(*frames)


def test_rehashed_other_plan(api, frames):
    a, c, f, u = frames
    blob = b"undo "
    with pytest.raises(ValueError):
        api._bind(a, c, f, replace(u, plan=blob, plan_sha256=sha(blob)))


def test_rehashed_wrong_survey(api, frames):
    a, c, f, u = frames
    with pytest.raises(ValueError):
        api._bind(a, c, f, replace(u, before=export(api, 2, 1, b"other")))


def test_mismatched_sources(api, frames):
    a, c, f, u = frames
    for bad in ((a, a, f, u), (c, a, f, u), (a, c, u, f), (a, c, f, replace(u, before=c))):
        with pytest.raises(ValueError):
            api._bind(*bad)


def test_cross_version_constraints(api, frames, monkeypatch):
    a, c, f, u = frames
    docs = (a, c, f.after, u.after)
    ids = [
        (17, "a", "v0", 1, 0),
        (17, "b", "v1", 2, 0),
        (28, "a", "v2", 3, 1),
        (39, "a", "v3", 4, 1),
    ]
    separate = {x.native: list(ident) for x, ident in zip(docs, ids, strict=True)}
    monkeypatch.setattr(api.reexport.wire, "checked_rows", lambda data, _: [data])
    monkeypatch.setattr(api.reexport, "_header", separate.__getitem__)
    api._versions(docs)
    last = separate[u.after.native]
    for col, val in [(0, 38), (1, "b"), (2, "v2"), (2, "b"), (3, 3)]:
        last[col] = val
        with pytest.raises(ValueError):
            api._versions(docs)
        last[col] = ids[-1][col]


def test_survey_scope(api):
    model = [
        SimpleNamespace(dxf=SimpleNamespace(handle=f"{n:X}"), dxftype=lambda: "LINE")
        for n in range(1, 935)
    ]
    doc = SimpleNamespace(modelspace=lambda: model, layouts=[model, []])
    rows = [b"source.dwg", *[f"{i:X}:LINE".encode() for i in range(1, 935)], b"END", b""]
    sample = b"\r\n".join(rows)
    api._survey(sample, doc)
    for bad in (
        sample + b"a",
        sample[:-2],
        sample.replace(b"2:LINE", b"1:LINE", 1),
        sample.replace(b":LINE", b":TEXT", 1),
        sample.replace(b"source", b"target"),
    ):
        with pytest.raises(ValueError):
            api._survey(bad, doc)
    doc.layouts[1].append(model[0])
    with pytest.raises(ValueError):
        api._survey(sample, doc)
