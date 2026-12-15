"""Browser console and network faults count as failures with no judgement needed."""

from __future__ import annotations

try:
    from ..model import Finding
except ImportError:  # pragma: no cover
    from model import Finding


def check(snapshot: dict) -> list[Finding]:
    ignore = tuple(snapshot.get("ignore_console", []))
    found: list[Finding] = []
    for line in snapshot.get("console", []):
        if not any(part in str(line) for part in ignore):
            found.append(Finding("CONSOLE_ERROR", str(line)[:200]))
    for call in snapshot.get("network", []):
        status = call.get("status", 0)
        if isinstance(status, int) and status >= 400 and not call.get("expected"):
            severity = "error" if status >= 500 else "warn"
            found.append(Finding("NETWORK_ERROR", f"{call.get('url', '?')} answered {status}", severity=severity, where=str(call.get("url", ""))))
    return found
