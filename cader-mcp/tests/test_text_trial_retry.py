import hashlib

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("cv2")
trial = pytest.importorskip("cader_mcp.text_trial_retry")
_attributed, _bytes, decide = trial._attributed, trial._bytes, trial.decide


def sample():
    rows = [dict(window=i, index=i + 5, keep=True, lost=0, spill=0, propose=True) for i in range(2)]
    checks = dict(added=2, safe=True, issues=[])
    content = [dict(window=i, state="supported", source_ok=True, proof_ok=True) for i in range(2)]
    entries = [dict(index=i + 5, window=i, box=[4 + 20 * i, 6, 12 + 20 * i, 16]) for i in range(2)]
    local = dict(
        rows=rows, existing_changes=0, outside=0, before_score=[0.9, 0.6], after_score=[0.92, 0.63]
    )
    return local, checks, entries, content


def test_clean_local_gain_never_authorizes_delivery():
    values = sample()
    result = decide(*values)
    assert result["joint_pass"] and not result["delivery"] and not result["retry"]
    values[0]["after_score"][1] = 0.55
    assert not decide(*values)["joint_pass"] and not decide(*values)["retry"]


def test_external_spill_must_be_attributed_and_freshly_reprinted():
    local, checks, entries, votes = sample()
    before = np.zeros((24, 48), np.uint8)
    after = before.copy()
    after[8, 15] = 1
    local["outside"] = local["rows"][0]["spill"] = 1
    assert _attributed(before, after, entries, local["rows"])
    assert not decide(local, checks, entries, votes)["retry"]
    decision = decide(local, checks, entries, votes, localized=True)
    assert decision["retry"] == [1] and not decision["joint_pass"] and not decision["delivery"]
    after[22, 45] = 1
    assert not _attributed(before, after, entries, local["rows"])


@pytest.mark.parametrize(
    "field,value", [("state", "eligible"), ("proof_ok", False), ("source_ok", False)]
)
def test_spelling_or_print_veto_never_licenses_the_rest(field, value):
    local, checks, entries, votes = sample()
    votes[1][field] = value
    result = decide(local, checks, entries, votes)
    assert not result["joint_pass"] and result["retry"] == [0]
    local["existing_changes"] = 1
    assert not decide(local, checks, entries, votes)["retry"]
    local["existing_changes"] = 0
    checks["safe"] = False
    assert not decide(local, checks, entries, votes)["retry"]


@pytest.mark.parametrize("field,value", [("keep", False), ("lost", 1), ("propose", False)])
def test_ink_and_line_gates(field, value):
    data = sample()
    data[0]["rows"][0][field] = value
    result = decide(*data)
    assert not result["joint_pass"] and result["retry"] == [1]


def test_windows_cannot_be_swapped_duplicated_or_missing():
    data = sample()
    data[3].reverse()
    with pytest.raises(ValueError):
        decide(*data)
    data[3].reverse()
    for section in (data[0]["rows"], data[3], data[2]):
        section[0]["window"] = 1
    with pytest.raises(ValueError):
        decide(*data)
    data = sample()
    data[3].pop()
    with pytest.raises(ValueError):
        decide(*data)


def test_reading_is_bound_to_the_previously_measured_bytes(tmp_path):
    file = tmp_path / "artifact"
    file.write_bytes(b"source")
    digest = hashlib.sha256(b"source").hexdigest()
    assert _bytes(file, digest) == b"source"
    file.write_bytes(b"changed")
    with pytest.raises(ValueError):
        _bytes(file, digest)
