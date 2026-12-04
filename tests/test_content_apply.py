import contextlib
import io
import json
import shutil
import unittest
from dataclasses import replace
from unittest.mock import patch

from bridge import BridgeError, Reply, apply_pull, main, plan_pull
from test_apply import ticket
from test_aven_bridge import AvenFixture


def comment(id_, body="Discussion"):
    return Reply(id_, f"https://github.com/acme/site/issues/1#issuecomment-{id_}",
                 "dev-user", "2026-01-02T03:04:05Z", body)


@unittest.skipUnless(shutil.which("aven"), "requires the Aven CLI")
class ContentApply(AvenFixture, unittest.TestCase):
    def apply(self, *issues):
        with contextlib.redirect_stdout(io.StringIO()):
            apply_pull(self.aven, self.aven.require_project("first"), issues,
                       plan_pull(self.aven, issues))

    def detail(self, ref):
        return json.loads(self.cli("show", ref, "--full", "--json"))

    def test_creates_description_and_attributed_notes(self):
        self.apply(replace(ticket(1), description="# Opening\n\nOriginal Markdown", replies=(comment(42),)))
        task, = self.aven.inventory()
        detail = self.detail(task.id)
        self.assertEqual(detail["description"], "# Opening\n\nOriginal Markdown")
        note, = detail["notes"]
        self.assertIn("GitHub reply", note["body"])
        self.assertIn("dev-user", note["body"])
        self.assertIn("2026-01-02T03:04:05Z", note["body"])
        self.assertIn("#issuecomment-42", note["body"])
        self.assertIn("> Discussion", note["body"])

    def test_backfill_then_keep_local_text_and_reply_snapshots(self):
        self.apply(ticket(1))
        task, = self.aven.inventory()
        self.cli("note", task.id, "Local handoff")
        self.apply(replace(ticket(1), description="Opening", replies=(comment(42), comment(43))))
        initial = self.detail(task.id)
        self.assertEqual(initial["description"], "Opening")
        self.assertEqual(len(initial["notes"]), 3)
        self.cli("edit", task.id, "--description", "My local text")
        changed = replace(ticket(1), description="Changed", replies=(comment(42, "Edited"), comment(44)))
        self.apply(changed)
        after = self.detail(task.id)
        self.assertEqual(after["description"], "My local text")
        self.assertEqual(len(after["notes"]), 4)
        self.assertTrue(all(note in after["notes"] for note in initial["notes"]))
        self.apply(changed)
        self.assertEqual(self.detail(task.id), after)

    def test_guard_refuses_a_concurrent_description_edit(self):
        self.apply(ticket(1))
        task, = self.aven.inventory()
        call = self.aven.call

        def edit_before_write(*args, **kwargs):
            if args[:2] == ("text", "set"):
                self.cli("edit", task.id, "--description", "Last-minute edit")
            return call(*args, **kwargs)

        with patch.object(self.aven, "call", side_effect=edit_before_write):
            with self.assertRaisesRegex(BridgeError, "Preview again"):
                self.apply(replace(ticket(1), description="Do not overwrite"))
        self.assertEqual(self.detail(task.id)["description"], "Last-minute edit")

    def test_retry_appends_only_comments_missing_after_partial_write(self):
        item = replace(ticket(1), description="Opening", replies=(comment(42), comment(43)))
        call = self.aven.call

        def fail_second_note(*args, **kwargs):
            if args[0] == "note" and "#issuecomment-43" in kwargs.get("input_text", ""):
                raise BridgeError("simulated note failure")
            return call(*args, **kwargs)

        with patch.object(self.aven, "call", side_effect=fail_second_note):
            with self.assertRaisesRegex(BridgeError, "Preview again"):
                self.apply(item)
        task, = self.aven.inventory()
        partial = self.detail(task.id)
        self.assertEqual(len(partial["notes"]), 1)
        self.apply(item)
        after = self.detail(task.id)
        self.assertEqual(len(after["notes"]), 2)
        self.assertIn(partial["notes"][0], after["notes"])
        self.assertEqual(self.aven.inventory()[0].id, task.id)

    def test_preview_shows_content_counts_without_bodies(self):
        args = ["pull", "--db", str(self.db), "--workspace", "sandbox", "--project", "first",
                "--repo", "acme/site", "--all-issues", "--limit", "1"]
        output = io.StringIO()
        with patch("bridge.GitHub.fetch", return_value=(
            replace(ticket(1), description="Do not print this body", replies=(comment(42),)),
        )), contextlib.redirect_stdout(output):
            self.assertEqual(main(args), 0)
        self.assertIn("fill description; append 1 GitHub reply", output.getvalue())
        self.assertNotIn("Do not print this body", output.getvalue())
        self.assertNotIn("Discussion", output.getvalue())
        self.assertEqual(self.aven.inventory(), [])
