"""Grounding checks for AI answers: required facts, forbidden claims and real citations."""

from __future__ import annotations

try:
    from ..model import Finding
except ImportError:  # pragma: no cover
    from model import Finding


def check(snapshot: dict) -> list[Finding]:
    found: list[Finding] = []
    golden = snapshot.get("golden")
    if golden:
        answer = str(golden.get("answer", "")).lower()
        for fact in golden.get("required", []):
            if str(fact).lower() not in answer:
                found.append(Finding("GOLDEN_MISSING", f"the answer does not contain '{fact}'", where=str(golden.get("question", ""))))
        for claim in golden.get("forbidden", []):
            if str(claim).lower() in answer:
                found.append(Finding("GOLDEN_FORBIDDEN", f"the answer states '{claim}' with no evidence", where=str(golden.get("question", ""))))
    for answer in snapshot.get("answers", []):
        for citation in answer.get("citations", []):
            if not citation.get("exists", False):
                found.append(Finding("CITATION_MISSING", f"cites '{citation.get('file')}', which does not exist", where=str(citation.get("file", ""))))
    return found
