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

    def test_token_fallback_can_select_each_of_the_three_accounts(self):
        state = {"runs": [], "cooldowns": {}}
        with (
            patch.object(akhil.usage_sources, "codex_rate_limits", return_value=None),
            patch.object(akhil.usage_sources, "claude_rate_limit", return_value=None),
        ):
            for selected in akhil.AGENTS:
                totals = {agent: 9000 for agent in akhil.AGENTS}
                totals[selected] = 100
                with patch.object(akhil.usage_sources, "local_token_totals", return_value=totals):
                    self.assertEqual(akhil.select_agent(state, list(akhil.AGENTS)), selected)

    def test_rate_limit_retries_same_prompt_on_another_account(self):
        state = {"projects": {}, "runs": [], "cooldowns": {}}
        first = (False, None, 5, "rate limit reached")
        second = (True, "new-session", 20, "Answered using the project")
        with (
            patch.object(akhil.ai_router, "available", return_value=True),
            patch.object(akhil, "select_agent", side_effect=["codex", "claudeA"]),
            patch.object(akhil.ai_router, "run_agent", side_effect=[first, second]) as run,
            patch.object(akhil, "save_state"),
        ):
            success, answer = akhil.run_prompt_result(state, Path("C:/finops"), "Explain this repo", [], quiet=True)
        self.assertTrue(success)
        self.assertEqual(answer, "Answered using the project")
        self.assertEqual(run.call_count, 2)
        self.assertEqual(run.call_args_list[0].args[0], "codex")
        self.assertEqual(run.call_args_list[1].args[0], "claudeA")
        self.assertIn("codex", state["cooldowns"])
        self.assertEqual(len(state["projects"][str(Path("C:/finops"))]["history"]), 1)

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
        self.assertIn("Keep this conversation focused on the active project", same_agent_text)
        self.assertIn("ExampleProject", same_agent_text)

    def test_history_keeps_all_chats_in_their_own_project(self):
        state = {"projects": {}, "runs": [], "cooldowns": {}}
        project_path = Path("C:/finops")
        other_path = Path("C:/other")
        with (
            patch.object(akhil, "save_state"),
            patch.object(akhil.ai_router, "available", return_value=True),
            patch.object(akhil, "select_agent", return_value="codex"),
            patch.object(akhil.ai_router, "run_agent", return_value=(True, "session", 12, "FinOps answer")),
        ):
            for number in range(6):
                akhil.run_prompt_result(state, project_path, f"FinOps question {number}", [], quiet=True)
            other = akhil.remember_project(state, other_path)
        project = state["projects"][str(project_path.resolve())]
        self.assertEqual(len(akhil.project_history(project)), 6)
        self.assertEqual(len(project["recent"]), 4)
        self.assertEqual(project["history"][0]["user"], "FinOps question 0")
        self.assertEqual(akhil.project_history(other), [])

    def test_older_recent_chats_appear_in_history(self):
        project = {"recent": [{"user": "Earlier question", "assistant": "Earlier answer"}]}
        self.assertEqual(akhil.project_history(project)[0]["user"], "Earlier question")

    def test_context_includes_attachment_path(self):
        project = {"last_agent": "codex", "recent": []}
        text = akhil.context_for(project, Path("C:/ExampleProject"), "codex", "Review", [Path("C:/image.png")])
        self.assertIn("image.png", text)

    def test_multiline_paste_sends_one_request(self):
        state = {"projects": {}, "runs": [], "cooldowns": {}}
        captured = []

        def fake_run(_state, _path, prompt, _attachments, _mode):
            captured.append(prompt)
            return True

        with (
            patch.object(akhil, "load_state", return_value=state),
            patch.object(akhil, "save_state"),
            patch.object(akhil, "history_picker", return_value=None),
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
            patch("builtins.input", return_value="exit"),
            patch("sys.stdout", new_callable=StringIO) as output,
        ):
            self.assertEqual(akhil.main(), 0)
        picker.assert_called_once()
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

    def test_normal_prompts_never_open_interactive_account_checks(self):
        state = {"projects": {}, "runs": [], "cooldowns": {}}
        prompts = []

        def fake_run(_state, _path, prompt, _attachments, mode):
            self.assertEqual(mode, akhil.MODE_FULL)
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
        check.assert_not_called()
        self.assertEqual(prompts, ["first request", "second request"])

    def test_quiet_request_keeps_routing_and_returns_answer(self):
        state = {"projects": {}, "runs": [], "cooldowns": {}}
        image = Path("C:/example.png")
        document = Path("C:/example.pdf")
        with (
            patch.object(akhil, "save_state"),
            patch.object(akhil.ai_router, "available", return_value=True),
            patch.object(akhil, "select_agent", return_value="codex"),
            patch.object(akhil.ai_router, "run_agent", return_value=(True, "session", 12, "Done")) as run,
            patch("sys.stdout", new_callable=StringIO) as output,
        ):
            self.assertEqual(
                akhil.run_prompt_result(state, Path("C:/project"), "Review", [image, document], quiet=True),
                (True, "Done"),
            )
        self.assertEqual(output.getvalue(), "")
        self.assertEqual(run.call_args.kwargs["images"], [str(image)])
        self.assertEqual(run.call_args.kwargs["attachments"], [str(image), str(document)])
        self.assertFalse(run.call_args.kwargs["show_progress"])

    def test_plan_never_resumes_writable_session(self):
        state = {"projects": {}, "runs": [], "cooldowns": {}}
        path = Path("C:/project")
        with (
            patch.object(akhil, "save_state"),
            patch.object(akhil.ai_router, "available", return_value=True),
            patch.object(akhil, "select_agent", return_value="codex"),
            patch.object(akhil.ai_router, "run_agent", return_value=(True, "plan-session", 12, "Plan")) as run,
        ):
            akhil.remember_project(state, path)["sessions"]["codex"] = "writable-session"
            akhil.run_prompt_result(state, path, "Plan this", [], quiet=True, mode=akhil.MODE_PLAN)
        self.assertIsNone(run.call_args.args[2])
        self.assertEqual(run.call_args.kwargs["mode"], akhil.MODE_PLAN)
        self.assertIn("Do not edit files", run.call_args.args[1])
        self.assertEqual(state["projects"][str(path.resolve())]["sessions"]["codex"], "writable-session")

    def test_terminal_mode_switch_applies_to_next_request(self):
        state = {"projects": {}, "runs": [], "cooldowns": {}}
        modes = []
        with (
            patch.object(akhil, "load_state", return_value=state),
            patch.object(akhil, "save_state"),
            patch.object(akhil, "history_picker", return_value=None),
            patch.object(akhil, "run_prompt", side_effect=lambda *args: modes.append(args[-1]) or True),
            patch("builtins.input", side_effect=["/mode plan", "Plan this", "/mode full", "Do this", "/exit"]),
            patch("sys.stdout", new_callable=StringIO),
        ):
            self.assertEqual(akhil.main(), 0)
        self.assertEqual(modes, [akhil.MODE_PLAN, akhil.MODE_FULL])


if __name__ == "__main__":
    unittest.main()
