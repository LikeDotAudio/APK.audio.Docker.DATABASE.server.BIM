# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""A PART IS STORED TWICE: <model>.bim.json AND <model>.ifc (owner decision 1, 2026-11-06).

    library/<maker>/<model>.bim.json   the native part (part.py) — what an editor reads and writes
    library/<maker>/<model>.ifc        its IFC4X3_ADD2 twin, exactly ifc.build(<the JSON as stored>)

Both are written by `write_part()` and removed by `remove_part()`, and never one without the other:
the twin is built BEFORE anything touches the disk (a part whose IFC cannot be built is not saved —
`TwinError`, problem code `save_failed` in contracts/problems/problems.json), both land as temp files
in the same folder, then are renamed into place; if the second rename fails the first is put back.

The twin is built from the JSON text as it will be read back (json.loads(dumps(part))), so the file
on disk is byte-equal to `ifc.build(json.load(<model>.bim.json))` — `twin_problem()` checks one pair,
tools/ifc/write_twins.py writes or checks the whole library, and tests/test_ifc_oracle.py holds the
committed library to it. Standard library only.
"""
import json
import os
import tempfile
from pathlib import Path

from . import ifc
from . import part as P

SUFFIX = ".bim.json"
IFC_SUFFIX = ".ifc"
PROBLEM = "save_failed"   # contracts/problems/problems.json: "Couldn't save"


class TwinError(ValueError):
    """The save did not land and nothing changed on disk. `.code` is the contracts problem code."""
    code = PROBLEM


def ifc_path(json_path):
    """<maker>/<model>.bim.json → <maker>/<model>.ifc"""
    p = Path(json_path)
    if not p.name.endswith(SUFFIX):
        raise ValueError(f"{p.name}: a part file ends in {SUFFIX}")
    return p.with_name(p.name[:-len(SUFFIX)] + IFC_SUFFIX)


def render(part):
    """(json text, ifc text) for one part — the IFC built from the JSON exactly as it reads back."""
    text = P.dumps(part)
    try:
        twin = ifc.build(json.loads(text))
    except Exception as exc:   # any failure of the writer refuses the save
        raise TwinError(f"{PROBLEM}: {part.get('id')}: the IFC twin could not be built "
                        f"({type(exc).__name__}: {exc}), so neither file was written") from exc
    return text, twin


def render_file(json_path):
    """The twin a part file on disk should have (raises on unreadable JSON or a writer failure)."""
    return ifc.build(json.loads(Path(json_path).read_text("utf-8")))


def _temp(folder, data):
    fd, name = tempfile.mkstemp(prefix=".twin-", suffix=".tmp", dir=folder)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
    except BaseException:
        _gone(name)
        raise
    return name


def _gone(name):
    try:
        os.unlink(name)
    except FileNotFoundError:
        pass


def write_part(part, json_path):
    """Write the part and its IFC twin, both or neither. Returns (json path, ifc path)."""
    json_path = Path(json_path)
    twin_path = ifc_path(json_path)
    text, twin = render(part)
    folder = json_path.parent
    folder.mkdir(parents=True, exist_ok=True)
    tmp_json = tmp_ifc = None
    try:
        tmp_json = _temp(folder, text.encode("utf-8"))
        tmp_ifc = _temp(folder, twin.encode("utf-8"))
    except OSError as exc:
        for t in (tmp_json, tmp_ifc):
            if t:
                _gone(t)
        raise TwinError(f"{PROBLEM}: {part.get('id')}: could not write ({exc}); nothing changed") from exc
    old_twin = twin_path.read_bytes() if twin_path.is_file() else None
    try:
        os.replace(tmp_ifc, twin_path)
    except OSError as exc:
        _gone(tmp_json)
        _gone(tmp_ifc)
        raise TwinError(f"{PROBLEM}: {part.get('id')}: could not place {twin_path.name} ({exc}); nothing changed") from exc
    try:
        os.replace(tmp_json, json_path)
    except OSError as exc:
        _gone(tmp_json)
        _restore(twin_path, old_twin)
        raise TwinError(f"{PROBLEM}: {part.get('id')}: could not place {json_path.name} ({exc}); nothing changed") from exc
    return json_path, twin_path


def _restore(twin_path, old):
    """Put the twin back as it was before a failed save (absent stays absent)."""
    if old is None:
        _gone(twin_path)
        return
    try:
        os.replace(_temp(twin_path.parent, old), twin_path)
    except OSError:
        pass


def write_twin(json_path):
    """Bring one stored twin up to date with its JSON (the migration's step). True when it changed."""
    json_path = Path(json_path)
    twin_path = ifc_path(json_path)
    want = render_file(json_path).encode("utf-8")
    if twin_path.is_file() and twin_path.read_bytes() == want:
        return False
    os.replace(_temp(json_path.parent, want), twin_path)
    return True


def twin_problem(json_path):
    """None when <model>.ifc is byte-equal to ifc.build(<model>.bim.json), else 'missing' / 'differs' /
    'unbuildable: ...'."""
    json_path = Path(json_path)
    twin_path = ifc_path(json_path)
    if not twin_path.is_file():
        return "missing"
    try:
        want = render_file(json_path).encode("utf-8")
    except Exception as exc:
        return f"unbuildable: {type(exc).__name__}: {exc}"
    return None if twin_path.read_bytes() == want else "differs"


def remove_part(json_path):
    """Remove the part and its twin. True when the part file was there."""
    json_path = Path(json_path)
    twin_path = ifc_path(json_path)
    if not json_path.is_file():
        _gone(twin_path)   # an orphan twin goes too
        return False
    json_path.unlink()
    _gone(twin_path)
    return True
