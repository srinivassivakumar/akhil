"""Text a user can read that no finished screen should show."""

from __future__ import annotations

import re

try:
    from ..model import Finding, visible_text
except ImportError:  # pragma: no cover - direct execution
    from model import Finding, visible_text

# "86.5T" or "1.73L": a bare letter after a number can be read as Trillion or Litre.
BARE_UNIT = re.compile(r"(?<![\w.,])[-−]?\d[\d.,]*\s?[TL](?![A-Za-z0-9])")
PLACEHOLDER = re.compile(r"\b(undefined|null|NaN|Infinity)\b|\[object Object\]")
# "RaoCEO": a capitalised word run into an all-capital word.
JOINED = re.compile(r"\b[A-Z][a-z]+[A-Z]{2,}\b")
REPEATED = re.compile(r"\b([A-Za-z]{3,})\s+\1\b", re.IGNORECASE)
PROMPT_LEAK = re.compile(
    r"(system prompt|you are an ai\b|ignore (all|previous) instructions|<\|im_start\|>|BEGIN (SYSTEM|INSTRUCTIONS))",
    re.IGNORECASE,
)
ALLOWED_WORDS = {"GenBI", "ProcureIQ", "PowerBI", "PostgreSQL", "MySQL", "NoSQL", "OpenAPI", "OpenAI"}


def check(snapshot: dict) -> list[Finding]:
    text = visible_text(snapshot)
    allowed = ALLOWED_WORDS | set(snapshot.get("allow_words", []))
    found: list[Finding] = []
    for match in BARE_UNIT.finditer(text):
        found.append(Finding("TEXT_BARE_UNIT", f"'{match.group().strip()}' ends in a bare T or L; write Thousands, Lakhs or Crores", where=match.group().strip()))
    for match in PLACEHOLDER.finditer(text):
        found.append(Finding("TEXT_PLACEHOLDER", f"'{match.group()}' is showing on the screen", where=match.group()))
    for match in JOINED.finditer(text):
        if match.group() not in allowed:
            found.append(Finding("TEXT_JOINED_WORDS", f"'{match.group()}' looks like two words run together", where=match.group()))
    for match in REPEATED.finditer(text):
        found.append(Finding("TEXT_REPEATED_WORD", f"'{match.group()}' is repeated", severity="warn", where=match.group()))
    for match in PROMPT_LEAK.finditer(text):
        found.append(Finding("TEXT_PROMPT_LEAK", f"'{match.group()}' suggests internal instructions are showing", where=match.group()))
    return found
