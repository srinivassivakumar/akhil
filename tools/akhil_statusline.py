"""Capture Claude's documented rate-limit fields from status-line stdin."""

from __future__ import annotations

import json
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path


def main() -> int:
    if len(sys.argv) != 2 or sys.argv[1] not in ("claudeA", "claudeB"):
        return 1
    try:
        data = json.load(sys.stdin)
        rates = data.get("rate_limits") or {}
        windows = {}
        display = []
        for name, label in (("five_hour", "5h"), ("seven_day", "7d")):
            item = rates.get(name) or {}
            used = item.get("used_percentage")
            reset = item.get("resets_at")
            if isinstance(used, (int, float)) and isinstance(reset, (int, float)):
                windows[name] = {"used_percentage": float(used), "resets_at": float(reset)}
                display.append(f"{label}: {used:.0f}%")
        if windows:
            folder = Path.home() / ".akhil"
            folder.mkdir(exist_ok=True)
            target = folder / f"{sys.argv[1]}_limits.json"
            payload = {"observed_at": datetime.now(timezone.utc).isoformat(), "windows": windows}
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=folder, prefix="limits-", suffix=".tmp", delete=False
            ) as handle:
                json.dump(payload, handle)
                temp = Path(handle.name)
            temp.replace(target)
            print(" | ".join(display))
        return 0
    except (OSError, ValueError, TypeError):
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
