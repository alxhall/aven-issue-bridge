import contextlib
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from bridge import main


class ConfigTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.home = Path(root.name)
        self.config = self.home / ".config" / "aven-issue-bridge" / "config.toml"
        env = patch.dict(os.environ, {"HOME": str(self.home), "XDG_CONFIG_HOME": ""})
        env.start()
        self.addCleanup(env.stop)

    def write_config(self, content):
        self.config.parent.mkdir(parents=True, exist_ok=True)
        self.config.write_text(content, encoding="utf-8")

    def assert_route(self, command, db, workspace):
        with patch("bridge.Aven") as aven, patch("bridge.interactive"), patch("bridge.pull"):
            self.assertEqual(main(command), 0)
        aven.assert_called_once_with(Path(db), workspace)

    def assert_config_error(self, message, command=("interactive",)):
        error = io.StringIO()
        with patch("bridge.Aven") as aven, contextlib.redirect_stderr(error):
            self.assertNotEqual(main(command), 0)
        aven.assert_not_called()
        self.assertIn(message, error.getvalue())

    def test_config_applies_to_all_commands(self):
        self.write_config('db = "~/saved.db"\nworkspace = "saved"\n')
        commands = (
            ["interactive"],
            ["project", "list"],
            ["pull", "--project", "target", "--repo", "owner/repo", "--all-issues", "--limit", "1"],
        )
        for command in commands:
            with self.subTest(command=command):
                self.assert_route(command, self.home / "saved.db", "saved")

    def test_xdg_and_relative_db_do_not_depend_on_cwd(self):
        xdg = self.home / "custom-config"
        self.config = xdg / "aven-issue-bridge" / "config.toml"
        self.write_config('db = "saved.db"\nworkspace = "saved"\n')
        with patch.dict(os.environ, {"XDG_CONFIG_HOME": str(xdg)}):
            self.assert_route(["interactive"], self.config.parent / "saved.db", "saved")

    def test_legacy_config_fallback_preserves_relative_paths(self):
        self.config = self.config.parents[1] / "aven-importer" / "config.toml"
        self.write_config('db = "legacy.db"\nworkspace = "legacy"\n')
        self.assert_route(["interactive"], self.config.parent / "legacy.db", "legacy")

    def test_preferred_config_wins_without_merging_or_fallback(self):
        preferred = self.config
        self.config = preferred.parents[1] / "aven-importer" / "config.toml"
        self.write_config('db = "old.db"\nworkspace = "legacy"\n')
        self.config = preferred
        self.write_config('db = "new.db"\nworkspace = "preferred"\n')
        self.assert_route(["interactive"], preferred.parent / "new.db", "preferred")
        self.write_config('db = "new.db"\n')
        self.assert_config_error("Specify --workspace")
        self.write_config("[broken toml")
        self.assert_config_error(f"Invalid TOML in {preferred}")

    def test_each_flag_overrides_only_its_setting(self):
        self.write_config('db = "~/saved.db"\nworkspace = "saved"\n')
        self.assert_route(["interactive", "--db", "other.db"], "other.db", "saved")
        self.assert_route(["interactive", "--workspace", "other"], self.home / "saved.db", "other")

    def test_both_flags_bypass_invalid_config(self):
        self.write_config("[broken toml")
        self.assert_route(["interactive", "--db", "other.db", "--workspace", "other"], "other.db", "other")

    def test_invalid_and_missing_config_fail_before_access(self):
        self.assert_config_error("--db and --workspace")
        for content, message in (
            ("[broken toml", "Invalid TOML"),
            ('db = "~/saved.db"\n', "--workspace"),
            ("db = 42\n", "db must be a nonempty string"),
            ('workspace = "   "\n', "workspace must be a nonempty string"),
            ('project = "unexpected"\n', "Unsupported settings"),
        ):
            with self.subTest(content=content):
                self.write_config(content)
                self.assert_config_error(message)
