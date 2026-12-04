import contextlib
import io
import json
import unittest
from unittest.mock import patch

from bridge import main
import test_config
from test_github import issue


class PullProfiles(unittest.TestCase):
    setUp = test_config.ConfigTests.setUp
    write_config = test_config.ConfigTests.write_config
    assert_config_error = test_config.ConfigTests.assert_config_error

    def profile(self, extra=""):
        self.write_config("""db = "~/saved.db"
workspace = "saved"

[profiles.website-mine]
repo = "acme/site"
project = "target"
assignee = "@me"
state = "open"
limit = 3
metadata_only = true
""" + extra)

    def test_cli_profile_uses_saved_selection_without_applying(self):
        self.profile()
        output = io.StringIO()
        row = issue(1, assignees=[{"login": "dev-user"}])
        with patch("bridge.Aven") as aven, patch("bridge.active_github_login", return_value="dev-user"), \
                patch("bridge.github_get", return_value=json.dumps([row])) as get, \
                contextlib.redirect_stdout(output):
            aven.return_value.inventory.return_value = []
            aven.return_value.workspace = "override"
            self.assertEqual(main(["pull", "--profile", "website-mine", "--workspace", "override"],
                                  confirm=lambda _: self.fail("unexpected confirmation")), 0)
        aven.assert_called_once_with(self.home / "saved.db", "override")
        self.assertEqual(get.call_args.kwargs["assignee"], "dev-user")
        self.assertIn("override / target", output.getvalue())
        self.assertIn("limit: 3", output.getvalue())
        self.assertIn("Content: metadata only", output.getvalue())

    def test_menu_profile_is_explicit_and_cancelable(self):
        self.profile()
        output = io.StringIO()
        entries = iter(("p", "1"))
        with patch("bridge.Aven") as aven, patch("bridge.active_github_login", return_value="dev-user"), \
                patch("bridge.github_get", return_value=json.dumps([issue(1, assignees=[{"login": "dev-user"}])])), \
                contextlib.redirect_stdout(output):
            aven.return_value.projects.return_value = {}
            aven.return_value.inventory.return_value = []
            self.assertEqual(main(["interactive"], ask=lambda _: next(entries), confirm=lambda _: False), 0)
        self.assertIn("website-mine", output.getvalue())
        self.assertIn("Pull canceled.", output.getvalue())
        self.assertEqual([call[0] for call in aven.return_value.method_calls],
                         ["projects", "require_project", "inventory"])

    def test_unknown_profile_and_invalid_table_fail_closed(self):
        self.profile()
        self.assert_config_error("Unknown pull profile", ("pull", "--profile", "missing"))
        self.profile("apply = true\n")
        self.assert_config_error("Unsupported profile settings", ("pull", "--profile", "website-mine"))

    def test_profile_rejects_ad_hoc_filters_before_opening_aven(self):
        self.profile()
        for extra in (("--label", "bug"), ("--state", "open"), ("--project", "target"), ("--metadata-only",)):
            with self.subTest(extra=extra), patch("bridge.Aven") as aven, contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as caught:
                    main(["pull", "--profile", "website-mine", *extra])
                self.assertEqual(caught.exception.code, 2)
                aven.assert_not_called()
