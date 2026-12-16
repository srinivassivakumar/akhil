# AKHIL

Run `.\akhil.cmd` from this repository, or type `akhil` after adding this checkout to your PATH with `.\tools\install-akhil.ps1`. AKHIL opens a desktop chat window. Write a request in the prompt box and press **Enter** or **Send**. Use **Shift+Enter** for a new line.

Click **X** in the upper right to close AKHIL and return to your terminal. If a request is running, AKHIL stops that CLI process before closing; a stopped request may have made partial file changes.

Choose **Full access** or **Plan** in the chat header. Full access is the default and lets the coding agent act without permission prompts. Plan lets it read project files and return a plan; it cannot edit the project or run commands that change it. Plan requests use a fresh read-only session, so they never resume a writable session. Your choice is saved for the next launch.

The **+** button beside the prompt opens a file picker for images, documents, and other files. You can attach several files, remove one with its **×** chip, and send them with your next request. An image is also passed to Codex as an image attachment when Codex handles the request. Other files are passed as paths for the coding agent to inspect.

The workspace sidebar and **Switch project** button show recent AKHIL and VS Code folders. AKHIL keeps each project's agent sessions and chat history in its local state, shows only that project's conversation, and keeps answers focused on the selected project. Click **History** to browse earlier chats for that project. Older chats are available only if an earlier AKHIL version saved them.

The desktop chat starts without a persistent CMD window. While a request runs, AKHIL hides new CMD windows opened by child tools and closes those windows when the request finishes.

AKHIL chooses among signed-in Codex and two Claude Code profiles in the background. The chat shows only your requests and AKHIL's answers. It reads available quota snapshots when routing; if one is unavailable, it uses local token counts. A request that reports a usage limit makes AKHIL avoid that account for an hour on later requests. It does not automatically repeat a failed request because the first attempt may have edited files.

For terminal-only use, run `akhil terminal`. Type `/mode full` or `/mode plan` to change modes. The terminal also supports `+` for a file picker, `+ PATH`, `/paste`, `/usage`, `/project PATH`, `history`, and `exit`. Run `akhil morning` only when you specifically want to open interactive account sessions to refresh Claude's quota status-line snapshots. The normal chat flow does not interrupt a prompt for this check. Claude snapshots expire after 15 minutes; local token counts are used when they are stale.

Only one AKHIL window can use its state at once. Before using a second Claude account, sign in with `.\tools\claude-profile.ps1 -Profile secondary`. Its default profile folder is `~/.claude-akhil-secondary`; `AKHIL_CLAUDE_B_CONFIG_DIR` can point to an existing second profile.
