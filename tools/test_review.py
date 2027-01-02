import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools import review

FIXED = "def total(prices):\n    return sum(prices)\n"
BROKEN = "def total(prices):\n    return sum(prices[:-1])\n"
NEW_TEST = "import unittest\nimport cart\n\n\nclass T(unittest.TestCase):\n    def test_all_items(self):\n        self.assertEqual(cart.total([1, 2, 3]), 6)\n"


def make_repo(root: Path) -> Path:
    repo = root / "app"
    (repo / "tests").mkdir(parents=True)
    (repo / "cart.py").write_text(BROKEN, encoding="utf-8")
    (repo / "tests" / "__init__.py").write_text("", encoding="utf-8")
    (repo / "tests" / "test_empty.py").write_text("import unittest\nimport cart\n\n\nclass E(unittest.TestCase):\n    def test_empty(self):\n        self.assertEqual(cart.total([]), 0)\n", encoding="utf-8")
    for cmd in (["init", "-q"], ["add", "-A"], ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "base"]):
        subprocess.run(["git", *cmd], cwd=repo, check=True, capture_output=True)
    return repo


def scripted(verdicts, fix_text=FIXED, calls=None):
    """A fake agent runner: the fixer and tester really edit files; the verdicts come from the script."""
    queue = list(verdicts)

    def run(role, family, prompt, cwd):
        if calls is not None:
            calls.append((role, family))
        if role == "fixer":
            (cwd / "cart.py").write_text(fix_text, encoding="utf-8")
            return review.Output("claudeA", True, "fixed")
        if role == "tester":
            (cwd / "tests" / "test_items.py").write_text(NEW_TEST, encoding="utf-8")
            return review.Output("codex", True, "tested")
        if role == "reviewer":
            return review.Output("x", True, '```json\n{"verdict": "approve", "issues": []}\n```')
        if "You were wrong" in prompt:
            return review.Output("claudeA", True, '```json\n{"action": "add", "rule_number": null, "text": "Do not fail work that the facts show is fine."}\n```')
        verdict = queue.pop(0) if queue else "PASS"
        return review.Output("claudeA", True, '```json\n{"verdict": "%s", "why": "scripted"}\n```' % verdict)

    return run


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.repo = make_repo(self.root)
        self.rules = self.root / "rules.md"
        self.rules.write_text("1. Keep changes small.\n", encoding="utf-8")
        self.patches = [patch.object(review, "RULES_FILE", self.rules), patch.object(review.akhil, "STATE_DIR", self.root / "state"),
                        patch.object(review.akhil, "load_state", return_value={"projects": {}, "runs": [], "cooldowns": {}})]
        for item in self.patches:
            item.start()
        self.out = []
        self.say = patch.object(review, "say", lambda text="": self.out.append(text))
        self.say.start()

    def tearDown(self):
        self.say.stop()
        for item in self.patches:
            item.stop()
        self.tmp.cleanup()

    def test_pass_on_first_attempt_leaves_the_checkout_alone_and_measures_fail_before(self):
        calls = []
        result = review.supervise("fix the total", self.repo, "python -m unittest discover -s tests -t .", runner=scripted(["PASS"], calls=calls))
        self.assertTrue(result["accepted"])
        self.assertEqual(result["attempts"], 1)
        self.assertEqual((self.repo / "cart.py").read_text(encoding="utf-8"), BROKEN)  # user's folder untouched
        branches = subprocess.run(["git", "branch", "--list", "akhil-review/*"], cwd=self.repo, capture_output=True, text=True).stdout
        self.assertIn("akhil-review/", branches)
        self.assertIn("yes: they fail on the old code", "\n".join(self.out))
        self.assertEqual([c for c in calls if c[0] == "reviewer"], [("reviewer", "codex"), ("reviewer", "claude")])  # cross-family

    def test_three_fails_stop_and_a_passing_check_means_akhil_was_wrong(self):
        result = review.supervise("fix the total", self.repo, "python -m unittest discover -s tests -t .",
                                  check="python -c \"import cart;assert cart.total([1,2,3])==6\"", runner=scripted(["FAIL"] * 3))
        self.assertFalse(result["accepted"])
        self.assertEqual(result["attempts"], 3)
        self.assertTrue(result["check_passed"])
        self.assertEqual(result["rule_change"]["action"], "add")
        self.assertIn("2. Do not fail work", self.rules.read_text(encoding="utf-8"))

    def test_agreement_between_verdict_and_check_changes_no_rule(self):
        before = self.rules.read_text(encoding="utf-8")
        result = review.supervise("fix the total", self.repo, "python -m unittest discover -s tests -t .",
                                  check="python -c \"import cart;assert cart.total([1,2,3])==6\"", runner=scripted(["PASS"]))
        self.assertIsNone(result["rule_change"])
        self.assertEqual(self.rules.read_text(encoding="utf-8"), before)

    def test_a_pass_that_the_check_disproves_also_becomes_a_rule(self):
        result = review.supervise("fix the total", self.repo, "python -m unittest discover -s tests -t .",
                                  check="python -c \"import cart;assert cart.total([1,2,3])==6\"", runner=scripted(["PASS"], fix_text=BROKEN))
        self.assertTrue(result["accepted"])
        self.assertFalse(result["check_passed"])
        self.assertIsNotNone(result["rule_change"])

    def test_tightening_replaces_the_numbered_rule(self):
        def tighten(role, family, prompt, cwd):
            return review.Output("x", True, '```json\n{"action": "tighten", "rule_number": 1, "text": "Keep changes small and tested."}\n```')
        change = review.learn(tighten, self.repo, True, {"why": "w", "fix_diff": ""}, "evidence")
        self.assertEqual(change["before"], "1. Keep changes small.")
        self.assertEqual(self.rules.read_text(encoding="utf-8").strip(), "1. Keep changes small and tested.")

    def test_the_supervisor_and_reviewers_run_without_tools(self):
        seen = []

        def fake_run_agent(agent, prompt, session, **kwargs):
            seen.append((agent, kwargs.get("extra_args"), kwargs.get("sandbox")))
            return True, None, 5, "{}"

        state = {"projects": {}, "runs": [], "cooldowns": {}}
        with patch.object(review.ai_router, "run_agent", fake_run_agent), patch.object(review.ai_router, "available", return_value=True), \
                patch.object(review.akhil, "save_state"):
            runner = review.default_runner(state)
            runner("supervisor", "claude", "p", self.repo)
            runner("reviewer", "codex", "p", self.repo)
            runner("fixer", "claude", "p", self.repo)
        claude_supervisor, codex_reviewer, claude_fixer = seen
        self.assertEqual(claude_supervisor[1][:2], ["--tools", ""])
        self.assertIn("--strict-mcp-config", claude_supervisor[1])
        self.assertEqual(codex_reviewer[2], "read-only")
        self.assertNotIn("--tools", claude_fixer[1])

    def test_it_refuses_a_folder_that_is_not_a_git_repo(self):
        with self.assertRaises(RuntimeError):
            review.supervise("x", self.root, runner=scripted([]))

    def test_last_json_reads_the_final_fenced_block(self):
        self.assertEqual(review.last_json('x ```json\n{"a": 1}\n``` y ```json\n{"a": 2}\n```'), {"a": 2})
        self.assertEqual(review.last_json("no json here"), {})


if __name__ == "__main__":
    unittest.main()
