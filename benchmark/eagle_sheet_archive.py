"""Read the fixed six-terminal registration without following submitted paths.

The external index hash comes from the caller's trusted registration. The
index only restricts reads. It cannot designate an input, a directory, or a
tool. Capture content once and parse those exact bytes. Identical native
survey bytes in separate runs remain separate observations.
"""

import json
import math
import os
import re
from hashlib import sha256
from pathlib import Path

from cader_mcp.native_dimstyle import _require
from eagle_recheck import RUN, _direct, _same_file, _unique

CAMPAIGN = "p3109-20261230"
STAGES = ("damaged", "clean", "fixed", "undo")
_ROLES = {105: ("A", "B"), 106: STAGES[:2], 107: STAGES[2:], 108: STAGES}
_FORMAT = "cader.sheet-cycle.v1"
_DIGEST = re.compile("[0-9a-f]{64}")
_LIMIT = 64 << 20


def _sha(blob):
    return sha256(blob).hexdigest()


def _number(token):
    value = float(token)
    _require(math.isfinite(value))
    return value


def decode(blob):
    return json.loads(
        blob.decode("utf-8-sig"),
        object_pairs_hook=_unique,
        parse_float=_number,
        parse_constant=_number,
    )


def _canonical(value):
    return json.dumps(
        value, ensure_ascii=True, allow_nan=False, sort_keys=True, separators=(",", ":")
    ).encode("ascii")


def _read(root, key, limit):
    # Defense in depth, even though key only comes from the inventory below.
    _require(re.fullmatch(r"[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*", key))
    parts = key.split("/")
    _require(all(not p.endswith(".") for p in parts))
    _direct(root.parent, True)
    _direct(root, True)
    path = root
    for p in parts[:-1]:
        path /= p
        _direct(path, True)
    path /= parts[-1]
    info = _direct(path, False)
    _require(0 < info.st_size <= limit)
    with path.open("rb") as stream:
        _same_file(info, os.fstat(stream.fileno()))
        payload = stream.read(info.st_size + 1)
        _same_file(info, os.fstat(stream.fileno()))
    _same_file(info, _direct(path, False))
    _require(len(payload) == info.st_size)
    return payload


class Archive:
    """Fixed inventory. Nothing here interprets the index as an instruction."""

    def __init__(self, runs, expected):
        self.runs = runs
        self._expected = expected
        self._size = 0
        self.content = {}
        self.digests = {}
        self.folders = {}

    def _take(self, key, limit=2 << 20):
        _require(key not in self.content and len(self.content) < 320)
        if self._expected is not None:
            _require(key in self._expected)
        body = _read(self.runs, key, min(limit, _LIMIT - self._size))
        digest = _sha(body)
        if self._expected is not None:
            _require(self._expected[key] == digest)
        self._size += len(body)
        self.content[key] = body
        self.digests[key] = digest
        return body

    def _group(self, root, *names):
        for item in names:
            self._take(f"{root}/{item}")

    def _export(self, path):
        self._group(
            path + "/dwg-read",
            "source.dwg",
            "database.dxf",
            "native.txt",
            "dispatch.json",
            "receipt.json",
        )

    def _case(self, n, tag):
        origin = f"p3{n}-20261230/holdout/{tag}"
        obs = decode(self._take(origin + "/observed.json", 64 << 10))
        run = obs["run"]
        _require(type(run) is str and RUN.fullmatch(run))
        _require(all(run != path for _, path in self.folders.values()))
        self.folders[n, tag] = (origin, run)
        ext = "dxf" if n < 107 else "dwg"
        self._group(origin, "dispatch.json", "cli.out", "result.log", "input." + ext)
        # A failed run or an unexpected alternate output is not a valid proof.
        _direct(self.runs / run, True)
        _direct(self.runs / run / "sheet-1", True)
        conflicts = ["failure.json"]
        if n != 107:
            conflicts.extend(("edits.json", "sheet-1/rollback.json"))
        if n < 107:
            conflicts.append("dwg-read")
        conflicts.append("dwg-proof" if n != 108 else "sheet-1/dwg-save")
        for name in conflicts:
            if os.path.lexists(self.runs / run / name):
                raise ValueError("conflicting run")
        self._group(
            run,
            "manifest.json",
            "source." + ext,
            "sheet-1/model.json",
            "sheet-1/drawing.dxf",
        )
        if n >= 107:
            self._export(run)
        if n == 108:
            self._group(run + "/dwg-proof", "source.dwg", "dispatch.json", "proof.pdf")
            return
        save = run + "/sheet-1/dwg-save"
        self._group(
            save, "source." + ext, "dispatch.json", "receipt.json", "result.dwg"
        )
        self._export(save)
        if n == 107:
            self._group(origin, "edits.json", "lock.json")
            self._group(run, "edits.json", "sheet-1/rollback.json")
            self._group(save, "edits.dat", "rollback.json")

    def capture(self):
        self._group(CAMPAIGN + "/holdout", "source.sch", "source.brd", "txt.shx")
        for n, tags in _ROLES.items():
            if n != 107:
                self._take(f"p3{n}-20261230/holdout/lock.json")
            for tag in tags:
                self._case(n, tag)
        if self._expected is not None:
            _require(self._expected == self.digests)
        return self

    def record(self, key):
        obj = decode(self.content[key])
        _require(type(obj) is dict)
        return obj

    def index(self):
        # Call only during registration under independent human/host control.
        _, fixed = self.folders[107, "fixed"]
        return {
            "schema": _FORMAT,
            "files": self.digests,
            "fixed_dwg_sha256": self.digests[fixed + "/sheet-1/dwg-save/result.dwg"],
        }


def open_registered(campaign, index_sha256, fixed_dwg_sha256):
    _require(
        campaign == CAMPAIGN
        and all(
            type(x) is str and _DIGEST.fullmatch(x)
            for x in (index_sha256, fixed_dwg_sha256)
        )
    )
    runs = Path.cwd() / ".cader" / "runs"
    raw = _read(runs, CAMPAIGN + "/holdout/index.json", 128 << 10)
    _require(_sha(raw) == index_sha256)
    index = decode(raw)
    _require(
        type(index) is dict and index.keys() == {"schema", "files", "fixed_dwg_sha256"}
    )
    _require(
        index["schema"] == _FORMAT and index["fixed_dwg_sha256"] == fixed_dwg_sha256
    )
    expected = index["files"]
    _require(type(expected) is dict and 0 < len(expected) <= 320)
    _require(all(type(v) is str and _DIGEST.fullmatch(v) for v in expected.values()))
    archive = Archive(runs, expected).capture()
    _require(archive.index() == index)
    bound = {
        "index_sha256": index_sha256,
        "fixed_dwg_sha256": fixed_dwg_sha256,
        "evidence_sha256": _sha(_canonical(archive.digests)),
    }
    _require(len(set(bound.values())) == 3)
    return bound, archive
