"""Prompts for the tester, reviewer and fixer, and reading the JSON report an agent returns."""

from __future__ import annotations

import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
FENCE = re.compile(r"```json\s*(.*?)```", re.DOTALL | re.IGNORECASE)
SKILL_FILES = ("stack_react", "stack_node_api", "stack_data", "stack_ops", "lessons_learned")
HUMAN_SKILLS = """\
- cold_start: new user on a clean machine, no help, no prior state.
- control_sweep: click every control including dangerous ones; destructive ones must ask first and be recoverable by a non-owner.
- guide_vs_screen: compare each step of the demo guide with the screen: text, numbers, layout.
- junk_input: bad names, impossible dates, fake emails, wrong file types: expect a clear message and no side effect.
- plausibility: numbers and dates that cannot be right (bare T or L, equal range ends, totals below parts).
- failure_and_retry: reuse, cancel, double click, back button, refresh in the middle.
- multi_app_and_role: apps opened together, two users, every role seeing the same shared facts.
- realistic_network: slow link, cold start, first byte time.
"""


class ReportError(ValueError):
    pass


def read_text(name: str) -> str:
    return (HERE / name).read_text(encoding="utf-8")


def skills_text() -> str:
    parts = [HUMAN_SKILLS]
    for name in SKILL_FILES:
        parts.append(read_text(f"skills/{name}.md"))
    return "\n\n".join(parts)


def known_bugs(bugs: list[dict], limit: int = 120) -> str:
    return "\n".join(f"- {bug['id']} ({bug['category']}): {bug['symptom']}" for bug in bugs[:limit])


def flows_text(flows: list[dict]) -> str:
    lines = []
    for flow in flows:
        lines.append(f"{flow['id']} [{flow['role']}] {flow['title']} (screen: {flow['screen']})")
        lines += [f"    step: {step}" for step in flow["steps"]]
        lines += [f"    expect: {item}" for item in flow["expect"]]
    return "\n".join(lines)


def tester_prompt(product: dict, flows: list[dict], bugs: list[dict], evidence: str, deterministic: str) -> str:
    return "\n\n".join([
        read_text("agents/tester.md"),
        f"PRODUCT: {product.get('name')} ({product.get('stack', '')})",
        "FLOWS:\n" + flows_text(flows),
        "KNOWN BUGS (look for the same kind of fault everywhere):\n" + known_bugs(bugs),
        "SKILLS:\n" + skills_text(),
        "EVIDENCE PROVIDED (snapshots and screenshots):\n" + evidence,
        "FINDINGS ALREADY MADE BY AUTOMATIC CHECKS:\n" + (deterministic or "none"),
    ])


def reviewer_prompt(product: dict, flows: list[dict], bugs: list[dict], evidence: str, tester_report: dict) -> str:
    covered = ", ".join(f"{item.get('flow')}/{item.get('role')}" for item in tester_report.get("coverage", [])) or "nothing listed"
    return "\n\n".join([
        read_text("agents/reviewer.md"),
        f"PRODUCT: {product.get('name')}",
        "FLOWS:\n" + flows_text(flows),
        "KNOWN BUGS:\n" + known_bugs(bugs),
        "SKILLS:\n" + skills_text(),
        "EVIDENCE PROVIDED:\n" + evidence,
        "TESTER REPORT:\n" + json.dumps(tester_report.get("findings", []), indent=1)[:6000],
        "TESTER COVERED: " + covered,
    ])


def fixer_prompt(finding: dict, layer_skill: str, notes: list[str]) -> str:
    retry = "\n\nPREVIOUS ATTEMPTS FAILED:\n" + "\n".join(f"- {note}" for note in notes) if notes else ""
    return "\n\n".join([
        read_text("agents/fixer.md"),
        "FINDING:\n" + json.dumps(finding, indent=1),
        "STACK SKILL FOR THIS LAYER:\n" + read_text(f"skills/{layer_skill}.md"),
        read_text("skills/stack_map.md"),
        "LESSONS FROM REAL PROBLEMS (keep the identity of the product unchanged, make one small change, add a regression test):\n" + read_text("skills/lessons_learned.md"),
    ]) + retry


def parse_report(text: str) -> dict:
    """Read the last fenced json block (or the whole text) and fill in missing keys."""
    blocks = FENCE.findall(text or "")
    candidate = blocks[-1] if blocks else (text or "")
    try:
        data = json.loads(candidate)
    except ValueError as exc:
        raise ReportError("the agent did not return a json report") from exc
    if not isinstance(data, dict) or not isinstance(data.get("findings", []), list):
        raise ReportError("the report has no findings list")
    findings = []
    for index, item in enumerate(data.get("findings", []), 1):
        if not isinstance(item, dict) or not item.get("title") or not item.get("actual"):
            raise ReportError(f"finding {index} needs a title and what actually happened")
        findings.append({
            "id": str(item.get("id") or f"A{index}"), "flow": item.get("flow", ""), "role": item.get("role", ""),
            "screen": item.get("screen", ""), "skill": item.get("skill", ""), "severity": item.get("severity", "error"),
            "title": item["title"], "steps": item.get("steps", []), "expected": item.get("expected", ""),
            "actual": item["actual"], "evidence": item.get("evidence", ""),
        })
    return {"findings": findings, "coverage": normalize_coverage(data.get("coverage", [])), "not_covered": [str(item) for item in data.get("not_covered", [])]}


def normalize_coverage(items) -> list[dict]:
    """Accept {"flow", "role"} objects and "F03/ceo" strings; ignore anything that does not name both a flow and a role."""
    result = []
    for item in items if isinstance(items, list) else []:
        if isinstance(item, str) and "/" in item:
            flow, role = item.split("/", 1)
            item = {"flow": flow.strip(), "role": role.strip()}
        if isinstance(item, dict) and item.get("flow") and item.get("role"):
            result.append({"flow": str(item["flow"]), "role": str(item["role"]), "skills": item.get("skills", [])})
    return result
