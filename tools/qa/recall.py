"""Recall score: how many past human-found bugs the checks catch, and whether they stay quiet on good screens."""

from __future__ import annotations

from dataclasses import dataclass, field

try:
    from .checks import run_all
    from .corpus import load_corpus
except ImportError:  # pragma: no cover
    from checks import run_all
    from corpus import load_corpus


@dataclass
class BugResult:
    bug_id: str
    symptom: str
    expected: list[str]
    found: list[str]
    caught: bool
    false_alarms: list[str] = field(default_factory=list)


def score(bugs: list[dict]) -> list[BugResult]:
    results = []
    for bug in bugs:
        found = sorted({item.code for item in run_all(bug["bad"])})
        noise = sorted({item.code for item in run_all(bug["good"])})
        results.append(BugResult(bug["id"], bug["symptom"], bug["expect"], found, set(bug["expect"]) <= set(found), noise))
    return results


def report(results: list[BugResult]) -> tuple[str, bool]:
    lines = []
    for item in results:
        mark = "CAUGHT" if item.caught else "MISSED"
        extra = f"  false alarm on the good screen: {', '.join(item.false_alarms)}" if item.false_alarms else ""
        lines.append(f"{mark:6} {item.bug_id}  {item.symptom[:70]}{extra}")
        if not item.caught:
            lines.append(f"       wanted {', '.join(item.expected)}; checks found {', '.join(item.found) or 'nothing'}")
    caught = sum(1 for item in results if item.caught)
    noisy = sum(1 for item in results if item.false_alarms)
    total = len(results)
    percent = 100 * caught / total if total else 0
    lines.append("")
    lines.append(f"Recall: {caught} of {total} past human-found bugs caught ({percent:.0f}%). Good screens with false alarms: {noisy}.")
    lines.append("This replays saved screen snapshots. It proves the checks recognise each symptom, not that today's app is free of it.")
    return "\n".join(lines), caught == total and noisy == 0
