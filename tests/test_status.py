import contextlib
import io
import json
import shutil
import unittest
from unittest.mock import patch

from bridge import BridgeError, main
from test_aven_bridge import AvenFixture
from test_github import issue


@unittest.skipUnless(shutil.which("aven"), "requires the Aven CLI")
class StatusReview(AvenFixture, unittest.TestCase):
    def link(self, number, project="first", url=None):
        ref = self.add(number, project=project, status="active")
        if url is None:
            url = f"https://github.com/acme/site/issues/{number}"
        if url:
            self.cli("edit", ref, "--metadata", f"tracker.url={url}")
        return ref

    def review(self, *options):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            result = main(["status", "--db", str(self.db), "--workspace", "sandbox", *options],
                          confirm=lambda _: self.fail("status is read-only"))
        self.assertEqual(result, 0)
        return output.getvalue()

    def test_report_groups_results_limits_distinct_issues_and_does_not_write(self):
        keep = self.link(1)
        self.link(1)
        self.link(2)
        self.link(3)
        self.link(4)
        self.link(5, "second")
        deleted = self.link(6)
        self.cli("delete", deleted)
        self.cli("note", keep, "Keep this handoff")
        before = self.cli("show", keep, "--full", "--json")
        responses = {
            "repos/acme/site/issues/1": issue(1, state="closed", comments=20),
            "repos/acme/site/issues/2": issue(2),
            "repos/acme/site/issues/3": issue(30, state="closed"),
        }
        with patch("bridge.github_get", side_effect=lambda path: json.dumps(responses[path])) as api:
            output = self.review("--project", "first", "--limit", "3")
        self.assertEqual(api.call_count, 3)
        self.assertIn("sandbox / first", output)
        self.assertIn("Closed: https://github.com/acme/site/issues/1", output)
        self.assertIn("Open: https://github.com/acme/site/issues/2", output)
        self.assertIn("Unverified: https://github.com/acme/site/issues/3", output)
        self.assertIn("Unchecked: https://github.com/acme/site/issues/4", output)
        self.assertNotIn("issues/5", output)
        self.assertNotIn("issues/6", output)
        self.assertEqual(self.cli("show", keep, "--full", "--json"), before)

    def test_missing_invalid_and_failed_links_are_not_closed(self):
        self.link(1, url="")
        self.link(2, url="https://example.test/acme/site/issues/2")
        self.link(3)
        self.link(4)
        with patch("bridge.github_get", side_effect=[BridgeError("read denied"), json.dumps(issue(4))]) as api:
            output = self.review()
        self.assertEqual(api.call_count, 2)
        self.assertIn("Unverified: no valid GitHub issue link", output)
        self.assertIn("Unavailable: https://github.com/acme/site/issues/3", output)
        self.assertIn("Open: https://github.com/acme/site/issues/4", output)
        self.assertNotIn("Closed:", output)
