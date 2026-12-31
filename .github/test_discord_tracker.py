import unittest
from unittest.mock import patch, Mock

from discord_tracker_sync import CHANNEL, identify, plan, deliver


class Tracker(unittest.TestCase):
    def setUp(self):
        self.a = dict(id="u1", title="One", date="2026-01-01", detail="First")
        self.b = dict(self.a, id="u2", title="Two", detail="Second")
        self.mid = "1588154419319414847"
        self.state = dict(keys=["u1", "u2"], messages={"note-u1": self.mid}, groups={})
        self.old = dict(updates=[self.a, self.b], streams=[])

    def work(self, *items):
        return plan(self.old, dict(updates=items, streams=[]), self.state, "abc")[1]

    def test_order_and_archive(self):
        self.assertEqual(self.work(dict(self.b, detail="Correction"), self.a), {})

    @patch("discord_tracker_sync.request")
    def test_edit_same_message(self, http):
        work = self.work(self.b, dict(self.a, date="2026-02-02", title="Three", detail="Edited"))
        http.side_effect = [dict(channel_id=CHANNEL, id=self.mid, content="First"), dict(id=self.mid)]
        save = Mock()
        deliver(work, self.state, "url", save, False)
        endpoint, method, payload = http.call_args.args
        self.assertEqual((endpoint, method), ("url/messages/" + self.mid, "PATCH"))
        self.assertIn("Edited", payload["content"])
        self.assertEqual(payload["allowed_mentions"]["parse"], [])
        save.assert_not_called()

    @patch("discord_tracker_sync.request")
    def test_add_and_retry(self, http):
        added = dict(title="Three", date=self.a["date"], detail="New")
        work = self.work(added, self.a, self.b)
        self.assertEqual(list(work), ["note-auto-abc-0"])
        post = dict(id="1234567890123456789", channel_id=CHANNEL, content=next(iter(work.values())))
        http.return_value = post
        deliver(work, self.state, "url", Mock(), False)
        deliver(work, self.state, "url", Mock(), False)
        self.assertEqual(http.call_count, 2)
        self.assertEqual(http.call_args_list[0].args[1], "POST")
        self.assertEqual(len(http.call_args.args), 1)
        self.assertEqual(identify([added], [dict(added, detail="Edit")], ["auto-abc-0"], "def"), ["auto-abc-0"])

    def test_duplicate_or_ambiguous(self):
        with self.assertRaises(ValueError):
            self.work(self.a, self.a)
        with self.assertRaises(ValueError):
            self.work(dict(title="Unknown", date=self.a["date"], detail="Unknown"))

    def test_group(self):
        self.state["groups"]["pages-1"] = ["project"]
        self.old["streams"] = [dict(id="project", title="Before")]
        new = dict(self.old, streams=[dict(id="project", title="Renamed")])
        work = plan(self.old, new, self.state, "abc")[1]
        self.assertEqual(list(work), ["pages-1"])
        self.assertIn("Renamed", work["pages-1"])

    @patch("discord_tracker_sync.request")
    def test_missing_message_never_reposts(self, http):
        http.side_effect = SystemExit("404")
        with self.assertRaises(SystemExit):
            deliver({"note-u1": "Test"}, self.state, "url", Mock(), False)
        http.assert_called_once_with("url/messages/" + self.mid)

    @patch("discord_tracker_sync.request")
    def test_preview(self, http):
        deliver({"note-new": "Test"}, self.state, "url", Mock(), True)
        http.assert_not_called()


if __name__ == "__main__":
    unittest.main()
