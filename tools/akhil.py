"""A single terminal prompt for Codex and two Claude Code accounts."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import unquote, urlparse
from urllib.request import url2pathname

try:
    from . import ai_router
    from . import usage_sources
except ImportError:  # Direct execution as tools/akhil.py.
    import ai_router
    import usage_sources


AGENTS = ai_router.AGENTS
STATE_DIR = Path(os.environ.get("AKHIL_STATE_DIR") or Path.home() / ".akhil")
STATE_FILE = STATE_DIR / "state.json"
WINDOW = timedelta(hours=5)
COOLDOWN = timedelta(hours=1)
INDIA_TIME = timezone(timedelta(hours=5, minutes=30))
IMAGE_TYPES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp"}
MODE_FULL = "full_access"
MODE_PLAN = "plan"
MODES = (MODE_FULL, MODE_PLAN)


def current_mode(state: dict) -> str:
    mode = state.get("mode", MODE_FULL)
    return mode if mode in MODES else MODE_FULL


@contextmanager
def single_instance():
    """Keep two interactive AKHIL windows from overwriting the same state."""
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    with (STATE_DIR / "akhil.lock").open("a+b") as handle:
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise RuntimeError("AKHIL is already open in another terminal.") from exc
        try:
            yield
        finally:
            if os.name == "nt":
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def check_day() -> str:
    return now_utc().astimezone(INDIA_TIME).date().isoformat()


def load_state() -> dict:
    if not STATE_FILE.exists():
        return {"projects": {}, "runs": [], "cooldowns": {}}
    data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("AKHIL state is invalid")
    data.setdefault("projects", {})
    data.setdefault("runs", [])
    data.setdefault("cooldowns", {})
    return data


def save_state(state: dict) -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=STATE_DIR, prefix="state-", suffix=".tmp", delete=False
    ) as handle:
        json.dump(state, handle, indent=2, ensure_ascii=False)
        temp = Path(handle.name)
    os.replace(temp, STATE_FILE)


def remember_project(state: dict, path: Path) -> dict:
    key = str(path.resolve())
    project = state["projects"].setdefault(key, {"sessions": {}, "recent": [], "last_agent": None})
    project_history(project)
    project["last_touched"] = now_utc().isoformat()
    save_state(state)
    return project


def project_history(project: dict) -> list[dict]:
    """Keep full chats per project, including exchanges saved by older versions."""
    if "history" not in project:
        project["history"] = [dict(exchange) for exchange in project.get("recent", [])]
    return project["history"]


def vscode_recent_projects() -> list[tuple[str, dict]]:
    """Find local folders opened in VS Code, newest workspace records first."""
    appdata = os.environ.get("APPDATA")
    if not appdata:
        return []
    folder = Path(appdata) / "Code" / "User" / "workspaceStorage"
    projects = []
    for record in folder.glob("*/workspace.json"):
        try:
            uri = json.loads(record.read_text(encoding="utf-8")).get("folder")
            parsed = urlparse(uri) if isinstance(uri, str) else None
            if not parsed or parsed.scheme != "file" or parsed.netloc:
                continue
            path = Path(url2pathname(unquote(parsed.path))).resolve()
            if path.is_dir():
                touched = datetime.fromtimestamp(record.stat().st_mtime, timezone.utc).isoformat()
                projects.append((str(path), {"last_touched": touched}))
        except (OSError, ValueError, TypeError):
            continue
    return projects


def recent_projects(state: dict) -> list[tuple[str, dict]]:
    """Combine AKHIL history with local VS Code folders and show five distinct projects."""
    choices: dict[str, tuple[str, dict]] = {}
    for path, info in list(state["projects"].items()) + vscode_recent_projects():
        folder = Path(path)
        if not folder.is_dir():
            continue
        key = os.path.normcase(str(folder.resolve()))
        if key not in choices or info.get("last_touched", "") > choices[key][1].get("last_touched", ""):
            choices[key] = (str(folder.resolve()), info)
    return sorted(choices.values(), key=lambda item: item[1].get("last_touched", ""), reverse=True)[:5]


def format_time(iso: str) -> str:
    try:
        return datetime.fromisoformat(iso).astimezone().strftime("%d %b %Y, %I:%M %p")
    except ValueError:
        return "unknown"


def history_picker(state: dict) -> Path | None:
    recent = recent_projects(state)
    if not recent:
        print("No projects in history yet.")
        return None
    labels = [f"{Path(path).name}  —  {format_time(info.get('last_touched', ''))}\n{path}" for path, info in recent]
    try:
        import tkinter as tk

        selected: list[int] = []
        root = tk.Tk()
        root.title("AKHIL — recent projects")
        root.geometry("760x350")
        root.lift()
        root.attributes("-topmost", True)
        listbox = tk.Listbox(root, font=("Consolas", 11), height=15)
        listbox.pack(fill="both", expand=True, padx=12, pady=12)
        for label in labels:
            listbox.insert(tk.END, label.replace("\n", "   "))

        def open_selected(_event=None):
            if listbox.curselection():
                selected.append(listbox.curselection()[0])
            root.destroy()

        listbox.bind("<Double-Button-1>", open_selected)
        listbox.bind("<Return>", open_selected)
        tk.Button(root, text="Open selected project", command=open_selected).pack(pady=(0, 12))
        root.mainloop()
        return Path(recent[selected[0]][0]) if selected else None
    except Exception:  # No graphical desktop or Tk support: use the terminal picker.
        for number, label in enumerate(labels, 1):
            print(f"{number}. {label}")
        choice = input("Open project number (Enter to cancel): ").strip()
        if choice.isdigit() and 1 <= int(choice) <= len(recent):
            return Path(recent[int(choice) - 1][0])
        return None


def choose_attachment() -> Path | None:
    try:
        from tkinter import filedialog
        import tkinter as tk

        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        chosen = filedialog.askopenfilename(title="Attach an image or document to AKHIL", parent=root)
        root.destroy()
        return Path(chosen).resolve() if chosen else None
    except Exception:  # No graphical desktop or Tk support: ask for a file path.
        entered = input("File path (Enter to cancel): ").strip().strip('"')
        return Path(entered).expanduser().resolve() if entered else None


def token_totals(state: dict) -> dict[str, int]:
    cutoff = now_utc() - WINDOW
    totals = {agent: 0 for agent in AGENTS}
    for run in state["runs"]:
        try:
            if datetime.fromisoformat(run["at"]) >= cutoff and run["agent"] in totals:
                totals[run["agent"]] += int(run["tokens"])
        except (KeyError, TypeError, ValueError):
            continue
    # The native CLIs and VS Code extensions write local usage records. Prefer
    # those records; retain AKHIL's own counters when a record is unavailable.
    local = usage_sources.local_token_totals(cutoff)
    return {agent: max(totals[agent], local[agent]) for agent in AGENTS}


def cooling_down(state: dict, agent: str) -> bool:
    try:
        return datetime.fromisoformat(state["cooldowns"][agent]) > now_utc()
    except (KeyError, ValueError):
        return False


def select_agent(state: dict, ready: list[str], avoid: list[str] | None = None, prefer: str | None = None) -> str:
    """Pick an account by fresh quota, then recent tokens when quota is unknown."""
    usable = [agent for agent in ready if not cooling_down(state, agent)]
    if not usable:
        raise RuntimeError("No signed-in account is currently available.")
    if avoid:
        others = [agent for agent in usable if agent not in avoid]
        usable = others or usable
    if prefer in usable:
        return prefer
    quotas = {
        "codex": usage_sources.codex_used_percent(usage_sources.codex_rate_limits()) if "codex" in usable else None,
        "claudeA": usage_sources.claude_rate_limit("claudeA") if "claudeA" in usable else None,
        "claudeB": usage_sources.claude_rate_limit("claudeB") if "claudeB" in usable else None,
    }
    if len(usable) > 1:
        below_limit = [agent for agent in usable if quotas[agent] is None or quotas[agent] < 90]
        if below_limit:
            usable = below_limit
    totals = token_totals(state)
    if all(quotas[agent] is not None for agent in usable):
        return min(usable, key=lambda agent: (quotas[agent], totals[agent]))
    return min(usable, key=lambda agent: (totals[agent], AGENTS.index(agent)))


def context_for(
    project: dict, path: Path, agent: str, prompt: str, attachments: list[Path], mode: str = MODE_FULL
) -> str:
    parts = [
        f"Active project: {path} (project name: {path.name}).",
        "Keep this conversation focused on the active project. Interpret requests in its context and answer using "
        "its files and this project's chat history. If a request is unrelated to this project or clearly about "
        "another project, briefly ask the user to select the relevant project instead of answering that topic. "
        "Do not use context from other projects.",
    ]
    if agent != project.get("last_agent") or mode != project.get("last_mode", MODE_FULL):
        for filename in ("docs/AI_HANDOFF.md", "AGENTS.md", "CLAUDE.md"):
            if (path / filename).exists():
                parts.append(f"Read {filename} for current project context.")
        recent = project.get("recent", [])[-4:]
        if recent:
            parts.append("Recent exchange from this project (verify against files):")
            for exchange in recent:
                parts.append(f"User: {exchange.get('user', '')}\nAssistant: {exchange.get('assistant', '')}")
    parts.append(f"Current request:\n{prompt}")
    if attachments:
        parts.append("Attachments for this request (inspect the relevant files):")
        parts.extend(str(item) for item in attachments)
    if mode == MODE_PLAN:
        parts.append(
            "Plan only. Read what is needed, then give a concrete plan. Do not edit files, run commands that change state, "
            "deploy, publish, or perform external actions. Do not ask to start implementation in this request."
        )
    else:
        parts.append("Check the current project files and relevant instructions before acting. Summarize what you changed and verified.")
    return "\n\n".join(parts)


def run_prompt_result(
    state: dict, path: Path, prompt: str, attachments: list[Path], *, quiet: bool = False,
    mode: str = MODE_FULL, stop_event: threading.Event | None = None,
) -> tuple[bool, str]:
    if mode not in MODES:
        raise ValueError(f"Unknown AKHIL mode: {mode}")
    project = remember_project(state, path)
    if stop_event and stop_event.is_set():
        raise RuntimeError("Request stopped.")
    ready = [agent for agent in AGENTS if ai_router.available(agent)]
    if stop_event and stop_event.is_set():
        raise RuntimeError("Request stopped.")
    images = [str(item) for item in attachments if item.suffix.lower() in IMAGE_TYPES]
    if not quiet:
        print("AKHIL is working...", flush=True)
    attempted: set[str] = set()
    while True:
        agent = select_agent(state, [item for item in ready if item not in attempted])
        session = project["sessions"].get(agent) if mode == MODE_FULL else None
        full_prompt = context_for(project, path, agent, prompt, attachments, mode)
        success, new_session, tokens, result = ai_router.run_agent(
            agent, full_prompt, session, cwd=path, images=images,
            attachments=[str(item) for item in attachments], show_progress=not quiet, mode=mode,
            stop_event=stop_event,
        )
        if new_session and mode == MODE_FULL:
            project["sessions"][agent] = new_session
        state["runs"].append(
            {"at": now_utc().isoformat(), "agent": agent, "tokens": tokens or 0, "measured": tokens is not None}
        )
        limit_hit = not success and any(
            phrase in result.lower() for phrase in ("rate limit", "usage limit", "quota exceeded", "limit reached")
        )
        if limit_hit:
            state["cooldowns"][agent] = (now_utc() + COOLDOWN).isoformat()
        attempted.add(agent)
        if not limit_hit or stop_event and stop_event.is_set() or not any(
            item not in attempted and not cooling_down(state, item) for item in ready
        ):
            break
        if not quiet:
            print(f"{agent} reached its limit. Trying another signed-in account...", flush=True)
    if not quiet:
        print(result or "No final response was returned.")
    if success:
        project["last_agent"] = agent
        project["last_mode"] = mode
        project_history(project).append({
            "at": now_utc().isoformat(), "user": prompt, "assistant": result,
            "attachments": [str(item) for item in attachments],
        })
        project["recent"].append({"user": prompt[:1200], "assistant": result[-1600:]})
        project["recent"] = project["recent"][-4:]
    cutoff = now_utc() - WINDOW
    state["runs"] = [run for run in state["runs"] if datetime.fromisoformat(run["at"]) >= cutoff]
    save_state(state)
    if not success and not quiet:
        print("This run failed. Inspect any file edits before retrying.")
    return success, result or "No final response was returned."


def run_prompt(state: dict, path: Path, prompt: str, attachments: list[Path], mode: str = MODE_FULL) -> bool:
    return run_prompt_result(state, path, prompt, attachments, mode=mode)[0]


def show_usage(state: dict) -> None:
    totals = token_totals(state)
    quotas = {
        "codex": usage_sources.codex_used_percent(usage_sources.codex_rate_limits()),
        "claudeA": usage_sources.claude_rate_limit("claudeA"),
        "claudeB": usage_sources.claude_rate_limit("claudeB"),
    }
    print("Tokens in local Codex/Claude session records in the last 5 hours:")
    for agent in AGENTS:
        status = "signed in" if ai_router.available(agent) else "not signed in"
        if cooling_down(state, agent):
            status = "cooldown"
        quota_text = f", quota {quotas[agent]:g}% used" if quotas[agent] is not None else ", quota unknown"
        print(f"  {agent}: {totals[agent]:,} ({status}{quota_text})")
    print("Quota is the most used reported window. Claude percentages require a recent status-line update.")
    print("Local VS Code sessions are included; browser/cloud use may be missing from token counts.")
    if any(quotas[agent] is None for agent in AGENTS):
        print("Routing falls back to local token counts while any account quota is unknown.")


def morning_check(path: Path | None = None) -> int:
    """Check Codex and walk through both interactive Claude quota snapshots."""
    if not sys.stdin.isatty():
        print("Run 'akhil morning' in an interactive VS Code terminal.")
        return 1
    path = path or ai_router.ROOT
    codex = usage_sources.codex_used_percent(usage_sources.codex_rate_limits())
    print(f"Codex: {codex:g}% used" if codex is not None else "Codex: quota unknown")
    print("Opening Codex. You can type /exit immediately; its quota was checked automatically.")
    try:
        input("Press Enter to open Codex...")
        subprocess.run([shutil.which("codex") or "codex"], cwd=path, check=False)
    except EOFError:
        print("Morning check stopped: this terminal cannot accept input.")
        return 1
    except OSError as exc:
        print(f"Codex: could not open the interactive window ({exc})")
    for agent, label in (("claudeA", "Claude A"), ("claudeB", "Claude B")):
        print(f"\nOpening {label}. Send one short message, then type /exit.")
        print("The message lets Claude update AKHIL's usage reading.")
        try:
            input("Press Enter to open Claude...")
        except EOFError:
            print("Morning check stopped: this terminal cannot accept input.")
            return 1
        started_at = now_utc().timestamp()
        try:
            subprocess.run(["claude"], cwd=path, env=ai_router.agent_env(agent), check=False)
        except OSError as exc:
            print(f"{label}: could not open Claude ({exc})")
            continue
        snapshot = STATE_DIR / f"{agent}_limits.json"
        try:
            updated = snapshot.stat().st_mtime >= started_at
        except OSError:
            updated = False
        quota = usage_sources.claude_rate_limit(agent) if updated else None
        if quota is None:
            print(f"{label}: no new quota reading was captured.")
        else:
            print(f"{label}: {quota:g}% used (captured now)")
    print("\nMorning check finished. Type /usage in AKHIL to see all three readings.")
    print("Claude readings expire after 15 minutes; AKHIL then uses local token estimates.")
    return 0


def main() -> int:
    try:
        state = load_state()
        project_path = history_picker(state) or Path.cwd().resolve()
        remember_project(state, project_path)
        attachments: list[Path] = []
        print(f"Opened {project_path}")
        print("AKHIL ready. Type a prompt, /mode full, /mode plan, history, +, /paste, /usage, /project PATH, or /exit.")
        while True:
            try:
                line = input(f"AKHIL [{project_path.name}]> ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                return 0
            if not line:
                continue
            lower = line.lower()
            if lower in ("/exit", "/quit", "exit", "quit"):
                return 0
            if lower in ("history", "/history"):
                selected = history_picker(state)
                if selected:
                    project_path = selected
                    attachments.clear()
                    remember_project(state, project_path)
                    print(f"Opened {project_path}")
                continue
            if lower in ("/usage", "usage", "/status"):
                show_usage(state)
                continue
            if lower in ("/mode full", "/mode plan"):
                state["mode"] = MODE_FULL if lower.endswith("full") else MODE_PLAN
                save_state(state)
                print("Mode: Full access" if state["mode"] == MODE_FULL else "Mode: Plan")
                continue
            if lower.startswith("/project "):
                selected = Path(line.split(" ", 1)[1].strip(' "')).expanduser().resolve()
                if selected.is_dir():
                    project_path = selected
                    attachments.clear()
                    remember_project(state, project_path)
                    print(f"Opened {project_path}")
                else:
                    print("That project folder does not exist.")
                continue
            if lower == "/qa" or lower.startswith("/qa "):
                try:
                    from .qa import cli as qa_cli
                except ImportError:
                    from qa import cli as qa_cli
                qa_cli.main(line[3:].split())
                continue
            if lower == "+" or lower.startswith("+ "):
                item = choose_attachment() if lower == "+" else Path(line[2:].strip().strip('"')).expanduser().resolve()
                if item and item.is_file():
                    attachments.append(item)
                    print(f"Attached {item.name} for the next prompt.")
                elif item:
                    print("That file does not exist.")
                continue
            if lower == "/paste":
                print("Paste a multiline prompt. Enter .end on its own line to send.")
                lines = []
                while True:
                    try:
                        piece = input()
                    except EOFError:
                        break
                    if piece.strip() == ".end":
                        break
                    lines.append(piece)
                line = "\n".join(lines).strip()
                if not line:
                    continue
            try:
                if run_prompt(state, project_path, line, attachments, current_mode(state)):
                    attachments.clear()
            except KeyboardInterrupt:
                print("\nAKHIL stopped the run. Check for partial file edits before retrying.")
            except (OSError, RuntimeError, ValueError) as exc:
                print(f"AKHIL error: {exc}")
    except (OSError, ValueError) as exc:
        print(f"AKHIL could not start: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    try:
        if len(sys.argv) == 2 and sys.argv[1].lower() == "morning":
            with single_instance():
                result = morning_check(Path.cwd().resolve())
                if result == 0:
                    state = load_state()
                    state["morning_check_date"] = check_day()
                    save_state(state)
                raise SystemExit(result)
        if len(sys.argv) >= 2 and sys.argv[1].lower() == "qa":
            try:
                from .qa import cli as qa_cli
            except ImportError:
                from qa import cli as qa_cli
            raise SystemExit(qa_cli.main(sys.argv[2:]))
        if len(sys.argv) >= 2 and sys.argv[1].lower() == "review":
            try:
                from . import review as review_module
            except ImportError:
                import review as review_module
            raise SystemExit(review_module.main(sys.argv[2:]))
        if len(sys.argv) == 2 and sys.argv[1].lower() == "terminal":
            with single_instance():
                raise SystemExit(main())
        if len(sys.argv) > 1:
            print("Usage: akhil [terminal | morning | qa PRODUCT --recall | review \"goal\" [--repo DIR] [--test CMD] [--check CMD]]", file=sys.stderr)
            raise SystemExit(2)
        with single_instance():
            try:
                from .akhil_gui import main as gui_main
            except ImportError:
                from akhil_gui import main as gui_main
            raise SystemExit(gui_main())
    except RuntimeError as exc:
        print(f"AKHIL: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
