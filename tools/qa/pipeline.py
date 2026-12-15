"""One QA run: checks on every snapshot, then the tester and reviewer agents, then a report."""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field
from pathlib import Path

try:
    from . import protocol
    from .checks import run_all
    from .corpus import load_corpus
    from .dispatch import Dispatcher
    from .spec import load_flows, load_product
except ImportError:  # pragma: no cover
    import protocol
    from checks import run_all
    from corpus import load_corpus
    from dispatch import Dispatcher
    from spec import load_flows, load_product


def qa_dir() -> Path:
    return Path(os.environ.get("AKHIL_QA_DIR") or Path.home() / ".akhil" / "qa")


@dataclass
class Report:
    product: str
    run_id: str
    verdict: str
    findings: list[dict] = field(default_factory=list)
    covered: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    not_covered: list[str] = field(default_factory=list)
    agents: dict = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)
    path: Path | None = None


def load_snapshots(folder: Path) -> list[dict]:
    snapshots = []
    for path in sorted(folder.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            data.setdefault("_file", path.name)
            snapshots.append(data)
    return snapshots


def evidence_text(snapshots: list[dict]) -> str:
    lines = []
    for snap in snapshots:
        shots = ", ".join(str(item) for item in snap.get("screenshots", [])) or "no screenshot"
        lines.append(f"{snap.get('_file')}: flow {snap.get('flow', '?')}, role {snap.get('role', '?')}, screen {snap.get('screen', '?')}, {shots}")
    return "\n".join(lines) or "none"


def merge_hierarchies(snapshots: list[dict]) -> dict | None:
    """Combine the organisation chart seen by each role into one snapshot so the roles can be compared."""
    nodes = {}
    for snap in snapshots:
        for role, items in (snap.get("hierarchy_views") or {}).get("nodes", {}).items():
            nodes[snap.get("role") or role] = items
    if len(nodes) < 2:
        return None
    return {"flow": "F05", "role": "all roles", "screen": "Hierarchy", "hierarchy_views": {"same_for_all": True, "nodes": nodes}, "_file": "(merged from each role's F05 snapshot)"}


def check_snapshots(snapshots: list[dict]) -> list[dict]:
    records = []
    merged = merge_hierarchies(snapshots)
    if merged:
        snapshots = snapshots + [merged]
    for snap in snapshots:
        for item in run_all(snap):
            records.append({
                "id": f"C{len(records) + 1}", "source": "checks", "flow": snap.get("flow", ""), "role": snap.get("role", ""),
                "screen": snap.get("screen", ""), "skill": item.code, "severity": item.severity,
                "title": f"{item.code}: {item.message}", "steps": [f"Open {snap.get('screen', 'the screen')} as {snap.get('role', 'the role')}"],
                "expected": "no such problem", "actual": item.message, "evidence": snap.get("_file", ""),
            })
    return dedupe(records)


def dedupe(records: list[dict]) -> list[dict]:
    """One finding per kind and text, with the number of screens it was seen on (the sidebar repeats on every screen)."""
    groups: dict[tuple, list[dict]] = {}
    for item in records:
        groups.setdefault((item["skill"], item["title"]), []).append(item)
    merged = []
    for index, items in enumerate(groups.values(), 1):
        first = dict(items[0], id=f"C{index}")
        if len(items) > 1:
            where = sorted({f"{item['flow']}/{item['role']}" for item in items})
            first["actual"] = f"{first['actual']} (seen {len(items)} times, on {', '.join(where[:6])}{' and more' if len(where) > 6 else ''})"
        merged.append(first)
    return merged


def verdict_for(findings: list[dict], missing: list[str]) -> str:
    if any(item.get("severity", "error") == "error" for item in findings):
        return "FAIL"
    return "INCOMPLETE" if missing else "PASS"


def run_pipeline(
    product_name: str,
    snapshots_dir: Path,
    dispatcher: Dispatcher | None = None,
    use_agents: bool = False,
    roles: list[str] | None = None,
    out_root: Path | None = None,
    data_dir: Path | None = None,
    work_dir: Path | None = None,
) -> Report:
    product = load_product(product_name, data_dir)
    flows = load_flows(product_name, data_dir, roles)
    bugs = load_corpus((data_dir / "corpus") if data_dir else None)
    snapshots = load_snapshots(snapshots_dir)
    findings = check_snapshots(snapshots)
    covered = {f"{snap.get('flow')}/{snap.get('role')}" for snap in snapshots if snap.get("flow")}
    not_covered: list[str] = []
    agents: dict = {}
    notes: list[str] = []
    if use_agents:
        if dispatcher is None:
            raise ValueError("agents were requested but no dispatcher was given")
        evidence = evidence_text(snapshots)
        deterministic = "\n".join(f"- {item['title']} ({item['flow']}/{item['role']})" for item in findings)
        cwd = work_dir or snapshots_dir
        tester = dispatcher("tester", protocol.tester_prompt(product, flows, bugs, evidence, deterministic), cwd, None)
        agents["tester"] = tester.agent
        reports = []
        if tester.ok:
            try:
                reports.append(("tester", protocol.parse_report(tester.text)))
            except protocol.ReportError as exc:
                notes.append(f"tester report could not be read: {exc}")
        else:
            notes.append("the tester agent failed to run")
        first = reports[0][1] if reports else {"findings": [], "coverage": []}
        reviewer = dispatcher("reviewer", protocol.reviewer_prompt(product, flows, bugs, evidence, first), cwd, [tester.agent])
        agents["reviewer"] = reviewer.agent
        if reviewer.ok:
            try:
                reports.append(("reviewer", protocol.parse_report(reviewer.text)))
            except protocol.ReportError as exc:
                notes.append(f"reviewer report could not be read: {exc}")
        else:
            notes.append("the reviewer agent failed to run")
        for source, report in reports:
            for item in report["findings"]:
                item = dict(item, source=source, id=f"{source[0].upper()}{item['id']}")
                findings.append(item)
            for item in report["coverage"]:
                covered.add(f"{item.get('flow')}/{item.get('role')}")
            not_covered += report["not_covered"]
    required = [f"{flow['id']}/{flow['role']}" for flow in flows]
    missing = [item for item in required if item not in covered]
    run_id = time.strftime("%Y%m%d-%H%M%S")
    report = Report(product_name, run_id, verdict_for(findings, missing), findings, sorted(covered), missing, not_covered, agents, notes)
    report.path = write_report(report, flows, out_root or qa_dir() / "runs")
    return report


def write_report(report: Report, flows: list[dict], out_root: Path) -> Path:
    folder = out_root / f"{report.product}-{report.run_id}"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "findings.json").write_text(json.dumps(report.findings, indent=2, ensure_ascii=False), encoding="utf-8")
    lines = [f"# QA report: {report.product} ({report.run_id})", "", f"**Verdict: {report.verdict}**", ""]
    if report.agents:
        lines.append("Agents: " + ", ".join(f"{role} on {name}" for role, name in report.agents.items()))
    lines.append(f"Flows covered: {len(report.covered)}; not covered: {len(report.missing)}; findings: {len(report.findings)}")
    lines.append("")
    if report.verdict == "INCOMPLETE":
        lines += ["No bugs were found, but these flows were not covered, so this is not a pass:", ""]
        lines += [f"- {item}" for item in report.missing] + [""]
    for item in report.findings:
        lines += [
            f"## {item['id']} [{item.get('severity', 'error')}] {item['title']}",
            f"- Flow/role/screen: {item.get('flow', '')} / {item.get('role', '')} / {item.get('screen', '')}",
            "- Steps: " + "; ".join(item.get("steps", [])),
            f"- Expected: {item.get('expected', '')}",
            f"- Actual: {item.get('actual', '')}",
            f"- Screenshot or file: {item.get('evidence', '')}",
            "",
        ]
    if report.not_covered:
        lines += ["## Not checked", ""] + [f"- {item}" for item in report.not_covered] + [""]
    if report.notes:
        lines += ["## Notes", ""] + [f"- {item}" for item in report.notes] + [""]
    lines += ["## Coverage matrix", "", "| Flow | Role | Title | Covered |", "|---|---|---|---|"]
    for flow in flows:
        key = flow["id"] + "/" + flow["role"]
        answer = "yes" if key in report.covered else "NO"
        lines.append("| " + " | ".join([flow["id"], flow["role"], flow["title"], answer]) + " |")
    path = folder / "report.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path
