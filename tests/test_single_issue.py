import contextlib
import io
import json
import shutil
import unittest
from unittest.mock import patch

from bridge import main
from test_aven_bridge import AvenFixture
from test_discussion import reply
from test_github import issue

URL = "https://github.com/acme/site/issues/1"


class SingleIssueInputs(unittest.TestCase):
    def test_unsupported_urls_and_conflicts_fail_before_access(self):
        base = ["pull", "--db", "unused", "--workspace", "sandbox", "--project", "first"]
        for flags in (
            ["--issue", "https://example.test/acme/site/issues/1"],
            ["--issue", "https://github.com/acme/site/pull/1"],
            ["--issue", URL, "--state", "open"],
            ["--issue", URL, "--repo", "acme/site"],
            ["--issue", URL, "--limit", "1"],
            ["--issue", URL, "--profile", "saved"],
        ):
            with self.subTest(flags=flags), patch("bridge.Aven") as aven, patch("bridge.github_get") as api, \
                    contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
                main([*base, *flags])
            self.assertEqual(error.exception.code, 2)
            aven.assert_not_called()
            api.assert_not_called()

    def test_rejects_pull_request_or_a_different_issue_response(self):
        args = ["pull", "--db", "unused", "--workspace", "sandbox", "--project", "first", "--issue", URL]
        for row in (issue(1, pull_request={}), issue(2)):
            with self.subTest(row=row), patch("bridge.Aven") as aven, \
                    patch("bridge.github_get", return_value=json.dumps(row)) as api, \
                    contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(main(args), 1)
            api.assert_called_once_with("repos/acme/site/issues/1")
            aven.return_value.inventory.assert_not_called()


@unittest.skipUnless(shutil.which("aven"), "requires the Aven CLI")
class SingleIssuePull(AvenFixture, unittest.TestCase):
    def args(self, command):
        return [command, "--db", str(self.db), "--workspace", "sandbox"]

    def test_cli_preview_requests_one_issue_and_its_discussion_only(self):
        args = [*self.args("pull"), "--project", "first", "--issue", URL + "/"]
        output = io.StringIO()
        with patch("bridge.github_get", side_effect=[
            json.dumps(issue(1, body="Opening", comments=1)), json.dumps([reply(42)]),
        ]) as api, contextlib.redirect_stdout(output):
            self.assertEqual(main(args, confirm=lambda _: self.fail("unexpected confirmation")), 0)
        self.assertEqual([call.args for call in api.call_args_list],
                         [("repos/acme/site/issues/1",), ("repos/acme/site/issues/1/comments",)])
        self.assertIn(URL, output.getvalue())
        self.assertIn("fill description; append 1 GitHub reply", output.getvalue())
        self.assertEqual(self.aven.inventory(), [])

    def test_menu_direct_pull_reuses_the_linked_task(self):
        ref = self.add(1, project="second", status="active")
        self.cli("edit", ref, "--description", "Local description")
        self.cli("note", ref, "Local handoff")
        before = json.loads(self.cli("show", ref, "--full", "--json"))
        entries = iter(("1", URL, "n"))
        output = io.StringIO()
        with patch("bridge.github_get", return_value=json.dumps(issue(1, comments=1))) as api, \
                contextlib.redirect_stdout(output):
            self.assertEqual(main(self.args("interactive"), ask=lambda _: next(entries), confirm=lambda _: True), 0)
        api.assert_called_once_with("repos/acme/site/issues/1")
        self.assertIn("Content: metadata only", output.getvalue())
        self.assertEqual(len(self.aven.inventory()), 1)
        after = json.loads(self.cli("show", ref, "--full", "--json"))
        for field in ("id", "project", "status"):
            self.assertEqual(after["task"][field], before["task"][field])
        self.assertEqual(after["description"], before["description"])
        self.assertEqual(after["notes"], before["notes"])
