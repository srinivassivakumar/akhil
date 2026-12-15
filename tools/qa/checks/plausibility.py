"""Numbers and dates that cannot be right even though nothing crashed."""

from __future__ import annotations

import re

try:
    from ..model import Finding, visible_text
except ImportError:  # pragma: no cover
    from model import Finding, visible_text

RANGE_IDENTICAL = re.compile(r"(\d[\d,]*(?:\.\d+)?)\s*(?:to|–)\s*\1(?![\d,])")
ERROR_ABOUT_ZERO = re.compile(r"error (?:of )?about 0(?!\d|\.\d)", re.IGNORECASE)
# 18,790,517 (groups of three) versus 1,87,90,517 (Indian: last three, then pairs).
WESTERN_NUMBER = re.compile(r"(?<![\d,])\d{1,3}(?:,\d{3}){2,}(?![\d,])")
INDIAN_NUMBER = re.compile(r"(?<![\d,])\d{1,2}(?:,\d{2})+,\d{3}(?![\d,])")
DATE_TOKEN = re.compile(r"(?<![\d.])(\d{1,2})[-/](\d{1,2})[-/](\d+)(?![\d.])")


def impossible_date(day_or_month_a: int, day_or_month_b: int, year: str) -> str | None:
    if len(year) not in (2, 4):
        return f"year '{year}' has {len(year)} digits"
    if len(year) == 4 and not 1990 <= int(year) <= 2100:
        return f"year {year} is outside 1990 to 2100"
    if max(day_or_month_a, day_or_month_b) > 31 or min(day_or_month_a, day_or_month_b) < 1:
        return "day or month out of range"
    if day_or_month_a > 12 and day_or_month_b > 12:
        return "neither part can be a month"
    return None


def check(snapshot: dict) -> list[Finding]:
    text = visible_text(snapshot)
    found: list[Finding] = []
    for match in RANGE_IDENTICAL.finditer(text):
        found.append(Finding("RANGE_IDENTICAL", f"range '{match.group()}' has the same number at both ends", where=match.group()))
    for match in ERROR_ABOUT_ZERO.finditer(text):
        found.append(Finding("ERROR_ABOUT_ZERO", f"'{match.group()}' claims no uncertainty", where=match.group()))
    western, indian = WESTERN_NUMBER.search(text), INDIAN_NUMBER.search(text)
    if western and indian:
        found.append(Finding("NUMBER_STYLE_MIXED", f"'{indian.group()}' and '{western.group()}' group digits in two different ways", where=f"{indian.group()} / {western.group()}"))
    for match in DATE_TOKEN.finditer(text):
        reason = impossible_date(int(match.group(1)), int(match.group(2)), match.group(3))
        if reason:
            found.append(Finding("TEXT_IMPOSSIBLE_DATE", f"'{match.group()}': {reason}", where=match.group()))
    for table in snapshot.get("tables", []):
        parts, total = table.get("parts", []), table.get("total")
        if total is not None and parts and abs(sum(parts) - total) > max(0.5, abs(total) * 0.001):
            found.append(Finding("SUM_MISMATCH", f"total {total} but the parts add up to {sum(parts)}", where=table.get("name", "")))
    for name, count in snapshot.get("counts", {}).items():
        if isinstance(count, (int, float)) and count < 0:
            found.append(Finding("NEGATIVE_COUNT", f"{name} is {count}", where=name))
    for item in snapshot.get("dates", []):
        if item.get("shown") != item.get("expected"):
            found.append(Finding("DATE_MISMATCH", f"{item.get('label', 'date')} shows {item.get('shown')} but should be {item.get('expected')}", where=item.get("label", "")))
    return found
