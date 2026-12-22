"""Read-only collection of container and system logs from the VMs, turned into a snapshot the log checks understand."""

from __future__ import annotations

import base64
import json
import re
import subprocess
from typing import Callable

try:
    from .checks import run_all
    from .checks.server_logs import summarize
except ImportError:  # pragma: no cover
    from checks import run_all
    from checks.server_logs import summarize

# Runs on the VM. Only reads: docker logs and journalctl. Error-like lines only, capped, tagged with where they came from.
REMOTE_SCRIPT = r"""
for c in $(docker ps --format '{{.Names}}' 2>/dev/null); do
  docker logs --since %(since)s "$c" 2>&1 | sed -E 's/\x1b\[[0-9;]*m//g' | grep -iE 'error|exception|fatal|unhandled|econn|timed? ?out|failed' | head -4000 | sed "s#^#$c\t#"
done
journalctl -p err --since "%(since_words)s" --no-pager -q 2>/dev/null | head -2000 | sed "s#^#journal\t#"
"""

# Services that run under systemd (no Docker), e.g. ProcureIQ's pa-server. Read with journalctl -u, read-only.
UNIT_SCRIPT = r"""
journalctl -u %(unit)s --since "%(since_words)s" --no-pager -q -o cat 2>/dev/null | grep -iE 'error|exception|traceback|fatal|unhandled|econn|timed? ?out|failed' | head -4000 | sed "s#^#unit:%(unit)s	#"
"""
UNIT_NAME = re.compile(r"^[A-Za-z0-9_.@-]{1,80}$")

Runner = Callable[[str, int, str], str]


def ssh_runner(host: str, vm: int, script: str) -> str:
    """Run a bash script inside a VM through the Proxmox host (qm guest exec) and return what it printed."""
    encoded = base64.b64encode(script.encode()).decode()
    command = f"echo {encoded} | base64 -d | qm guest exec {vm} --pass-stdin 1 --timeout 120 -- bash"
    done = subprocess.run(
        ["ssh", "-o", "ConnectTimeout=20", "-o", "BatchMode=yes", host, command],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=240,
    )
    try:
        return json.loads(done.stdout).get("out-data", "")
    except ValueError:
        raise RuntimeError(f"VM {vm} did not answer: {(done.stderr or done.stdout)[:200]}")


def words_for(since: str) -> str:
    """'24h' -> '24 hours ago' for journalctl."""
    if since.endswith("h") and since[:-1].isdigit():
        return f"{since[:-1]} hours ago"
    if since.endswith("m") and since[:-1].isdigit():
        return f"{since[:-1]} minutes ago"
    return "24 hours ago"


def unit_script(units, since: str) -> str:
    """Journal reads for systemd services; names are checked so nothing but a unit name reaches the shell."""
    names = [u[:-8] if u.endswith(".service") else u for u in units]
    bad = [u for u in names if not UNIT_NAME.match(u)]
    if bad:
        raise ValueError(f"not a service name: {bad[0]!r}")
    return "".join(UNIT_SCRIPT % {"unit": u, "since_words": words_for(since)} for u in names)


def collect(host: str, vm: int, since: str = "24h", runner: Runner = ssh_runner, units=()) -> dict:
    """One snapshot for one VM: every distinct error-like log line with how many times it appeared."""
    script = REMOTE_SCRIPT % {"since": since, "since_words": words_for(since)} + unit_script(units, since)
    text = runner(host, vm, script)
    by_source: dict[str, list[str]] = {}
    for line in text.splitlines():
        source, _, rest = line.partition("\t")
        if rest:
            by_source.setdefault(source, []).append(rest)
    entries = []
    for source, lines in sorted(by_source.items()):
        for row in summarize(lines)[:40]:
            entries.append({"source": source, "line": row["line"], "count": row["count"]})
    return {"flow": "LOGS", "role": f"vm{vm}", "screen": "server logs", "server_logs": entries}


def check_vm_logs(product: dict, since: str = "24h", runner: Runner = ssh_runner) -> tuple[list[dict], list[str]]:
    """Run the log checks on every VM a product lists. Returns (findings, notes about VMs that could not be read)."""
    host = (product.get("rooms", {}).get("vm") or product.get("rooms", {}).get("testing") or product.get("rooms", {}).get("demo") or {}).get("host", product.get("host", ""))
    findings, notes = [], []
    for source in product.get("log_sources", []):
        vm = int(source["vm"])
        try:
            snapshot = collect(host, vm, since, runner, source.get("units", []))
        except (RuntimeError, OSError, subprocess.SubprocessError) as exc:
            notes.append(f"VM {vm}: {exc}")
            continue
        snapshot["allow_logs"] = source.get("allow", [])
        for item in run_all(snapshot):
            findings.append({"vm": vm, "label": source.get("label", f"VM {vm}"), "code": item.code, "severity": item.severity, "message": item.message, "where": item.where})
    return findings, notes
