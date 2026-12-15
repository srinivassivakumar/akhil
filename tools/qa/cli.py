"""`akhil qa` command line: recall score, snapshot check and corpus listing."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

try:
    from .checks import run_all
    from .corpus import DATA_DIR, load_corpus
    from . import recall
except ImportError:  # pragma: no cover
    from checks import run_all
    from corpus import DATA_DIR, load_corpus
    import recall


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="akhil qa", description="Check screens the way the human tester did.")
    parser.add_argument("product", nargs="?", help="product name (genbi, procureiq); filters the corpus")
    parser.add_argument("--recall", action="store_true", help="replay every past human-found bug and print the recall score")
    parser.add_argument("--check", metavar="SNAPSHOT.json", help="run every check on one screen snapshot")
    parser.add_argument("--list", action="store_true", help="list the bug corpus")
    return parser


def corpus_for(product: str | None) -> list[dict]:
    bugs = load_corpus()
    if not product:
        return bugs
    word = product.lower()
    return [bug for bug in bugs if word in bug["product"].lower()]


def main(argv: list[str]) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.check:
            snapshot = json.loads(Path(args.check).read_text(encoding="utf-8"))
            findings = run_all(snapshot)
            for item in findings:
                print(item.line())
            print(f"{len(findings)} finding(s).")
            return 1 if any(item.severity == "error" for item in findings) else 0
        bugs = corpus_for(args.product)
        if args.list:
            for bug in bugs:
                print(f"{bug['id']}  {bug['date']}  {bug['product']:<20} {bug['category']:<26} {bug['symptom'][:60]}")
            print(f"{len(bugs)} bug(s) in {DATA_DIR / 'corpus'}")
            return 0
        if args.recall or not any((args.check, args.list)):
            text, perfect = recall.report(recall.score(bugs))
            print(text)
            return 0 if perfect else 1
    except (OSError, ValueError) as exc:
        print(f"akhil qa: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
