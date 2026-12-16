"""Nightly run: the cheap checks always run; quota only matters for heavy work (agents, real apps), which is not part of this run."""

from __future__ import annotations

import json
import time
from pathlib import Path

try:
    from . import logs as logs_module
    from . import mutation, recall
    from .corpus import DATA_DIR, load_corpus
    from .pipeline import qa_dir
    from .spec import load_product
except ImportError:  # pragma: no cover
    import logs as logs_module
    import mutation
    import recall
    from corpus import DATA_DIR, load_corpus
    from pipeline import qa_dir
    from spec import load_product

QUOTA_LIMIT = 70.0  # heavy work (agents, real apps) does not start when every known account is at or above this percent


def decide(today: str, last_run: str | None, quotas: dict, force: bool = False, limit: float = QUOTA_LIMIT) -> tuple[bool, str]:
    """Whether HEAVY work (agent runs, live apps) may start. The cheap nightly checks do not ask."""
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


def products_with_files() -> list[str]:
    return sorted(path.stem for path in (DATA_DIR / "products").glob("*.json"))


def corpus_for(product: str) -> list[dict]:
    word = product.lower()
    return [bug for bug in load_corpus() if word in bug["product"].lower().replace(" ", "")]


def run_nightly(product: str, force: bool = False, quotas: dict | None = None, today: str | None = None,
                logs: bool = False, log_runner=None, since: str = "24h") -> int:
    """Recall, mutation test and (when logs=True) a read-only look at the VM logs. Writes a note and returns 0 or 1."""
    folder = qa_dir()
    folder.mkdir(parents=True, exist_ok=True)
    note_path = folder / "nightly.json"
    last = json.loads(note_path.read_text(encoding="utf-8")) if note_path.exists() else {}
    today = today or time.strftime("%Y-%m-%d")
    ran = dict(last.get("runs", {}))
    if last.get("product") == product and last.get("date"):  # notes written before per-product dates existed
        ran.setdefault(product, last["date"])
    if ran.get(product) == today and not force:
        print(f"Nightly QA for {product}: skipped (already ran today)")
        return 0
    if quotas is None:
        quotas = read_quotas()
    heavy_ok, heavy_why = decide(today, None, quotas, force)
    print(f"Nightly QA for {product}: running the cheap checks. Heavy work (agents, real apps) {'may start' if heavy_ok else 'is held'}: {heavy_why}")
    bugs = corpus_for(product)
    recall_ok = mutation_ok = True
    if bugs:
        text, recall_ok = recall.report(recall.score(bugs))
        print(text.splitlines()[-2])
    else:
        print(f"Recall: no corpus entries for {product} yet.")
    base_quiet, results = mutation.run_mutations()
    mutation_text, mutation_ok = mutation.report(base_quiet, results)
    print(mutation_text.splitlines()[-1])
    log_findings, log_notes = [], []
    if logs:
        try:
            config = load_product(product)
        except ValueError:
            config = {}
        if config.get("log_sources"):
            kwargs = {"runner": log_runner} if log_runner else {}
            log_findings, log_notes = logs_module.check_vm_logs(config, since, **kwargs)
            errors = [item for item in log_findings if item["severity"] == "error"]
            print(f"Logs (last {since}): {len(errors)} error finding(s), {len(log_findings) - len(errors)} warning(s)" + (f"; could not read: {'; '.join(log_notes)}" if log_notes else ""))
            for item in errors[:6]:
                print(f"  {item['label']}: {item['code']} [{item['where'][:80]}]")
    ran[product] = today
    note = {"date": today, "product": product, "runs": ran, "recall_ok": recall_ok, "mutation_ok": mutation_ok,
            "log_errors": len([item for item in log_findings if item["severity"] == "error"]), "log_notes": log_notes, "heavy_allowed": heavy_ok}
    note_path.write_text(json.dumps(note, indent=2), encoding="utf-8")
    healthy = recall_ok and mutation_ok and not note["log_errors"] and not log_notes
    return 0 if healthy else 1


def run_all(product: str | None = None, force: bool = False, logs: bool = True) -> int:
    worst = 0
    for name in ([product] if product else products_with_files()):
        worst = max(worst, run_nightly(name, force, logs=logs))
    return worst


def read_quotas() -> dict:
    """Quota percent per account from AKHIL's own readings; empty when unknown."""
    try:
        import usage_sources
        return {
            "codex": usage_sources.codex_used_percent(usage_sources.codex_rate_limits()),
            "claudeA": usage_sources.claude_rate_limit("claudeA"),
            "claudeB": usage_sources.claude_rate_limit("claudeB"),
        }
    except Exception:  # No readings available: treat every quota as unknown.
        return {}
