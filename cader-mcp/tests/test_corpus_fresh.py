"""Isolation and attribution tests with synthetic sources only."""

import hashlib
import importlib
import json

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("cv2")
pytest.importorskip("ezdxf")
check = importlib.import_module("cader_mcp.corpus_fresh")


def _hash(data):
    return hashlib.sha256(data).hexdigest()


def _source(root):
    inputs = root / "inputs"
    inputs.mkdir()
    identity = _hash(b"image")
    key = "B" + identity[:12]
    data = dict(id=key, sha256=identity)
    (inputs / (key + ".png")).write_bytes(b"image")
    listing = inputs / "manifest.jsonl"
    listing.write_text(json.dumps(data) + "\n")
    return data, listing


@pytest.mark.parametrize("problem", ["leaked", "tampered", "duplicate", "metadata"])
def test_isolation(tmp_path, problem):
    row, listing = _source(tmp_path)
    expected = _hash(listing.read_bytes())
    assert check.verify_inputs(tmp_path, expected) == [row]
    if problem == "leaked":
        (listing.parent / "reference.json").write_text("{}")
    elif problem == "tampered":
        (listing.parent / (row["id"] + ".png")).write_bytes(b"wrong")
    elif problem == "duplicate":
        listing.write_text((json.dumps(row) + "\n") * 2)
    else:
        listing.write_text(json.dumps(dict(row, labels=[])))
    with pytest.raises(ValueError):
        check.verify_inputs(tmp_path, _hash(listing.read_bytes()))


def _pack(root, item, peak=0.2):
    source = _hash(b"dwg")
    folder = root / "eligible" / source
    folder.mkdir(parents=True, exist_ok=True)
    (root / "reference").mkdir(exist_ok=True)
    (root / "reference" / (item["id"] + ".json")).write_text("{}")
    np.savez(folder / "profiles.npz", image=np.array([1.0, 0]), geometry=np.array([0.0, 1.0]))
    row = dict(
        source=source,
        dxf_sha256=_hash(b"dxf"),
        tier=4,
        family="f",
        parent_family="f",
        png_sha256=item["sha256"],
        answer_sha256=_hash(b"{}"),
        markers=[],
        peaks=[peak, 0.1],
        features_sha256=_hash((folder / "profiles.npz").read_bytes()),
    )
    (folder / "source.json").write_text(json.dumps(row))
    private = dict(id=item["id"], family="f", row=row, answer_sha256=row["answer_sha256"])
    manifest = root / "cases.jsonl"
    manifest.write_text(json.dumps(private))
    return _hash(manifest.read_bytes())


def test_frozen_answers_and_history_bound(tmp_path):
    row, _ = _source(tmp_path)
    digest = _pack(tmp_path, row)
    assert len(check.verify_sources(tmp_path, [row], digest)) == 1
    (tmp_path / "reference" / (row["id"] + ".json")).write_text("[]")
    with pytest.raises(ValueError, match="changed blind evidence"):
        check.verify_sources(tmp_path, [row], digest)
    digest = _pack(tmp_path, row, peak=0.93)
    with pytest.raises(ValueError, match="similarity"):
        check.verify_sources(tmp_path, [row], digest)


def test_content_audit_keeps_nearby_mistakes_and_missing_evidence_separate():
    reference = dict(
        transform=[1, 0, 0],
        labels=[
            dict(value=text, rotation=turn, anchor=[x, 0], height=12)
            for x, text, turn in [(10, "1", 0), (70, "X3", 90), (130, "电", 0), (170, "4", 0)]
        ],
    )
    rows = [
        dict(type="TEXT", at=[x, 0], rotation=0, value=v)
        for x, v in [(10, "1"), (70, "X3"), (130, "申"), (170, "4"), (220, "3")]
    ]
    boxes = [[x, 0, x + 10, 12] for x in [10, 70, 130, 170, 220]]
    plan = dict(entities=rows, label_targets=boxes, source="same")
    prior = dict(plan, entities=rows[:1], label_targets=boxes[:1])
    report = check.score(reference, plan, prior)
    assert report["groups"]["tiny_strict"] == 2
    assert report["groups"]["rotated"] == 1
    assert report["groups"]["han"] == 1
    assert report["groups"]["digits"] == 2
    assert report["change"] == dict(added=4, gained=1, lost=0)
    assert report["additions"] == dict(
        strict=1, same_text_rotated=1, different_text_close=1, no_reference=1
    )
    with pytest.raises(ValueError, match="existing label"):
        check.score(reference, dict(plan, source="other"), prior)


def test_supported_is_a_vote_and_not_truth():
    reference = dict(
        transform=[1, 0, 0],
        labels=[dict(value="10", anchor=[32, 0], height=11, rotation=0)],
    )
    plan = dict(
        entities=[dict(type="TEXT", value="19", at=[x, 0]) for x in (32, 100)],
        label_targets=[[30, 0, 48, 10], [100, 0, 118, 10]],
    )
    report = check.score(reference, plan, decisions=["supported", "supported"])
    assert report["content"]["supported"] == dict(different_text_close=1, no_reference=1)
    with pytest.raises(ValueError, match="count"):
        check.score(reference, plan, decisions=["fragment"])
    with pytest.raises(ValueError, match="unknown"):
        check.score(reference, plan, decisions=["strict", "strict"])
