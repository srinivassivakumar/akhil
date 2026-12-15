import unittest
from io import StringIO
from datetime import datetime, timedelta, timezone
from subprocess import CompletedProcess
from unittest.mock import patch

from tools import ai_router


class RouterTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime.now(timezone.utc)

    def test_recent_tokens_ignores_expired_runs(self):
        state = {
            "runs": [
                {"at": (self.now - timedelta(minutes=5)).isoformat(), "agent": "codex", "tokens": 8000},
                {"at": (self.now - timedelta(hours=6)).isoformat(), "agent": "codex", "tokens": 9000},
            ]
        }
        self.assertEqual(ai_router.recent_tokens(state, self.now)["codex"], 8000)

    def test_stays_with_session_until_usage_gap_is_material(self):
        state = {
            "runs": [{"at": self.now.isoformat(), "agent": "codex", "tokens": 20000}],
            "last_agent": "codex",
        }
        self.assertEqual(ai_router.choose_agent(state, ["codex", "claudeA"]), "codex")
        state["runs"][0]["tokens"] = 30000
        self.assertEqual(ai_router.choose_agent(state, ["codex", "claudeA"]), "claudeA")

    def test_usage_parses_both_cli_formats(self):
        self.assertEqual(
            ai_router.usage_tokens({"usage": {"input_tokens": 100, "output_tokens": 20}}, "codex"), 120
        )
        self.assertEqual(
            ai_router.usage_tokens(
                {"usage": {"input_tokens": 10, "output_tokens": 5, "cache_read_input_tokens": 90}}, "claudeA"
            ), 105
        )
        self.assertEqual(
            ai_router.usage_tokens({"modelUsage": {"sonnet": {"inputTokens": 10, "outputTokens": 5}}}, "claudeB"), 15
        )

    def test_cooldown_expires(self):
        state = {"cooldowns": {"claudeA": (self.now + timedelta(minutes=30)).isoformat()}}
        self.assertTrue(ai_router.cooling_down(state, "claudeA", self.now))
        self.assertFalse(ai_router.cooling_down(state, "claudeA", self.now + timedelta(hours=1)))

    def test_codex_login_status_can_be_on_stderr(self):
        response = CompletedProcess(["codex", "login", "status"], 0, "", "Logged in using ChatGPT")
        with patch.object(ai_router.subprocess, "run", return_value=response):
            self.assertTrue(ai_router.available("codex"))

    def test_reads_codex_json_events_without_a_live_request(self):
        class FakeProcess:
            stdin = StringIO()
            stdout = StringIO(
                '{"type":"thread.started","thread_id":"abc"}\n'
                '{"type":"item.completed","item":{"type":"agent_message","text":"Done"}}\n'
                '{"type":"turn.completed","usage":{"input_tokens":100,"output_tokens":20}}\n'
            )

            def wait(self):
                return 0

        with patch.object(ai_router.subprocess, "Popen", return_value=FakeProcess()):
            self.assertEqual(ai_router.run_agent("codex", "task", None), (True, "abc", 120, "Done"))

    def test_reads_claude_result_without_a_live_request(self):
        class FakeProcess:
            stdin = StringIO()
            stdout = StringIO(
                '{"type":"result","session_id":"abc","result":"Done","is_error":false,'
                '"usage":{"input_tokens":10,"output_tokens":5,"cache_read_input_tokens":90}}\n'
            )

            def wait(self):
                return 0

        with patch.object(ai_router.subprocess, "Popen", return_value=FakeProcess()):
            self.assertEqual(ai_router.run_agent("claudeA", "task", None), (True, "abc", 105, "Done"))

    def test_missing_completion_is_a_failure(self):
        class FakeProcess:
            stdin = StringIO()
            stdout = StringIO('{"type":"thread.started","thread_id":"abc"}\n')

            def wait(self):
                return 0

        with patch.object(ai_router.subprocess, "Popen", return_value=FakeProcess()):
            success, session, tokens, message = ai_router.run_agent("codex", "task", None)
        self.assertFalse(success)
        self.assertEqual(session, "abc")
        self.assertIsNone(tokens)
        self.assertIn("without a completed response", message)


if __name__ == "__main__":
    unittest.main()
