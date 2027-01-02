"""Supervised code change: two AIs build and cross-check, AKHIL says PASS or FAIL, and a wrong call becomes a rule.

One attempt:
  1. Claude fixes the code.                 2. Codex writes the tests.
  3. AKHIL measures: do the tests pass, and do the new tests fail on the old code?
  4. Codex reviews Claude's diff.           5. Claude reviews Codex's tests.
  6. AKHIL gives PASS or FAIL and one line why.

Nobody sees the whole chat. The reviewers get the goal, the rules, one diff and the measured facts. AKHIL's verdict call is
a Claude call with no tools and no MCP servers, so it has nothing to browse or run. Work happens in a git worktree on its own
branch, so the user's checkout is never touched.

When a separate check (the --check command, which no agent sees) disagrees with AKHIL's verdict, or a person says
"akhil review wrong ...", AKHIL writes a new rule or tightens an existing one in code_review_rules.md.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

try:
    from . import ai_router, akhil
    from .qa import protect
except ImportError:  # Direct execution as tools/review.py.
    import ai_router
    import akhil
    from qa import protect

RULES_FILE = Path(os.environ.get("AKHIL_RULES_FILE") or Path(__file__).resolve().parent / "qa" / "skills" / "code_review_rules.md")
MAX_ATTEMPTS = 3
MAX_RULES = 12
FENCE = re.compile(r"```json\s*(.*?)```", re.DOTALL | re.IGNORECASE)
CLAUDE_FAMILY = ("claudeA", "claudeB")
NO_TOOLS = ["--tools", "", "--strict-mcp-config", "--disable-slash-commands"]


@dataclass
class Output:
    agent: str
    ok: bool
    text: str
    tokens: int = 0


# (role, family, prompt, cwd) -> Output. Roles: fixer, tester (may edit), reviewer, supervisor (read only, no tools).
Runner = Callable[[str, str, str, Path], Output]


def say(text: str = "") -> None:
    print(text, flush=True)


def banner(text: str) -> None:
    say("\n" + "=" * 48 + f"\n{text}\n" + "=" * 48)


def short(text: str, limit: int) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[: limit - 4] + " ..."


def pick(state: dict, family: str) -> str:
    """The least-used signed-in account of one family. Never falls back to the other family."""
    names = ["codex"] if family == "codex" else list(CLAUDE_FAMILY)
    ready = [name for name in names if ai_router.available(name)]
    if not ready:
        raise RuntimeError(f"No signed-in {family} account: a cross-review needs both Claude and Codex.")
    return akhil.select_agent(state, ready)


def default_runner(state: dict) -> Runner:
    def run(role: str, family: str, prompt: str, cwd: Path) -> Output:
        agent = pick(state, family)
        editing = role in ("fixer", "tester")
        if agent == "codex":
            extra, sandbox, permission = [], ("workspace-write" if editing else "read-only"), None
        elif editing:
            extra, sandbox, permission = ["--allowedTools", "Bash(python:*)"], None, "acceptEdits"
        else:
            extra, sandbox, permission = list(NO_TOOLS), None, None
        ok, _session, tokens, text = ai_router.run_agent(
            agent, prompt, None, cwd=cwd, extra_args=extra, sandbox=sandbox, permission_mode=permission, show_progress=False
        )
        state["runs"].append({"at": akhil.now_utc().isoformat(), "agent": agent, "tokens": tokens or 0, "measured": tokens is not None})
        akhil.save_state(state)
        return Output(agent, ok, text, tokens or 0)

    return run


def last_json(text: str) -> dict:
    blocks = FENCE.findall(text or "")
    try:
        data = json.loads(blocks[-1] if blocks else text)
        return data if isinstance(data, dict) else {}
    except ValueError:
        return {}


def git(repo: Path, *args: str) -> str:
    done = subprocess.run(["git", "-c", "user.name=AKHIL", "-c", "user.email=akhil@localhost", *args],
                          cwd=repo, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return done.stdout + done.stderr


def run_command(command: str, cwd: Path) -> tuple[bool, str]:
    done = subprocess.run(command, cwd=cwd, shell=True, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1800)
    return done.returncode == 0, (done.stdout + done.stderr).strip()


def detect_test_command(repo: Path) -> str:
    if (repo / "package.json").exists():
        return "npm test --silent"
    if (repo / "tests" / "__init__.py").exists():
        return "python -m unittest discover -s tests -t ."
    return "python -m pytest -q"


def last_line(text: str) -> str:
    lines = [line for line in text.splitlines() if line.strip()]
    return lines[-1] if lines else ""


def load_rules() -> list[str]:
    return [line for line in RULES_FILE.read_text(encoding="utf-8").splitlines() if re.match(r"\d+\.", line)]


def new_tests_fail_on_old_code(repo: Path, base: str, worktree: Path, test_cmd: str) -> str:
    """Measured, not claimed: copy the new test files onto the untouched base commit and run them there."""
    added = [p for p in git(worktree, "diff", "--name-only", "--diff-filter=A", base, "HEAD").split() if protect.is_test_path(p)]
    if not added:
        return "no new test file was added"
    old = Path(tempfile.mkdtemp(prefix="akhil-old-"))
    old.rmdir()
    git(repo, "worktree", "add", "--detach", str(old), base)
    try:
        for rel in added:
            target = old / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes((worktree / rel).read_bytes())
        ok, out = run_command(test_cmd, old)
        return "no: the new tests also pass on the old code" if ok else f"yes: they fail on the old code ({short(last_line(out), 60)})"
    finally:
        git(repo, "worktree", "remove", "--force", str(old))


REPORT = '```json\n{"verdict": "approve" or "changes", "issues": ["..."]}\n```'


def attempt(run: Runner, repo: Path, worktree: Path, base: str, goal: str, rules: str, test_cmd: str, notes: list[str], number: int) -> dict:
    git(worktree, "reset", "--hard", "-q", base)
    git(worktree, "clean", "-fdq")
    retry = "\n\nWhat the reviewers found last time:\n" + "\n".join(f"- {note}" for note in notes) if notes else ""

    banner(f"ATTEMPT {number}/{MAX_ATTEMPTS}  1. Claude fixes the code")
    note = run("fixer", "claude", f"GOAL: {goal}\n\nEdit source files only, not tests. Make the smallest correct change. Work only in this folder. "
               f"When done, say in 2 sentences what you changed.{retry}", worktree)
    say(short(note.text, 260))
    git(worktree, "add", "-A")
    git(worktree, "commit", "-qm", "fix", "--allow-empty")

    banner(f"ATTEMPT {number}  2. Codex writes the tests")
    note = run("tester", "codex", f"GOAL: {goal}\n\nWrite NEW test files for this goal covering the main case and likely edge cases. Do not edit any "
               f"source file or existing test. Run them with: {test_cmd}. Say in 2 sentences what you tested.{retry}", worktree)
    say(short(note.text, 260))
    git(worktree, "add", "-A")
    git(worktree, "commit", "-qm", "tests", "--allow-empty")
    fix_diff = git(worktree, "show", "HEAD~1", "--format=", "--", ".")
    test_diff = git(worktree, "show", "HEAD", "--format=", "--", ".")

    passed, out = run_command(test_cmd, worktree)
    before = new_tests_fail_on_old_code(repo, base, worktree, test_cmd)
    facts = (f"MEASURED BY AKHIL (not claimed by the authors):\n- test run on the new code: {'PASS' if passed else 'FAIL'} ({short(last_line(out), 80)})\n"
             f"- do the new tests fail on the old code? {before}\n- files changed by the fix: "
             f"{', '.join(git(worktree, 'show', 'HEAD~1', '--name-only', '--format=').split()) or 'none'}")
    banner(f"ATTEMPT {number}  measured")
    say(facts.split("\n", 1)[1])

    def review(label: str, family: str, who: str, what: str, diff: str) -> dict:
        banner(f"ATTEMPT {number}  {label}")
        result = last_json(run("reviewer", family, f"You review another AI's work. Use only what is below.\n\nGOAL: {goal}\n\nRULES:\n{rules}\n\n{facts}\n\n"
                               f"{what}:\n{diff}\n\nThe facts above are measured; do not ask for a run that is already shown. Reject only for a concrete "
                               f"problem you can point to. End with one fenced json block: {REPORT}", worktree).text)
        say(f"{who}: {str(result.get('verdict', '?')).upper()}")
        for issue in result.get("issues", [])[:2]:
            say(f"  - {short(issue, 120)}")
        return result

    first = review("3. Codex reviews Claude's change", "codex", "Codex", "THE DIFF", fix_diff)
    second = review("4. Claude reviews Codex's tests", "claude", "Claude", "THE NEW TESTS", test_diff)

    banner(f"ATTEMPT {number}  5. AKHIL's verdict")
    answer = last_json(run("supervisor", "claude", f"You are AKHIL, a supervisor of two AI coders. You have no tools and no internet. You see only the goal, "
                           f"the rules, the diffs, the facts AKHIL measured, and two reviews.\n\nGOAL: {goal}\n\nRULES:\n{rules}\n\n{facts}\n\n"
                           f"CODE DIFF:\n{fix_diff}\n\nTEST DIFF:\n{test_diff}\n\nREVIEW OF THE CODE: {json.dumps(first)}\n\nREVIEW OF THE TESTS: {json.dumps(second)}\n\n"
                           f"Say PASS if the goal is met and the rules are kept. Say FAIL only for a concrete problem. Evidence that the measured facts already "
                           f"give is never a reason to FAIL. End with one fenced json block: "
                           f'```json\n{{"verdict": "PASS" or "FAIL", "why": "one short sentence"}}\n```', worktree).text)
    verdict = str(answer.get("verdict", "FAIL")).upper()
    verdict = verdict if verdict in ("PASS", "FAIL") else "FAIL"
    why = str(answer.get("why") or "no reason given")
    say(f"{verdict}: {short(why, 200)}")
    issues = [str(i) for r in (first, second) for i in r.get("issues", [])][:4]
    return {"verdict": verdict, "why": why, "issues": issues, "fix_diff": fix_diff, "test_diff": test_diff}


def learn(run: Runner, repo: Path, accepted: bool, final: dict, evidence: str) -> dict | None:
    """AKHIL was shown to be wrong: add one general rule, or tighten one, in the rules file."""
    rules = RULES_FILE.read_text(encoding="utf-8")
    how = "you PASSED the work but it is wrong" if accepted else "you FAILED the work but it is right"
    must_tighten = "The rule list is full: you MUST tighten an existing rule." if len(load_rules()) >= MAX_RULES else ""
    text = run("supervisor", "claude", f"You are AKHIL. You were wrong: {how}.\n\nEVIDENCE:\n{evidence}\n\nYOUR REASON: {final.get('why')}\n\n"
               f"THE DIFF:\n{final.get('fix_diff', '')[:3000]}\n\nCURRENT RULES:\n{rules}\n\n{must_tighten}\nWrite ONE general rule (no names from this task, under 300 "
               f"characters) or tighten ONE existing rule so this is caught next time. End with one fenced json block: "
               f'```json\n{{"action": "add" or "tighten", "rule_number": null or the number, "text": "the full rule sentence"}}\n```', repo).text
    data = last_json(text)
    rule = str(data.get("text") or "").strip()
    if not rule:
        return None
    lines = rules.rstrip("\n").split("\n")
    before = None
    wanted = data.get("rule_number")
    if data.get("action") == "tighten" or must_tighten:
        for index, line in enumerate(lines):
            if wanted and line.startswith(f"{wanted}."):
                before, lines[index] = line, f"{wanted}. {rule}"
    if before is None:
        if len(load_rules()) >= MAX_RULES:
            return None
        wanted = 1 + max([int(m.group(1)) for line in lines if (m := re.match(r"(\d+)\.", line))] or [0])
        lines.append(f"{wanted}. {rule}")
    RULES_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {"action": "tighten" if before else "add", "rule_number": wanted, "before": before, "after": f"{wanted}. {rule}"}


def supervise(goal: str, repo: Path, test_cmd: str | None = None, check: str | None = None, runner: Runner | None = None) -> dict:
    repo = repo.resolve()
    if not (repo / ".git").exists():
        raise RuntimeError("akhil review needs a git repository, so the work can happen on its own branch.")
    state = akhil.load_state()
    run = runner or default_runner(state)
    test_cmd = test_cmd or detect_test_command(repo)
    rules = RULES_FILE.read_text(encoding="utf-8")
    base = git(repo, "rev-parse", "HEAD").strip()
    branch = f"akhil-review/{int(time.time())}"
    worktree = Path(tempfile.mkdtemp(prefix="akhil-review-"))
    worktree.rmdir()
    git(repo, "worktree", "add", "-b", branch, str(worktree), base)

    banner("AKHIL  (supervising Claude and Codex)")
    say(f"Task:  {goal}")
    say(f"Rules in force: {len(load_rules())}")
    notes: list[str] = []
    final: dict = {}
    number = 0
    try:
        for number in range(1, MAX_ATTEMPTS + 1):
            final = attempt(run, repo, worktree, base, goal, rules, test_cmd, notes, number)
            if final["verdict"] == "PASS":
                break
            notes = [final["why"]] + final["issues"]
        accepted = final["verdict"] == "PASS"
        outcome = {"goal": goal, "accepted": accepted, "why": final["why"], "attempts": number, "branch": branch,
                   "checked": False, "check_passed": None, "rule_change": None}
        if check:
            ok, out = run_command(check, worktree)
            outcome.update(checked=True, check_passed=ok)
            banner("INDEPENDENT CHECK (no agent saw it)")
            say(("PASS" if ok else "FAIL") + ": " + short(last_line(out), 100))
            if ok != accepted:
                banner("AKHIL WAS WRONG: updating the rules")
                change = learn(run, repo, accepted, final, f"An independent check {'passed' if ok else 'failed'}:\n{out[-800:]}")
                outcome["rule_change"] = change
                if change:
                    say(f"{change['action'].upper()} rule {change['rule_number']}")
                    if change["before"]:
                        say(f"BEFORE: {change['before']}")
                    say(f"AFTER:  {change['after']}")
            else:
                banner("AKHIL WAS RIGHT: no rule change")
        banner(("PASS" if accepted else "FAIL") + f" after {number} attempt(s)")
        say(f"Work is on branch {branch} (your checkout is untouched).")
    finally:
        git(repo, "worktree", "remove", "--force", str(worktree))
    (akhil.STATE_DIR).mkdir(parents=True, exist_ok=True)
    (akhil.STATE_DIR / "review_last.json").write_text(json.dumps({**outcome, "fix_diff": final.get("fix_diff", "")[:6000]}, indent=2), encoding="utf-8")
    return outcome


def mark_wrong(what: str, runner: Runner | None = None) -> dict | None:
    """A person says the last verdict was wrong: turn that into a rule."""
    path = akhil.STATE_DIR / "review_last.json"
    if not path.exists():
        raise RuntimeError("There is no earlier review to mark as wrong.")
    last = json.loads(path.read_text(encoding="utf-8"))
    run = runner or default_runner(akhil.load_state())
    change = learn(run, Path.cwd(), bool(last.get("accepted")), {"why": last.get("why"), "fix_diff": last.get("fix_diff", "")}, f"A person said: {what}")
    if change:
        say(f"{change['action'].upper()} rule {change['rule_number']}")
        if change["before"]:
            say(f"BEFORE: {change['before']}")
        say(f"AFTER:  {change['after']}")
    else:
        say("No rule was changed.")
    return change


def main(argv: list[str]) -> int:
    try:
        if argv and argv[0] == "wrong":
            mark_wrong(" ".join(argv[1:]) or "the verdict was wrong")
            return 0
        goal, repo, test_cmd, check = [], Path.cwd(), None, None
        items = iter(argv)
        for item in items:
            if item == "--repo":
                repo = Path(next(items))
            elif item == "--test":
                test_cmd = next(items)
            elif item == "--check":
                check = next(items)
            else:
                goal.append(item)
        if not goal:
            print('Usage: akhil review "goal" [--repo DIR] [--test CMD] [--check CMD]  |  akhil review wrong "what was wrong"', file=sys.stderr)
            return 2
        return 0 if supervise(" ".join(goal), repo, test_cmd, check)["accepted"] else 1
    except (RuntimeError, OSError, StopIteration) as exc:
        print(f"AKHIL review: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
