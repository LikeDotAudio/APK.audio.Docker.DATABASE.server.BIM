# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""Two views of a part that are DERIVED, so never stored:

  panel_svg(part)  the front panel, drawn in millimetres (viewBox units = mm) —
                   the catalogue's picture when the maker gave none, and the
                   same chassis the Device editor draws.
  oca_bin(part)    the OcaBin/OcaTable wrapper the OS BIM window and the
                   simulation read (`ports` as `side:terminal:domain:count`),
                   so OS/BIM keeps working while it moves to this server.
"""
from html import escape

from .part import RACK_WIDTH_MM, RU_MM

ABBR = {
    "phoenix": "PHX", "euroblock": "PHX", "terminal": "TB", "xlr": "XLR", "rj45": "RJ45", "ethercon": "eCON",
    "bnc": "BNC", "hdmi": "HDMI", "usb": "USB", "sfp": "SFP", "iec": "IEC", "powercon": "PWR", "speakon": "SPK",
    "trs": "TRS", "db": "DB", "optical": "OPT", "fiber": "FBR", "lc": "LC", "sc": "SC", "dvi": "DVI",
    "displayport": "DP", "rca": "RCA", "banana": "BAN", "jack": "JK", "tt": "TT", "bantam": "TT",
}
DOMAIN_COLOUR = {
    "audio": "#3B82F6", "video": "#A855F7", "network": "#10B981", "control": "#F59E0B", "power": "#EF4444",
    "clock": "#14B8A6", "rf": "#EC4899", "usb": "#64748B", "midi": "#F97316", "signal": "#94A3B8",
}


def _abbr(connector):
    c = (connector or "").lower()
    for key, short in ABBR.items():
        if key in c:
            return short
    return (connector or "•")[:4]


def panel_svg(part, max_glyphs=96):
    phys = part.get("physical") or {}
    ru = phys.get("rack_units")
    rack = bool(ru) or phys.get("mount") == "rack"
    width = phys.get("width_mm") or (RACK_WIDTH_MM if rack else 220)
    height = phys.get("height_mm") or ((ru or 1) * RU_MM if rack else 60)
    ear = 15.875 if rack else 0
    face_x, face_w = ear, width - 2 * ear
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width:g} {height:g}" '
           f'width="{width:g}mm" height="{height:g}mm" font-family="Inter,Arial,sans-serif">',
           f'<rect x="0" y="0" width="{width:g}" height="{height:g}" rx="1.5" fill="#1b1d22"/>']
    if rack:
        for x in (0, width - ear):
            out.append(f'<rect x="{x:g}" y="0" width="{ear:g}" height="{height:g}" fill="#25282f" stroke="#3a3f48" stroke-width="0.4"/>')
            for row in range(int(ru or 1)):
                cy = row * RU_MM + RU_MM / 2
                out.append(f'<rect x="{x + ear / 2 - 3:g}" y="{cy - 2.5:g}" width="6" height="5" rx="2.5" fill="#0d0e11"/>')
    out.append(f'<rect x="{face_x:g}" y="0.6" width="{face_w:g}" height="{height - 1.2:g}" rx="1" fill="#22252b" stroke="#3a3f48" stroke-width="0.5"/>')
    text_h = min(height * 0.28, 9)
    out.append(f'<text x="{face_x + 6:g}" y="{min(height * 0.42, 14):g}" font-size="{text_h:g}" font-weight="700" fill="#F4902C">{escape((part.get("manufacturer") or "").upper())}</text>')
    out.append(f'<text x="{face_x + 6:g}" y="{min(height * 0.42, 14) + text_h * 1.05:g}" font-size="{text_h * 0.8:g}" fill="#e5e7eb">{escape(part.get("model") or "")}</text>')

    glyphs = []
    for port in part.get("ports") or []:
        if (port.get("face") or "front") == "rear" and any((p.get("face") or "front") != "rear" for p in part.get("ports") or []):
            continue
        for _ in range(min(port.get("count", 1), 64)):
            glyphs.append(port)
    extra = max(0, len(glyphs) - max_glyphs)
    glyphs = glyphs[:max_glyphs]
    if glyphs:
        left = face_x + max(70, face_w * 0.3)
        span = face_x + face_w - 6 - left
        rows = max(1, min(int(height // 13), 4))
        per_row = -(-len(glyphs) // rows)
        cell = min(span / per_row, 14, (height - 4) / rows)
        size = cell * 0.82
        for i, port in enumerate(glyphs):
            r, c = divmod(i, per_row)
            x = left + c * cell
            y = (height - rows * cell) / 2 + r * cell
            colour = DOMAIN_COLOUR.get(port.get("domain"), "#94A3B8")
            out.append(f'<g><title>{escape(port.get("group") or port.get("terminal") or "")} · {escape(port.get("connector") or "")}</title>'
                       f'<rect x="{x:g}" y="{y:g}" width="{size:g}" height="{size:g}" rx="{size * 0.18:g}" fill="#121318" stroke="{colour}" stroke-width="0.6"/>'
                       f'<text x="{x + size / 2:g}" y="{y + size * 0.62:g}" font-size="{size * 0.3:g}" text-anchor="middle" fill="{colour}">{escape(_abbr(port.get("connector")))}</text></g>')
        if extra:
            out.append(f'<text x="{face_x + face_w - 4:g}" y="{height - 2:g}" font-size="3.5" text-anchor="end" fill="#9ca3af">+{extra} more</text>')
    out.append("</svg>")
    return "".join(out)


CODE = {"input": "in", "output": "out", "connection": "conn", "supply": "pwr"}


def oca_bin(part):
    ports = part.get("ports") or []
    text = "; ".join(f'{CODE.get(p.get("side"), "in")}:{p.get("group") or p.get("terminal") or "PORT"}:{p.get("domain", "signal")}:{p.get("count", 1)}' for p in ports)
    name = part.get("name") or part["id"]
    return {name: {
        "type": "OcaBin",
        "description": {"En": f"BIM — {name}: {part.get('description') or part.get('class') or ''}".strip()},
        "behavior": {"overflow_ns": "auto"},
        "blocks": {"BIMS": {
            "type": "OcaTable",
            "description": {"En": "A declared device, served by DATABASE.server.BIM. Ports are `side:terminal:domain:count`."},
            "topic": "APK.audio/Gui/Simulation/BIMS",
            "headers": ["bim", "ref", "name", "family", "symbol", "ports", "inputs", "outputs", "connections", "note", "saved at"],
            "data": [{
                "bim": name, "ref": "", "name": name, "family": part.get("category") or "",
                "symbol": part.get("symbol") or "", "ports": text,
                "inputs": sum(p.get("count", 1) for p in ports if p.get("side") == "input"),
                "outputs": sum(p.get("count", 1) for p in ports if p.get("side") == "output"),
                "connections": sum(p.get("count", 1) for p in ports if p.get("side") == "connection"),
                "note": part.get("note") or "", "saved at": (part.get("updated_at") or "")[:19].replace("T", " "),
            }],
            "refresh": {"source": "DATABASE.server.BIM", "bim": name, "model": part.get("model"),
                        "manufacturer": part.get("manufacturer"), "manufacturer_aka": part.get("aka") or [],
                        "class": part.get("class"), "ifc": f"/api/bim/parts/{part['id']}.ifc"},
        }},
    }}
