"""Register coverage is separate from independent sign-off and from CAD writes."""

import hashlib
import importlib
import json
from pathlib import Path

import pytest


@pytest.fixture
def intake(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    api = importlib.import_module("field_evidence")

    def put(name, text):
        file = tmp_path / name
        data = text.encode()
        file.write_bytes(data)
        return file, hashlib.sha256(data).hexdigest()

    def check(rows, extra=""):
        return api.assess(
            put("source.dwg", "AC1032test"),
            scope=["project1", "D1", "A", "01"],
            devices=put("d.csv", ",".join(api.DEVICE) + "\nproject1,D1,A,01,KM1,1,relay\n" + extra),
            network=put("n.csv", ",".join(api.NETWORK) + "\n" + rows),
        )

    return api, check, put


def test_missing_sources_cannot_be_inferred_from_dwg(intake):
    api, _, put = intake
    path, digest = put("sample.dwg", "AC1032")
    result = api.assess((path, digest))
    assert result["missing"] == ["scope", "devices", "network"]
    assert result["status"] == "incomplete"
    path.write_bytes(b"AC1032changed")
    with pytest.raises(ValueError, match="digest"):
        api.assess((path, digest))


def test_matching_coverage_never_signs_off_or_exposes_references(intake):
    _, check, _ = intake
    report = check(
        "project1,D1,A,01,KM1,1,connected,P1\nproject1,D1,A,01,KM1,2,unconnected,",
        "project1,D1,A,01,KM1,2,relay",
    )
    assert report["coverage_complete"] and report["unconnected"] == 1
    assert report["status"] == "needs_independent_review"
    assert not any(
        report[k] for k in ("signoff_verified", "write_authorized", "engineering_verified")
    )
    assert "KM1" not in json.dumps(report) and "project1" not in json.dumps(report)


def test_bidirectional_coverage(intake):
    report = intake[1]("project1,D1,A,01,KM2,1,connected,N1")
    assert report["absent_from_devices"] == report["absent_from_network"] == 1
    assert not report["coverage_complete"]


@pytest.mark.parametrize(
    "entry",
    [
        "project1,D1,B,01,KM1,1,connected,N2",
        "project1,D1,A,02,KM1,1,connected,N2",
        "project1,D1,A,01,KM1,1,connected,N2",
        "project1,D1,A,01,KM1,2,unconnected,N1",
        "project1,D1,A,01,KM1,2,connected,",
        "project1,D1,A,01,km1,2,connected,N1",
        "project1,D1,A,01,KM1,2,unknown,N1",
    ],
)
def test_reject_stale_duplicate_or_uncertain_terminal(intake, entry):
    with pytest.raises(ValueError):
        intake[1]("project1,D1,A,01,KM1,1,connected,N1\n" + entry)
