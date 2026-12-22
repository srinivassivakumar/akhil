import unittest

try:
    from qa import logs
except ImportError:  # Imported as tools.test_qa_logs.
    from .qa import logs

FAKE = "\n".join(
    ['genbi-testing-db-1\tERROR:  duplicate key value violates unique constraint "AutoRun_kind_key_key"'] * 60
    + ['genbi-testing-db-1\tLOG:  checkpoint complete: wrote 12 buffers'] * 80
    + ['genbi-testing-api-1\tERROR [TaskAlerts] Invalid `prisma.task.findMany()` invocation:',
       'journal\tsystemd-networkd-wait-online: Timeout occurred while waiting for network connectivity.',
       'no tab so ignored'])


class LogCollectionTests(unittest.TestCase):
    def test_collect_groups_lines_by_source_and_counts_repeats(self):
        snapshot = logs.collect("root@host", 111, "24h", runner=lambda host, vm, script: FAKE)
        flood = [item for item in snapshot["server_logs"] if item["source"] == "genbi-testing-db-1" and item["line"].startswith("ERROR:  duplicate key")]
        self.assertEqual([60], [item["count"] for item in flood])
        self.assertEqual("vm111", snapshot["role"])
        self.assertNotIn("no tab so ignored", str(snapshot))

    def test_findings_name_the_flood_and_the_failed_job(self):
        product = {"rooms": {}, "host": "root@host", "log_sources": [{"vm": 111, "label": "GenBi", "allow": ["checkpoint"]}]}
        findings, notes = logs.check_vm_logs(product, "24h", runner=lambda host, vm, script: FAKE)
        codes = {item["code"] for item in findings}
        self.assertEqual([], notes)
        self.assertTrue({"LOG_FLOOD", "LOG_CONSTRAINT", "LOG_JOB_ERROR"} <= codes)
        self.assertFalse(any("checkpoint" in item["where"] for item in findings))

    def test_a_vm_that_cannot_be_read_is_reported_not_hidden(self):
        def broken(host, vm, script):
            raise RuntimeError("VM 111 did not answer")
        findings, notes = logs.check_vm_logs({"host": "h", "log_sources": [{"vm": 111}]}, runner=broken)
        self.assertEqual([], findings)
        self.assertEqual(1, len(notes))

    def test_since_words(self):
        self.assertEqual("24 hours ago", logs.words_for("24h"))
        self.assertEqual("30 minutes ago", logs.words_for("30m"))
        self.assertEqual("24 hours ago", logs.words_for("yesterday"))

    def test_the_remote_script_only_reads(self):
        script = logs.REMOTE_SCRIPT % {"since": "24h", "since_words": "24 hours ago"}
        for word in ("rm ", "docker restart", "docker stop", "kill", "systemctl", "psql", ">>"):
            self.assertNotIn(word, script)

    def test_systemd_units_are_read_and_names_are_checked(self):
        seen = []
        logs.collect("h", 110, "24h", runner=lambda host, vm, script: seen.append(script) or "", units=["pa-server.service"])
        self.assertIn("journalctl -u pa-server ", seen[0])
        self.assertIn("traceback", seen[0])
        with self.assertRaises(ValueError):
            logs.unit_script(["x; rm -rf /"], "24h")
        for word in ("rm ", "systemctl", "kill", ">>"):
            self.assertNotIn(word, logs.unit_script(["pa-server"], "24h"))

    def test_unit_lines_become_a_source(self):
        text = "unit:pa-server" + chr(9) + "Traceback (most recent call last):"
        snap = logs.collect("h", 110, runner=lambda h, v, s: text, units=["pa-server"])
        self.assertEqual("unit:pa-server", snap["server_logs"][0]["source"])


if __name__ == "__main__":
    unittest.main()
