#!/usr/bin/env python3
# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""The rack catalogue a STATIC site ships, exported from the BIM library.

    python3 SRC/importers/export_rack.py > <site>/vendor/bim/parts.json

A page with the library behind it asks /api/bim. A published static site
(acoustics.like.audio) has nothing behind it, so it ships this file — a
GENERATED export, never edited by hand: every fully described part with a rack
height, carrying only what a rack plan reads (id, name, make, model, rack_units,
depth_mm). Re-run it after the library changes; the output is sorted, so an
unchanged library gives an unchanged file.
"""
import json
import sys
from pathlib import Path

LIBRARY = Path(__file__).resolve().parents[1] / "library"


def export(library=LIBRARY):
    parts = []
    for f in sorted(library.glob("*/*.bim.json")):
        p = json.loads(f.read_text("utf-8"))
        phys = p.get("physical") or {}
        if p.get("stage") != "declared" or not phys.get("rack_units"):
            continue
        row = {"id": p["id"], "name": p.get("name") or f"{p.get('manufacturer', '')} {p.get('model', '')}".strip(),
               "manufacturer": p.get("manufacturer"), "model": p.get("model"), "rack_units": phys["rack_units"]}
        if phys.get("depth_mm"):
            row["depth_mm"] = phys["depth_mm"]
        parts.append(row)
    return {
        "_comment": [
            "GENERATED — python3 PODS/POD.database/DATABASE.server.BIM/SRC/importers/export_rack.py",
            "from the BIM library (DATABASE.server.BIM). Do not edit: change the library and re-export.",
            "A static site ships this because it has no /api/bim behind it.",
        ],
        "parts": parts,
    }


if __name__ == "__main__":
    json.dump(export(), sys.stdout, indent=1, ensure_ascii=False)
    sys.stdout.write("\n")
