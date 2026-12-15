"""Mutation test of the checks: plant one fault in a clean screen and see whether the checks notice."""

from __future__ import annotations

import copy
from dataclasses import dataclass

try:
    from .checks import run_all
except ImportError:  # pragma: no cover
    from checks import run_all

CLEAN = {
    "screen": "Insights", "role": "ceo", "expect_content": True,
    "text": "Total Actual by Department. Likely range 3,10,000 to 3,80,000. Typical error about 8%.",
    "labels": ["1.73 Lakhs", "86.5 Thousands"],
    "answers": [{"question": "list employees", "text": "Rahul Mehta and Priya Nair", "count": 2, "names": ["Rahul Mehta", "Priya Nair"], "citations": [{"file": "org.xlsx", "exists": True}]}],
    "clicks": [{"target": "bar 1", "requests": 1}],
    "selectors": [{"control": "What if", "before": "3,46,000", "after": "3,11,400"}],
    "elements": [{"name": "a", "x": 0, "y": 0, "w": 100, "h": 20, "kind": "text"}, {"name": "b", "x": 0, "y": 40, "w": 100, "h": 20, "kind": "button"}],
    "align_groups": [{"label": "row", "tolerance": 6, "elements": [{"y": 10, "h": 30}, {"y": 11, "h": 29}]}],
    "controls": [{"name": "Disconnect", "destructive": True, "confirmation": True, "recoverable_by_non_owner": True}],
    "inputs": [{"field": "Role", "value": "abc", "accepted": False, "should_reject": True}],
    "lists": [{"name": "Assign to", "items": ["a"], "expected_nonempty": True}],
    "network": [{"url": "/api/x", "status": 200}], "console": [],
    "tables": [{"name": "t", "parts": [1, 2, 3], "total": 6}],
    "hierarchy_views": {"same_for_all": True, "nodes": {"ceo": ["a", "b"], "hr": ["b", "a"]}},
    "server_logs": [],
}


def _set(path, value):
    def apply(snapshot):
        target = snapshot
        for key in path[:-1]:
            target = target[key]
        target[path[-1]] = value
    return apply


def _append(path, value):
    def apply(snapshot):
        target = snapshot
        for key in path:
            target = target[key]
        target.append(value)
    return apply


MUTATIONS = [
    ("bare unit label", _append(["labels"], "86.5T"), "TEXT_BARE_UNIT"),
    ("placeholder text", _set(["text"], "Total: undefined"), "TEXT_PLACEHOLDER"),
    ("joined words", _set(["text"], "Asha RaoCEO"), "TEXT_JOINED_WORDS"),
    ("impossible date", _set(["text"], "Due 07-07-202778"), "TEXT_IMPOSSIBLE_DATE"),
    ("equal range ends", _set(["text"], "range 5,00,000 to 5,00,000"), "RANGE_IDENTICAL"),
    ("error about zero", _set(["text"], "Typical error about 0."), "ERROR_ABOUT_ZERO"),
    ("count without names", _set(["answers", 0, "names"], []), "COUNT_NAMES_MISMATCH"),
    ("invented citation", _set(["answers", 0, "citations", 0, "exists"], False), "CITATION_MISSING"),
    ("dead click", _set(["clicks", 0], {"target": "bar 1"}), "CLICK_NO_EFFECT"),
    ("stale selector", _set(["selectors", 0, "after"], "3,46,000"), "SELECTOR_STALE"),
    ("misaligned row", _set(["align_groups", 0, "elements", 1, "y"], 60), "ALIGN_OFF"),
    ("overlap", _set(["elements", 1, "y"], 5), "OVERLAP"),
    ("no confirmation", _set(["controls", 0, "confirmation"], False), "DESTRUCTIVE_NO_CONFIRM"),
    ("junk accepted", _set(["inputs", 0, "accepted"], True), "JUNK_ACCEPTED"),
    ("empty list", _set(["lists", 0, "items"], []), "EMPTY_LIST"),
    ("server error", _set(["network", 0, "status"], 500), "NETWORK_ERROR"),
    ("console error", _append(["console"], "TypeError: x is undefined"), "CONSOLE_ERROR"),
    ("sum mismatch", _set(["tables", 0, "total"], 9), "SUM_MISMATCH"),
    ("roles disagree", _set(["hierarchy_views", "nodes", "hr"], ["a"]), "VIEWS_DIFFER"),
    ("blank screen", _set(["text"], ""), "BLANK_SCREEN"),
    ("mixed digit grouping", _set(["text"], "Total 1,87,90,517 and 18,790,517"), "NUMBER_STYLE_MIXED"),
    ("refusal inconsistent", _set(["variants"], [{"question": "a", "refused": True}, {"question": "b", "facts": ["6"]}]), "REFUSAL_INCONSISTENT"),
    ("internal code", _set(["text"], "Priya Nair EMP002"), "TEXT_INTERNAL_CODE"),
    ("guide step missing", _set(["guide_steps"], [{"expects": "Ask for changes", "found": False}]), "GUIDE_STEP_NOT_FOUND"),
    ("future alarm refused", _set(["alarms"], [{"set_for": "2026-11-13T10:46", "now": "2026-11-13T05:30", "rejected_as_past": True}]), "ALARM_FUTURE_REJECTED"),
    ("pop-up shows wrong time left", _set(["popup_alerts"], [{"fileName": "c.pdf", "minutes": 400, "urgency": "yellow", "heading": "Expires in 13 hours"}]), "POPUP_REMAINING_WRONG"),
    ("pop-up has wrong colour band", _set(["popup_alerts"], [{"fileName": "c.pdf", "minutes": 300, "urgency": "yellow", "heading": "Expires in 5 hours"}]), "POPUP_BAND_WRONG"),
    ("alert without pop-up", _set(["popup_alerts"], [{"fileName": "c.pdf", "minutes": 300, "urgency": "red", "heading": None}]), "POPUP_NOT_SHOWN"),
    ("log flood", _append(["server_logs"], {"source": "db", "line": "ERROR: duplicate key value", "count": 200}), "LOG_FLOOD"),
]


@dataclass
class MutationResult:
    name: str
    expected: str
    killed: bool


def run_mutations() -> tuple[bool, list[MutationResult]]:
    """Return (clean screen is quiet, one result per planted fault)."""
    base_quiet = run_all(copy.deepcopy(CLEAN)) == []
    results = []
    for name, apply, code in MUTATIONS:
        snapshot = copy.deepcopy(CLEAN)
        apply(snapshot)
        results.append(MutationResult(name, code, code in {item.code for item in run_all(snapshot)}))
    return base_quiet, results


def report(base_quiet: bool, results: list[MutationResult]) -> tuple[str, bool]:
    lines = [f"{'KILLED' if item.killed else 'SURVIVED':8} {item.name} (wanted {item.expected})" for item in results]
    killed = sum(item.killed for item in results)
    lines.append("")
    lines.append(f"Mutation score: {killed} of {len(results)} planted faults noticed. Clean screen quiet: {'yes' if base_quiet else 'NO'}.")
    return "\n".join(lines), base_quiet and killed == len(results)
