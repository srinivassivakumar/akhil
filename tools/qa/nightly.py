"""Nightly run: decide from quota and the last run whether to go, then run the checks and write a note."""

from __future__ import annotations

import json
import time
from pathlib import Path

try:
    from . import mutation, recall
    from .corpus import load_corpus
    from .pipeline import qa_dir
except ImportError:  # pragma: no cover
    import mutation
    import recall
    from corpus import load_corpus
    from pipeline import qa_dir

QUOTA_LIMIT = 70.0  # do not start heavy work when every known account is at or above this percent


def decide(today: str, last_run: str | None, quotas: dict, force: bool = False, limit: float = QUOTA_LIMIT) -> tuple[bool, str]:
    if force:
        return True, "forced"
    if last_run == today:
        return False, "already ran today"
    known = [value for value in quotas.values() if value is not None]
    if not known:
        return False, "no quota reading is available; use --force to run anyway"
    if min(known) >= limit:
        return False, f"every known account is at {min(known):g}% or more"
    return True, f"an account has spare quota ({min(known):g}% used)"


def run_nightly(product: str, force: bool = False, quotas: dict | None = None, today: str | None = None) -> int:
    folder = qa_dir()
    folder.mkdir(parents=True, exist_ok=True)
    note_path = folder / "nightly.json"
    last = json.loads(note_path.read_text(encoding="utf-8")) if note_path.exists() else {}
    today = today or time.strftime("%Y-%m-%d")
    if quotas is None:
        quotas = read_quotas()
    go, why = decide(today, last.get("date"), quotas, force)
    print(f"Nightly QA for {product}: {'running' if go else 'skipped'} ({why})")
    if not go:
        return 0
    bugs = [bug for bug in load_corpus() if product.lower() in bug["product"].lower()]
    text, recall_ok = recall.report(recall.score(bugs))
    base_quiet, results = mutation.run_mutations()
    mutation_text, mutation_ok = mutation.report(base_quiet, results)
    print(text.splitlines()[-2])
    print(mutation_text.splitlines()[-1])
    note = {"date": today, "product": product, "recall_ok": recall_ok, "mutation_ok": mutation_ok, "reason": why}
    note_path.write_text(json.dumps(note, indent=2), encoding="utf-8")
    return 0 if recall_ok and mutation_ok else 1


def read_quotas() -> dict:
    """Quota percent per account from AKHIL's own readings; None when unknown."""
    try:
        import usage_sources
        return {
            "codex": usage_sources.codex_used_percent(usage_sources.codex_rate_limits()),
            "claudeA": usage_sources.claude_rate_limit("claudeA"),
            "claudeB": usage_sources.claude_rate_limit("claudeB"),
        }
    except Exception:  # No readings available: treat every quota as unknown.
        return {}
