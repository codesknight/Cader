"""Read-only fallback for an empty orphan object in legacy ASCII DXF files."""

from io import StringIO
from pathlib import Path


def _without_empty_project(lines):
    """Accept one bare 0/VBA_PROJECT pair in the OBJECTS section and nothing else."""
    section = None
    found = None
    for i in range(0, len(lines) - 1, 2):
        if lines[i].strip() != "0":
            continue
        value = lines[i + 1].rstrip("\r\n")
        if value == "SECTION":
            if i + 3 >= len(lines) or lines[i + 2].strip() != "2":
                return None
            section = lines[i + 3].rstrip("\r\n")
        elif value == "ENDSEC":
            section = None
        elif value == "VBA_PROJECT":
            if (
                section != "OBJECTS"
                or found is not None
                or i + 3 >= len(lines)
                or lines[i + 2].strip() != "0"
            ):
                return None
            found = i
    if found is None:
        return None
    return "".join(lines[:found] + lines[found + 2 :])


def load_for_index(path):
    """Return (drawing, read_only_fallback). Never write a filtered document."""
    import ezdxf
    from ezdxf.entities.dxfobj import VBAProject
    from ezdxf.filemanagement import dxf_file_info
    from ezdxf.lldxf.validator import is_binary_dxf_file

    from .native_block_index import include_members

    path = Path(path)
    try:
        doc = ezdxf.readfile(path)
    except IndexError as exc:
        trace = exc.__traceback__
        while trace.tb_next:
            trace = trace.tb_next
        if trace.tb_frame.f_code is not VBAProject.load_dxf_attribs.__code__ or is_binary_dxf_file(
            str(path)
        ):
            raise
        with path.open(encoding=dxf_file_info(path).encoding, errors="surrogateescape") as stream:
            cleaned = _without_empty_project(stream.readlines())
        if cleaned is None:
            raise
        doc = ezdxf.read(StringIO(cleaned))
        if include_members(doc, path):
            raise ValueError("cannot combine two index-only recoveries") from exc
        return doc, True
    return doc, include_members(doc, path)
