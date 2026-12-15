"""Layout facts from element boxes: blank screens, overlaps and misaligned rows."""

from __future__ import annotations

try:
    from ..model import Finding
except ImportError:  # pragma: no cover
    from model import Finding

TEXT_KINDS = {"button", "text", "input", "label"}


def overlap_area(a: dict, b: dict) -> float:
    width = min(a["x"] + a["w"], b["x"] + b["w"]) - max(a["x"], b["x"])
    height = min(a["y"] + a["h"], b["y"] + b["h"]) - max(a["y"], b["y"])
    return width * height if width > 0 and height > 0 else 0.0


def check(snapshot: dict) -> list[Finding]:
    found: list[Finding] = []
    if snapshot.get("expect_content") and len(str(snapshot.get("text", "")).strip()) < 3:
        found.append(Finding("BLANK_SCREEN", f"'{snapshot.get('screen', 'screen')}' shows no text", where=str(snapshot.get("screen", ""))))
    elements = [e for e in snapshot.get("elements", []) if e.get("kind") in TEXT_KINDS and not e.get("layer")]
    for index, first in enumerate(elements):
        for second in elements[index + 1:]:
            smaller = min(first["w"] * first["h"], second["w"] * second["h"])
            if smaller > 0 and overlap_area(first, second) / smaller > 0.05:
                found.append(Finding("OVERLAP", f"'{first.get('name')}' and '{second.get('name')}' overlap", where=f"{first.get('name')} / {second.get('name')}"))
    for group in snapshot.get("align_groups", []):
        tolerance = group.get("tolerance", 6)
        bottoms = [member["y"] + member["h"] for member in group.get("elements", [])]
        if bottoms and max(bottoms) - min(bottoms) > tolerance:
            found.append(Finding("ALIGN_OFF", f"bottom edges differ by {max(bottoms) - min(bottoms):.0f} px (allowed {tolerance})", where=str(group.get("label", ""))))
    return found
