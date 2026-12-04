import contextlib
import fcntl
import io
import json
import shutil
import unittest
from unittest.mock import patch

from bridge import BridgeError, Issue, apply_pull, main, plan_pull
from test_aven_bridge import AvenFixture


def ticket(id_, **kwargs):
    return Issue(f"github:github.com:{id_}", kwargs.get("url", f"https://github.com/acme/site/issues/{id_}"),
                 kwargs.get("title", f"Issue {id_}"), kwargs.get("state", "open"))


@unittest.skipUnless(shutil.which("aven"), "requires the Aven CLI")
class ApplyContract(AvenFixture, unittest.TestCase):

    def detail(self, id_):
        return json.loads(self.cli("show", id_, "--full", "--json"))

    def apply(self, issues, project="first"):
        with contextlib.redirect_stdout(io.StringIO()):
            apply_pull(self.aven, self.aven.require_project(project), issues, plan_pull(self.aven, issues))

    def test_new_github_title_uses_visible_issue_number(self):
        item = ticket(198765, url="https://github.com/acme/site/issues/57", title="Example")
        args = ["pull", "--db", str(self.db), "--workspace", "sandbox", "--project", "first",
                "--repo", "acme/site", "--all-issues", "--limit", "1", "--apply"]
        output = io.StringIO()
        with patch("bridge.GitHub.fetch", return_value=(item,)), contextlib.redirect_stdout(output):
            self.assertEqual(main(args, confirm=lambda _: True), 0)
        self.assertIn("create: #57: Example", output.getvalue())
        (task,) = self.aven.inventory()
        detail = self.detail(task.id)
        self.assertEqual(detail["task"]["title"], "#57: Example")
        self.assertEqual(detail["metadata"]["tracker.title"], "Example")
        self.assertEqual(detail["metadata"]["tracker.identity"], "github:github.com:198765")

    def test_refresh_keeps_task_and_local_fields(self):
        issues = (ticket(1), ticket(2))
        self.apply(issues)
        imported = {row.metadata["tracker.identity"]: row for row in self.aven.inventory()}
        first = imported[ticket(1).identity]
        self.cli("edit", first.id, "--title", "Local title", "--description", "Local description",
                 "--project", "second", "--status", "active", "--priority", "high",
                 "--metadata", "local.review=keep")
        self.cli("note", first.id, "Keep this local handoff")
        before = self.detail(first.id)
        self.apply(issues)
        self.assertEqual(self.detail(first.id), before)
        self.assertEqual(len(self.aven.inventory()), 2)
        second_before = self.detail(imported[ticket(2).identity].id)
        changed = ticket(1, state="closed", title="Upstream title", url="https://github.com/acme/new/issues/7")
        self.apply((changed,))
        after = self.detail(first.id)
        self.assertEqual(after["notes"], before["notes"])
        self.assertEqual(after["description"], before["description"])
        for field in ("project", "status", "priority", "title"):
            self.assertEqual(after["task"][field], before["task"][field])
        self.assertEqual(after["metadata"], {**before["metadata"], **changed.metadata})
        self.assertEqual(self.detail(imported[ticket(2).identity].id), second_before)
        self.assertEqual(len(self.aven.inventory()), 2)

    def test_deleted_and_ambiguous_matches_not_replaced(self):
        deleted = self.add(1)
        self.cli("delete", deleted)
        self.add(2)
        self.add(2, "second")
        issues = (ticket(1), ticket(2))
        actions = plan_pull(self.aven, issues)
        self.assertEqual([a.kind for a in actions], ["skip (deleted)", "skip (ambiguous)"])
        before = self.aven.inventory()
        self.apply(issues)
        self.assertEqual(self.aven.inventory(), before)

    def test_aborts_if_plan_changed_before_apply(self):
        issues = (ticket(1),)
        preview = plan_pull(self.aven, issues)
        self.add(1)
        with self.assertRaisesRegex(BridgeError, "preview"):
            apply_pull(self.aven, self.aven.require_project("first"), issues, preview)
        self.assertEqual(len(self.aven.inventory()), 1)

    def test_cli_refuses_a_recreated_destination_after_confirmation(self):
        args = ["pull", "--db", str(self.db), "--workspace", "Sandbox", "--project", "first",
                "--repo", "acme/site", "--label", "label", "--limit", "1", "--apply"]

        def replace_project(_):
            self.cli("project", "delete", "first")
            self.cli("project", "create", "First")
            return True

        error = io.StringIO()
        with patch("bridge.GitHub.fetch", return_value=(ticket(1),)), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(error):
            self.assertEqual(main(args, confirm=replace_project), 1)
        self.assertIn("destination changed", error.getvalue())
        self.assertEqual(self.aven.inventory(), [])

    def test_stops_on_failure_and_retries_without_duplicates(self):
        issues = (ticket(1), ticket(2), ticket(3))
        call = self.aven.call

        def fail_second(*args):
            if args[0] == "add" and "tracker.identity=github:github.com:2" in args:
                raise BridgeError("simulated write failure")
            return call(*args)

        with patch.object(self.aven, "call", side_effect=fail_second):
            with self.assertRaisesRegex(BridgeError, "1 of 3"):
                self.apply(issues)
        rows = self.aven.inventory()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].metadata["tracker.identity"], ticket(1).identity)
        self.apply(issues)
        self.assertEqual(len(self.aven.inventory()), 3)
        self.assertIn(rows[0].id, {row.id for row in self.aven.inventory()})

    def test_lock_prevents_concurrent_bridge_apply(self):
        with self.db.open("rb") as other:
            fcntl.flock(other, fcntl.LOCK_EX)
            with self.assertRaisesRegex(BridgeError, "Another bridge apply"):
                self.apply((ticket(1),))
        self.assertEqual(self.aven.inventory(), [])

    def test_declining_confirmation_never_writes(self):
        args = ["pull", "--db", str(self.db), "--workspace", "sandbox", "--project", "first",
                "--repo", "acme/site", "--label", "label", "--limit", "1", "--apply"]
        with patch("bridge.GitHub.fetch", return_value=(ticket(1),)), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(args, confirm=lambda _: False), 0)
        self.assertEqual(self.aven.inventory(), [])
