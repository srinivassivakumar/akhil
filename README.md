# AKHIL

Sri's Ai agent based on his first electronics mentor Akhil

AKHIL opens a desktop chat window for coding requests. It chooses among three signed-in accounts in the background, keeps per-project context, and has a visible + button for images, documents, and other files.

## Set up on Windows

1. Install Python 3.10 or newer, the Codex CLI, and Claude Code CLI. Run `python -m pip install Pillow` for the illustrated desktop backdrop.
2. Sign in to Codex with ChatGPT and to Claude Code with the first Claude subscription.
3. From this repository's root, run `.\tools\claude-profile.ps1 -Profile secondary` and sign in with the second Claude subscription. Its default profile folder is `~/.claude-akhil-secondary`. If you already have a separate Claude Code profile elsewhere, set `AKHIL_CLAUDE_B_CONFIG_DIR` to that folder instead.
4. Run `python .\tools\install_akhil_statusline.py` to enable Claude usage snapshots in both profiles.
5. Run `.\tools\install-akhil.ps1`, restart VS Code, and type `akhil` in a VS Code terminal. You can also run `.\akhil.cmd` from this folder without changing PATH.

To reuse an existing second Claude profile, set `AKHIL_CLAUDE_B_CONFIG_DIR` to its folder before step 4. In PowerShell, for example: `[Environment]::SetEnvironmentVariable('AKHIL_CLAUDE_B_CONFIG_DIR', 'C:\path\to\second-profile', 'User')`. Restart the terminal afterward.

Normal prompts go straight to the chat. Run `akhil morning` separately if you want to refresh interactive Claude quota snapshots. AKHIL uses local token estimates when snapshots are unavailable or older than 15 minutes.

Use the workspace sidebar to switch folders, **History** to review that project's chats, **+ Attach** to add files, and **Enter** to send (**Shift+Enter** adds a new line). Choose **Full access** to let AKHIL act without permission prompts, or **Plan** to get a read-only plan. AKHIL keeps answers focused on the selected project. Run `akhil terminal` for the original terminal interface, where `/mode full` and `/mode plan` switch modes. See [the full guide](docs/AKHIL.md).

## QA: checking screens the way the human tester did

`akhil qa genbi --recall` (or `/qa genbi --recall` inside AKHIL) replays 26 saved snapshots of bugs a human tester or demo giver found and prints how many the checks catch. `akhil qa --list` shows the bug corpus, and `akhil qa --check screen.json` runs every check on one screen snapshot. The checks are plain code (no AI call): unreadable text, impossible dates and numbers, counts that do not match their lists, clicks that do nothing, misaligned or overlapping elements, destructive buttons with no confirmation, junk accepted by forms, console and network errors, and AI answers missing required facts or citing missing files. This replays saved snapshots; it does not yet drive the real apps. More commands: `akhil qa --mutate` plants 21 faults in a clean screen and checks each is noticed; `akhil qa genbi --run --snapshots DIR [--agents] [--role R]` checks a folder of screen snapshots against the 15 expected flows in `qa-data/spec/genbi/flows.json` and writes a PASS, FAIL or INCOMPLETE report (a run that skips a flow is never a pass); `--agents` also runs the tester and then a reviewer on a different account, using the prompts in `tools/qa/agents/`; `--fix --repo DIR --verify "COMMAND"` tries each error finding on a throwaway `qa-fix/` git branch, at most three attempts, with edits to tests, the spec, the corpus and the checks blocked by a hook and re-checked afterwards, and a new regression test required; `akhil qa PRODUCT --logs [--since 24h]` reads each VM's container and system logs (read-only, through the Proxmox host) and runs the log checks: repeated errors, database refusals the app should have validated, missing tables, failed jobs; `--nightly` runs the recall and mutation checks once a day when quota allows (`tools/qa-nightly.ps1` is provided for Task Scheduler and is not registered by default). Data lives in `qa-data/` (`corpus/`, `products/`, `escapes.md`), code in `tools/qa/`, and the web-stack guidance for the tester and fixer in `tools/qa/skills/`.

## Review: Claude and Codex check each other, AKHIL judges

`akhil review "Fix the login bug" --repo DIR --test "COMMAND" --check "COMMAND"` runs a supervised change in a git worktree on its own branch (your checkout is never touched). Claude fixes the code, Codex writes the tests, then AKHIL measures the facts itself (do the tests pass, do the new tests fail on the old code), Codex reviews Claude's diff, Claude reviews Codex's tests, and AKHIL answers `PASS` or `FAIL` with one line why. Nobody receives the whole chat: reviewers get the goal, the rules, one diff and the measured facts. AKHIL's verdict is a Claude call with no tools and no MCP servers, so it cannot browse or run anything. It stops after 3 attempts.

When a separate `--check` command (which no agent sees) disagrees with AKHIL's verdict, AKHIL writes a new rule, or tightens one, in `tools/qa/skills/code_review_rules.md` (at most 12 rules). `akhil review wrong "what was wrong"` does the same from a person's feedback. `AKHIL_RULES_FILE` points the run at a different rules file. Codex reviewers run in a read-only sandbox, so they are not tool-less.

## Hide the project

The sidebar's **Project names: shown/hidden** switch hides the active project's name and folder, shows `Project 1, 2, ...` in the sidebar and menus, and masks project paths, project names and your home folder in the chat and history text. Saved chats are not changed. Set `AKHIL_HIDE_PROJECTS=1` to start hidden. `AKHIL_STATE_DIR` points AKHIL at a different state folder.

## Data

AKHIL stores its state in `~/.akhil/state.json`. Codex and Claude keep their own session histories and account data in their normal profile folders. The repository contains only the application code, tests, and documentation; do not commit those local profile or state folders.

## Check

Run `python -B -m unittest discover -s tools -p 'test_*.py' -q` from the repository root.
