"""Load a product's config and its expected flows."""

from __future__ import annotations

import json
from pathlib import Path

try:
    from .corpus import DATA_DIR
except ImportError:  # pragma: no cover
    from corpus import DATA_DIR


def load_product(name: str, data_dir: Path | None = None) -> dict:
    path = (data_dir or DATA_DIR) / "products" / f"{name.lower()}.json"
    if not path.exists():
        raise ValueError(f"no product file for '{name}' (looked for {path})")
    return json.loads(path.read_text(encoding="utf-8"))


def load_flows(name: str, data_dir: Path | None = None, roles: list[str] | None = None) -> list[dict]:
    path = (data_dir or DATA_DIR) / "spec" / name.lower() / "flows.json"
    if not path.exists():
        raise ValueError(f"no flows for '{name}' (looked for {path})")
    flows = json.loads(path.read_text(encoding="utf-8"))
    for flow in flows:
        for key in ("id", "title", "role", "screen", "steps", "expect"):
            if key not in flow:
                raise ValueError(f"flow {flow.get('id', '?')} is missing {key}")
    return [flow for flow in flows if not roles or flow["role"] in roles]
