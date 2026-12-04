import contextlib
import io
import json
import shutil
import unittest
from unittest.mock import patch

from bridge import BridgeError, main, run
from test_aven_bridge import AvenFixture
from test_azure import CANONICAL_URL, ORG_ID, WORK_ITEM_URL, batch, single_responses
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

    def link_azure(self, number=42, project="first", url=WORK_ITEM_URL, org=ORG_ID):
        return self.cli("add", "--project", project, "--status", "active", "--metadata",
                        f"tracker.identity=azure:dev.azure.com:{org}:{number}", "--metadata",
                        f"tracker.url={url}", "--", "Azure handoff").split()[1]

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

    def test_mixed_report_uses_actual_azure_state_and_one_shared_limit(self):
        self.link(1)
        self.link(42)
        ref = self.link_azure()
        duplicate = self.link_azure(url=CANONICAL_URL)
        self.link_azure(43, url=WORK_ITEM_URL.replace("/42", "/43"))
        self.link_azure(44, project="second", url=WORK_ITEM_URL.replace("/42", "/44"))
        deleted = self.link_azure(45, url=WORK_ITEM_URL.replace("/42", "/45"))
        self.cli("delete", deleted)
        self.cli("note", ref, "Keep the local handoff")
        before = self.cli("show", ref, "--full", "--json")
        reads = iter(single_responses(batch("Ready for Review")["value"][0]))
        azure_calls = []

        def dispatch(program, *args, **kwargs):
            if program != "az":
                return run(program, *args, **kwargs)
            azure_calls.append(args)
            return json.dumps(next(reads))

        responses = {f"repos/acme/site/issues/{n}": json.dumps(issue(n, state="closed")) for n in (1, 42)}
        with patch("bridge.run", side_effect=dispatch), patch("bridge.github_get", side_effect=responses.__getitem__) as gh:
            output = self.review("--project", "first", "--limit", "3")
        self.assertIn("Closed: https://github.com/acme/site/issues/42", output)
        line, = [line for line in output.splitlines() if line.startswith("Azure Boards: Ready for Review:")]
        self.assertIn(CANONICAL_URL, line)
        self.assertIn(ref, line)
        self.assertIn(duplicate, line)
        self.assertIn(f"Unchecked: {WORK_ITEM_URL.replace('/42', '/43')}", output)
        self.assertNotIn("/44", output)
        self.assertNotIn("/45", output)
        self.assertEqual(gh.call_count, 2)
        self.assertEqual(len(azure_calls), 3)
        paths = [call[call.index("--url") + 1] for call in azure_calls]
        self.assertFalse(any("wiql" in path or "Description" in path or "comments" in path.lower() for path in paths))
        self.assertTrue(all(call[call.index("--method") + 1] == "get" for call in azure_calls))
        self.assertEqual(self.cli("show", ref, "--full", "--json"), before)

    def test_azure_mismatches_and_failed_reads_do_not_report_a_state(self):
        invalid = self.link_azure(41, url=WORK_ITEM_URL)  # URL names a different item.
        mismatch = self.link_azure(org="d51918d5-993b-4efb-a272-46f14790017a")
        unavailable = self.link_azure(43, url=WORK_ITEM_URL.replace("/42", "/43"))
        reads = iter(single_responses(batch("Resolved")["value"][0]))
        azure_calls = []

        def dispatch(program, *args, **kwargs):
            if program != "az":
                return run(program, *args, **kwargs)
            azure_calls.append(args)
            row = next(reads, None)
            if row is None:
                raise BridgeError("not accessible")
            return json.dumps(row)

        with patch("bridge.run", side_effect=dispatch):
            output = self.review()
        self.assertIn(f"Unverified: no valid Azure work item link -> {invalid}", output)
        self.assertIn(f"Unverified: {WORK_ITEM_URL} -> {mismatch} (tracker identity does not match)", output)
        self.assertIn(f"Unavailable: {WORK_ITEM_URL.replace('/42', '/43')} -> {unavailable}", output)
        self.assertNotIn("Resolved", output)
        self.assertNotIn("Closed:", output)
        self.assertEqual(len(azure_calls), 4)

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
