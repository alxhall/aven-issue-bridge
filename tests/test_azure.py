import contextlib
import io
import json
import shutil
import unittest
from unittest.mock import patch

from bridge import BridgeError, load_profile, main
from test_aven_bridge import AvenFixture

ORG_ID = "e980be07-2f43-4769-815e-177315b7266d"
PROJECT_ID = "985a3ff2-fdde-41b4-a900-b7ba663ad2e5"
QUERY_ID = "bc942a2a-5880-4787-b873-12a503009834"
BASE = "https://dev.azure.com/example"
PROFILE = dict(provider="azure", organization="example", azure_project="Team Project",
               query_id=QUERY_ID, project="first", limit=3)


def source(**overrides):
    return load_profile({"profiles": {"azure": {**PROFILE, **overrides}}}, "azure")[1]


def batch(state="Ready"):
    return {"count": 1, "value": [
        {"id": 42, "fields": {"System.Id": 42, "System.Title": "Example item",
                              "System.State": state, "System.TeamProject": "Team Project"},
         "_links": {"html": {"href": f"{BASE}/{PROJECT_ID}/_workitems/edit/42"}}},
    ]}


def responses(query=None, result=None, org=ORG_ID):
    if query is None:
        query = {"queryType": "flat", "queryResultType": "workItem", "workItems": [{"id": 42}]}
    return [{"instanceId": org}, {"id": PROJECT_ID, "name": "Team Project"},
            query, result if result is not None else batch()]


WORK_ITEM_URL = f"{BASE}/Team%20Project/_workitems/edit/42"
CANONICAL_URL = f"{BASE}/{PROJECT_ID}/_workitems/edit/42"


def single_responses(row=None):
    if row is None:
        row = batch()["value"][0]
    return [{"instanceId": ORG_ID}, {"id": PROJECT_ID, "name": "Team Project"}, row]


class AzureURLReads(unittest.TestCase):
    def args(self, url=WORK_ITEM_URL):
        return ["pull", "--issue", url, "--project", "first", "--db", "unused", "--workspace", "sandbox"]

    def test_preview_reads_only_that_work_item_and_reuses_description_rules(self):
        row = batch()["value"][0]
        row["fields"]["System.Description"] = "<p>A description from Azure</p>"
        for options in ([], ["--metadata-only"]):
            with self.subTest(options=options), patch("bridge.Aven") as aven, patch(
                "bridge.run", side_effect=map(json.dumps, single_responses(row) + ([] if options else [comment_page()])),
            ) as run, contextlib.redirect_stdout(io.StringIO()) as output:
                aven.return_value.inventory.return_value = []
                self.assertEqual(main([*self.args(WORK_ITEM_URL + "/"), *options],
                                      confirm=lambda _: self.fail("not an apply")), 0)
            self.assertEqual(run.call_count, 3 if options else 4)
            paths = [call.args[call.args.index("--url") + 1] for call in run.call_args_list]
            self.assertTrue(all(call.args[call.args.index("--method") + 1] == "get"
                                for call in run.call_args_list))
            self.assertIn(f"{BASE}/_apis/projects/Team%20Project?", paths[1])
            self.assertIn(f"{BASE}/{PROJECT_ID}/_apis/wit/workitems/42?", paths[2])
            self.assertEqual("System.Description" in paths[2], not options)
            self.assertNotIn("A description from Azure", output.getvalue())
            self.assertEqual("(fill description)" in output.getvalue(), not options)
            self.assertIn("create: #42: Example item", output.getvalue())

    def test_rejects_bad_urls_and_conflicting_selection_before_io(self):
        invalid = (
            "https://dev.azure.com.example.test/example/Team/_workitems/edit/42",
            f"{BASE}/%2E%2E/_workitems/edit/42",
            f"{BASE}/Team%2FProject/_workitems/edit/42",
            f"{BASE}/Team/_workitems/edit/0",
            f"{BASE}/Team/_workitems/edit/42?x=5",
            f"{BASE}/Team/_queries/query/{QUERY_ID}",
        )
        for args in ([self.args(url) for url in invalid] +
                     [[*self.args(), "--repo", "acme/site"]]):
            with self.subTest(args=args), patch("bridge.Aven") as aven, patch("bridge.run") as run, \
                    contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as exc:
                main(args)
            self.assertEqual(exc.exception.code, 2)
            aven.assert_not_called()
            run.assert_not_called()

    def test_mismatched_response_stops_without_a_plan_or_confirmation(self):
        row = batch()["value"][0]
        for invalid in (
            {**row, "id": 99},
            {**row, "fields": {**row["fields"], "System.TeamProject": "Different Project"}},
            {**row, "_links": {"html": {"href": CANONICAL_URL.replace("/42", "/99")}}},
        ):
            with self.subTest(invalid=invalid), patch("bridge.Aven") as aven, patch(
                "bridge.run", side_effect=map(json.dumps, single_responses(invalid)),
            ), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(main([*self.args(), "--apply"], confirm=lambda _: self.fail("invalid result")), 1)
            aven.return_value.inventory.assert_not_called()


def comment(id_, text="<p>New &amp; useful</p>", **overrides):
    return {"workItemId": 42, "commentId": id_, "text": text, "format": "html",
            "createdBy": {"displayName": "Example Author"}, "createdDate": "2025-02-01T10:20:30.123Z",
            "isDeleted": False, **overrides}


def comment_page(*comments, **fields):
    return {"count": len(comments), "comments": list(comments), **fields}


class AzureDiscussionReads(unittest.TestCase):
    def test_reads_paged_comments_from_the_verified_work_item(self):
        pages = [comment_page(comment(7), nextPage="https://untrusted.example/", continuationToken="a&b+%"),
                 comment_page(comment(7), comment(8, isDeleted=True),
                              comment(9, "raw", renderedText="<div>First<br>Second</div><script>hidden</script>"))]
        with patch("bridge.run", side_effect=map(json.dumps, responses() + pages)) as run:
            (item,) = source().fetch()
        self.assertEqual([reply.id for reply in item.replies], [7, 9])
        note = item.replies[0].note()
        self.assertIn("Example Author on 2025-02-01T10:20:30.123Z", note)
        self.assertIn(f"Source: {CANONICAL_URL}", note)
        self.assertIn("> New & useful", note)
        self.assertIn("> First\n> Second", item.replies[1].note())
        self.assertNotIn("hidden", item.replies[1].note())
        paths = [call.args[call.args.index("--url") + 1] for call in run.call_args_list[4:]]
        self.assertEqual(len(paths), 2)
        self.assertTrue(all(path.startswith(f"{BASE}/{PROJECT_ID}/_apis/wit/workItems/42/comments?")
                            for path in paths))
        self.assertIn("api-version=7.1-preview.4", paths[0])
        self.assertIn("continuationToken=a%26b%2B%25", paths[1])
        self.assertTrue(all(call.args[call.args.index("--method") + 1] == "get"
                            for call in run.call_args_list[4:]))

    def test_rejects_bad_comment_pages_and_incomplete_reads(self):
        first = comment_page(comment(7), continuationToken="next")
        for pages in ([comment_page(comment(7, workItemId=43))],
                      [comment_page(comment(7, createdDate="2025-02-01\n10:20:30Z"))],
                      [comment_page(continuationToken="\ud800")],
                      [{"comments": []}], [comment_page(nextPage="https://example.test")],
                      [first, first], [first, comment_page(comment(7, "changed"))],
                      [comment_page(continuationToken=str(i)) for i in range(10)]):
            with self.subTest(pages=pages), patch("bridge.run", side_effect=map(json.dumps, responses() + pages)):
                with self.assertRaisesRegex(BridgeError, "[Cc]omment"):
                    source().fetch()

    def test_incomplete_url_preview_does_not_confirm_or_plan_changes(self):
        args = ["pull", "--issue", WORK_ITEM_URL, "--project", "first",
                "--db", "unused", "--workspace", "sandbox", "--apply"]
        with patch("bridge.Aven") as aven, patch("bridge.run", side_effect=map(
            json.dumps, single_responses() + [comment_page(comment(7, workItemId=99))],
        )), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(args, confirm=lambda _: self.fail("incomplete read")), 1)
        aven.return_value.inventory.assert_not_called()


class AzureReads(unittest.TestCase):
    def test_uses_bounded_read_endpoints_with_exact_batch(self):
        with patch("bridge.run", side_effect=map(json.dumps, responses() + [comment_page()])) as run:
            (item,) = source().fetch()
        self.assertEqual(item.identity, f"azure:dev.azure.com:{ORG_ID}:42")
        self.assertEqual(item.state, "Ready")
        self.assertEqual(item.url, f"{BASE}/{PROJECT_ID}/_workitems/edit/42")
        self.assertIsNone(item.description)
        self.assertEqual(item.replies, ())
        self.assertEqual(run.call_count, 5)
        commands = [call.args for call in run.call_args_list]
        self.assertTrue(all(c[:2] == ("az", "rest") for c in commands))
        for command in commands[:3]:
            self.assertEqual(command[command.index("--method") + 1], "get")
        self.assertIn(f"{BASE}/{PROJECT_ID}/_apis/wit/wiql/{QUERY_ID}?api-version=7.1&$top=3", commands[2])
        self.assertIn(f"{BASE}/{PROJECT_ID}/_apis/wit/workitemsbatch?api-version=7.1", commands[3])
        self.assertEqual(commands[3][commands[3].index("--method") + 1], "post")
        body = json.loads(commands[3][commands[3].index("--body") + 1])
        self.assertEqual(body["ids"], [42])
        self.assertEqual(body["errorPolicy"], "Fail")

    def test_converts_description_by_default_and_omits_it_in_metadata_mode(self):
        data = batch()
        data["value"][0]["fields"]["System.Description"] = (
            '<div>First &amp; second<br>Another line</div><p>Next paragraph</p>'
            '<ul><li>Bullet one</li><li>Bullet <b>two</b></li></ul>'
            '<script>ignored</script><style>also ignored</style>'
            '<img src="https://example.test/no-fetch">'
        )
        for metadata_only in (False, True):
            with self.subTest(metadata_only=metadata_only), patch(
                "bridge.run", side_effect=map(json.dumps, responses(result=data) + ([] if metadata_only else [comment_page()])),
            ) as run:
                (item,) = source(metadata_only=metadata_only).fetch()
            self.assertEqual(run.call_count, 4 if metadata_only else 5)
            args = run.call_args_list[3].args
            fields = json.loads(args[args.index("--body") + 1])["fields"]
            self.assertEqual("System.Description" in fields, not metadata_only)
            self.assertEqual(item.description, None if metadata_only else
                             "First & second\nAnother line\n\nNext paragraph\n\n- Bullet one\n- Bullet two")

    def test_handles_empty_description_and_rejects_malformed_content(self):
        for value in (None, "<p>&nbsp;<br></p>", 42):
            data = batch()
            data["value"][0]["fields"]["System.Description"] = value
            with self.subTest(value=value), patch("bridge.run", side_effect=map(json.dumps, responses(result=data) + [comment_page()])):
                if type(value) is int:
                    with self.assertRaisesRegex(BridgeError, "description"):
                        source().fetch()
                else:
                    self.assertIsNone(source().fetch()[0].description)

    def test_empty_selection_skips_batch(self):
        query = {"queryType": "flat", "queryResultType": "workItem", "workItems": []}
        with patch("bridge.run", side_effect=map(json.dumps, responses(query))) as run:
            self.assertEqual(source().fetch(), ())
        self.assertEqual(run.call_count, 3)

    def test_rejects_invalid_scope_and_incomplete_reads(self):
        queries = [
            {"queryType": "tree", "queryResultType": "workItemLink", "workItems": []},
            {"queryType": "flat", "queryResultType": "workItem", "workItems": [{"id": 42}] * 2},
            {"queryType": "flat", "queryResultType": "workItem", "workItems": [{"id": n} for n in range(1, 5)]},
        ]
        for query in queries:
            with self.subTest(query=query), patch("bridge.run", side_effect=map(json.dumps, responses(query))) as run:
                with self.assertRaises(BridgeError):
                    source().fetch()
                self.assertEqual(run.call_count, 3)
        wrong_project = batch()
        wrong_project["value"][0]["fields"]["System.TeamProject"] = "Other Project"
        wrong_url = batch()
        wrong_url["value"][0]["_links"]["html"]["href"] = "https://wrong.test/workitems/42"
        for result in ({"count": 0, "value": []}, wrong_project, wrong_url):
            with self.subTest(result=result), patch("bridge.run", side_effect=map(json.dumps, responses(result=result))):
                with self.assertRaises(BridgeError):
                    source().fetch()
        with patch("bridge.run", return_value='{"instanceId": "00000000-0000-0000-0000-000000000000"}') as run:
            with self.assertRaises(BridgeError):
                source().fetch()
            self.assertEqual(run.call_count, 1)

    def test_organization_identity_namespaces_numeric_ids(self):
        another_org = "d51918d5-993b-4efb-a272-46f14790017a"
        with patch("bridge.run", side_effect=map(json.dumps, responses() + responses(org=another_org))):
            reader = source(metadata_only=True)
            first, second = reader.fetch()[0], reader.fetch()[0]
        self.assertNotEqual(first.identity, second.identity)

    def test_invalid_profile_and_failure_do_not_fall_back(self):
        for overrides in ({"organization": "https://wrong.test"}, {"azure_project": ".."},
                          {"query_id": "invalid"}, {"limit": True}, {"label": "bug"},
                          {"metadata_only": "yes"}, {"provider": "unknown"}):
            with self.subTest(overrides=overrides), self.assertRaises(BridgeError):
                source(**overrides)
        error = io.StringIO()
        with patch("bridge.Aven") as aven, patch("bridge.load_config", return_value={
            "db": "unused.db", "workspace": "sandbox", "profiles": {"azure": PROFILE},
        }), patch("bridge.run", side_effect=BridgeError("sensitive diagnostic")), contextlib.redirect_stderr(error):
            self.assertEqual(main(["pull", "--profile", "azure", "--apply"],
                                  confirm=lambda _: self.fail("not a valid preview")), 1)
        aven.return_value.inventory.assert_not_called()
        self.assertIn("az login", error.getvalue())
        self.assertNotIn("sensitive diagnostic", error.getvalue())


@unittest.skipUnless(shutil.which("aven"), "requires the Aven CLI")
class AzureApply(AvenFixture, unittest.TestCase):
    def test_comments_are_previewed_then_appended_once_across_pull_modes(self):
        route = ["--db", str(self.db), "--workspace", "sandbox"]
        url = ["pull", "--issue", WORK_ITEM_URL, "--project", "first", *route]
        import bridge
        original = bridge.run
        first_pull = single_responses() + [comment_page(comment(7))]
        subsequent_pull = responses() + [comment_page(comment(7, "Edited upstream"), comment(8, "Follow-up"))]
        upstream = iter(map(json.dumps, first_pull * 2 + subsequent_pull + first_pull))

        def run(program, *args, **kwargs):
            return next(upstream) if program == "az" else original(program, *args, **kwargs)

        with patch("bridge.load_config", return_value={"profiles": {"azure": PROFILE}}), \
                patch("bridge.run", side_effect=run), contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(main([*url, "--apply"], confirm=lambda _: False), 0)
            self.assertEqual(self.aven.inventory(), [])
            self.assertIn("append 1 Azure comment", output.getvalue())
            self.assertNotIn("New & useful", output.getvalue())
            self.assertEqual(main([*url, "--apply"], confirm=lambda _: True), 0)
            (task,) = self.aven.inventory()
            self.cli("note", task.id, "Local handoff")
            self.assertEqual(main(["pull", "--profile", "azure", "--apply", *route], confirm=lambda _: True), 0)
            self.assertEqual(main([*url, "--apply"], confirm=lambda _: self.fail("no changes")), 0)
        notes = json.loads(self.cli("show", task.id, "--full", "--json"))["notes"]
        self.assertEqual(len(notes), 3)
        bodies = "\n".join(note["body"] for note in notes)
        self.assertIn("New & useful", bodies)
        self.assertIn("Local handoff", bodies)
        self.assertIn("Follow-up", bodies)
        self.assertNotIn("Edited upstream", bodies)

    def test_url_menu_matches_saved_query_task_and_can_backfill_description(self):
        route = ["--db", str(self.db), "--workspace", "sandbox"]
        row = batch()["value"][0]
        row["fields"]["System.Description"] = "<p>Context from Azure</p>"
        import bridge
        original = bridge.run
        upstream = iter(map(json.dumps, responses() + [comment_page()] + single_responses(row) + [comment_page()]))

        def run(program, *args, **kwargs):
            return next(upstream) if program == "az" else original(program, *args, **kwargs)

        with patch("bridge.load_config", return_value={"profiles": {"azure": PROFILE}}), \
                patch("bridge.run", side_effect=run), contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(main(["pull", "--profile", "azure", "--apply", *route], confirm=lambda _: True), 0)
            (existing,) = self.aven.inventory()
            self.cli("edit", existing.id, "--title", "Local title", "--status", "active", "--project", "second")
            self.cli("note", existing.id, "Local handoff")
            entries = iter(("1", CANONICAL_URL, ""))
            self.assertEqual(main(["interactive", *route], ask=lambda _: next(entries), confirm=lambda _: True), 0)
            self.assertIsNone(next(upstream, None))
        (item,) = self.aven.inventory()
        self.assertEqual(item.id, existing.id)
        self.assertEqual(item.project, "second")
        detail = json.loads(self.cli("show", item.id, "--full", "--json"))
        self.assertEqual(detail["task"]["title"], "Local title")
        self.assertEqual(detail["task"]["status"], "active")
        self.assertEqual(detail["notes"][0]["body"], "Local handoff")
        self.assertEqual(detail["description"], "Context from Azure")
        self.assertIn("work item descriptions", output.getvalue())

    def test_cli_and_menu_reconcile_without_overwriting_local_work(self):
        route = ["--db", str(self.db), "--workspace", "sandbox"]
        empty_query_id = "38a6d875-9f22-4f82-8316-9429e7bd1642"
        config = {"profiles": {"azure": PROFILE, "empty": {**PROFILE, "query_id": empty_query_id}}}
        output = io.StringIO()
        backfill = batch("Completed")
        backfill["value"][0]["fields"]["System.Description"] = "<p>Context from Azure</p>"
        latest = batch("Completed")
        latest["value"][0]["fields"]["System.Description"] = "<p>Updated upstream</p>"
        replies = [*responses(), comment_page(), *responses(result=backfill), comment_page(),
                   *responses(result=latest), comment_page(), *responses({
                       "queryType": "flat", "queryResultType": "workItem", "workItems": [],
                   })[:3]]
        # Only Azure upstream calls are stubbed; the local database is real.
        import bridge
        original = bridge.run
        upstream = iter(map(json.dumps, replies))

        def run(program, *args, **kwargs):
            if program == "az":
                result = next(upstream)
                if json.loads(result).get("workItems") == []:
                    self.assertIn(f"{BASE}/{PROJECT_ID}/_apis/wit/wiql/{empty_query_id}?api-version=7.1&$top=3", args)
                return result
            return original(program, *args, **kwargs)

        with patch("bridge.load_config", return_value=config), patch("bridge.run", side_effect=run), \
                contextlib.redirect_stdout(output):
            self.assertEqual(main(["pull", "--profile", "azure", "--apply", *route], confirm=lambda _: True), 0)
            (task,) = self.aven.inventory()
            created = json.loads(self.cli("show", task.id, "--full", "--json"))
            self.assertEqual(created["task"]["title"], "#42: Example item")
            self.assertEqual(created["metadata"]["tracker.title"], "Example item")
            self.cli("edit", task.id, "--title", "Local title", "--status", "active", "--priority", "high",
                     "--project", "second")
            self.cli("note", task.id, "Local handoff")
            before = json.loads(self.cli("show", task.id, "--full", "--json"))
            entries = iter(("p", "1"))
            self.assertEqual(main(["interactive", *route], ask=lambda _: next(entries),
                                  confirm=lambda _: True), 0)
            after = json.loads(self.cli("show", task.id, "--full", "--json"))
            self.assertEqual(after["description"], "Context from Azure")
            self.assertEqual(main(["pull", "--profile", "azure", "--apply", *route],
                                  confirm=lambda _: self.fail("no Aven changes expected")), 0)
            self.assertEqual(main(["pull", "--profile", "empty", "--apply", *route],
                                  confirm=lambda _: self.fail("empty result requires no confirmation")), 0)
        self.assertEqual(after, json.loads(self.cli("show", task.id, "--full", "--json")))
        self.assertEqual(len(self.aven.inventory()), 1)
        for key in ("id", "project", "title", "priority", "status"):
            self.assertEqual(before["task"][key], after["task"][key])
        self.assertEqual(before["notes"], after["notes"])
        self.assertEqual(after["metadata"]["tracker.state"], "Completed")
        self.assertIn("Azure Boards: example / Team Project", output.getvalue())
        self.assertIn("(fill description)", output.getvalue())
        self.assertNotIn("Context from Azure", output.getvalue())
