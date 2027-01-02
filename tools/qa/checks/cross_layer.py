"""Checks taken from the 2026-12-17 findings: parts that disagree, builds that drift, counts that do not follow the data,
parallel 500s and test scripts that hide failures. Each needs the snapshot to carry the data (see skills/lessons_learned.md)."""

from __future__ import annotations

import re

try:
    from ..model import Finding
except ImportError:  # pragma: no cover
    from model import Finding

DEMO_WORDS = ("GENBIDEMO", "Karan", "Priya Nair", "Bluewave", "Demo Company")
OUTSIDE_TOOL = re.compile(r"power automate|zapier|webhook|JSON|contentBase64|http request", re.I)
LOG_ONLY_CATCH = re.compile(r"catch\s*(?:\([^)]*\))?\s*\{\s*console\.(?:log|error)\([^;{}]*\);?\s*\}")


def check(snapshot: dict) -> list[Finding]:
    found: list[Finding] = []
    for layer in snapshot.get("layers", []):
        missing = sorted(set(layer.get("server", [])) - set(layer.get("client", [])))
        if missing:
            found.append(Finding("LAYER_MISMATCH", f"{layer.get('what', 'a list')}: the server accepts {missing} but the app never sends them", where=str(layer.get("what", ""))))
    artifact = snapshot.get("artifact")
    if artifact:
        expected, seen = artifact.get("expected", {}), artifact.get("found", {})
        for key, want in expected.items():
            if seen.get(key) != want:
                found.append(Finding("ARTIFACT_DRIFT", f"{artifact.get('name', 'the build')}: {key} is '{seen.get(key)}' but the deployed app has '{want}'", where=str(key)))
    for item in snapshot.get("parallel", []):
        bad = sorted({status for status in item.get("statuses", []) if isinstance(status, int) and status >= 500})
        if bad:
            found.append(Finding("PARALLEL_5XX", f"{item.get('route', '?')} answered {bad} when sent many times at once", where=str(item.get("route", ""))))
    for change in snapshot.get("data_changes", []):
        if str(change.get("answer")) != str(change.get("real")):
            found.append(Finding("COUNT_STALE", f"{change.get('what', 'a count')}: the data says {change.get('real')} but the answer says {change.get('answer')}", where=str(change.get("what", ""))))
    for script in snapshot.get("scripts", []):
        text, name = str(script.get("text", "")), str(script.get("name", "a script"))
        for word in script.get("demo_words", DEMO_WORDS):
            if word.lower() in text.lower():
                found.append(Finding("DEMO_IDENTIFIER_IN_TEST", f"{name} depends on the demo data '{word}'", where=name))
        if LOG_ONLY_CATCH.search(text):
            found.append(Finding("SILENT_FAILURE_IN_TEST", f"{name} catches an error and only prints it, so a crash can look like a pass", where=name))
    for screen in snapshot.get("screens", []):
        hit = OUTSIDE_TOOL.search(str(screen.get("text", "")))
        if hit:
            found.append(Finding("NEEDS_OUTSIDE_TOOL", f"{screen.get('name', 'a screen')} tells the user to use an outside tool ('{hit.group(0)}') for something the product should do itself", where=str(screen.get("name", ""))))
    for item in snapshot.get("calculations", []):
        answer, name = str(item.get("answer", "")), str(item.get("question", "a question"))[:80]
        missing = [x for x in item.get("expected", []) if str(x) not in answer]
        if missing:
            found.append(Finding("CALC_NOT_DONE", f"'{name}': the answer does not hold the computed totals {missing} (raw rows or a refusal instead)", where=name))
        if item.get("chart_asked") and not item.get("chart"):
            found.append(Finding("CHART_MISSING", f"'{name}': a chart was asked for but none came back", where=name))
    return found
