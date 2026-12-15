"""Which files the fixer may not change. Used by the fixer hook and re-checked by the fix loop."""

from __future__ import annotations

from pathlib import Path

PROTECTED_PREFIXES = (
    "qa-data/spec/",
    "qa-data/corpus/",
    "tools/qa/checks/",
    "tools/qa/hooks/",
    "tools/qa/protect.py",
    ".git/",
)
TEST_SUFFIXES = (".spec.ts", ".spec.tsx", ".spec.js", ".test.ts", ".test.tsx", ".test.js", "_test.py")


def relative(path: str | Path, root: str | Path) -> str:
    candidate = Path(path)
    if candidate.is_absolute():
        try:
            return candidate.resolve().relative_to(Path(root).resolve()).as_posix()
        except (ValueError, OSError):
            return candidate.as_posix()
    return candidate.as_posix().removeprefix("./")


def is_test_path(rel: str) -> bool:
    parts = rel.lower().split("/")
    name = parts[-1]
    return name.startswith("test_") or name.endswith(TEST_SUFFIXES) or any(part in ("test", "tests", "__tests__") for part in parts[:-1])


def is_protected_dir(rel: str) -> bool:
    return any(rel == prefix.rstrip("/") or rel.startswith(prefix) for prefix in PROTECTED_PREFIXES)


def check_edit(path: str | Path, root: str | Path) -> tuple[bool, str]:
    """Return (allowed, reason). New test files are allowed; existing tests and protected folders are not."""
    rel = relative(path, root)
    if is_protected_dir(rel):
        return False, f"{rel} is protected: the fixer may not change the spec, corpus, checks or hooks."
    if is_test_path(rel) and (Path(root) / rel).exists():
        return False, f"{rel} is an existing test: add a new test file instead of editing it."
    return True, ""
