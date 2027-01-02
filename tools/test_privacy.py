import os
import unittest
from pathlib import Path
from unittest.mock import patch

from tools import privacy


class PrivacyTests(unittest.TestCase):
    def setUp(self):
        self.project = Path("C:/Work/secret-client/billing-portal")

    def test_hides_path_in_both_slash_styles_and_the_name(self):
        text = r"Edited C:\Work\secret-client\billing-portal\app.py and C:/Work/secret-client/billing-portal/b.py in billing-portal."
        out = privacy.scrub(text, [self.project])
        self.assertNotIn("billing-portal", out)
        self.assertNotIn("secret-client", out)
        self.assertIn(privacy.MASK, out)

    def test_hides_the_home_folder_and_user_name(self):
        home = Path.home()
        out = privacy.scrub(f"saved to {home}\\notes.txt by {home.name}", [self.project])
        self.assertNotIn(str(home), out)
        if len(home.name) >= privacy.MIN_NAME:
            self.assertNotIn(home.name, out)

    def test_short_folder_names_do_not_blank_ordinary_words(self):
        out = privacy.scrub("the src folder has a lib", [Path("C:/Work/src")])
        self.assertEqual(out, "the src folder has a lib")

    def test_text_without_secrets_is_unchanged(self):
        self.assertEqual(privacy.scrub("All tests passed.", [self.project]), "All tests passed.")

    def test_alias_and_env_flag(self):
        self.assertEqual(privacy.alias(2), "Project 2")
        with patch.dict(os.environ, {privacy.ENV_FLAG: "1"}):
            self.assertTrue(privacy.env_wants_hiding())
        with patch.dict(os.environ, {privacy.ENV_FLAG: "0"}):
            self.assertFalse(privacy.env_wants_hiding())


if __name__ == "__main__":
    unittest.main()
