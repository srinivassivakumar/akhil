import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

try:
    from qa import cli, corpus, recall
    from qa.checks import run_all
except ImportError:  # Imported as tools.test_qa_corpus.
    from .qa import cli, corpus, recall
    from .qa.checks import run_all


class CorpusTests(unittest.TestCase):
    def test_every_corpus_file_is_valid_and_has_a_unique_id(self):
        bugs = corpus.load_corpus()
        self.assertGreaterEqual(len(bugs), 20)
        ids = [bug["id"] for bug in bugs]
        self.assertEqual(len(ids), len(set(ids)))

    def test_every_past_bug_is_caught_and_good_screens_stay_quiet(self):
        results = recall.score(corpus.load_corpus())
        missed = [item.bug_id for item in results if not item.caught]
        noisy = [item.bug_id for item in results if item.false_alarms]
        self.assertEqual([], missed)
        self.assertEqual([], noisy)

    def test_each_skill_named_in_the_corpus_has_a_skill_file(self):
        skills = Path(corpus.ROOT, "tools", "qa", "skills")
        for bug in corpus.load_corpus():
            if bug.get("skill"):
                self.assertTrue((skills / f"{bug['skill']}.md").exists(), bug["id"])

    def test_a_check_that_stops_working_is_reported_as_a_miss(self):
        bug = {"id": "X-1", "symptom": "demo", "expect": ["CLICK_NO_EFFECT"], "bad": {}, "good": {}}
        self.assertFalse(recall.score([bug])[0].caught)

    def test_incomplete_corpus_entry_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "x.json").write_text(json.dumps({"id": "X"}), encoding="utf-8")
            with self.assertRaises(ValueError):
                corpus.load_corpus(Path(folder))


class CliTests(unittest.TestCase):
    def run_cli(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = cli.main(list(args))
        return code, out.getvalue()

    def test_recall_passes_for_each_product(self):
        for product in ("genbi", "procureiq"):
            code, text = self.run_cli(product, "--recall")
            self.assertEqual(0, code, text)
            self.assertIn("100%", text)

    def test_list_names_the_bugs(self):
        code, text = self.run_cli("--list")
        self.assertEqual(0, code)
        self.assertIn("GB-009", text)

    def test_check_command_reports_findings_and_sets_exit_code(self):
        with tempfile.TemporaryDirectory() as folder:
            bad, good = Path(folder, "bad.json"), Path(folder, "good.json")
            bad.write_text(json.dumps({"labels": ["86.5T"]}), encoding="utf-8")
            good.write_text(json.dumps({"labels": ["86.5 Thousands"]}), encoding="utf-8")
            code, text = self.run_cli("--check", str(bad))
            self.assertEqual(1, code)
            self.assertIn("TEXT_BARE_UNIT", text)
            self.assertEqual(0, self.run_cli("--check", str(good))[0])

    def test_missing_snapshot_file_is_a_clean_error(self):
        self.assertEqual(2, self.run_cli("--check", "does-not-exist.json")[0])


if __name__ == "__main__":
    unittest.main()
