import contextlib
import io
import shutil
import unittest
from unittest.mock import patch

from bridge import AzureComment, Issue, main
from test_azure import BASE, ORG_ID, PROFILE, PROJECT_ID
from test_apply import ticket
from test_aven_bridge import AvenFixture


@unittest.skipUnless(shutil.which("aven"), "requires the Aven CLI")
class SelectiveApply(AvenFixture, unittest.TestCase):
    def args(self):
        return ["pull", "--db", str(self.db), "--workspace", "sandbox", "--project", "first",
                "--repo", "acme/site", "--all-issues", "--limit", "3", "--apply", "--select"]

    def run_pull(self, args=None, *, ask, confirm, expected=0, items=None):
        output = io.StringIO()
        with patch("bridge.GitHub.fetch", return_value=items or (ticket(1), ticket(2), ticket(3))), \
                contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            self.assertEqual(main(args or self.args(), ask=ask, confirm=confirm), expected, output.getvalue())
        return output.getvalue()

    def ids(self):
        return {task.metadata["tracker.identity"].rsplit(":", 1)[-1] for task in self.aven.inventory()}

    def test_only_selected_rows_write_and_are_shown_again(self):
        output = self.run_pull(ask=lambda _: "3,1", confirm=lambda _: True)
        selection = output.split("Selected 2 task changes:", 1)[1]
        self.assertIn("1. create: #1:", selection)
        self.assertIn("3. create: #3:", selection)
        self.assertNotIn("#2:", selection)
        self.assertEqual(self.ids(), {"1", "3"})

    def test_herdr_offers_picker_and_all_is_explicit(self):
        args = ["interactive", "--db", str(self.db), "--workspace", "sandbox"]
        entries = iter(("1", "acme/site", "a", "open", "3", "", "all"))
        output = self.run_pull(args, ask=lambda _: next(entries), confirm=lambda _: True)
        self.assertIn("Selected 3 task changes:", output)
        self.assertEqual(self.ids(), {"1", "2", "3"})

    def test_azure_profile_imports_comments_only_for_selected_items(self):
        items = []
        for n in (41, 42):
            identity = f"azure:dev.azure.com:{ORG_ID}:{n}"
            url = f"{BASE}/{PROJECT_ID}/_workitems/edit/{n}"
            comment = AzureComment(7, url, "Example Author", "2025-02-01T10:20:30Z", f"Note {n}", identity)
            items.append(Issue(identity, url, f"Item {n}", "Active", replies=(comment,)))
        entries = iter(("p", "1", "2"))
        args = ["interactive", "--db", str(self.db), "--workspace", "sandbox"]
        with patch("bridge.load_config", return_value={"profiles": {"ncm": PROFILE}}), \
                patch("bridge.AzureBoards.fetch", return_value=items), contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(main(args, ask=lambda _: next(entries), confirm=lambda _: True), 0)
        self.assertIn("Selected 1 task change", output.getvalue())
        self.assertEqual(self.ids(), {"42"})
        (task,) = self.aven.inventory()
        self.assertEqual(task.discussion_markers, {items[1].replies[0].marker})

    def test_skipped_rows_and_bad_input_never_apply(self):
        self.cli("delete", self.add(2))
        for answer, expected in (("2", 1), ("1,9", 1), ("1,1", 1), ("1,", 1), ("", 0), ("q", 0)):
            with self.subTest(answer=answer):
                self.run_pull(ask=lambda _: answer, expected=expected,
                              confirm=lambda _: self.fail("must not confirm"))
                self.assertEqual(self.ids(), {"2"})

    def test_declined_confirmation_makes_no_changes(self):
        self.run_pull(ask=lambda _: "1,3", confirm=lambda _: False)
        self.assertEqual(self.ids(), set())

    def test_selected_plan_drift_refuses_before_writing(self):
        def change_plan(_):
            self.add(3)
            return True

        output = self.run_pull(ask=lambda _: "1,3", confirm=change_plan, expected=1)
        self.assertIn("The Aven plan changed", output)
        self.assertEqual(self.ids(), {"3"})

    def test_selection_cannot_run_without_a_terminal(self):
        with patch("bridge.sys.stdin.isatty", return_value=False):
            output = self.run_pull(ask=input, expected=1, confirm=lambda _: self.fail("must not confirm"))
        self.assertIn("Selection requires a terminal", output)
        self.assertEqual(self.ids(), set())

    def test_eof_cancels_without_confirming(self):
        def end_input(_):
            raise EOFError

        self.run_pull(ask=end_input, expected=130, confirm=lambda _: self.fail("must not confirm"))
        self.assertEqual(self.ids(), set())

    def test_select_without_apply_is_a_usage_error(self):
        args = [arg for arg in self.args() if arg != "--apply"]
        with contextlib.redirect_stderr(io.StringIO()) as error, self.assertRaises(SystemExit) as exc:
            main(args)
        self.assertEqual(exc.exception.code, 2)
        self.assertIn("--select requires --apply", error.getvalue())
        self.assertEqual(self.ids(), set())
