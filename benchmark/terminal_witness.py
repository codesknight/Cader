"""Optional offline two-role receipts for an exact cross-sheet evidence set.

Only use public keys obtained outside the supplied package. A valid signature
authenticates bytes under a supplied key, not the owner's identity, the origin
of observations, the DWG-to-DXF conversion or engineering correctness.
"""

import json
from hashlib import sha256

from field_evidence import read_frozen
from terminal_cores import compare


def manifest(scope, sheets, cores, *, profiles=None):
    """Bind drawings, readbacks, registers, roles and tag mapping to one revision."""
    if len(scope) != 3 or not all(isinstance(v, str) and v.strip() for v in scope):
        raise ValueError("invalid project scope")
    if not cores or not cores.keys() <= sheets.keys() or len(sheets) < 2:
        raise ValueError("invalid core set")
    files = []
    seen = set()
    for name, group in sorted(sheets.items()):
        if set(group) != {"dwg", "dxf", "devices", "network"}:
            raise ValueError("expected a drawing, readback and two registers")
        inputs = dict(group)
        if name in cores:
            inputs["cores"] = cores[name]
        for role, (path, digest) in sorted(inputs.items()):
            if digest in seen:
                raise ValueError("duplicate evidence")
            seen.add(digest)
            read_frozen(path, digest, drawing=role == "dwg")
            files.append([name, role, digest])
    body = dict(
        schema="cader.cross_core.v1", scope=list(scope), profiles=profiles, files=files
    )
    return json.dumps(
        body, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode("utf-8")


def review(scope, sheets, cores, *, trusted_keys, signatures, profiles=None):
    """Verify issuer and reviewer before interpreting the registered ends."""
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    roles = {"issuer", "reviewer"}
    if (
        set(trusted_keys) != roles
        or set(signatures) != roles
        or not all(isinstance(v, bytes) and len(v) == 32 for v in trusted_keys.values())
        or len(set(trusted_keys.values())) != 2
    ):
        raise ValueError("two distinct pinned public keys and receipts required")
    payload = manifest(scope, sheets, cores, profiles=profiles)
    for role in sorted(roles):
        key = Ed25519PublicKey.from_public_bytes(trusted_keys[role])
        try:
            key.verify(signatures[role], role.encode("ascii") + b"\0" + payload)
        except InvalidSignature as e:
            raise ValueError("invalid register signature") from e
    result = compare(scope, sheets, cores, profiles=profiles)
    if manifest(scope, sheets, cores, profiles=profiles) != payload:
        raise ValueError("evidence changed during review")
    return dict(
        result,
        manifest_sha256=sha256(payload).hexdigest(),
        signatures_verified=True,
        independent_origin_verified=False,
    )
