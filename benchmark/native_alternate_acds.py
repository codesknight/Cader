"""Bound AC1032 model-only, single-attribute native reads for export comparison."""

from cader_mcp import native_snapshot_bytes as wire

if __package__:
    from . import eagle_native_chain as chain
    from . import native_attribute_chains as attributes
else:
    import eagle_native_chain as chain
    import native_attribute_chains as attributes


def has_acds(data, pin):
    """Select one reader from the entire framed stream, before either is tried."""
    require = attributes.require
    require(not wire.bind(data, pin))
    order = []
    section = None
    ended = False
    for i, row in enumerate(wire.checked_rows(data, None)):
        require(i < 200000 and not ended and row[0][0] == 0)
        kind = row[0][1]
        if kind == "SECTION":
            require(not section and len(row) > 1 and row[1][0] == 2)
            section = row[1][1]
            order.append(section)
            require(len(order) <= len(attributes.SECTIONS))
        elif kind == "ENDSEC":
            require(section and len(row) == 1)
            section = None
        elif kind == "EOF":
            require(not section and len(row) == 1)
            ended = True
        else:
            require(section)
            if kind in ("ACDSSCHEMA", "ACDSRECORD"):
                require(section == "ACDSDATA")
    require(ended)
    if tuple(order) == attributes.SECTIONS:
        return True
    legacy = attributes.exports.SECTIONS
    require(tuple(order) in (legacy, (*legacy, "THUMBNAILIMAGE")))
    return False


def read(data, pin):
    try:
        return _read(data, pin)
    except Exception:  # noqa: BLE001 - a decoder error may contain drawing identities
        raise ValueError("unverified native export") from None


def _read(data, pin):
    """Check the complete body and the original thumbnail stream independently."""
    exports = attributes.exports
    sections = chain._binary_sections(data, pin)
    model, _, _, count = chain._inventory(sections, True)
    # The bounded section reader deliberately discards auxiliary bodies.
    # Read the original rows again for all five schemas, model-layout 320,
    # counted 310 chunks, physical chains, exact section order and EOF.
    evidence = attributes._read(wire.checked_rows(data, None))
    doc = evidence.index
    exports.require(doc.model == model and len(doc.inserts) == count)
    for section in ("TABLES", "BLOCKS", "ENTITIES", "OBJECTS"):
        for row in sections[section]:
            other = 5 if row[0] == (0, "DIMSTYLE") else 105
            exports.require(exports._one(row, other) is None)
            if section in ("BLOCKS", "ENTITIES"):
                owner = exports._drawing_owner(row)
                exports._layout(row, model if section == "ENTITIES" else owner, doc)
    return evidence
