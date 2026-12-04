import contextlib
import io
import json
import subprocess
import unittest
from unittest.mock import patch

from bridge import BridgeError, GitHub, main


def issue(id_, **overrides):
    return {"id": id_, "html_url": f"https://github.com/acme/site/issues/{id_}",
            "title": f"Issue {id_}", "state": "open",
            "labels": [{"name": "high priority"}, {"name": "label"}],
            "body": None, "comments": 0, **overrides}


class GitHubPreview(unittest.TestCase):
    def test_paging_uses_get_and_counts_distinct_issues_not_prs(self):
        source = GitHub("acme/site", "high priority", "open", 2)
        first = [issue(1), *[{"pull_request": {}}] * 99]
        second = [issue(1), issue(2), issue(3)]
        with patch("bridge.run", side_effect=[json.dumps(first), json.dumps(second)]) as run:
            self.assertEqual([i.identity for i in source.fetch()],
                             ["github:github.com:1", "github:github.com:2"])
        self.assertEqual(run.call_count, 2)
        for page, call in enumerate(run.call_args_list, 1):
            self.assertEqual(call.args, ("gh", "api", "--hostname", "github.com",
                             "--method", "GET", "--include", "repos/acme/site/issues",
                             "-f", "state=open", "-f", "labels=high priority",
                             "-f", "per_page=100", "-f", f"page={page}"))

    def test_empty_slice_and_invalid_responses(self):
        source = GitHub("acme/site", "label", "open", 3)
        with patch("bridge.run", return_value="[]"):
            self.assertEqual(source.fetch(), ())
        for data in ("", "[{}]", json.dumps([issue(True)]),
                     json.dumps([issue(1, html_url="https://github.com@bad.test/acme/site/issues/1")]),
                     json.dumps([issue(1), issue(1, title="changed")])):
            with self.subTest(data=data), patch("bridge.run", return_value=data):
                with self.assertRaises(BridgeError):
                    source.fetch()
        with patch("bridge.run", return_value=json.dumps([{"pull_request": {}}] * 100)):
            with self.assertRaisesRegex(BridgeError, "page budget"):
                source.fetch()

    def test_untrusted_title_is_safe_and_preview_never_mutates(self):
        args = ["pull", "--db", "unused", "--workspace", "sandbox", "--project", "first",
                "--repo", "acme/site", "--label", "label", "--limit", "1"]
        output = io.StringIO()
        with patch("bridge.Aven") as aven, patch("bridge.run", return_value=json.dumps([
            issue(1, title="Line\n\x1b[2J"),
        ])), contextlib.redirect_stdout(output):
            aven.return_value.inventory.return_value = []
            aven.return_value.workspace = "sandbox"
            self.assertEqual(main(args, confirm=lambda _: self.fail("unexpected confirmation")), 0)
        self.assertIn("create", output.getvalue())
        self.assertIn("sandbox / first", output.getvalue())
        self.assertNotIn("\x1b", output.getvalue())
        self.assertEqual([call[0] for call in aven.return_value.method_calls],
                         ["require_project", "inventory"])

    def preview_args(self, *selection):
        return ["pull", "--db", "unused", "--workspace", "sandbox", "--project", "first",
                "--repo", "acme/site", "--limit", "1", *selection]

    def test_me_resolves_the_same_account_once_and_previews_it(self):
        responses = ['{"login":"dev-user"}', json.dumps([
            issue(1, assignees=[{"login": "second-user"}, {"login": "Dev-User"}]),
        ])]
        output = io.StringIO()
        with patch("bridge.Aven") as aven, patch("bridge.run", side_effect=responses) as run, \
                contextlib.redirect_stdout(output):
            aven.return_value.inventory.return_value = []
            self.assertEqual(main(self.preview_args("--assignee", "@me")), 0)
        self.assertEqual(run.call_count, 2)
        self.assertEqual(run.call_args_list[0].args,
                         ("gh", "api", "--hostname", "github.com", "--method", "GET", "--include", "user"))
        self.assertIn("assignee=dev-user", run.call_args_list[1].args)
        self.assertIn("assignee: dev-user", output.getvalue())

    def test_me_failure_never_fetches_issues_or_applies(self):
        for result in (BridgeError("upstream details"), '{"login":null}', "[]"):
            with self.subTest(result=result):
                error = io.StringIO()
                with patch("bridge.Aven") as aven, patch("bridge.run", side_effect=[result]) as run, \
                        contextlib.redirect_stderr(error):
                    self.assertEqual(main(self.preview_args("--assignee", "@me", "--apply")), 1)
                self.assertEqual(run.call_count, 1)
                self.assertIn("gh auth status", error.getvalue())
                self.assertNotIn("upstream details", error.getvalue())
                aven.return_value.inventory.assert_not_called()

    def test_custom_and_all_use_distinct_query_parameters(self):
        result = json.dumps([issue(1, assignees=[{"login": "dev-user"}])])
        for selection, expected, excluded in (
            (("--label", "high priority", "--assignee", "dev-user"),
             ("labels=high priority", "assignee=dev-user"), ()),
            (("--all-issues", "--state", "all"), ("state=all",), ("labels=", "assignee=")),
        ):
            with self.subTest(selection=selection):
                output = io.StringIO()
                with patch("bridge.Aven") as aven, patch("bridge.run", return_value=result) as run, \
                        contextlib.redirect_stdout(output):
                    aven.return_value.inventory.return_value = []
                    self.assertEqual(main(self.preview_args(*selection)), 0)
                self.assertEqual(run.call_count, 1)
                params = run.call_args.args
                for param in expected:
                    self.assertIn(param, params)
                self.assertFalse(any(arg.startswith(excluded) for arg in params))
                if selection[0] == "--all-issues":
                    self.assertIn("label: any | assignee: any", output.getvalue())

    def test_requires_a_filter_or_explicit_all(self):
        for selection in ((), ("--all-issues", "--label", "label"),
                          ("--all-issues", "--assignee", "@me"), ("--assignee", "")):
            with self.subTest(selection=selection), patch("bridge.Aven") as aven, \
                    patch("bridge.run") as run, contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as caught:
                    main(self.preview_args(*selection))
                self.assertEqual(caught.exception.code, 2)
                aven.assert_not_called()
                run.assert_not_called()

    def test_rejects_rows_outside_the_label_or_assignee_selection(self):
        source = GitHub("acme/site", "high priority", "open", 1, "dev-user")
        for row in (issue(1, assignees=[{"login": "other"}]),
                    issue(1, labels=[], assignees=[{"login": "dev-user"}])):
            with self.subTest(row=row), patch("bridge.run", return_value=json.dumps([row])):
                with self.assertRaisesRegex(BridgeError, "outside the requested"):
                    source.fetch()

    def test_github_status_reads_without_leaking_raw_diagnostics(self):
        source = GitHub("acme/site", "label", "open", 1)
        responses = (
            (401, "gh auth status"),
            (403, "Issues read access"),
            (404, "not found or not accessible"),
            (429, "rate limit"),
            (503, "temporarily unavailable"),
            (None, "network"),
        )
        for code, hint in responses:
            with self.subTest(code=code):
                stdout = f"HTTP/2.0 {code} Status\n\nPRIVATE BODY" if code else ""
                result = subprocess.CompletedProcess([], 1, stdout, "PRIVATE DIAGNOSTIC")
                with patch("bridge.subprocess.run", return_value=result):
                    with self.assertRaisesRegex(BridgeError, hint) as caught:
                        source.fetch()
                self.assertNotIn("PRIVATE", str(caught.exception))

    def test_github_success_strips_headers_before_parsing_body(self):
        source = GitHub("acme/site", "label", "open", 1)
        result = subprocess.CompletedProcess([], 0, "HTTP/2.0 200 OK\nX-Test: ignored\n\n[]", "")
        with patch("bridge.subprocess.run", return_value=result):
            self.assertEqual(source.fetch(), ())

    def test_fetch_failure_does_not_read_inventory_or_write(self):
        args = ["pull", "--db", "unused", "--workspace", "sandbox", "--project", "first",
                "--repo", "acme/site", "--label", "label", "--limit", "1"]
        with patch("bridge.Aven") as aven, patch("bridge.run", side_effect=BridgeError("fetch failed")), \
                contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(args), 1)
        self.assertEqual([call[0] for call in aven.return_value.method_calls], ["require_project"])
