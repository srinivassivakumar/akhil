"""Load the bug corpus: one JSON file per bug a human found, with a bad and a good screen snapshot."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "qa-data"
REQUIRED = ("id", "date", "product", "reporter", "category", "symptom", "expect", "bad", "good")


def load_corpus(directory: Path | None = None) -> list[dict]:
    folder = directory or DATA_DIR / "corpus"
    bugs = []
    for path in sorted(folder.glob("*.json")):
        entry = json.loads(path.read_text(encoding="utf-8"))
        missing = [key for key in REQUIRED if key not in entry]
        if missing:
            raise ValueError(f"{path.name} is missing {', '.join(missing)}")
        if not entry["expect"]:
            raise ValueError(f"{path.name} expects no finding, so it cannot prove anything")
        bugs.append(entry)
    return bugs
