import unittest

try:
    from qa.checks import run_all
    from qa.checks import click_effect, controls, cross_layer, invariants, layout, plausibility, text_lint
except ImportError:  # Imported as tools.test_qa_checks.
    from .qa.checks import run_all
    from .qa.checks import click_effect, controls, cross_layer, invariants, layout, plausibility, text_lint


def codes(findings):
    return {item.code for item in findings}


class TextLintTests(unittest.TestCase):
    def test_bare_unit_letters_are_flagged_but_words_are_not(self):
        self.assertIn("TEXT_BARE_UNIT", codes(text_lint.check({"labels": ["86.5T", "1.73L"]})))
        self.assertNotIn("TEXT_BARE_UNIT", codes(text_lint.check({"labels": ["86.5 Thousands", "1.73 Lakhs", "5 Crores"]})))

    def test_joined_words_allow_product_names(self):
        self.assertIn("TEXT_JOINED_WORDS", codes(text_lint.check({"text": "Asha RaoCEO"})))
        self.assertEqual(set(), codes(text_lint.check({"text": "GenBI and ProcureIQ and PostgreSQL"})))
        self.assertEqual(set(), codes(text_lint.check({"text": "RaoCEO", "allow_words": ["RaoCEO"]})))

    def test_placeholder_text(self):
        self.assertIn("TEXT_PLACEHOLDER", codes(text_lint.check({"text": "Total: undefined"})))
        self.assertIn("TEXT_PLACEHOLDER", codes(text_lint.check({"text": "Hello [object Object]"})))
        self.assertEqual(set(), codes(text_lint.check({"text": "Nullable columns are allowed"})))


class RemovedFeatureTests(unittest.TestCase):
    def test_removed_feature_name_is_flagged_case_insensitively(self):
        snap = {"text": "Ask GenBi from WhatsApp or Microsoft Teams", "forbidden_text": ["WhatsApp"]}
        self.assertIn("TEXT_REMOVED_FEATURE", codes(text_lint.check(snap)))
        self.assertIn("TEXT_REMOVED_FEATURE", codes(text_lint.check({**snap, "text": "link whatsapp"})))

    def test_clean_screen_and_missing_list_are_quiet(self):
        self.assertNotIn("TEXT_REMOVED_FEATURE", codes(text_lint.check({"text": "Ask GenBi from Microsoft Teams", "forbidden_text": ["WhatsApp"]})))
        self.assertNotIn("TEXT_REMOVED_FEATURE", codes(text_lint.check({"text": "WhatsApp"})))


class PlausibilityTests(unittest.TestCase):
    def test_dates(self):
        self.assertIn("TEXT_IMPOSSIBLE_DATE", codes(plausibility.check({"text": "07-07-202778"})))
        self.assertIn("TEXT_IMPOSSIBLE_DATE", codes(plausibility.check({"text": "45/45/2026"})))
        self.assertEqual(set(), codes(plausibility.check({"text": "12-12-2026 08:15 and 31/01/26 and version 1.2.3"})))

    def test_ranges_and_error_claims(self):
        found = codes(plausibility.check({"text": "range 3,46,000 to 3,46,000. Typical error about 0."}))
        self.assertEqual({"RANGE_IDENTICAL", "ERROR_ABOUT_ZERO"}, found)
        self.assertEqual(set(), codes(plausibility.check({"text": "range 3,10,000 to 3,80,000. Typical error about 0.5%."})))

    def test_sums_and_dates(self):
        self.assertIn("SUM_MISMATCH", codes(plausibility.check({"tables": [{"parts": [1, 2, 3], "total": 7}]})))
        self.assertEqual(set(), codes(plausibility.check({"tables": [{"parts": [1, 2, 3], "total": 6}]})))
        self.assertIn("DATE_MISMATCH", codes(plausibility.check({"dates": [{"label": "x", "shown": "a", "expected": "b"}]})))


class InvariantTests(unittest.TestCase):
    def test_count_must_match_names(self):
        self.assertIn("COUNT_NAMES_MISMATCH", codes(invariants.check({"answers": [{"count": 6, "names": []}]})))
        self.assertEqual(set(), codes(invariants.check({"answers": [{"count": 2, "names": ["a", "b"]}]})))
        self.assertEqual(set(), codes(invariants.check({"answers": [{"text": "no count given"}]})))

    def test_roles_must_agree_when_required(self):
        views = {"same_for_all": True, "nodes": {"ceo": ["a", "b"], "hr": ["a"]}}
        self.assertIn("VIEWS_DIFFER", codes(invariants.check({"hierarchy_views": views})))
        views["same_for_all"] = False
        self.assertEqual(set(), codes(invariants.check({"hierarchy_views": views})))

    def test_question_variants_must_agree(self):
        same = {"variants": [{"facts": ["a", "b"]}, {"facts": ["b", "a"]}]}
        different = {"variants": [{"facts": ["a", "b"]}, {"facts": ["a"]}]}
        self.assertEqual(set(), codes(invariants.check(same)))
        self.assertIn("FACTS_DIFFER", codes(invariants.check(different)))


class ClickAndLayoutTests(unittest.TestCase):
    def test_click_needs_an_effect(self):
        self.assertIn("CLICK_NO_EFFECT", codes(click_effect.check({"clicks": [{"target": "bar"}]})))
        self.assertEqual(set(), codes(click_effect.check({"clicks": [{"target": "bar", "requests": 1}]})))

    def test_alignment_and_overlap(self):
        off = {"align_groups": [{"label": "row", "elements": [{"y": 0, "h": 40}, {"y": -30, "h": 40}]}]}
        self.assertIn("ALIGN_OFF", codes(layout.check(off)))
        ok = {"align_groups": [{"label": "row", "elements": [{"y": 0, "h": 40}, {"y": 3, "h": 37}]}]}
        self.assertEqual(set(), codes(layout.check(ok)))
        boxes = [{"name": "a", "x": 0, "y": 0, "w": 100, "h": 20, "kind": "text"}, {"name": "b", "x": 50, "y": 0, "w": 100, "h": 20, "kind": "text"}]
        self.assertIn("OVERLAP", codes(layout.check({"elements": boxes})))
        boxes[1]["layer"] = True
        self.assertEqual(set(), codes(layout.check({"elements": boxes})))

    def test_blank_screen_only_when_content_is_expected(self):
        self.assertIn("BLANK_SCREEN", codes(layout.check({"expect_content": True, "text": " "})))
        self.assertEqual(set(), codes(layout.check({"text": ""})))


class ControlTests(unittest.TestCase):
    def test_destructive_control_needs_confirmation_and_recovery(self):
        risky = {"controls": [{"name": "Disconnect", "destructive": True, "confirmation": False, "recoverable_by_non_owner": False}]}
        self.assertEqual({"DESTRUCTIVE_NO_CONFIRM", "NOT_RECOVERABLE"}, codes(controls.check(risky)))

    def test_vague_errors(self):
        self.assertIn("ERROR_UNHELPFUL", codes(controls.check({"alerts": ["Error."]})))
        self.assertEqual(set(), codes(controls.check({"alerts": ["That file type is not supported."]})))

    def test_popup_windows(self):
        self.assertIn("POPUP_TEXT_MISMATCH", codes(controls.check({"popups": [{"window_hours": 6, "text": "Expiring in 24 hours"}]})))
        self.assertIn("POPUP_MISSING", codes(controls.check({"popups_expected": [24, 6], "popups_shown": [6]})))


class RunAllTests(unittest.TestCase):
    def test_empty_snapshot_has_no_findings(self):
        self.assertEqual([], run_all({}))

    def test_network_5xx_is_an_error_and_4xx_a_warning(self):
        found = run_all({"network": [{"url": "/a", "status": 500}, {"url": "/b", "status": 404}, {"url": "/c", "status": 400, "expected": True}]})
        self.assertEqual({"/a": "error", "/b": "warn"}, {item.where: item.severity for item in found})


if __name__ == "__main__":
    unittest.main()


class ServerLogTests(unittest.TestCase):
    def test_flood_constraint_missing_table_and_job_failure(self):
        from qa.checks import server_logs
        logs = [
            {"source": "db", "line": 'ERROR: duplicate key value violates unique constraint "k"', "count": 100},
            {"source": "db", "line": 'ERROR: relation "OtpCode" does not exist', "count": 1},
            {"source": "api", "line": "ERROR [TaskAlerts] Invalid prisma call", "count": 1},
            {"source": "api", "line": "Unhandled promise rejection: boom", "count": 1},
        ]
        found = codes(server_logs.check({"server_logs": logs}))
        self.assertEqual({"LOG_FLOOD", "LOG_CONSTRAINT", "LOG_MISSING_RELATION", "LOG_JOB_ERROR", "LOG_UNHANDLED"}, found)

    def test_quiet_logs_and_allowed_lines_pass(self):
        from qa.checks import server_logs
        self.assertEqual(set(), codes(server_logs.check({"server_logs": [{"source": "db", "line": "LOG: checkpoint complete", "count": 500}]})))
        allowed = {"server_logs": [{"source": "db", "line": 'ERROR: duplicate key "k"', "count": 100}], "allow_logs": ["duplicate key"]}
        self.assertEqual(set(), codes(server_logs.check(allowed)))

    def test_summarize_groups_and_hides_secrets(self):
        from qa.checks import server_logs
        rows = server_logs.summarize(["error id 12 token=abc123", "error id 99 token=zzz", "other"])
        self.assertEqual({"line": "error id N token=<hidden>", "count": 2}, rows[0])


class AgentFoundChecksTests(unittest.TestCase):
    def test_mixed_digit_grouping(self):
        self.assertIn("NUMBER_STYLE_MIXED", codes(plausibility.check({"text": "Total 1,87,90,517 and 18,790,517"})))
        self.assertEqual(set(), codes(plausibility.check({"text": "Total 1,87,90,517 and 3,46,000 and 12,345 and 123"})))
        self.assertEqual(set(), codes(plausibility.check({"text": "Total 18,790,517 and 6,798,000"})))

    def test_refusal_must_not_depend_on_wording(self):
        mixed = {"variants": [{"question": "a", "refused": True}, {"question": "b", "facts": ["6"]}]}
        self.assertIn("REFUSAL_INCONSISTENT", codes(invariants.check(mixed)))
        both_refused = {"variants": [{"question": "a", "refused": True}, {"question": "b", "refused": True}]}
        self.assertEqual(set(), codes(invariants.check(both_refused)))

    def test_internal_codes_are_reported_once_each(self):
        found = text_lint.check({"text": "EMP001 and EMP001 and EMP002 in GENBIDEMOCOMPAN_609646"})
        self.assertEqual(3, len([item for item in found if item.code == "TEXT_INTERNAL_CODE"]))
        self.assertEqual(set(), codes(text_lint.check({"text": "EMP001", "allow_words": ["EMP001"]})))


class DocumentBugChecksTests(unittest.TestCase):
    def test_guide_step_and_alarm(self):
        self.assertIn("GUIDE_STEP_NOT_FOUND", codes(controls.check({"guide_steps": [{"expects": "x", "found": False}]})))
        self.assertEqual(set(), codes(controls.check({"guide_steps": [{"expects": "x", "found": True}]})))
        future_refused = {"alarms": [{"set_for": "2026-11-13T10:46", "now": "2026-11-13T05:30", "rejected_as_past": True}]}
        self.assertIn("ALARM_FUTURE_REJECTED", codes(controls.check(future_refused)))
        past_refused = {"alarms": [{"set_for": "2026-11-13T10:46", "now": "2026-11-13T11:22", "rejected_as_past": True}]}
        self.assertEqual(set(), codes(controls.check(past_refused)))


class PopupAlertTests(unittest.TestCase):
    def test_heading_must_match_the_real_time_left(self):
        good = {"popup_alerts": [{"fileName": "c.pdf", "minutes": 1020, "urgency": "yellow", "heading": "⚠️ Expires in 17 hours"}]}
        self.assertEqual(set(), codes(controls.check(good)))
        wrong = {"popup_alerts": [{"fileName": "c.pdf", "minutes": 1020, "urgency": "yellow", "heading": "Expires in 24 hours"}]}
        self.assertIn("POPUP_REMAINING_WRONG", codes(controls.check(wrong)))

    def test_band_and_presence(self):
        self.assertIn("POPUP_BAND_WRONG", codes(controls.check({"popup_alerts": [{"minutes": 30, "urgency": "red", "heading": "Expires in 30 minutes"}]})))
        self.assertIn("POPUP_NOT_SHOWN", codes(controls.check({"popup_alerts": [{"minutes": 30, "urgency": "critical", "heading": None}]})))
        self.assertEqual(set(), codes(controls.check({"popup_alerts": [{"minutes": 200, "urgency": "red", "heading": "Expires in 3 hours 20 min"}]})))


class SelfMarkTests(unittest.TestCase):
    def test_the_you_marker_is_not_a_different_person(self):
        views = {"same_for_all": True, "nodes": {"ceo": ["Priya Nair (you)", "Rahul Mehta"], "hr": ["Priya Nair", "Rahul Mehta (You)"]}}
        self.assertEqual(set(), codes(invariants.check({"hierarchy_views": views})))
        views["nodes"]["hr"] = ["Priya Nair", "Someone Else"]
        self.assertIn("VIEWS_DIFFER", codes(invariants.check({"hierarchy_views": views})))


class NestingIsNotOverlapTests(unittest.TestCase):
    def test_a_box_inside_another_is_nesting(self):
        label = {"name": "Email", "x": 100, "y": 100, "w": 300, "h": 60, "kind": "text"}
        field = {"name": "INPUT", "x": 102, "y": 128, "w": 296, "h": 30, "kind": "input"}
        show = {"name": "Show", "x": 340, "y": 131, "w": 50, "h": 24, "kind": "button"}
        self.assertEqual(set(), codes(layout.check({"elements": [label, field, show]})))

    def test_a_real_partial_overlap_is_still_found(self):
        first = {"name": "title", "x": 0, "y": 0, "w": 300, "h": 40, "kind": "text"}
        second = {"name": "welcome", "x": 200, "y": 10, "w": 300, "h": 40, "kind": "text"}
        self.assertIn("OVERLAP", codes(layout.check({"elements": [first, second]})))


class RealAppReportTests(unittest.TestCase):
    def test_a_greyed_button_with_no_reason_is_found(self):
        self.assertIn("DISABLED_NO_REASON", codes(controls.check({"buttons": [{"name": "Assign", "disabled": True}]})))
        self.assertEqual(set(), codes(controls.check({"buttons": [{"name": "Assign", "disabled": True, "reason_shown": True}]})))

    def test_a_promise_scan_that_finds_nothing_is_found(self):
        bad = {"promise_scan": {"pressed": True, "file": "p.txt", "expected_min": 7, "suggested": 0}}
        self.assertIn("PROMISES_MISSING", codes(controls.check(bad)))
        bad["promise_scan"]["suggested"] = 7
        self.assertEqual(set(), codes(controls.check(bad)))


class JourneyFindingTests(unittest.TestCase):
    def test_a_wrong_placeholder_is_found(self):
        bad = {"fields": [{"name": "Employee Code", "placeholder": "EMP004", "expected_placeholder": "EMP001"}]}
        self.assertIn("PLACEHOLDER_WRONG", codes(controls.check(bad)))
        bad["fields"][0]["placeholder"] = "EMP001"
        self.assertEqual(set(), codes(controls.check(bad)))

    def test_an_ignored_file_type_is_found(self):
        self.assertIn("FILE_TYPE_IGNORED", codes(controls.check({"folder_sync": [{"type": "csv", "advertised": True, "uploaded": False}]})))
        self.assertEqual(set(), codes(controls.check({"folder_sync": [{"type": "csv", "advertised": True, "uploaded": True}]})))


class LessonsChecksTests(unittest.TestCase):
    def test_a_layer_the_app_never_sends_is_found(self):
        bad = {"layers": [{"what": "file types", "server": ["csv", "pdf"], "client": ["pdf"]}]}
        self.assertIn("LAYER_MISMATCH", codes(cross_layer.check(bad)))
        bad["layers"][0]["client"] = ["pdf", "csv"]
        self.assertEqual(set(), codes(cross_layer.check(bad)))

    def test_a_build_that_drifts_from_the_deployed_app_is_found(self):
        snap = {"artifact": {"name": "app", "expected": {"title": "GenBi"}, "found": {"title": "AIBI"}}}
        self.assertIn("ARTIFACT_DRIFT", codes(cross_layer.check(snap)))
        snap["artifact"]["found"]["title"] = "GenBi"
        self.assertEqual(set(), codes(cross_layer.check(snap)))

    def test_a_500_under_parallel_requests_is_found(self):
        self.assertIn("PARALLEL_5XX", codes(cross_layer.check({"parallel": [{"route": "POST /x", "statuses": [200, 500]}]})))
        self.assertEqual(set(), codes(cross_layer.check({"parallel": [{"route": "POST /x", "statuses": [200, 429]}]})))

    def test_a_count_that_does_not_follow_the_data_is_found(self):
        self.assertIn("COUNT_STALE", codes(cross_layer.check({"data_changes": [{"what": "people", "real": 5, "answer": 6}]})))
        self.assertEqual(set(), codes(cross_layer.check({"data_changes": [{"what": "people", "real": 0, "answer": "0"}]})))

    def test_test_scripts_that_hide_failures_or_need_demo_data_are_found(self):
        silent = {"scripts": [{"name": "a.mjs", "text": "try { run(); } catch (e) { console.log('failed', e.message); }"}]}
        self.assertIn("SILENT_FAILURE_IN_TEST", codes(cross_layer.check(silent)))
        demo = {"scripts": [{"name": "b.mjs", "text": "people.find((p) => /Karan/.test(p.name))"}]}
        self.assertIn("DEMO_IDENTIFIER_IN_TEST", codes(cross_layer.check(demo)))
        clean = {"scripts": [{"name": "c.mjs", "text": "try { run(); } catch (e) { console.log(e); process.exitCode = 1; throw e; }"}]}
        self.assertEqual(set(), codes(cross_layer.check(clean)))


class StaticChecksTests(unittest.TestCase):
    def test_the_server_and_desktop_lists_are_read_and_compared(self):
        import tempfile
        from pathlib import Path
        from qa import static_checks
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); (root / "backend/src/documents").mkdir(parents=True); (root / "desktop").mkdir()
            (root / "backend/src/documents/extract.ts").write_text("export const ALLOWED_EXTENSIONS = ['pdf', 'csv', 'txt'] as const;", encoding="utf-8")
            (root / "desktop/main.js").write_text("const ALLOWED_EXT = new Set(['.pdf', '.txt']);", encoding="utf-8")
            self.assertIn("LAYER_MISMATCH", codes(cross_layer.check(static_checks.genbi_snapshot(root))))
            (root / "desktop/main.js").write_text("const ALLOWED_EXT = new Set(['.pdf', '.csv', '.txt']);", encoding="utf-8")
            self.assertEqual(set(), codes(cross_layer.check(static_checks.genbi_snapshot(root))))
