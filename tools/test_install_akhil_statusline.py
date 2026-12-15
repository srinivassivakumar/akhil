import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from tools.install_akhil_statusline import SCRIPT, install


class StatusLineInstallTests(unittest.TestCase):
    def test_moves_an_existing_akhil_status_line_to_this_checkout(self):
        with TemporaryDirectory() as folder:
            profile = Path(folder)
            settings = profile / "settings.json"
            settings.write_text(
                json.dumps({
                    "statusLine": {"type": "command", "command": 'python "C:/old-install/tools/akhil_statusline.py" claudeA'},
                    "permissions": {"defaultMode": "auto"},
                }),
                encoding="utf-8",
            )
            install(profile, "claudeA")
            saved = json.loads(settings.read_text(encoding="utf-8"))
            self.assertIn(SCRIPT.as_posix(), saved["statusLine"]["command"])
            self.assertEqual(saved["permissions"], {"defaultMode": "auto"})

    def test_keeps_an_unrelated_custom_status_line(self):
        with TemporaryDirectory() as folder:
            profile = Path(folder)
            settings = profile / "settings.json"
            settings.write_text(json.dumps({"statusLine": {"type": "command", "command": "echo custom"}}), encoding="utf-8")
            result = install(profile, "claudeB")
            self.assertIn("custom status line kept", result)
            self.assertEqual(json.loads(settings.read_text(encoding="utf-8"))["statusLine"]["command"], "echo custom")


if __name__ == "__main__":
    unittest.main()
