import contextlib
import io
import shutil
import sqlite3
import subprocess
import tempfile
import unittest
from pathlib import Path

from bridge import Aven, BridgeError, main

IDENTITY = "tracker.identity"


class AvenFixture:
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.db = Path(directory.name) / "aven.sqlite"
        self.cli("workspace", "create", "Sandbox", scoped=False)
        self.cli("project", "create", "First")
        self.cli("project", "create", "Second")
        self.aven = Aven(self.db, "sandbox")

    def cli(self, *args, scoped=True):
        route = ["--workspace", "sandbox"] if scoped else []
        return subprocess.check_output(
            ["aven", "--db", str(self.db), *route, *args], text=True
        )

    def add(self, key, project="first", status="inbox", available=False):
        timing = ["--available-at", "2099-01-01"] if available else []
        return self.cli(
            "add", "--project", project, "--status", status, *timing,
            "--metadata", f"{IDENTITY}=github:github.com:{key}", "--", f"Issue {key}",
        ).split()[1]


@unittest.skipUnless(shutil.which("aven"), "requires the Aven CLI")
class AvenContract(AvenFixture, unittest.TestCase):
    def test_inventory_includes_hidden_tasks_and_excludes_other_workspaces(self):
        self.add(1)
        self.add(2, "second", status="todo", available=True)
        self.add(3, "second", status="done", available=True)
        deleted = self.add(4, "second", available=True)
        self.cli("delete", deleted)
        self.cli("workspace", "create", "Other", scoped=False)
        self.cli("--workspace", "other", "add", "--metadata", f"{IDENTITY}=github:github.com:1",
                 "Other workspace task", scoped=False)
        inventory = self.aven.inventory()
        self.assertEqual({task.metadata[IDENTITY] for task in inventory},
                         {f"github:github.com:{n}" for n in range(1, 5)})
        self.assertEqual({task.ref for task in inventory if task.deleted}, {deleted})

    def test_project_creation_needs_confirmation(self):
        args = ["project", "create", "--db", str(self.db), "--workspace", "sandbox", "Third"]
        self.assertEqual(main(args, confirm=lambda _: False), 0)
        self.assertEqual(set(self.aven.projects()), {"first", "second"})
        self.assertEqual(main(args, confirm=lambda _: True), 0)
        self.assertIn("third", self.aven.projects())
        self.assertEqual(self.aven.inventory(), [])

    def test_preview_leaves_foreign_database_untouched(self):
        foreign = self.db.with_name("other.sqlite")
        with contextlib.closing(sqlite3.connect(foreign)) as db, db:
            db.execute("CREATE TABLE example (value TEXT)")
        before = foreign.read_bytes()
        args = ["pull", "--db", str(foreign), "--workspace", "sandbox", "--project", "first",
                "--repo", "acme/site", "--label", "sample", "--limit", "1"]
        error = io.StringIO()
        with contextlib.redirect_stderr(error):
            self.assertEqual(main(args), 1)
        self.assertEqual(foreign.read_bytes(), before)
        self.assertIn("current Aven schema", error.getvalue())

    def test_invalid_routing_does_not_create_a_database(self):
        missing = self.db.with_name("missing.sqlite")
        with self.assertRaises(BridgeError):
            Aven(missing, "sandbox")
        self.assertFalse(missing.exists())
        with self.assertRaises(BridgeError):
            Aven(self.db, "nonexistent").projects()
        with self.assertRaises(BridgeError):
            self.aven.require_project("near-match")
        self.assertEqual(self.aven.inventory(), [])
