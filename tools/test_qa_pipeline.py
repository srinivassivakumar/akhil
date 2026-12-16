import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import ai_router
import akhil
from qa import dispatch, fixloop, mutation, nightly, pipeline, protect, protocol
from qa.dispatch import AgentResult
from qa.spec import load_flows

TOOLS = Path(__file__).resolve().parent
CLEAN_SCREEN = {"text": "Total Actual by Department", "labels": ["1.73 Lakhs"]}


class RouterOptionTests(unittest.TestCase):
    def test_defaults_are_unchanged(self):
        claude = ai_router.build_command("claudeA", None)
        self.assertEqual(["--permission-mode", "auto"], claude[-2:])
        self.assertEqual(["codex", "exec", "--json", "--sandbox", "workspace-write", "-"], ai_router.build_command("codex", None))

    def test_extra_arguments_and_sandbox(self):
        claude = ai_router.build_command("claudeB", None, extra_args=["--disallowedTools", "Edit"])
        self.assertEqual(["--disallowedTools", "Edit"], claude[-2:])
        codex = ai_router.build_command("codex", None, sandbox="read-only")
        self.assertIn("read-only", codex)

    def test_select_agent_can_avoid_and_prefer(self):
        state = {"runs": [], "cooldowns": {}, "projects": {}}
        self.assertEqual("claudeB", akhil.select_agent(state, ["codex", "claudeA", "claudeB"], prefer="claudeB"))
        with mock.patch.object(akhil.usage_sources, "codex_rate_limits", return_value=None), \
                mock.patch.object(akhil.usage_sources, "codex_used_percent", return_value=None), \
                mock.patch.object(akhil.usage_sources, "claude_rate_limit", return_value=None), \
                mock.patch.object(akhil.usage_sources, "local_token_totals", return_value={a: 0 for a in akhil.AGENTS}):
            picked = akhil.select_agent(state, ["codex", "claudeA"], avoid=["codex"])
            self.assertEqual("claudeA", picked)
            only = akhil.select_agent(state, ["codex"], avoid=["codex"])
            self.assertEqual("codex", only)


class ProtectTests(unittest.TestCase):
    def test_protected_existing_tests_and_new_tests(self):
        with tempfile.TemporaryDirectory() as root:
            (Path(root) / "test_old.py").write_text("x", encoding="utf-8")
            self.assertFalse(protect.check_edit("qa-data/spec/genbi/flows.json", root)[0])
            self.assertFalse(protect.check_edit("tools/qa/checks/text_lint.py", root)[0])
            self.assertFalse(protect.check_edit(Path(root, "test_old.py"), root)[0])
            self.assertTrue(protect.check_edit("test_new.py", root)[0])
            self.assertTrue(protect.check_edit("backend/src/app.ts", root)[0])

    def test_hook_blocks_with_exit_code_two(self):
        hook = TOOLS / "qa" / "hooks" / "protect_tests.py"
        with tempfile.TemporaryDirectory() as root:
            def run(path):
                payload = json.dumps({"cwd": root, "tool_input": {"file_path": path}})
                return subprocess.run([sys.executable, "-I", str(hook)], input=payload, capture_output=True, text=True).returncode
            self.assertEqual(2, run(str(Path(root, "qa-data", "corpus", "GB-001.json"))))
            self.assertEqual(0, run(str(Path(root, "src", "app.py"))))

    def test_fixer_settings_register_the_hook(self):
        path = dispatch.fixer_settings_file(Path("hook.py"))
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        finally:
            path.unlink()
        self.assertIn("PreToolUse", data["hooks"])
        self.assertIn("hook.py", data["hooks"]["PreToolUse"][0]["hooks"][0]["command"])


class ProtocolTests(unittest.TestCase):
    def test_reads_last_json_block(self):
        text = 'Notes\n```json\n{"findings": []}\n```\nMore\n```json\n{"findings": [{"title": "t", "actual": "a"}], "coverage": [{"flow": "F01", "role": "ceo"}]}\n```'
        report = protocol.parse_report(text)
        self.assertEqual("t", report["findings"][0]["title"])
        self.assertEqual("A1", report["findings"][0]["id"])

    def test_coverage_accepts_objects_and_flow_role_strings_only(self):
        body = {"findings": [], "coverage": ["F03/ceo", {"flow": "F01", "role": "ceo"}, "F04", {"flow": "F05"}, 7], "not_covered": ["x", 3]}
        report = protocol.parse_report("```json\n" + json.dumps(body) + "\n```")
        self.assertEqual([("F03", "ceo"), ("F01", "ceo")], [(item["flow"], item["role"]) for item in report["coverage"]])
        self.assertEqual(["x", "3"], report["not_covered"])

    def test_rejects_bad_reports(self):
        for text in ("no json here", '```json\n{"findings": [{"title": "only title"}]}\n```', '```json\n[1]\n```'):
            with self.assertRaises(protocol.ReportError):
                protocol.parse_report(text)

    def test_prompts_carry_skills_and_known_bugs(self):
        bugs = [{"id": "GB-009", "category": "Missing interaction", "symptom": "chart bar does nothing"}]
        prompt = protocol.tester_prompt({"name": "genbi"}, load_flows("genbi"), bugs, "e", "d")
        for needle in ("GB-009", "control_sweep", "Silence is a failure", "Stack skill: React", "F01"):
            self.assertIn(needle, prompt)
        self.assertIn("Do not weaken a check", protocol.fixer_prompt({"id": "X"}, "stack_react", ["earlier failure"]))


def write_snapshots(folder: Path, skip: str | None = None, extra: dict | None = None) -> None:
    for flow in load_flows("genbi"):
        if flow["id"] == skip:
            continue
        data = dict(CLEAN_SCREEN, flow=flow["id"], role=flow["role"], screen=flow["screen"])
        (folder / f"{flow['id']}.json").write_text(json.dumps(data), encoding="utf-8")
    if extra:
        (folder / "zz_extra.json").write_text(json.dumps(extra), encoding="utf-8")


class PipelineTests(unittest.TestCase):
    def run_pipeline(self, folder, **kwargs):
        with tempfile.TemporaryDirectory() as out:
            return pipeline.run_pipeline("genbi", Path(folder), out_root=Path(out), **kwargs), out

    def test_full_clean_coverage_passes(self):
        with tempfile.TemporaryDirectory() as folder:
            write_snapshots(Path(folder))
            report, _ = self.run_pipeline(folder)
            self.assertEqual("PASS", report.verdict)

    def test_missing_flow_is_incomplete_not_pass(self):
        with tempfile.TemporaryDirectory() as folder:
            write_snapshots(Path(folder), skip="F03")
            report, _ = self.run_pipeline(folder)
            self.assertEqual("INCOMPLETE", report.verdict)
            self.assertEqual(["F03/ceo"], report.missing)

    def test_empty_run_is_never_a_pass(self):
        with tempfile.TemporaryDirectory() as folder:
            report, _ = self.run_pipeline(folder)
            self.assertEqual("INCOMPLETE", report.verdict)

    def test_a_bad_screen_fails_and_the_report_is_written(self):
        with tempfile.TemporaryDirectory() as folder:
            write_snapshots(Path(folder), extra={"flow": "F07", "role": "ceo", "labels": ["86.5T"]})
            with tempfile.TemporaryDirectory() as out:
                report = pipeline.run_pipeline("genbi", Path(folder), out_root=Path(out))
                self.assertEqual("FAIL", report.verdict)
                text = report.path.read_text(encoding="utf-8")
                self.assertIn("TEXT_BARE_UNIT", text)
                self.assertIn("Coverage matrix", text)

    def test_agents_run_and_the_reviewer_avoids_the_tester_account(self):
        calls = []

        def fake(role, prompt, cwd, avoid=None):
            calls.append((role, avoid))
            if role == "tester":
                body = {"findings": [{"title": "Bar does nothing", "actual": "no rows shown", "flow": "F03", "role": "ceo"}], "coverage": [{"flow": "F03", "role": "ceo"}]}
                return AgentResult("claudeA", True, "```json\n" + json.dumps(body) + "\n```")
            return AgentResult("codex", True, '```json\n{"findings": [], "coverage": [], "not_covered": ["mobile app"]}\n```')

        with tempfile.TemporaryDirectory() as folder:
            write_snapshots(Path(folder), skip="F03")
            report, _ = self.run_pipeline(folder, dispatcher=fake, use_agents=True)
            self.assertEqual("FAIL", report.verdict)
            self.assertEqual([("tester", None), ("reviewer", ["claudeA"])], calls)
            self.assertEqual({"tester": "claudeA", "reviewer": "codex"}, report.agents)
            self.assertNotIn("F03/ceo", report.missing)
            self.assertEqual(["mobile app"], report.not_covered)

    def test_an_unreadable_agent_report_is_noted_and_never_a_pass(self):
        def fake(role, prompt, cwd, avoid=None):
            return AgentResult("claudeA", True, "I found nothing.")

        with tempfile.TemporaryDirectory() as folder:
            write_snapshots(Path(folder))
            report, _ = self.run_pipeline(folder, dispatcher=fake, use_agents=True)
            self.assertEqual("PASS", report.verdict)  # the checks covered every flow
            self.assertEqual(2, len(report.notes))
        with tempfile.TemporaryDirectory() as folder:
            report, _ = self.run_pipeline(folder, dispatcher=fake, use_agents=True)
            self.assertEqual("INCOMPLETE", report.verdict)


def git(repo, *args):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=repo, capture_output=True, text=True, check=True).stdout


class FixLoopTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name) / "repo"
        self.repo.mkdir()
        git(self.repo, "init", "-q", "-b", "main")
        (self.repo / "app.py").write_text("def add(a, b):\n    return a - b\n", encoding="utf-8")
        (self.repo / "test_app.py").write_text("# existing test\n", encoding="utf-8")
        (self.repo / "qa-data" / "spec").mkdir(parents=True)
        (self.repo / "qa-data" / "spec" / "flows.json").write_text("[]", encoding="utf-8")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "base")

    def tearDown(self):
        subprocess.run(["git", "worktree", "prune"], cwd=self.repo, capture_output=True)
        self.tmp.cleanup()

    def run_fix(self, edits, verify, attempts=3):
        calls = []

        def fixer(role, prompt, cwd, avoid=None):
            calls.append(Path(cwd))
            edits(Path(cwd), len(calls))
            return AgentResult("claudeB", True, "done")

        result = fixloop.run_fix(self.repo, {"id": "T1", "title": "add is wrong"}, fixer, verify, attempts=attempts, work_root=Path(self.tmp.name))
        return result, calls

    def branches(self):
        return git(self.repo, "branch", "--list", "qa-fix/*").split()

    def test_good_fix_is_committed_on_its_own_branch(self):
        def edits(wt, n):
            (wt / "app.py").write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")
            (wt / "test_add.py").write_text("from app import add\nassert add(1, 2) == 3\n", encoding="utf-8")

        result, _ = self.run_fix(edits, lambda wt: (True, ""))
        self.assertTrue(result.ok)
        self.assertTrue(fixloop.is_fixer_branch(result.branch))
        self.assertEqual([result.branch], self.branches())
        self.assertIn("return a + b", git(self.repo, "show", f"{result.branch}:app.py"))
        self.assertIn("return a - b", (self.repo / "app.py").read_text(encoding="utf-8"))  # main checkout untouched

    def test_edits_to_tests_and_spec_are_reverted(self):
        seen = {}

        def edits(wt, n):
            (wt / "app.py").write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")
            (wt / "test_app.py").write_text("# weakened\n", encoding="utf-8")
            (wt / "qa-data" / "spec" / "flows.json").write_text("[1]", encoding="utf-8")
            (wt / "test_new.py").write_text("pass\n", encoding="utf-8")

        def verify(wt):
            seen["test"] = (wt / "test_app.py").read_text(encoding="utf-8")
            seen["spec"] = (wt / "qa-data" / "spec" / "flows.json").read_text(encoding="utf-8")
            return True, ""

        result, _ = self.run_fix(edits, verify)
        self.assertTrue(result.ok)
        self.assertEqual("# existing test\n", seen["test"])
        self.assertEqual("[]", seen["spec"])
        self.assertTrue(any("protected" in note for note in result.notes))

    def test_no_new_test_means_the_attempt_fails_and_the_branch_is_removed(self):
        def edits(wt, n):
            (wt / "app.py").write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")

        result, calls = self.run_fix(edits, lambda wt: (True, ""))
        self.assertFalse(result.ok)
        self.assertEqual(3, result.attempts)
        self.assertEqual(3, len(calls))
        self.assertEqual([], self.branches())

    def test_failing_verification_stops_after_three_attempts(self):
        def edits(wt, n):
            (wt / f"test_try{n}.py").write_text("pass\n", encoding="utf-8")

        result, _ = self.run_fix(edits, lambda wt: (False, "still failing"))
        self.assertFalse(result.ok)
        self.assertEqual(3, result.attempts)
        self.assertTrue(any("still failing" in note for note in result.notes))
        self.assertEqual([], self.branches())


class NightlyAndMutationTests(unittest.TestCase):
    def test_decision_rules(self):
        self.assertEqual((True, "forced"), nightly.decide("d", "d", {}, force=True))
        self.assertFalse(nightly.decide("d", "d", {"codex": 10.0})[0])
        self.assertFalse(nightly.decide("d", None, {})[0])
        self.assertFalse(nightly.decide("d", None, {"codex": 80.0, "claudeA": 90.0})[0])
        self.assertTrue(nightly.decide("d", None, {"codex": 80.0, "claudeA": 20.0})[0])

    def test_nightly_runs_once_a_day(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict(os.environ, {"AKHIL_QA_DIR": folder}):
            self.assertEqual(0, nightly.run_nightly("genbi", quotas={"codex": 10.0}, today="2026-12-16"))
            note = json.loads(Path(folder, "nightly.json").read_text(encoding="utf-8"))
            self.assertTrue(note["recall_ok"] and note["mutation_ok"])
            Path(folder, "nightly.json").write_text(json.dumps({"date": "2026-12-16"}), encoding="utf-8")
            self.assertEqual(0, nightly.run_nightly("genbi", quotas={"codex": 10.0}, today="2026-12-16"))

    def test_every_planted_fault_is_noticed_and_the_clean_screen_is_quiet(self):
        base_quiet, results = mutation.run_mutations()
        self.assertTrue(base_quiet)
        self.assertEqual([], [item.name for item in results if not item.killed])


class SpecFilesTests(unittest.TestCase):
    def test_every_product_has_flows_and_a_config_and_flow_bugs_exist_in_the_corpus(self):
        from qa.corpus import load_corpus
        from qa.spec import load_product
        ids = {bug["id"] for bug in load_corpus()}
        for product in ("genbi", "procureiq", "finops"):
            self.assertEqual(product, load_product(product)["name"])
            flows = load_flows(product)
            self.assertGreaterEqual(len(flows), 3)
            self.assertEqual(len(flows), len({flow["id"] for flow in flows}))
            for flow in flows:
                self.assertTrue(not flow.get("bug") or flow["bug"] in ids, f"{product} {flow['id']} names an unknown bug")


class CrossRoleTests(unittest.TestCase):
    def test_hierarchies_from_separate_role_runs_are_compared(self):
        def snap(role, nodes):
            return {"flow": "F05", "role": role, "screen": "Hierarchy", "hierarchy_views": {"same_for_all": True, "nodes": {role: nodes}}}
        same = pipeline.check_snapshots([snap("ceo", ["a", "b"]), snap("hr", ["b", "a"])])
        self.assertEqual([], [item for item in same if item["skill"] == "VIEWS_DIFFER"])
        different = pipeline.check_snapshots([snap("ceo", ["a", "b"]), snap("hr", ["a"])])
        self.assertEqual(1, len([item for item in different if item["skill"] == "VIEWS_DIFFER"]))
        self.assertIsNone(pipeline.merge_hierarchies([snap("ceo", ["a"])]))


class DedupeTests(unittest.TestCase):
    def test_repeated_findings_become_one_with_a_count(self):
        def rec(flow, role):
            return {"id": "x", "skill": "TEXT_INTERNAL_CODE", "title": "EMP001", "flow": flow, "role": role, "actual": "shown", "severity": "warn"}
        merged = pipeline.dedupe([rec("F01", "ceo"), rec("F06", "hr"), rec("F05", "ceo")])
        self.assertEqual(1, len(merged))
        self.assertIn("seen 3 times", merged[0]["actual"])


class NightlyDesignTests(unittest.TestCase):
    def test_the_cheap_checks_run_even_when_quota_is_unknown(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict(os.environ, {"AKHIL_QA_DIR": folder}):
            self.assertEqual(0, nightly.run_nightly("genbi", quotas={}, today="2026-12-17"))
            note = json.loads(Path(folder, "nightly.json").read_text(encoding="utf-8"))
            self.assertEqual("2026-12-17", note["runs"]["genbi"])
            self.assertFalse(note["heavy_allowed"])

    def test_each_product_runs_once_a_day_and_log_errors_fail_the_run(self):
        flood = ("genbi-testing-db-1" + chr(9) + "ERROR:  duplicate key value violates unique constraint k" + chr(10)) * 60
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict(os.environ, {"AKHIL_QA_DIR": folder}):
            runner = lambda host, vm, script: flood
            self.assertEqual(1, nightly.run_nightly("genbi", quotas={}, today="2026-12-17", logs=True, log_runner=runner))
            note = json.loads(Path(folder, "nightly.json").read_text(encoding="utf-8"))
            self.assertGreaterEqual(note["log_errors"], 1)
            self.assertEqual(0, nightly.run_nightly("genbi", quotas={}, today="2026-12-17", logs=True, log_runner=runner))
            self.assertEqual(0, nightly.run_nightly("finops", quotas={}, today="2026-12-17"))
            runs = json.loads(Path(folder, "nightly.json").read_text(encoding="utf-8"))["runs"]
            self.assertEqual({"genbi", "finops"}, set(runs))

    def test_a_product_without_corpus_entries_does_not_pretend(self):
        self.assertEqual([], nightly.corpus_for("nosuchproduct"))
        self.assertTrue(nightly.corpus_for("aisurveillance"))


if __name__ == "__main__":
    unittest.main()
