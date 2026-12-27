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


@pytest.mark.parametrize(
    "fault", ["ok", "short", "missing", "unconnected", "duplicate", "scope", "loop"]
)
def test_point_to_point_cores_do_not_grant_signoff(intake, fault):
    api, _, put = intake
    scope = ["project1", "D1", "A", "01"]
    prefix = ",".join(scope) + ","

    def csv(name, header, rows):
        return put(name, ",".join(header) + "\n" + "".join(prefix + row + "\n" for row in rows))

    end = {"short": "connected,Y", "unconnected": "unconnected,"}.get(fault, "connected,X")
    devices = csv("d.csv", api.DEVICE, ["U,1,relay", "U,2,relay"])
    nets = csv("n.csv", api.NETWORK, ["U,1,connected,X", "U,2," + end])
    target = {"missing": "3", "loop": "1"}.get(fault, "2")
    wire = "W,1,U,1,U," + target
    cores = csv("c.csv", api.CORES, [wire] + (["W,１,U,1,U,2"] if fault == "duplicate" else []))
    if fault == "scope":
        cores = put("old.csv", cores[0].read_text().replace(",A,", ",B,"))

    def run():
        return api.assess(
            put("source.dwg", "AC1032x"), scope=scope, devices=devices, network=nets, cores=cores
        )

    if fault != "ok":
        with pytest.raises(ValueError):
            run()
        return
    result = run()
    assert result["core_endpoints"] == 2 and result["connected_without_core"] == 0
    assert not result["signoff_verified"] and not result["write_authorized"]
    assert "relay" not in json.dumps(result)
