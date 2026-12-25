"""Byte-preserving splice for the restricted modelspace emitted by sheet_dxf."""

import hashlib
import io
from pathlib import Path

from .native_legacy import _records


def _label(row, handle, owner, newline):
    from ezdxf.entities import MText, Text
    from ezdxf.lldxf.tagwriter import TagWriter

    if (
        row["type"] not in ("TEXT", "MTEXT")
        or row["layer"] != "LABELS"
        or "align" in row
        or any(ord(c) < 32 for c in row["value"])
    ):
        raise ValueError("unexpected local TEXT")
    if row["type"] == "MTEXT":
        from .sheet_paragraph import attachment, content

        entity = MText.new(
            handle,
            owner,
            dxfattribs=dict(
                insert=row["at"],
                layer="LABELS",
                style=row.get("style", "CADER"),
                char_height=row["height"],
                attachment_point=attachment(row),
                **({"rotation": row["rotation"]} if row.get("rotation") else {}),
            ),
        )
        entity.text = content(row)
    else:
        entity = Text.new(
            handle,
            owner,
            dxfattribs=dict(
                insert=row["at"],
                layer="LABELS",
                style=row.get("style", "CADER"),
                text=row["value"],
                height=row["height"],
                width=row["factor"],
                rotation=row.get("rotation", 0),
            ),
        )
    stream = io.StringIO()
    entity.export_dxf(TagWriter(stream, dxfversion="AC1024"))
    return stream.getvalue().encode().replace(b"\n", newline)


def splice(source, dest, before, edits, cuts):
    """Enumerate existing records, allocating new handles only above HANDSEED.

    Nothing is reserialized except the next handle. The same routine can be
    replayed into a digest to check the entire candidate, including non-entities.
    """
    if not edits or not cuts or set(cuts.values()) != {e["window"] for e in edits}:
        raise ValueError("empty stroke set")
    n = len(before["label_targets"])
    journal = dict(inserted=[], removed=[])
    rows = before["entities"]
    seed = None
    owner = None
    active = False
    styles = set()
    pos = 0
    for record in _records(source):
        kind = record[0][-1].strip()
        if kind == b"SECTION":
            section = record[1][-1].strip()
            active = section == b"ENTITIES"
            if section == b"HEADER":
                for i, (code, _, value) in enumerate(record):
                    if code == 9 and value.strip() == b"$HANDSEED":
                        tag, line, original = record[i + 1]
                        if tag != 5 or seed is not None:
                            raise ValueError("bad handle seed")
                        seed = int(original, 16)
                        newline = b"\r\n" if original.endswith(b"\r\n") else b"\n"
                        record[i + 1] = (tag, line, f"{seed + len(edits):X}".encode() + newline)
        elif kind == b"ENDSEC":
            active = False
        elif kind == b"STYLE":
            styles.update(v.strip().decode() for code, _, v in record if code == 2)
        elif active:
            row = rows[pos]
            fields = {k: v.strip().decode() for k, _, v in record if k in (5, 8, 330)}
            if owner is None:
                owner = fields[330]
            if (
                kind.decode() != row["type"]
                or fields[8] != row["layer"]
                or fields[330] != owner
                or not seed
                or int(fields[5], 16) >= seed
            ):
                raise ValueError("unbound modelspace entity")
            if pos == n:
                for j, e in enumerate(edits):
                    if e["label"].get("style", "CADER") not in styles:
                        raise ValueError("undefined local style")
                    handle = f"{seed + j:X}"
                    dest.write(_label(e["label"], handle, owner, newline))
                    journal["inserted"].append(dict(handle=handle, window=e["window"]))
            pos += 1
            if pos - 1 in cuts:
                if kind != b"LWPOLYLINE" or fields[8] not in ("OUTLINES", "TEXT_HINT"):
                    raise ValueError("protected entity")
                journal["removed"].append(dict(handle=fields[5], window=cuts[pos - 1]))
                continue
        dest.write(b"".join(v for _, line, value in record for v in (line, value)))
    if (
        pos != len(rows)
        or len(journal["removed"]) != len(cuts)
        or len(journal["inserted"]) != len(edits)
    ):
        raise ValueError("incomplete local splice")
    return journal


class _Checksum:
    def __init__(self):
        self.hash = hashlib.sha256()

    def write(self, data):
        self.hash.update(data)


def check(source: Path, candidate_sha, before, edits, cuts, journal):
    out = _Checksum()
    with source.open("rb") as raw:
        if (
            splice(raw, out, before, edits, cuts) != journal
            or out.hash.hexdigest() != candidate_sha
        ):
            raise ValueError("unattributed DXF change")
