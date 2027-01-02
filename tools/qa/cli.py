"""`akhil qa` command line: recall, mutation test, snapshot checks, QA runs, fixer and nightly."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

try:
    from .checks import run_all
    from .corpus import DATA_DIR, load_corpus
    from . import fixloop, logs, mutation, nightly, pipeline, recall
except ImportError:  # pragma: no cover
    from checks import run_all
    from corpus import DATA_DIR, load_corpus
    import fixloop, logs, mutation, nightly, pipeline, recall


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="akhil qa", description="Check screens the way the human tester did.")
    parser.add_argument("product", nargs="?", help="product name (genbi, procureiq); filters the corpus")
    parser.add_argument("--recall", action="store_true", help="replay every past human-found bug and print the recall score")
    parser.add_argument("--mutate", action="store_true", help="plant faults in a clean screen and check that they are noticed")
    parser.add_argument("--check", metavar="SNAPSHOT.json", help="run every check on one screen snapshot")
    parser.add_argument("--list", action="store_true", help="list the bug corpus")
    parser.add_argument("--run", action="store_true", help="run the checks on a folder of snapshots and write a report")
    parser.add_argument("--snapshots", metavar="DIR", help="folder of screen snapshots collected from the app")
    parser.add_argument("--agents", action="store_true", help="also run the tester and reviewer agents (uses account quota)")
    parser.add_argument("--role", action="append", help="limit a run to these roles (repeatable)")
    parser.add_argument("--out", metavar="DIR", help="where to write the report")
    parser.add_argument("--fix", action="store_true", help="after a run, try to fix each error finding on a throwaway branch")
    parser.add_argument("--repo", metavar="DIR", help="git repository holding the product source (for --fix)")
    parser.add_argument("--verify", metavar="COMMAND", help="command that must pass in the fix branch (for --fix)")
    parser.add_argument("--logs", action="store_true", help="read the VMs' container and system logs (read-only) and run the log checks")
    parser.add_argument("--since", default="24h", help="with --logs: how far back to read (default 24h)")
    parser.add_argument("--static", metavar="DIR", help="compare the server and the desktop app source (folder holding backend/ and desktop/) with no app running")
    parser.add_argument("--nightly", action="store_true", help="run the nightly checks if quota and the last run allow it")
    parser.add_argument("--force", action="store_true", help="with --nightly: run even when quota is unknown or high")
    return parser


def corpus_for(product: str | None) -> list[dict]:
    bugs = load_corpus()
    if not product:
        return bugs
    word = product.lower()
    return [bug for bug in bugs if word in bug["product"].lower().replace(" ", "")]


def layer_for(finding: dict) -> str:
    code = str(finding.get("skill", "")) + " " + str(finding.get("title", ""))
    if any(part in code for part in ("CLICK_", "SELECTOR_", "ALIGN_", "OVERLAP", "TEXT_", "BLANK_")):
        return "stack_react"
    if any(part in code for part in ("LOG_", "DATE_", "SUM_", "NEGATIVE_")):
        return "stack_data"
    if any(part in code for part in ("PROCESS_", "RETRY_", "SLOW", "DESTRUCTIVE_", "NOT_RECOVERABLE")):
        return "stack_ops"
    return "stack_node_api"


def verify_with(command: str):
    def verify(worktree: Path) -> tuple[bool, str]:
        env = dict(os.environ, PYTHONIOENCODING="utf-8")  # tick marks and accents must not crash a Windows pipe
        done = subprocess.run(command, cwd=worktree, shell=True, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1800, env=env)
        return done.returncode == 0, (done.stdout + done.stderr)[-600:]
    return verify


def fix_findings(args, report) -> int:
    if not (args.repo and args.verify):
        print("--fix needs --repo (the product source) and --verify (a command that must pass).", file=sys.stderr)
        return 2
    from .dispatch import make_dispatcher
    dispatcher = make_dispatcher()
    failures = 0
    for finding in [item for item in report.findings if item.get("severity", "error") == "error"]:
        result = fixloop.run_fix(Path(args.repo), finding, dispatcher, verify_with(args.verify), layer_for(finding), report.agents.get("tester"))
        status = f"fixed on branch {result.branch}" if result.ok else "not fixed after " + str(result.attempts) + " attempt(s)"
        print(f"{finding['id']}: {status}")
        for note in result.notes:
            print(f"    {note}")
        failures += 0 if result.ok else 1
    return 1 if failures else 0


def main(argv: list[str]) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.nightly:
            return nightly.run_all(args.product, args.force, logs=True)
        if args.logs:
            from .spec import load_product
            findings, notes = logs.check_vm_logs(load_product(args.product or "genbi"), args.since)
            for note in notes:
                print("note:", note)
            for item in findings:
                print(f"{item['severity'].upper():5} {item['label']}: {item['code']} [{item['where'][:90]}] {item['message']}")
            print(f"{len(findings)} finding(s) in the last {args.since}.")
            return 1 if any(item["severity"] == "error" for item in findings) or notes else 0
        if args.static:
            from . import static_checks
            findings = run_all(static_checks.genbi_snapshot(Path(args.static)))
            for item in findings:
                print(item.line())
            print(f"{len(findings)} finding(s).")
            return 1 if any(item.severity == "error" for item in findings) else 0
        if args.check:
            snapshot = json.loads(Path(args.check).read_text(encoding="utf-8"))
            findings = run_all(snapshot)
            for item in findings:
                print(item.line())
            print(f"{len(findings)} finding(s).")
            return 1 if any(item.severity == "error" for item in findings) else 0
        if args.mutate:
            text, perfect = mutation.report(*mutation.run_mutations())
            print(text)
            return 0 if perfect else 1
        if args.run:
            if not args.product or not args.snapshots:
                print("--run needs a product and --snapshots DIR. Live collection from the real apps is not wired yet.", file=sys.stderr)
                return 2
            dispatcher = None
            if args.agents:
                from .dispatch import make_dispatcher
                dispatcher = make_dispatcher()
            report = pipeline.run_pipeline(
                args.product, Path(args.snapshots), dispatcher, args.agents, args.role,
                Path(args.out) if args.out else None,
            )
            print(f"Verdict: {report.verdict}. {len(report.findings)} finding(s); {len(report.missing)} flow(s) not covered.")
            print(f"Report: {report.path}")
            code = 0 if report.verdict == "PASS" else 1
            if args.fix and report.findings:
                code = fix_findings(args, report) or code
            return code
        bugs = corpus_for(args.product)
        if args.list:
            for bug in bugs:
                print(f"{bug['id']}  {bug['date']}  {bug['product']:<20} {bug['category']:<26} {bug['symptom'][:60]}")
            print(f"{len(bugs)} bug(s) in {DATA_DIR / 'corpus'}")
            return 0
        text, perfect = recall.report(recall.score(bugs))
        print(text)
        return 0 if perfect else 1
    except (OSError, ValueError) as exc:
        print(f"akhil qa: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
