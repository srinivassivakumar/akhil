"""Server and database log lines: errors a user never sees but that show a defect."""

from __future__ import annotations

import re

try:
    from ..model import Finding
except ImportError:  # pragma: no cover
    from model import Finding

FLOOD_AT = 50
ERRORISH = re.compile(r"\b(ERROR|FATAL|exception|unhandled|traceback|failed)\b", re.IGNORECASE)
CONSTRAINT = re.compile(r"violates (?:check|unique|foreign key|not-null) constraint", re.IGNORECASE)
MISSING_RELATION = re.compile(r'relation "[^"]+" does not exist', re.IGNORECASE)
JOB_FAILED = re.compile(r"ERROR\s+\[(?P<job>[A-Za-z]+)\]")
UNHANDLED = re.compile(r"unhandled(?: promise)? rejection|uncaughtexception|traceback \(most recent call last\)", re.IGNORECASE)

_ID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
_SECRET = re.compile(r"(token|password|secret|key)=\S+", re.IGNORECASE)
_NUMBER = re.compile(r"\d+")


def normalize(line: str) -> str:
    """Make lines that differ only by id, number or secret compare equal; hide secrets."""
    line = _SECRET.sub(r"\1=<hidden>", line)
    return _NUMBER.sub("N", _ID.sub("<id>", line)).strip()[:200]


def summarize(lines: list[str]) -> list[dict]:
    counts: dict[str, int] = {}
    for line in lines:
        key = normalize(line)
        if key:
            counts[key] = counts.get(key, 0) + 1
    return [{"line": key, "count": number} for key, number in sorted(counts.items(), key=lambda item: -item[1])]


def check(snapshot: dict) -> list[Finding]:
    ignore = tuple(snapshot.get("allow_logs", []))
    found: list[Finding] = []
    for entry in snapshot.get("server_logs", []):
        line, count, source = str(entry.get("line", "")), int(entry.get("count", 1)), str(entry.get("source", ""))
        if any(part in line for part in ignore):
            continue
        where = f"{source}: {line[:80]}"
        if count >= FLOOD_AT and ERRORISH.search(line):
            found.append(Finding("LOG_FLOOD", f"the same error appeared {count} times, which hides real errors and loads the database", where=where))
        if CONSTRAINT.search(line):
            found.append(Finding("LOG_CONSTRAINT", "the database rejected a row the application should have validated first", where=where))
        if MISSING_RELATION.search(line):
            found.append(Finding("LOG_MISSING_RELATION", "a query used a table that does not exist", where=where))
        if UNHANDLED.search(line):
            found.append(Finding("LOG_UNHANDLED", "an error was not handled by the application", where=where))
        job = JOB_FAILED.search(line)
        if job:
            found.append(Finding("LOG_JOB_ERROR", f"background job {job.group('job')} failed; it should survive a short database outage", severity="warn", where=where))
    return found
