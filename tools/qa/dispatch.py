"""Run one QA role (tester, reviewer, fixer) on one of AKHIL's accounts, with that role's limits."""

from __future__ import annotations

import json
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

READ_ONLY_TOOLS = ["--disallowedTools", "Edit", "Write", "MultiEdit", "NotebookEdit"]


@dataclass
class AgentResult:
    agent: str
    ok: bool
    text: str
    tokens: int = 0


# role -> how the agent CLI is limited. Codex uses a sandbox; Claude uses a tool deny-list and, for the fixer, a hook file.
ROLE_LIMITS = {
    "tester": {"sandbox": "read-only", "extra": READ_ONLY_TOOLS},
    "reviewer": {"sandbox": "read-only", "extra": READ_ONLY_TOOLS},
    "fixer": {"sandbox": "workspace-write", "extra": []},
}

Dispatcher = Callable[..., AgentResult]


def fixer_settings_file(hook_script: Path) -> Path:
    """Write the settings that run the protection hook before every file edit. Hook option names: verify with claude --help."""
    settings = {
        "hooks": {
            "PreToolUse": [
                {
                    "matcher": "Edit|Write|MultiEdit|NotebookEdit",
                    "hooks": [{"type": "command", "command": f'python "{hook_script}"'}],
                }
            ]
        }
    }
    handle = tempfile.NamedTemporaryFile("w", suffix=".json", prefix="akhil-fixer-", delete=False, encoding="utf-8")
    with handle:
        json.dump(settings, handle)
    return Path(handle.name)


def make_dispatcher(mcp_config: str | None = None) -> Dispatcher:
    """Build the real dispatcher. Imports AKHIL lazily so the QA package can be tested without any CLI."""
    try:
        import akhil as akhil_module
        import ai_router
    except ImportError:  # pragma: no cover
        from .. import akhil as akhil_module, ai_router

    hook = Path(__file__).resolve().parent / "hooks" / "protect_tests.py"

    def dispatch(role: str, prompt: str, cwd: Path, avoid: list[str] | None = None) -> AgentResult:
        limits = ROLE_LIMITS[role]
        state = akhil_module.load_state()
        ready = [agent for agent in ai_router.AGENTS if ai_router.available(agent)]
        agent = akhil_module.select_agent(state, ready, avoid=avoid)
        extra = list(limits["extra"])
        settings_path = None
        if agent != "codex":
            if role == "fixer":
                settings_path = fixer_settings_file(hook)
                extra = ["--settings", str(settings_path)] + extra
            if mcp_config and role in ("tester", "reviewer"):
                extra = ["--mcp-config", mcp_config] + extra
        else:
            extra = []
        try:
            ok, _session, tokens, text = ai_router.run_agent(
                agent, prompt, None, cwd=cwd, extra_args=extra, sandbox=limits["sandbox"] if agent == "codex" else None
            )
        finally:
            if settings_path:
                settings_path.unlink(missing_ok=True)
        state["runs"].append({"at": akhil_module.now_utc().isoformat(), "agent": agent, "tokens": tokens or 0, "measured": tokens is not None})
        akhil_module.save_state(state)
        return AgentResult(agent, ok, text, tokens or 0)

    return dispatch
