"""Isolated Agent trial boundary. Synthetic files only, no CAD or vision dependencies."""

import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from cader_mcp import agent_text_trial as trial
from cader_mcp.engineering import digest, write

PNG = b"\x89PNG\r\n\x1a\nfixture"
DXF = b"0\nSECTION\n2\nENTITIES\n"


def read(path):
    return json.loads(path.read_bytes())


@pytest.fixture
def case(tmp_path, monkeypatch):
    workspace = tmp_path.resolve()
    job = workspace / ".cader/runs" / ("vector-" + "1" * 36)
    prior = job / "engine/final"
    native = job / "native"
    output = job / "text-trial"
    prior.mkdir(parents=True)
    native.mkdir()
    (job / "source.png").write_bytes(PNG)
    source = digest(job / "source.png")
    key = "B" + source[:12]
    item = dict(id=key, sha256=source)
    (native / "proof.png").write_bytes(PNG + b"proof")
    (native / "result.dwg").write_bytes(b"AC1032fixture")
    (prior / (key + ".dxf")).write_bytes(DXF)
    cad = dict(source=item, entities=[dict(type="TEXT")], label_targets=[[1, 1, 4, 6]])
    write(prior / (key + ".cad.json"), cad)
    for ext in (".json", *trial.FILES[2:]):
        write(prior / (key + ext), dict(source=item))

    binding = dict(
        source=source,
        dwg=digest(native / "result.dwg"),
        batch=digest(prior / (key + ".cad.json")),
        proof=digest(native / "proof.png"),
    )
    write(job / "claim.json", dict(source=source))
    write(job / "dispatch.json", dict(source=source, batch=binding["batch"], target="native"))
    write(job / "text-trial-claim.json", dict(binding, original=digest(prior / (key + ".dxf"))))
    audit = dict(binding, validator="print-pair-v1", decisions=["uncertain"])
    write(native / "content.json", dict(audit, stroke_check="weight-contrast-v1"))
    report = dict(
        ok=True,
        local_verified=True,
        run="native",
        batch_sha256=binding["batch"],
        dwg_sha256=binding["dwg"],
        verified_entities=1,
        content=dict(
            total=1,
            supported=0,
            uncertain=1,
            fragment=0,
            conflict=0,
            validator="print-pair-v1",
            sha256=digest(native / "content.json"),
        ),
    )
    write(native / "report.json", report)
    state = SimpleNamespace(
        workspace=workspace,
        job=job,
        key=key,
        item=item,
        source=source,
        prior=prior,
        output=output,
        report=report,
        added=1,
        review=dict(
            source_sha256=source,
            pixels_sha256=source,
            model_sha256=trial.small_review.PINNED,
            review_only=True,
            rows=[dict(rotation=0, box=[1, 4, 5, 8])],
            oblique_rows=[dict(rotation=357, deskew=3, review_only=True)],
        ),
        checks=dict(safe=True, added=1, issues=[]),
        replays=0,
        verified=0,
        run=lambda: trial.run(workspace, job, source),
    )

    def review(image, expected, model, *, limit):
        assert image == output / "inputs" / (key + ".png")
        assert digest(image) == expected == source
        assert limit == 1440
        return state.review

    def fingerprints(folder):
        return {ext: digest(folder / (key + ext)) for ext in trial.FILES}

    def replay(inputs, original, predictions, ocr, model, folder, found):
        state.replays += 1
        assert found == item and original == prior and folder == output
        observed = predictions / (key + ".json")
        assert set(read(observed)) == {"source", "model", "rows", "limit"}
        assert read(observed)["rows"] == state.review["rows"]
        if state.added:
            (output / (key + ".dxf")).write_bytes(DXF + b"0\nTEXT\n")
            for ext in trial.FILES[1:]:
                write(output / (key + ext), dict(source=item, added=1))
        receipt = dict(
            source=item,
            engine="content-v3",
            prior=fingerprints(prior),
            files=fingerprints(output) if state.added else {},
            added=state.added,
            observations=digest(observed),
            outcomes=["trial" if state.added else "protected"],
        )
        write(output / (key + ".receipt.json"), receipt)
        return 1, state.added

    def verify(*args):
        state.verified += 1
        return state.checks

    monkeypatch.setattr(trial, "_models", lambda: object())
    monkeypatch.setattr(trial.small_review, "review", review)
    monkeypatch.setattr(trial.small_staged, "_replay", replay)
    monkeypatch.setattr(trial.small_staged, "_verify", verify)
    return state


@pytest.mark.parametrize(
    "version", ["absent", "weight-contrast-v1", "weight-gray-v2", None, "unknown"]
)
def test_receipt_rejects_unknown_stroke_check(case, version):
    proof = case.job / "native" / "content.json"
    audit = read(proof)
    if version == "absent":
        del audit["stroke_check"]
    else:
        audit["stroke_check"] = version
    proof.write_text(json.dumps(audit))
    case.report["content"]["sha256"] = digest(proof)
    (case.job / "native/report.json").write_text(json.dumps(case.report))
    assert case.run()["status"] == ("held" if version in (None, "unknown") else "ready")


def test_spaced_label_stays_outside_editable_observations(case):
    row = dict(kind="spaced_han", review_only=True, proposal="电  流")
    case.review.update(spaced_rows=[row], code_rows=[], repeat_rows=[], review_attempts=3)
    assert case.run()["status"] == "ready"
    report = read(case.output / "review-only.json")
    assert report["spaced_rows"] == [row] and report["orthogonal"] == 1
    assert case.replays == 1


@pytest.mark.parametrize("oblique", [True, False])
def test_isolated_candidate_requires_verification_and_cannot_repeat(case, oblique):
    if not oblique:
        del case.review["oblique_rows"]  # P3.28 review packets
    else:
        case.review["tall_rows"] = [dict(review_only=True, kind="tall_ink", rotation=0)]
    before = {p: digest(p) for p in case.job.rglob("*") if p.is_file()}
    result = case.run()
    candidate = case.output / "candidate.dxf"
    assert result == dict(
        status="ready", safe=True, added=1, delivery=False, sha256=digest(candidate)
    )
    assert digest(candidate) != digest(case.prior / (case.key + ".dxf"))
    verification = read(case.output / "verification.json")
    assert verification["content_review_required"] and not verification["printed"]
    assert verification["review_only_sha256"] == digest(case.output / "review-only.json")
    review = read(case.output / "review-only.json")
    assert review["review_only"] and not review["delivery"] and review["orthogonal"] == 1
    assert review["oblique_rows"] == case.review.get("oblique_rows", [])
    assert review["tall_rows"] == case.review.get("tall_rows", [])
    rollback = read(case.output / "rollback.json")
    assert not rollback["applied"] and not rollback["delivery"]
    assert rollback["original"]["binding"] == read(case.job / "text-trial-claim.json")
    assert case.run()["status"] == "held"
    assert case.replays == case.verified == 1
    assert all(digest(p) == signature for p, signature in before.items())


@pytest.mark.parametrize("reason", ["missing", "empty", "unsafe", "issue", "wrong-count"])
def test_no_candidate_if_missing_empty_or_unsafe(case, reason, monkeypatch):
    if reason == "missing":

        def unavailable():
            raise FileNotFoundError

        monkeypatch.setattr(trial, "_models", unavailable)
    if reason == "empty":
        case.added = case.checks["added"] = 0
    if reason == "unsafe":
        case.checks["safe"] = False
    if reason == "issue":
        case.checks["issues"] = ["network"]
    if reason == "wrong-count":
        case.checks["added"] = True
    result = case.run()
    assert result["status"] == {"missing": "unavailable", "empty": "empty"}.get(reason, "held")
    assert result["safe"] == (reason == "empty") and not result["delivery"]
    assert "sha256" not in result and not (case.output / "candidate.dxf").exists()
    assert case.replays == case.verified == int(reason != "missing")


@pytest.mark.parametrize("problem", ["workspace", "dispatch", "report", "proof", "content", "link"])
def test_parent_binding_checked_before_reading_text(case, problem, monkeypatch):
    if problem == "workspace":
        assert trial.run(case.workspace.parent, case.job, case.source)["status"] == "held"
    else:
        if problem == "dispatch":
            (case.job / "dispatch.json").write_bytes(b"{}")
        if problem == "report":
            case.report["content"].update(supported=1, uncertain=0)
            (case.job / "native/report.json").write_text(json.dumps(case.report))
        if problem == "proof":
            (case.job / "native/proof.png").write_bytes(PNG)
        if problem == "content":
            (case.job / "native/content.json").write_bytes(b"{}")
        if problem == "link":
            dwg = case.job / "native/result.dwg"
            try:
                os.link(dwg, case.workspace / "elsewhere.dwg")
            except PermissionError:
                # The Windows sandbox may deny new links even in a pytest temp directory.
                original = Path.stat

                def linked(path, *args, **kwargs):
                    info = original(path, *args, **kwargs)
                    if path == dwg and kwargs.get("follow_symlinks", True):
                        return os.stat_result((*info[:3], 2, *info[4:]))
                    return info

                monkeypatch.setattr(Path, "stat", linked)
        assert case.run()["status"] == "held"
    assert not case.output.exists() and case.replays == 0


@pytest.mark.parametrize(
    "problem",
    [
        "tilt",
        "deskew",
        "flag",
        "budget",
        "stale",
        "unmarked",
        "primary-repeat",
        "primary-spaced",
        "partial",
        "inconsistent",
        "excess",
        "writable",
    ],
)
def test_quarantine_oblique_or_unbound_evidence(case, problem):
    row = case.review["rows"][0]
    if problem == "tilt":
        row["rotation"] = 357
    if problem == "deskew":
        row["deskew"] = 3
    if problem == "flag":
        row["review_only"] = True
    if problem == "budget":
        case.review["oblique_rows"] *= 1440
    if problem == "stale":
        case.review["pixels_sha256"] = "1" * 64
    if problem == "unmarked":
        case.review["oblique_rows"][0]["review_only"] = False
    if problem == "primary-repeat":
        row["kind"] = "repeated_code"
    if problem == "primary-spaced":
        row["kind"] = "spaced_han"
    if problem == "partial":
        case.review["review_attempts"] = 2
    if problem in ("inconsistent", "excess", "writable"):
        case.review.update(
            review_attempts={"inconsistent": 2, "excess": 1441, "writable": 3}[problem],
            code_rows=[dict(review_only=problem != "writable")],
            repeat_rows=[],
        )
    assert case.run()["status"] == "held" and case.replays == 0


@pytest.mark.parametrize(
    "path",
    [
        "native/content.json",
        "native/result.dwg",
        "text-trial/review-only.json",
        "text-trial/{key}.graph.json",
        "text-trial/{key}.receipt.json",
        "text-trial/observations/{key}.json",
        "engine/final/{key}.dxf",
    ],
)
def test_tampered_verification_cannot_publish(case, path, monkeypatch):
    def change(*args):
        (case.job / path.format(key=case.key)).write_bytes(b"changed")
        return case.checks

    monkeypatch.setattr(trial.small_staged, "_verify", change)
    assert case.run()["status"] == "held" and case.replays == 1
    assert not (case.output / "candidate.dxf").exists()


def test_main_stdout_is_one_bounded_status_line(case, monkeypatch, capsys):
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "agent_text_trial",
            "--workspace",
            str(case.workspace),
            "--job",
            str(case.job),
            "--source",
            case.source,
        ],
    )
    monkeypatch.setattr(trial, "_models", lambda: print("local startup"))
    trial.main()
    streams = capsys.readouterr()
    assert len(streams.out.splitlines()) == 1
    assert json.loads(streams.out)["status"] == "ready"
    assert "local startup" in streams.err
    assert case.source not in streams.out
