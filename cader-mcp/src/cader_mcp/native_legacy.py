"""Conservative lossless AC1015 fallback for missing DIMSTYLE arrow blocks."""

from .native_dim_arrows import CODES


def missing_arrow(doc, error):
    return doc.dxfversion == "AC1015" and any(
        name and name not in doc.blocks and str(error) == f'Block "{name}" does not exist.'
        for style in doc.dimstyles
        for attr in CODES.values()
        if (name := style.dxf.get(attr))
    )


def _records(stream):
    """Yield original byte pairs, splitting records on group zero only."""
    if stream.peek(22).startswith(b"AutoCAD Binary DXF"):
        raise ValueError("legacy text patch requires ASCII DXF")
    record = []
    while code_line := stream.readline():
        value = stream.readline()
        if not code_line.strip().isdigit() or not value:
            raise ValueError("malformed ASCII DXF")
        code = int(code_line)
        if code == 0 and record:
            yield record
            record = []
        record.append((code, code_line, value))
    if record:
        yield record


def patch_text(doc, source, scratch, edits):
    """Called only after _edit has authorized each command and normal writing failed."""
    targets = {}
    for cmd in edits:
        entity = doc.entitydb[cmd["handle"]]
        if "text" not in cmd or entity.dxftype() not in {"TEXT", "ATTRIB", "MTEXT"}:
            raise ValueError("legacy fallback requires simple text edits")
        if entity.dxftype() == "MTEXT":
            # A single short literal only. Never reflow chunked content,
            # columns, fields, control sequences or rich text.
            if entity.has_columns or any(
                not s.strip() or not s.isprintable() or any(c in s for c in "\\{}^%")
                for s in (cmd["expected"], cmd["text"])
            ):
                raise ValueError("unsafe legacy MTEXT edit")
        targets[cmd["handle"].encode("ascii").upper()] = (entity.dxftype().encode("ascii"), cmd)
    if not targets or len(targets) != len(edits):
        raise ValueError("missing or ambiguous legacy edits")

    found = set()
    section = None
    with source.open("rb") as stream, scratch.open("wb") as output:
        for record in _records(stream):
            kind = record[0][2].strip() if record[0][0] == 0 else None
            if kind == b"SECTION":
                section = next((v.strip() for c, _, v in record if c == 2), None)
            elif kind == b"ENDSEC":
                section = None
            # HEADER, DIMSTYLE and OBJECTS can contain unrelated code 5
            # values, including repeated sort handles in SORTENTSTABLE.
            handles = []
            if section in (b"ENTITIES", b"BLOCKS"):
                handles = [v.strip().upper() for c, _, v in record if c == 5]
            for handle in handles:
                if handle not in targets:
                    continue
                expected_kind, cmd = targets[handle]
                values = [i for i, (c, _, _) in enumerate(record) if c == 1]
                if (
                    kind != expected_kind
                    or len(handles) != 1
                    or len(values) != 1
                    or handle in found
                ):
                    raise ValueError("ambiguous legacy text target")
                index = values[0]
                code, prefix, raw = record[index]
                newline = b"\r\n" if raw.endswith(b"\r\n") else b"\n"
                try:
                    original = raw[: -len(newline)].decode(doc.encoding)
                    encoded = cmd["text"].encode(doc.encoding)
                    roundtrip = encoded.decode(doc.encoding)
                except UnicodeError:
                    raise ValueError("invalid legacy text encoding") from None
                if (
                    not raw.endswith(newline)
                    or original != cmd["expected"]
                    or (
                        kind == b"MTEXT"
                        and (
                            any(c == 3 for c, _, _ in record)
                            or len(raw) - len(newline) >= 250
                            or len(encoded) >= 250
                        )
                    )
                    or len(encoded) > 255
                    or roundtrip != cmd["text"]
                    or b"\r" in encoded
                    or b"\n" in encoded
                ):
                    raise ValueError("stale or unrepresentable legacy text")
                record[index] = code, prefix, encoded + newline
                found.add(handle)
            for _, prefix, raw in record:
                output.write(prefix)
                output.write(raw)
    if found != targets.keys():
        raise ValueError("incomplete legacy text patch")


def check_targets(doc, edits):
    for cmd in edits:
        entity = doc.entitydb.get(cmd["handle"])
        if entity is None or entity.dxf.text != cmd["text"]:
            raise ValueError("legacy text readback mismatch")
