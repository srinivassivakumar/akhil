"""Read local CLI usage records and Codex's supported rate-limit snapshot."""

from __future__ import annotations

import json
import queue
import shutil
import subprocess
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    from .profile_paths import secondary_profile_dir
except ImportError:
    from profile_paths import secondary_profile_dir


_local_cache: tuple[float, str, dict[str, int]] | None = None
_codex_quota_cache: tuple[float, dict[str, Any] | None] | None = None


def _timestamp(value: str) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed if parsed.tzinfo else None
    except (ValueError, AttributeError):
        return None


def _recent_files(folder: Path, cutoff: datetime):
    if not folder.exists():
        return
    for path in folder.rglob("*.jsonl"):
        try:
            if datetime.fromtimestamp(path.stat().st_mtime, timezone.utc) >= cutoff:
                yield path
        except OSError:
            continue


def claude_tokens(folder: Path, cutoff: datetime) -> int:
    """Count unique model responses, including cached input, in local Claude sessions."""
    usage_by_message: dict[str, int] = {}
    for path in _recent_files(folder, cutoff):
        try:
            with path.open(encoding="utf-8", errors="replace") as lines:
                for line in lines:
                    try:
                        item = json.loads(line)
                    except ValueError:
                        continue
                    when = _timestamp(item.get("timestamp"))
                    if not when or when < cutoff or item.get("type") != "assistant":
                        continue
                    message = item.get("message")
                    if not isinstance(message, dict) or not isinstance(message.get("usage"), dict):
                        continue
                    identity = message.get("id") or item.get("requestId") or item.get("uuid")
                    if not identity:
                        continue
                    usage = message["usage"]
                    count = sum(
                        int(usage.get(key) or 0)
                        for key in ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
                    )
                    usage_by_message[identity] = max(count, usage_by_message.get(identity, 0))
        except OSError:
            continue
    return sum(usage_by_message.values())


def codex_tokens(folder: Path, cutoff: datetime) -> int:
    """Sum changes in cumulative token counters in local Codex sessions."""
    total = 0
    for path in _recent_files(folder, cutoff):
        previous: int | None = None
        try:
            with path.open(encoding="utf-8", errors="replace") as lines:
                for line in lines:
                    try:
                        item = json.loads(line)
                    except ValueError:
                        continue
                    if item.get("type") != "event_msg":
                        continue
                    payload = item.get("payload") or {}
                    if payload.get("type") != "token_count":
                        continue
                    info = payload.get("info") or {}
                    cumulative = (info.get("total_token_usage") or {}).get("total_tokens")
                    last = (info.get("last_token_usage") or {}).get("total_tokens")
                    if cumulative is None:
                        continue
                    current = int(cumulative)
                    delta = max(0, current - previous) if previous is not None else int(last or 0)
                    previous = current
                    when = _timestamp(item.get("timestamp"))
                    if when and when >= cutoff:
                        total += delta
        except OSError:
            continue
    return total


def local_token_totals(cutoff: datetime, home: Path | None = None) -> dict[str, int]:
    global _local_cache
    secondary = secondary_profile_dir(home)
    home = home or Path.home()
    cache_key = str(home) + "|" + str(secondary)
    if _local_cache and time.monotonic() - _local_cache[0] < 20 and _local_cache[1] == cache_key:
        return _local_cache[2].copy()
    totals = {
        "codex": codex_tokens(home / ".codex" / "sessions", cutoff),
        "claudeA": claude_tokens(home / ".claude" / "projects", cutoff),
        "claudeB": claude_tokens(secondary / "projects", cutoff),
    }
    _local_cache = (time.monotonic(), cache_key, totals)
    return totals.copy()


def codex_rate_limits(timeout: float = 12) -> dict[str, Any] | None:
    """Fetch the official Codex app-server snapshot without starting a model turn."""
    global _codex_quota_cache
    if _codex_quota_cache and time.monotonic() - _codex_quota_cache[0] < 20:
        return _codex_quota_cache[1]
    try:
        process = subprocess.Popen(
            [shutil.which("codex") or "codex", "app-server"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except OSError:
        return None
    responses: queue.Queue[str] = queue.Queue()

    def read_output() -> None:
        assert process.stdout is not None
        for line in process.stdout:
            responses.put(line)

    threading.Thread(target=read_output, daemon=True).start()

    def send(message: dict) -> None:
        assert process.stdin is not None
        process.stdin.write(json.dumps(message) + "\n")
        process.stdin.flush()

    try:
        send({"method": "initialize", "id": 1, "params": {"clientInfo": {"name": "akhil", "title": "AKHIL", "version": "0.1.0"}}})
        while True:
            message = json.loads(responses.get(timeout=timeout))
            if message.get("id") == 1:
                if message.get("error"):
                    return None
                break
        send({"method": "initialized", "params": {}})
        send({"method": "account/rateLimits/read", "id": 2})
        while True:
            message = json.loads(responses.get(timeout=timeout))
            if message.get("id") == 2:
                result = message.get("result") if isinstance(message.get("result"), dict) else None
                _codex_quota_cache = (time.monotonic(), result)
                return result
    except (OSError, ValueError, queue.Empty):
        return None
    finally:
        process.terminate()
        try:
            process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            process.kill()


def codex_used_percent(snapshot: dict[str, Any] | None) -> float | None:
    if not snapshot:
        return None
    bucket = (snapshot.get("rateLimitsByLimitId") or {}).get("codex") or snapshot.get("rateLimits") or {}
    percents = []
    for name in ("primary", "secondary"):
        value = (bucket.get(name) or {}).get("usedPercent")
        if isinstance(value, (int, float)):
            percents.append(float(value))
    return max(percents) if percents else None


def claude_rate_limit(agent: str, max_age_minutes: int = 15) -> float | None:
    """Read a fresh quota snapshot captured by Claude's status-line interface."""
    if agent not in ("claudeA", "claudeB"):
        return None
    path = Path.home() / ".akhil" / f"{agent}_limits.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        observed = _timestamp(data.get("observed_at"))
        now = datetime.now(timezone.utc)
        if not observed or (now - observed).total_seconds() > max_age_minutes * 60:
            return None
        percents = []
        for window in (data.get("windows") or {}).values():
            if float(window.get("resets_at", 0)) > now.timestamp():
                percents.append(float(window["used_percentage"]))
        return max(percents) if percents else None
    except (OSError, ValueError, TypeError, KeyError):
        return None
