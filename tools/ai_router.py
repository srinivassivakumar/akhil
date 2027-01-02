"""Route VS Code terminal prompts among Codex and two Claude Code profiles.

The counters are local estimates from runs through this script, not provider quotas.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

try:
    from .profile_paths import secondary_profile_dir
except ImportError:
    from profile_paths import secondary_profile_dir


ROOT = Path(__file__).resolve().parent.parent
AGENTS = ("codex", "claudeA", "claudeB")
NO_CONSOLE_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def agent_window_options() -> dict[str, Any]:
    """Give an agent and its shell children one hidden Windows console."""
    if os.name != "nt":
        return {}
    startup = subprocess.STARTUPINFO()
    startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startup.wShowWindow = subprocess.SW_HIDE
    return {"creationflags": subprocess.CREATE_NEW_CONSOLE, "startupinfo": startup}
WINDOW = timedelta(hours=5)
STICKY_MARGIN = 25_000  # Prefer a live conversation until it is materially ahead in local usage.
LIMIT_COOLDOWN = timedelta(hours=1)
STATE_DIR = Path(os.environ.get("AI_ROUTER_STATE_DIR", Path.home() / ".akhil-router"))
STATE_FILE = STATE_DIR / "state.json"


def load_state() -> dict[str, Any]:
    if not STATE_FILE.exists():
        return {"runs": [], "sessions": {}, "last_agent": None}
    try:
        data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("state must be an object")
        data.setdefault("runs", [])
        data.setdefault("sessions", {})
        data.setdefault("last_agent", None)
        return data
    except (OSError, ValueError) as exc:
        raise RuntimeError(f"Cannot read {STATE_FILE}: {exc}") from exc


def save_state(data: dict[str, Any]) -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=STATE_DIR, prefix="state-", suffix=".tmp", delete=False
    ) as handle:
        json.dump(data, handle, indent=2)
        temp_path = Path(handle.name)
    os.replace(temp_path, STATE_FILE)


def agent_env(agent: str) -> dict[str, str]:
    env = os.environ.copy()
    if agent == "claudeB":
        env["CLAUDE_CONFIG_DIR"] = str(secondary_profile_dir())
    elif agent == "claudeA":
        env.pop("CLAUDE_CONFIG_DIR", None)
    return env


def available(agent: str) -> bool:
    try:
        if agent == "codex":
            check = subprocess.run(
                [shutil.which("codex") or "codex", "login", "status"], cwd=ROOT,
                capture_output=True, text=True, timeout=15, creationflags=NO_CONSOLE_WINDOW,
            )
            return check.returncode == 0 and "logged in using chatgpt" in (check.stdout + check.stderr).lower()
        check = subprocess.run(
            ["claude", "auth", "status", "--json"],
            cwd=ROOT,
            env=agent_env(agent),
            capture_output=True,
            text=True,
            timeout=15,
            creationflags=NO_CONSOLE_WINDOW,
        )
        if check.returncode != 0:
            return False
        status = json.loads(check.stdout)
        return status.get("loggedIn") is True and status.get("authMethod") == "claude.ai"
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return False


def cooling_down(state: dict[str, Any], agent: str, now: datetime | None = None) -> bool:
    until = state.get("cooldowns", {}).get(agent)
    if not until:
        return False
    try:
        return datetime.fromisoformat(until) > (now or datetime.now(timezone.utc))
    except ValueError:
        return False


def recent_tokens(state: dict[str, Any], now: datetime | None = None) -> dict[str, int]:
    now = now or datetime.now(timezone.utc)
    totals = {agent: 0 for agent in AGENTS}
    for run in state["runs"]:
        try:
            when = datetime.fromisoformat(run["at"])
            if when.tzinfo is None or not timedelta(0) <= now - when < WINDOW:
                continue
            if run["agent"] in totals:
                totals[run["agent"]] += int(run["tokens"])
        except (KeyError, TypeError, ValueError):
            continue
    return totals


def choose_agent(state: dict[str, Any], ready: list[str]) -> str:
    if not ready:
        raise RuntimeError("No signed-in agent is available.")
    totals = recent_tokens(state)
    previous = state.get("last_agent")
    if previous in ready and totals[previous] <= min(totals[agent] for agent in ready) + STICKY_MARGIN:
        return previous
    # A tie goes to a different agent when possible.
    return min(ready, key=lambda agent: (totals[agent], agent == state["last_agent"], AGENTS.index(agent)))


def usage_tokens(data: dict[str, Any], agent: str) -> int | None:
    usage = data.get("usage")
    if not isinstance(usage, dict):
        if agent != "codex" and isinstance(data.get("modelUsage"), dict):
            return sum(
                int(model.get("inputTokens", 0))
                + int(model.get("outputTokens", 0))
                + int(model.get("cacheReadInputTokens", 0))
                + int(model.get("cacheCreationInputTokens", 0))
                for model in data["modelUsage"].values()
                if isinstance(model, dict)
            )
        return None
    if agent == "codex":
        return int(usage.get("input_tokens", 0)) + int(usage.get("output_tokens", 0))
    # Claude includes cache reads/writes as separate input-token fields.
    return sum(
        int(usage.get(key, 0))
        for key in ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")
    )


def in_git_repo(folder: Path) -> bool:
    """True when folder or one of its parents holds a .git entry."""
    return any((parent / ".git").exists() for parent in [Path(folder).resolve(), *Path(folder).resolve().parents])


def build_command(
    agent: str,
    session: str | None,
    images: list[str] | None = None,
    attachments: list[str] | None = None,
    cwd: Path = ROOT,
    extra_args: list[str] | None = None,
    sandbox: str | None = None,
    permission_mode: str | None = None,
    mode: str | None = None,
) -> list[str]:
    """Build the CLI command. extra_args, sandbox and permission_mode are for QA roles; defaults are unchanged."""
    if mode not in (None, "full_access", "plan"):
        raise ValueError(f"Unknown AKHIL mode: {mode}")
    if mode == "plan":
        session = None  # Never resume a writable conversation in a planning request.
    if agent == "codex":
        if session:
            command = ["codex", "exec", "resume", "--json", session]
        else:
            command = ["codex", "exec", "--json"]
        if mode == "full_access":
            command += ["--dangerously-bypass-approvals-and-sandbox"]
        elif mode == "plan":
            command += ["--sandbox", "read-only", "-c", "approval_policy=never", "--ephemeral"]
        elif not session:
            command += ["--sandbox", sandbox or "workspace-write"]
        for image in images or []:
            command += ["--image", image]
        if not in_git_repo(cwd):
            command += ["--skip-git-repo-check"]  # Codex refuses a folder that is not a git repository, e.g. a QA snapshots folder.
        return command + list(extra_args or []) + ["-"]
    command = ["claude", "--print", "--verbose", "--output-format", "stream-json"]
    if mode == "full_access":
        command += ["--dangerously-skip-permissions"]
    elif mode == "plan":
        command += ["--permission-mode", "plan", "--tools", "Read,Glob,Grep", "--strict-mcp-config"]
    else:
        command += ["--permission-mode", permission_mode or "auto"]
    extra_dirs = {str(Path(item).parent) for item in attachments or [] if not Path(item).is_relative_to(cwd)}
    for directory in sorted(extra_dirs):
        command += ["--add-dir", directory]
    if session:
        command += ["--resume", session]
    return command + list(extra_args or [])


def run_agent(
    agent: str,
    prompt: str,
    session: str | None,
    cwd: Path = ROOT,
    images: list[str] | None = None,
    attachments: list[str] | None = None,
    extra_args: list[str] | None = None,
    sandbox: str | None = None,
    permission_mode: str | None = None,
    show_progress: bool = True,
    mode: str | None = None,
    stop_event: threading.Event | None = None,
) -> tuple[bool, str | None, int | None, str]:
    if stop_event and stop_event.is_set():
        raise RuntimeError("Request stopped.")
    command = build_command(agent, session, images, attachments, cwd, extra_args, sandbox, permission_mode, mode)
    command[0] = shutil.which(command[0]) or command[0]  # Windows npm shims such as codex.cmd cannot be started by bare name
    final_message = ""
    new_session = session
    tokens: int | None = None
    failed = False
    error_message = ""
    completed = False

    with tempfile.TemporaryFile(mode="w+t", encoding="utf-8") as errors:
        process = subprocess.Popen(
            command,
            cwd=cwd,
            env=agent_env(agent),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=errors,
            text=True,
            encoding="utf-8",
            errors="replace",
            **agent_window_options(),
        )
        if stop_event:
            def stop_process() -> None:
                while not stop_event.wait(0.2):
                    if process.poll() is not None:
                        return
                if process.poll() is not None:
                    return
                if os.name == "nt":
                    try:
                        subprocess.run(
                            ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                            capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW,
                            check=False, timeout=6,
                        )
                    except (OSError, subprocess.TimeoutExpired):
                        pass
                if process.poll() is None:
                    process.terminate()

            threading.Thread(target=stop_process, daemon=True).start()
        stop_heartbeat = threading.Event()

        def heartbeat() -> None:
            while not stop_heartbeat.wait(25):
                if show_progress:
                    print("AKHIL is still working...", flush=True)

        threading.Thread(target=heartbeat, daemon=True).start()
        try:
            assert process.stdin is not None
            process.stdin.write(prompt)
            process.stdin.close()
            assert process.stdout is not None
            for line in process.stdout:
                try:
                    event = json.loads(line)
                except ValueError:
                    continue
                kind = event.get("type")
                if agent == "codex":
                    if kind == "thread.started":
                        new_session = event.get("thread_id", new_session)
                    elif kind == "item.completed" and event.get("item", {}).get("type") == "agent_message":
                        final_message = event["item"].get("text", final_message)
                    elif kind == "turn.completed":
                        completed = True
                        tokens = usage_tokens(event, agent)
                    elif kind in ("turn.failed", "error"):
                        failed = True
                        error_message = str(event.get("error") or event.get("message") or "Codex reported a failure")
                elif kind == "result":
                    completed = True
                    new_session = event.get("session_id", new_session)
                    final_message = str(event.get("result") or final_message)
                    tokens = usage_tokens(event, agent)
                    failed = bool(event.get("is_error", False))
                    if failed:
                        error_message = final_message or str(event.get("subtype", "Claude reported a failure"))
            exit_code = process.wait()
        except KeyboardInterrupt:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
            raise
        finally:
            stop_heartbeat.set()
            if process.stdout is not None:
                process.stdout.close()
        errors.seek(0)
        stderr_text = errors.read().strip()

    if exit_code != 0:
        failed = True
        error_message = error_message or stderr_text or f"{agent} exited with code {exit_code}"
    if not completed:
        failed = True
        error_message = error_message or stderr_text or f"{agent} ended without a completed response"
    return not failed, new_session, tokens, final_message or error_message


def record_run(state: dict[str, Any], agent: str, session: str | None, tokens: int | None) -> None:
    if session:
        state["sessions"][agent] = session
    state["last_agent"] = agent
    state["runs"].append(
        {"at": datetime.now(timezone.utc).isoformat(), "agent": agent, "tokens": tokens or 0, "measured": tokens is not None}
    )
    cutoff = datetime.now(timezone.utc) - WINDOW
    state["runs"] = [run for run in state["runs"] if datetime.fromisoformat(run["at"]) >= cutoff]
    save_state(state)


def print_status(state: dict[str, Any], ready: list[str]) -> None:
    totals = recent_tokens(state)
    print("Local tokens measured through this router in the last 5 hours:")
    for agent in AGENTS:
        flag = "signed in" if agent in ready else "not signed in"
        if agent in ready and cooling_down(state, agent):
            flag = "quota cooldown"
        print(f"  {agent:8} {totals[agent]:>10,}  {flag}")
    print("These are not subscription quota or usage from the VS Code chat panels.")


def dispatch(prompt: str, state: dict[str, Any], ready: list[str], forced: str | None, dry_run: bool) -> None:
    selectable = [agent for agent in ready if not cooling_down(state, agent)]
    agent = forced or choose_agent(state, selectable)
    if agent not in ready:
        raise RuntimeError(f"{agent} is not signed in. Use its native CLI to sign in first.")
    if dry_run:
        print(f"Would route to {agent}.")
        return

    session = state["sessions"].get(agent)
    if (ROOT / "docs" / "AI_HANDOFF.md").exists():
        if agent != state.get("last_agent"):
            prompt = "Read docs/AI_HANDOFF.md for current task context. Then handle this request:\n\n" + prompt
        prompt += "\n\nIf you change code or make a task decision, update docs/AI_HANDOFF.md briefly before finishing."

    print(f"Routing to {agent}. Working in {ROOT}...", flush=True)
    success, new_session, tokens, result = run_agent(agent, prompt, session)
    if not success and any(phrase in result.lower() for phrase in ("rate limit", "usage limit", "quota exceeded", "limit reached")):
        state.setdefault("cooldowns", {})[agent] = (datetime.now(timezone.utc) + LIMIT_COOLDOWN).isoformat()
        print(f"[{agent} hit a usage limit; routing will skip it for one hour.]", file=sys.stderr)
    record_run(state, agent, new_session, tokens)
    print(result or "(No final message returned.)")
    if tokens is None:
        print("[Router could not read token usage for this run.]", file=sys.stderr)
    else:
        print(f"[Local measured tokens: {tokens:,}]", file=sys.stderr)
    if not success:
        print("[Run failed. Review any file edits before sending the prompt again.]", file=sys.stderr)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prompt", nargs="*", help="Prompt to send; omit for an interactive prompt loop")
    parser.add_argument("--agent", choices=AGENTS, help="Override automatic routing")
    parser.add_argument("--status", action="store_true", help="Show local usage and login status")
    parser.add_argument("--dry-run", action="store_true", help="Show where the prompt would go")
    args = parser.parse_args()
    try:
        state = load_state()
        ready = [agent for agent in AGENTS if available(agent)]
        if args.status:
            print_status(state, ready)
            return 0
        if not ready:
            raise RuntimeError("No agents are signed in. Sign into Codex or Claude Code first.")
        if args.prompt:
            dispatch(" ".join(args.prompt), state, ready, args.agent, args.dry_run)
            return 0
        print("AI router: type a prompt. /status shows local usage; /quit exits.")
        while True:
            try:
                prompt = input("ai> ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not prompt:
                continue
            if prompt.lower() in ("/quit", "/exit"):
                break
            if prompt.lower() == "/status":
                ready = [agent for agent in AGENTS if available(agent)]
                print_status(state, ready)
                continue
            dispatch(prompt, state, ready, args.agent, args.dry_run)
        return 0
    except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
        print(f"AI router: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
