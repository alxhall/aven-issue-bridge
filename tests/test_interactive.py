import contextlib
import io
import shutil
import unittest
from unittest.mock import patch

from bridge import main
from test_apply import ticket
from test_aven_bridge import AvenFixture


@unittest.skipUnless(shutil.which("aven"), "requires the Aven CLI")
class InteractivePull(AvenFixture, unittest.TestCase):
    def run_menu(self, inputs, decisions, expected=0):
        prompts = iter(inputs)
        answers = iter(decisions)
        output = io.StringIO()
        with patch("bridge.GitHub.fetch", return_value=(ticket(1),)), \
                contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            result = main(["interactive", "--db", str(self.db), "--workspace", "sandbox"],
                          ask=lambda _: next(prompts), confirm=lambda _: next(answers))
        self.assertEqual(result, expected)
        self.assertEqual(list(prompts), [])
        self.assertEqual(list(answers), [])
        return output.getvalue()

    def test_select_existing_project_then_cancel(self):
        output = self.run_menu(["2", "acme/site", "c", "backlog", "dev-user", "", "3", ""], [False])
        self.assertIn("sandbox / second", output)
        self.assertIn("label: backlog | assignee: dev-user", output)
        self.assertIn("Pull canceled.", output)
        self.assertEqual(self.aven.inventory(), [])

    def test_confirm_new_project_then_apply_after_preview(self):
        output = self.run_menu(["n", "Third", "acme/site", "a", "all", "2", ""], [True, True])
        self.assertIn("sandbox / third", output)
        self.assertIn("label: any | assignee: any | state: all | limit: 2", output)
        self.assertIn("Applied 1 task changes.", output)
        self.assertEqual([task.project for task in self.aven.inventory()], ["third"])

    def test_assigned_to_me_uses_the_resolved_account_in_preview(self):
        with patch("bridge.active_github_login", return_value="dev-user") as resolve:
            output = self.run_menu(["1", "acme/site", "m", "closed", "12", ""], [False])
        resolve.assert_called_once_with()
        self.assertIn("label: any | assignee: dev-user | state: closed | limit: 12", output)
        self.assertEqual(self.aven.inventory(), [])

    def test_menu_can_select_metadata_only(self):
        output = self.run_menu(["1", "acme/site", "a", "", "2", "n"], [False])
        self.assertIn("Content: metadata only", output)
        self.assertEqual(self.aven.inventory(), [])

    def test_empty_custom_filter_does_not_start_a_pull(self):
        output = self.run_menu(["1", "acme/site", "c", "", ""], [], expected=1)
        self.assertIn("Enter a label or assignee", output)
        self.assertNotIn("Source:", output)
        self.assertEqual(self.aven.inventory(), [])

    def test_decline_new_project(self):
        output = self.run_menu(["n", "Third", "q"], [False])
        self.assertIn("Project creation canceled.", output)
        self.assertNotIn("third", self.aven.projects())
        self.assertEqual(self.aven.inventory(), [])
