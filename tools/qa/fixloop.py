"""Fixer loop: one finding, one throwaway branch, at most three attempts, protected files, a new test required."""

from __future__ import annotations

import re
import subprocess
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

try:
    from . import protect, protocol
    from .dispatch import Dispatcher
except ImportError:  # pragma: no cover
    import protect
    import protocol
    from dispatch import Dispatcher

FIXER_PREFIX = "qa-fix/"
MAX_ATTEMPTS = 3
Verify = Callable[[Path], "tuple[bool, str]"]


@dataclass
class FixResult:
    ok: bool
    branch: str = ""
    attempts: int = 0
    notes: list[str] = field(default_factory=list)
    agent: str = ""


def is_fixer_branch(name: str) -> bool:
    """CI and the loop use this so the fixer's own branches never start another fix."""
    return name.startswith(FIXER_PREFIX)


def git(args: list[str], cwd: Path) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=False)


def changed_paths(worktree: Path) -> list[tuple[str, str]]:
    """(status, path) for every change in the worktree; status is 'new' for untracked or added files."""
    out = git(["status", "--porcelain", "-uall"], worktree).stdout.splitlines()
    result = []
    for line in out:
        code, path = line[:2], line[3:].strip().strip('"')
        if " -> " in path:
            path = path.split(" -> ", 1)[1]
        result.append(("new" if code in ("??", "A ", "AM") else "changed", path))
    return result


def enforce(worktree: Path) -> tuple[list[str], int]:
    """Revert forbidden edits. Returns (violations, number of new test files kept)."""
    violations, new_tests = [], 0
    for status, rel in changed_paths(worktree):
        if protect.is_protected_dir(rel) or (status == "changed" and protect.is_test_path(rel)):
            violations.append(rel)
            if status == "new":
                (worktree / rel).unlink(missing_ok=True)
            else:
                git(["checkout", "HEAD", "--", rel], worktree)
        elif status == "new" and protect.is_test_path(rel):
            new_tests += 1
    return violations, new_tests


def slug(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "-", text).strip("-").lower()[:40] or "finding"


def run_fix(
    repo: Path,
    finding: dict,
    dispatcher: Dispatcher,
    verify: Verify,
    layer_skill: str = "stack_node_api",
    tester_agent: str | None = None,
    attempts: int = MAX_ATTEMPTS,
    base: str = "HEAD",
    work_root: Path | None = None,
) -> FixResult:
    branch = f"{FIXER_PREFIX}{slug(str(finding.get('id', 'f')))}-{time.strftime('%H%M%S')}"
    worktree = Path(tempfile.mkdtemp(prefix="akhil-fix-", dir=work_root))
    worktree.rmdir()
    made = git(["worktree", "add", "-b", branch, str(worktree), base], repo)
    if made.returncode != 0:
        return FixResult(False, "", 0, [f"could not create a worktree: {made.stderr.strip()[:200]}"])
    result = FixResult(False, branch)
    try:
        for number in range(1, attempts + 1):
            result.attempts = number
            run = dispatcher("fixer", protocol.fixer_prompt(finding, layer_skill, result.notes), worktree, [tester_agent] if tester_agent else None)
            result.agent = run.agent
            if not run.ok:
                result.notes.append(f"attempt {number}: the fixer agent failed to run")
                continue
            violations, new_tests = enforce(worktree)
            if violations:
                result.notes.append(f"attempt {number}: edits to protected files were reverted: {', '.join(violations)}")
            if not [1 for status, _ in changed_paths(worktree) if status]:
                result.notes.append(f"attempt {number}: no change was made")
                continue
            if new_tests == 0:
                result.notes.append(f"attempt {number}: no new regression test file was added")
                continue
            ok, output = verify(worktree)
            if not ok:
                result.notes.append(f"attempt {number}: verification failed: {output[:400]}")
                continue
            git(["add", "-A"], worktree)
            message = f"QA fix for {finding.get('id', 'finding')}: {str(finding.get('title', ''))[:60]}\n\nCo-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
            committed = git(["-c", "user.name=AKHIL QA", "-c", "user.email=qa@akhil.invalid", "commit", "-q", "-m", message], worktree)
            if committed.returncode != 0:
                result.notes.append(f"attempt {number}: commit failed: {committed.stderr.strip()[:200]}")
                continue
            result.ok = True
            return result
        return result
    finally:
        git(["worktree", "remove", "--force", str(worktree)], repo)
        if not result.ok:
            git(["branch", "-D", branch], repo)
