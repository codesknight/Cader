"""Corpus-free checks for the sealed P3.78 replay and separate lead challenge."""

import importlib
import re
from collections import Counter
from pathlib import Path

import pytest


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_blind")


def test_manifest(api):
    families = Counter(key.split("/")[0] for key in api.P378)
    assert len(families) == len(api.REVISIONS) == 9
    assert families.keys() == {k.split("/")[1] for k in api.REVISIONS}
    assert max(families.values()) == 5 and len(api.P378) == 28
    assert all(re.fullmatch("[0-9a-f]{40}", rev) for rev in api.REVISIONS.values())
    assert all(re.fullmatch("[0-9a-f]{64}", h) for pair in api.P378.values() for h in pair)
    assert len(api.DUPLICATES) == 2
    for repeat, first in api.DUPLICATES.items():
        assert repeat in api.P378 and first in api.P378 and repeat != first
        assert repeat.split("/")[0] == first.split("/")[0]
    assert api.EXAMPLES == {"p378-20": api.WATT}
    assert api.WATT in api.P378 and api.WATT not in api.DUPLICATES


def test_first_round_is_bound_to_content_and_normalizes_line_endings(api, tmp_path, monkeypatch):
    monkeypatch.setattr(api, "FIRST", {"audit": api.sha(b"a\nb")})
    report = tmp_path / "audit.json"
    report.write_bytes(b"a\r\nb")
    api._verify(tmp_path, "audit")
    report.write_bytes(b"a\r\nc")
    with pytest.raises(ValueError, match="different first round"):
        api._verify(tmp_path, "audit")


def test_refusal_and_failed_inverse_are_different(api, monkeypatch):
    changes = {3: ("x1", "2", "1")}
    edits = {3: ("x1", "1", "2")}

    def reject(damaged, board):
        assert damaged == b"broken" and board == b"board"
        raise ValueError("uncertain")

    def grade(method):
        return api._grade(method, b"broken", b"board", b"original", changes)

    assert grade(reject) == {"status": "refused", "reason": "uncertain"}
    monkeypatch.setattr(api.sheet, "patch", lambda fixed, edits: b"broken")
    assert grade(lambda *args: (b"original", edits)) == {"status": "recovered", "edits": 1}
    for fake in [(b"different", edits), (b"original", changes)]:
        with pytest.raises(AssertionError):
            grade(lambda *args, fake=fake: fake)
    monkeypatch.setattr(api.sheet, "patch", lambda fixed, edits: b"wrong rollback")
    with pytest.raises(AssertionError):
        grade(lambda *args: (b"original", edits))


@pytest.mark.parametrize("invalid", ["duplicate", "occupied", "degree", "missing", "none"])
def test_four_unique_three_arm_locations(api, monkeypatch, invalid):
    data, wires, options = [], [], {}
    points = set()
    for i in range(4):
        xy = (10 * i, 0)
        tag = f'<junction x="{xy[0]}" y="0"/>'
        if i or invalid != "missing":
            data.append(tag)
        if not i and invalid == "duplicate":
            data.append(tag)
        if not i and invalid == "occupied":
            points.add(xy)
        options[str(i)] = [(len(wires), ("x1", "start", "stop"))]
        for dx, dy in [(1, 0), (-1, 0), (0, 1)]:
            wires.append((xy, (xy[0] + dx, dy)))
        if not i and invalid == "degree":
            wires.append((xy, (0, -1)))
    source = (
        "<eagle><drawing><schematic><sheets><sheet><nets><net><segment>"
        + "".join(data)
        + "</segment></net></nets></sheet></sheets></schematic></drawing></eagle>"
    ).encode()
    ok = dict(faults=[], missing=[], unexpected=[])
    monkeypatch.setattr(api.sheet, "inspect_sheet", lambda *args: (ok, wires, [], points))
    monkeypatch.setattr(api.sheet, "shortfalls", lambda *args: options)
    if invalid == "none":
        assert set(api.independent(source, {}, {})) == {0, 3, 6, 9}
    else:
        with pytest.raises(ValueError, match="insufficient"):
            api.independent(source, {}, {})


def test_projection_bound_to_case_and_both_files(api):
    pytest.importorskip("ezdxf")
    check = importlib.import_module("eagle_recheck")
    projector = importlib.import_module("eagle_projection")
    assert check._reference(20) == (api.WATT, api.P378[api.WATT])
    assert projector.mic_title("p378-20") == "P3.78"
    assert projector.mic_title("p377-20") is None
    assert projector.mic_title("p378-19") is None


def test_later_review_requires_all_four_original_reports(api, tmp_path, monkeypatch):
    for key in api.FIRST:
        if key != "fanout":
            (tmp_path / (key + ".json")).write_bytes(b"{}")
    monkeypatch.setattr(api, "FIRST", {key: api.sha(b"{}") for key in api.FIRST})
    with pytest.raises(FileNotFoundError):
        api.independent_review(tmp_path, tmp_path)
    (tmp_path / "fanout.json").write_bytes(b"changed")
    with pytest.raises(ValueError, match="fanout"):
        api.independent_review(tmp_path, tmp_path)
    assert not (tmp_path / "independent.json").exists()


def test_later_review_only_excludes_explicit_no_target_result(api, tmp_path, monkeypatch):
    monkeypatch.setattr(api, "FIRST", {})
    (tmp_path / "audit.json").write_text('{"a":{"admitted":true},"b":{"admitted":false}}')
    monkeypatch.setattr(
        api.boards, "_frozen_inputs", lambda *args: [("a", b"1", b"2"), ("b", b"x", b"x")]
    )

    def decline(a, b):
        assert (a, b) == (b"1", b"2")
        raise api.InsufficientTargets()

    def mistake(*args):
        raise ValueError("invalid inverse")

    monkeypatch.setattr(api, "_lead_trial", mistake)
    with pytest.raises(ValueError, match="invalid inverse"):
        api.independent_review(tmp_path, tmp_path)
    monkeypatch.setattr(api, "_lead_trial", decline)
    assert api.independent_review(tmp_path, tmp_path) == {"insufficient_targets": 1}
    with pytest.raises(FileExistsError):
        api.independent_review(tmp_path, tmp_path)
