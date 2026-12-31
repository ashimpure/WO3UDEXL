import io
import json
import unittest
from unittest.mock import patch

from discord_build_notes import SERVER, CHANNELS, message, verify
from discord_note_sync import sync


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

    def run_sync(self, feed, action):
        event = {"action": action, "release": {"id": 123}}
        sync(feed, "test", event, message, lambda *_: None)

    def test_sync(self):
        for feed in CHANNELS:
            release = dict(self.release, id=123)
            mid = "1234567890123456789"
            with patch("discord_note_sync.read_record", return_value=(None, None)) as read, \
                    patch("discord_note_sync.store", return_value="revision") as save, \
                    patch("discord_note_sync.request") as http:
                self.run_sync(feed, "edited")
                http.assert_not_called()
                http.side_effect = [release, {"id": mid}]
                self.run_sync(feed, "published")
                self.assertEqual(http.call_args.args[1], "POST")
                self.assertEqual([c.args[1] for c in save.call_args_list], ["pending", mid])
                original = http.call_args.args[2]["content"]
                read.return_value = (mid, "revision")
                http.side_effect = [release, {"content": original}]
                self.run_sync(feed, "published")
                self.assertEqual(http.call_args.args, ("test/messages/" + mid,))
                release["body"] = "### Fixed\n- New fix\n### Known issues\n- New issue"
                http.side_effect = [release, {"content": original}, {"id": mid}]
                self.run_sync(feed, "edited")
                path, method, payload = http.call_args.args
                self.assertEqual((path, method), ("test/messages/" + mid, "PATCH"))
                self.assertIn("New fix" if feed == "alpha" else "New issue", payload["content"])
                self.assertEqual(payload["allowed_mentions"]["parse"], [])
                self.assertEqual(save.call_count, 2)

    def test_uncertain_delivery(self):
        with patch("discord_note_sync.read_record", return_value=("pending", "revision")), \
                patch("discord_note_sync.request") as http:
            with self.assertRaises(SystemExit):
                self.run_sync("issues", "published")
            http.assert_not_called()

    def test_removed_issues(self):
        release = dict(self.release, body="### Fixed\n- Private change")
        text = message("issues", release, existing=True)
        self.assertIn("don't list", text)
        self.assertNotIn("Private change", text)

    def test_wrong_channel(self):
        data = {"guild_id": SERVER, "channel_id": CHANNELS["issues"]}
        with patch("urllib.request.urlopen", return_value=io.BytesIO(json.dumps(data).encode())):
            with self.assertRaises(SystemExit):
                verify("alpha", "https://discord.com/api/webhooks/1/test")


if __name__ == "__main__":
    unittest.main()
