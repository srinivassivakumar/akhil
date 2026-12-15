"""Shared types. A snapshot is a plain dict describing what a tester saw on one screen."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Finding:
    code: str
    message: str
    severity: str = "error"
    where: str = ""

    def line(self) -> str:
        spot = f" [{self.where}]" if self.where else ""
        return f"{self.severity.upper():5} {self.code}{spot}: {self.message}"


def visible_text(snapshot: dict) -> str:
    """Every piece of text the user could read on the screen, joined for pattern checks."""
    parts = [str(snapshot.get("text", ""))]
    parts += [str(item) for item in snapshot.get("labels", [])]
    parts += [str(item) for item in snapshot.get("alerts", [])]
    for answer in snapshot.get("answers", []):
        parts.append(str(answer.get("text", "")))
    return "\n".join(part for part in parts if part)
