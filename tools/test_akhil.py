import unittest
import os
import time
import json
from io import StringIO
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from tools import akhil


class AkhilTests(unittest.TestCase):
    def test_selects_least_used_signed_in_account(self):
        now = datetime.now(timezone.utc)
        state = {
            "runs": [
                {"at": now.isoformat(), "agent": "codex", "tokens": 4000},
                {"at": now.isoformat(), "agent": "claudeA", "tokens": 2000},
                {"at": (now - timedelta(hours=6)).isoformat(), "agent": "claudeB", "tokens": 9000},
            ],
            "cooldowns": {},
        }
        with (
            patch.object(akhil.usage_sources, "local_token_totals", return_value={agent: 0 for agent in akhil.AGENTS}),
            patch.object(akhil.usage_sources, "codex_rate_limits", return_value=None),
            patch.object(akhil.usage_sources, "claude_rate_limit", return_value=None),
        ):
            self.assertEqual(akhil.select_agent(state, list(akhil.AGENTS)), "claudeB")

    def test_prefers_fresh_quota_when_all_accounts_report_it(self):
        state = {"runs": [], "cooldowns": {}}
        quotas = {"claudeA": 70, "claudeB": 20}
        with (
            patch.object(akhil.usage_sources, "local_token_totals", return_value={agent: 0 for agent in akhil.AGENTS}),
            patch.object(akhil.usage_sources, "codex_rate_limits", return_value={"rateLimits": {"primary": {"usedPercent": 55}}}),
            patch.object(akhil.usage_sources, "claude_rate_limit", side_effect=lambda agent: quotas[agent]),
        ):
            self.assertEqual(akhil.select_agent(state, list(akhil.AGENTS)), "claudeB")

    def test_context_passes_recent_exchange_when_account_changes(self):
        project = {
            "last_agent": "codex",
            "recent": [{"user": "Fix login", "assistant": "Changed login_screen.dart"}],
        }
        text = akhil.context_for(project, Path("C:/ExampleProject"), "claudeA", "Check the result", [])
        self.assertIn("Fix login", text)
        self.assertIn("Check the result", text)
        same_agent_text = akhil.context_for(project, Path("C:/ExampleProject"), "codex", "Check the result", [])
        self.assertNotIn("Fix login", same_agent_text)

    def test_context_includes_attachment_path(self):
        project = {"last_agent": "codex", "recent": []}
        text = akhil.context_for(project, Path("C:/ExampleProject"), "codex", "Review", [Path("C:/image.png")])
        self.assertIn("image.png", text)

    def test_multiline_paste_sends_one_request(self):
        state = {"projects": {}, "runs": [], "cooldowns": {}}
        captured = []

        def fake_run(_state, _path, prompt, _attachments):
            captured.append(prompt)
            return True

        with (
            patch.object(akhil, "load_state", return_value=state),
            patch.object(akhil, "save_state"),
            patch.object(akhil, "history_picker", return_value=None),
            patch.object(akhil, "first_prompt_check"),
            patch.object(akhil, "run_prompt", side_effect=fake_run),
            patch("builtins.input", side_effect=["/paste", "first line", "second line", ".end", "/exit"]),
            patch("sys.stdout", new_callable=StringIO),
        ):
            self.assertEqual(akhil.main(), 0)
        self.assertEqual(captured, ["first line\nsecond line"])

    def test_second_window_cannot_take_same_state_lock(self):
        with TemporaryDirectory() as folder, patch.object(akhil, "STATE_DIR", Path(folder)):
            with akhil.single_instance():
                with self.assertRaisesRegex(RuntimeError, "already open"):
                    with akhil.single_instance():
                        pass

    def test_startup_opens_selected_project_and_exit_closes(self):
        state = {"projects": {}, "runs": [], "cooldowns": {}}
        selected = Path("C:/ExampleProject")
        with (
            patch.object(akhil, "load_state", return_value=state),
            patch.object(akhil, "save_state"),
            patch.object(akhil, "history_picker", return_value=selected) as picker,
            patch.object(akhil, "first_prompt_check") as check,
            patch("builtins.input", return_value="exit"),
            patch("sys.stdout", new_callable=StringIO) as output,
        ):
            self.assertEqual(akhil.main(), 0)
        picker.assert_called_once()
        check.assert_not_called()
        self.assertIn("Opened", output.getvalue())

    def test_recent_projects_includes_vscode_folders(self):
        with TemporaryDirectory() as folder:
            base = Path(folder)
            project = base / "Example Project"
            project.mkdir()
            record = base / "Code" / "User" / "workspaceStorage" / "one" / "workspace.json"
            record.parent.mkdir(parents=True)
            record.write_text(json.dumps({"folder": project.as_uri()}), encoding="utf-8")
            with patch.dict(os.environ, {"APPDATA": str(base)}):
                recent = akhil.recent_projects({"projects": {}})
            self.assertEqual([Path(path) for path, _ in recent], [project])

    def test_morning_check_reports_only_new_claude_readings(self):
        with TemporaryDirectory() as folder:
            snapshots = Path(folder)
            old = snapshots / "claudeA_limits.json"
            old.write_text("old", encoding="utf-8")
            os.utime(old, (time.time() - 3600, time.time() - 3600))

            commands = []

            def open_agent(command, **kwargs):
                commands.append(command[0])
                if kwargs.get("env", {}).get("CLAUDE_CONFIG_DIR"):
                    captured = snapshots / "claudeB_limits.json"
                    captured.write_text("new", encoding="utf-8")
                    os.utime(captured, (time.time() + 5, time.time() + 5))

            with (
                patch.object(akhil, "STATE_DIR", snapshots),
                patch.object(akhil.sys.stdin, "isatty", return_value=True),
                patch("builtins.input", return_value=""),
                patch.object(akhil.subprocess, "run", side_effect=open_agent),
                patch.object(akhil.usage_sources, "codex_rate_limits", return_value={"rateLimits": {"primary": {"usedPercent": 30}}}),
                patch.object(akhil.usage_sources, "claude_rate_limit", return_value=40),
                patch("sys.stdout", new_callable=StringIO) as output,
            ):
                self.assertEqual(akhil.morning_check(), 0)
            self.assertIn("Claude A: no new quota reading", output.getvalue())
            self.assertIn("Claude B: 40% used", output.getvalue())
            # codex may be resolved to a full npm shim path (codex.CMD) on Windows, so compare program names
            self.assertEqual([Path(item).stem.lower() for item in commands], ["codex", "claude", "claude"])

    def test_first_prompt_checks_once_then_keeps_original_prompt(self):
        state = {"projects": {}, "runs": [], "cooldowns": {}}
        prompts = []

        def fake_run(_state, _path, prompt, _attachments):
            prompts.append(prompt)
            return True

        with (
            patch.object(akhil, "load_state", return_value=state),
            patch.object(akhil, "save_state"),
            patch.object(akhil, "history_picker", return_value=None),
            patch.object(akhil, "morning_check", return_value=0) as check,
            patch.object(akhil, "run_prompt", side_effect=fake_run),
            patch("builtins.input", side_effect=["first request", "second request", "/exit"]),
            patch("sys.stdout", new_callable=StringIO),
        ):
            self.assertEqual(akhil.main(), 0)
        self.assertEqual(check.call_count, 1)
        self.assertEqual(prompts, ["first request", "second request"])


if __name__ == "__main__":
    unittest.main()
