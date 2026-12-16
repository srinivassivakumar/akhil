import json
import io
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from tools import usage_sources
from tools import akhil_statusline
from tools import profile_paths
from tools import ai_router


class UsageSourceTests(unittest.TestCase):
    def test_secondary_profile_can_be_used_for_any_project(self):
        with tempfile.TemporaryDirectory() as folder:
            custom = Path(folder) / "second-account"
            with patch.dict(os.environ, {"AKHIL_CLAUDE_B_CONFIG_DIR": str(custom)}):
                self.assertEqual(profile_paths.secondary_profile_dir(), custom)
                self.assertEqual(ai_router.agent_env("claudeB")["CLAUDE_CONFIG_DIR"], str(custom))
                self.assertEqual(profile_paths.secondary_profile_dir(Path(folder)), Path(folder) / ".claude-akhil-secondary")

    def test_claude_deduplicates_message_ids(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "session.jsonl"
            now = datetime.now(timezone.utc).isoformat()
            item = {
                "timestamp": now,
                "type": "assistant",
                "message": {"id": "msg1", "usage": {"input_tokens": 10, "output_tokens": 5, "cache_read_input_tokens": 20}},
            }
            larger = json.loads(json.dumps(item))
            larger["message"]["usage"]["output_tokens"] = 10
            path.write_text(json.dumps(item) + "\n" + json.dumps(larger) + "\n", encoding="utf-8")
            self.assertEqual(usage_sources.claude_tokens(Path(folder), datetime.now(timezone.utc) - timedelta(hours=1)), 40)

    def test_codex_sums_cumulative_deltas(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "session.jsonl"
            now = datetime.now(timezone.utc).isoformat()
            rows = []
            for total, last in ((100, 100), (150, 50)):
                rows.append(
                    json.dumps(
                        {"timestamp": now, "type": "event_msg", "payload": {"type": "token_count", "info": {"total_token_usage": {"total_tokens": total}, "last_token_usage": {"total_tokens": last}}}}
                    )
                )
            path.write_text("\n".join(rows), encoding="utf-8")
            self.assertEqual(usage_sources.codex_tokens(Path(folder), datetime.now(timezone.utc) - timedelta(hours=1)), 150)

    def test_codex_quota_check_does_not_open_a_console(self):
        class FakeProcess:
            stdin = io.StringIO()
            stdout = io.StringIO('{"id":1,"result":{}}\n{"id":2,"result":{"rateLimits":{}}}\n')

            def terminate(self):
                pass

            def wait(self, timeout=None):
                return 0

        with (
            patch.object(usage_sources, "_codex_quota_cache", None),
            patch.object(usage_sources.subprocess, "Popen", return_value=FakeProcess()) as popen,
        ):
            self.assertIsNotNone(usage_sources.codex_rate_limits())
        self.assertEqual(
            popen.call_args.kwargs["creationflags"],
            getattr(usage_sources.subprocess, "CREATE_NO_WINDOW", 0),
        )

    def test_claude_quota_snapshot_expires(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / ".akhil"
            root.mkdir()
            path = root / "claudeA_limits.json"
            future = datetime.now(timezone.utc).timestamp() + 1800
            path.write_text(json.dumps({"observed_at": datetime.now(timezone.utc).isoformat(), "windows": {"five_hour": {"used_percentage": 42, "resets_at": future}}}), encoding="utf-8")
            with patch.object(usage_sources.Path, "home", return_value=Path(folder)):
                self.assertEqual(usage_sources.claude_rate_limit("claudeA"), 42)
                self.assertIsNone(usage_sources.claude_rate_limit("claudeA", max_age_minutes=-1))

    def test_statusline_captures_quota_without_credentials(self):
        with tempfile.TemporaryDirectory() as folder:
            payload = {"rate_limits": {"five_hour": {"used_percentage": 38, "resets_at": datetime.now(timezone.utc).timestamp() + 3600}}}
            with (
                patch.object(akhil_statusline.Path, "home", return_value=Path(folder)),
                patch("sys.argv", ["akhil_statusline.py", "claudeB"]),
                patch("sys.stdin", io.StringIO(json.dumps(payload))),
                patch("sys.stdout", new_callable=io.StringIO),
            ):
                self.assertEqual(akhil_statusline.main(), 0)
            saved = json.loads((Path(folder) / ".akhil" / "claudeB_limits.json").read_text(encoding="utf-8"))
            self.assertEqual(saved["windows"]["five_hour"]["used_percentage"], 38)


if __name__ == "__main__":
    unittest.main()
