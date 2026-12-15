# AKHIL in VS Code

Open a VS Code terminal and type `akhil` after running the installer and restarting VS Code. From this repository's root, you can run `.\akhil.cmd` immediately.

AKHIL opens a clickable picker at startup with up to five recently used local project folders from AKHIL and VS Code. Double-click a project, or select it and click **Open selected project**. If you close the picker without choosing, AKHIL uses the terminal's current folder. Type `exit` at the `AKHIL>` prompt to return to the normal terminal. The `history` command opens the picker again later.

On the first real AKHIL prompt each day, AKHIL checks usage before sending that same prompt. It reads Codex's quota directly, then opens Codex, Claude A, and Claude B in sequence. In Codex, type `/exit` immediately; no extra model request is needed. In each Claude window, send one short message and type `/exit` so its status line can capture a new reading. After the three windows close, AKHIL sends your original prompt to the selected agent and prints its answer. The check runs once per India calendar day, even if AKHIL stays open overnight. You can also run `akhil morning` separately (or `.\akhil.cmd morning` from this folder) to perform the check before writing a prompt. If a Claude reading was not captured, AKHIL says so. Type `/usage` inside AKHIL to see all three. Claude readings are used for routing for 15 minutes; after that AKHIL uses local token counts as an estimate. A morning check cannot provide an exact balance for the whole day, especially if you also use the accounts in a browser or on another device.

At the `AKHIL>` prompt:

- Type a normal request to send it to one coding agent.
- Type `history` to open the recent-project picker again.
- Type `/project C:\path\to\project` to add or switch to a project folder.
- Type `+` to choose an image or document with a file picker. It is attached to the next request. `+ C:\path\to\file` also works.
- Type `/paste` for a multiline request, then enter `.end` on its own line to send it.
- Type `/usage` to inspect AKHIL's local counters. Type `exit` or `/exit` to close AKHIL.

AKHIL chooses one of Codex, the existing Claude login, and the second Claude login. It reads local Codex and Claude session records, including VS Code extension sessions. It reads Codex's official rate-limit snapshot and captures Claude's documented five-hour and seven-day percentages through a small status-line script. When every available account has a fresh quota percentage, AKHIL chooses the least used quota. Otherwise it uses local token counts from the past five hours. If an account reports at least 90% used and another is available, AKHIL prefers the other. Account selection stays out of the normal prompt view. For a given project, AKHIL resumes each account's own session when it returns to that account. When it switches accounts, it passes a short recent exchange and asks the new agent to read project handoff files if present.

Before the second Claude account can be used, run `.\tools\claude-profile.ps1 -Profile secondary` from this repository's root and sign in through Claude's normal flow. Its default profile folder is `~/.claude-akhil-secondary`; set `AKHIL_CLAUDE_B_CONFIG_DIR` to reuse a profile in another folder. Inside Claude, use `/status` to confirm the account, then `/exit`.

The local counters include sessions stored on this computer, even if they were created in the VS Code chat panels. Browser, cloud, or other-device usage may be absent from local records. Codex quota data is queried directly. Claude quota snapshots come from the status-line data of an interactive Claude session. AKHIL's headless Claude requests do not trigger that status line, so Claude percentages can remain unknown even after using AKHIL. AKHIL treats snapshots older than 15 minutes as unknown and falls back to local token counts. To see the live Claude quota yourself, use `/status` in Claude Code. If a CLI reports a usage limit, AKHIL skips that account for an hour and selects another available account for the next request. It does not automatically repeat a request after a failed run, because that run might already have edited files.

AKHIL accepts one-line requests. For longer pasted instructions, type `/paste`, paste your text, then enter `.end` on its own line. A long-running request prints a progress reminder. Press Ctrl+C to stop the child CLI; inspect partial file edits before retrying. Only one AKHIL window can be active at once so its history is not overwritten.
