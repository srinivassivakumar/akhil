"""Facts that must agree with each other, with no written expected answer needed."""

from __future__ import annotations

import re

try:
    from ..model import Finding
except ImportError:  # pragma: no cover
    from model import Finding


_SELF_MARK = re.compile(r"\s*\((?:you|me|current user)\)\s*$", re.IGNORECASE)


def clean_name(item) -> str:
    """The screen marks the signed-in person, e.g. 'Priya Nair (you)'; that mark must not count as a different person."""
    return _SELF_MARK.sub("", str(item)).strip()


def check(snapshot: dict) -> list[Finding]:
    found: list[Finding] = []
    for answer in snapshot.get("answers", []):
        count, names = answer.get("count"), answer.get("names")
        if count is not None and names is not None and len(names) != count:
            found.append(Finding(
                "COUNT_NAMES_MISMATCH",
                f"answer gives a count of {count} but lists {len(names)} names",
                where=str(answer.get("question", "")),
            ))
    variants = snapshot.get("variants", [])
    refused = [bool(item.get("refused")) for item in variants]
    if len(variants) > 1 and any(refused) and not all(refused):
        found.append(Finding("REFUSAL_INCONSISTENT", "one wording of the question was refused while another wording was answered", where="; ".join(str(v.get("question", "")) for v in variants)))
    if len(variants) > 1 and not any(refused):
        sets = [frozenset(item.get("facts", [])) for item in variants]
        if len(set(sets)) > 1:
            found.append(Finding("FACTS_DIFFER", "the same question asked different ways gave different facts", where="; ".join(str(v.get("question", "")) for v in variants)))
    views = snapshot.get("hierarchy_views")
    if views and views.get("same_for_all"):
        nodes = {role: frozenset(clean_name(item) for item in items) for role, items in views.get("nodes", {}).items()}
        if len(set(nodes.values())) > 1:
            reference = next(iter(nodes.values()))
            odd = sorted(role for role, items in nodes.items() if items != reference)
            found.append(Finding("VIEWS_DIFFER", f"roles see different people: {', '.join(odd)} differ from the first role", where="hierarchy"))
    return found
