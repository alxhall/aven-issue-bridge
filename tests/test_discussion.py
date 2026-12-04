import contextlib
import io
import json
import unittest
from unittest.mock import patch

from bridge import BridgeError, GitHub, main
from test_github import issue


def reply(id_, issue_number=1, **overrides):
    return {"id": id_, "html_url": f"https://github.com/acme/site/issues/{issue_number}#issuecomment-{id_}",
            "body": f"Reply {id_}", "created_at": "2026-01-02T03:04:05Z",
            "user": {"login": "dev-user"}, **overrides}


class DiscussionReads(unittest.TestCase):
    def test_fetches_body_and_paginates_replies_for_the_selected_issue_only(self):
        rows = json.dumps([issue(1, body="# Opening\r\n\r\nParagraph", comments=3),
                           issue(2, body="Another body", comments=1)])
        with patch("bridge.PAGE_SIZE", 2), patch("bridge.github_get", side_effect=[
            rows, json.dumps([reply(10), reply(11)]), json.dumps([reply(12, user=None)]),
        ]) as get:
            selected = GitHub("acme/site", None, "open", 1).fetch()
        self.assertEqual(len(selected), 1)
        self.assertEqual(selected[0].description, "# Opening\n\nParagraph")
        self.assertEqual([r.id for r in selected[0].replies], [10, 11, 12])
        self.assertEqual(selected[0].replies[-1].author, "unknown author")
        self.assertEqual([call.args for call in get.call_args_list], [
            ("repos/acme/site/issues",), ("repos/acme/site/issues/1/comments",),
            ("repos/acme/site/issues/1/comments",),
        ])
        self.assertEqual(get.call_args.kwargs["page"], 2)

    def test_metadata_only_ignores_body_and_skips_comment_requests(self):
        with patch("bridge.github_get", return_value=json.dumps([issue(1, body="Not wanted", comments=1)])) as get:
            selected = GitHub("acme/site", None, "open", 1, metadata_only=True).fetch()
        self.assertIsNone(selected[0].description)
        self.assertEqual(selected[0].replies, ())
        self.assertEqual(get.call_count, 1)

    def test_cli_metadata_only_never_fetches_replies(self):
        args = ["pull", "--db", "unused", "--workspace", "sandbox", "--project", "first",
                "--repo", "acme/site", "--all-issues", "--limit", "1", "--metadata-only"]
        rows = json.dumps([issue(1, body="Private issue body", comments=2)])
        output = io.StringIO()
        with patch("bridge.Aven") as aven, patch("bridge.github_get", return_value=rows) as get, \
                contextlib.redirect_stdout(output):
            aven.return_value.inventory.return_value = []
            self.assertEqual(main(args), 0)
        get.assert_called_once()
        self.assertIn("Content: metadata only", output.getvalue())
        self.assertNotIn("fill description", output.getvalue())

    def test_rejects_malformed_content_and_incomplete_reply_reads(self):
        for bad_reply in (reply(1, body=None), reply(2, issue_number=9), reply(3, created_at="not a time")):
            with self.subTest(reply_id=bad_reply["id"]), patch("bridge.github_get", side_effect=[
                json.dumps([issue(1, body=None, comments=1)]), json.dumps([bad_reply]),
            ]):
                with self.assertRaises(BridgeError):
                    GitHub("acme/site", None, "open", 1).fetch()
        with patch("bridge.PAGE_SIZE", 1), patch("bridge.COMMENT_PAGE_BUDGET", 1), patch(
            "bridge.github_get", side_effect=[json.dumps([issue(1, comments=2)]), json.dumps([reply(1)])],
        ):
            with self.assertRaisesRegex(BridgeError, "reply page budget"):
                GitHub("acme/site", None, "open", 1).fetch()
        with patch("bridge.github_get", side_effect=[json.dumps([issue(1, comments=2)]), BridgeError("read failed")]):
            with self.assertRaisesRegex(BridgeError, "read failed"):
                GitHub("acme/site", None, "open", 1).fetch()
