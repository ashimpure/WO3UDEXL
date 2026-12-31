import io
import json
import unittest
from unittest.mock import patch

from discord_build_notes import SERVER, CHANNELS, message, verify


class BuildNotes(unittest.TestCase):
    def setUp(self):
        self.release = dict(tag_name="0.0.5-alpha1", draft=False, published_at="2026-12-23",
                            body="Intro\n### Changed\n- New setting\n### Fixed\n- Fixed crash\n"
                                 "### Known issues\n- Cloth clipping\n\nTester guide\n"
                                 "### Extra\n- Not for Discord")

    def test_separation(self):
        public = message("issues", self.release)
        alpha = message("alpha", self.release)
        self.assertIn("Cloth clipping", public)
        self.assertNotIn("New setting", public)
        self.assertNotIn("Fixed crash", public)
        self.assertIn("New setting", alpha)
        self.assertIn("Fixed crash", alpha)
        self.assertNotIn("Cloth clipping", alpha)
        for text in [public, alpha]:
            for unwanted in ("Intro", "Tester guide", "Not for Discord"):
                self.assertNotIn(unwanted, text)

    def test_version(self):
        for tag in ["data-0.0.5-alpha1", "hd-1.0", "random"]:
            for key in CHANNELS:
                self.assertIsNone(message(key, dict(self.release, tag_name=tag)))
        for tag in ["v1.0.0", "0.0.4-dev", "1.0-rc1", "1.0-beta"]:
            r = dict(self.release, tag_name=tag)
            self.assertIsNone(message("alpha", r))
            self.assertTrue(message("issues", r))
        for key in CHANNELS:
            self.assertIsNone(message(key, dict(self.release, draft=True)))

    def test_length_and_missing_section(self):
        r = dict(self.release, body="## Known issues\n" + "- Example issue\n" * 300)
        self.assertLessEqual(len(message("issues", r)), 2000)
        with patch("builtins.print"):
            self.assertIsNone(message("issues", dict(self.release, body="## Fixed\n- Done")))

    def test_wrong_channel(self):
        data = {"guild_id": SERVER, "channel_id": CHANNELS["issues"]}
        with patch("urllib.request.urlopen", return_value=io.BytesIO(json.dumps(data).encode())):
            with self.assertRaises(SystemExit):
                verify("alpha", "https://discord.com/api/webhooks/1/test")


if __name__ == "__main__":
    unittest.main()
