#!/usr/bin/env python3
"""Pull a bounded set of shared work items into Aven without writing upstream."""

import argparse
import fcntl
import hashlib
import json
import os
import re
import sqlite3
import subprocess
import sys
import tomllib
import unicodedata
from contextlib import closing
from dataclasses import dataclass, replace
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote, unquote

IDENTITY = "tracker.identity"
EMPTY_DESCRIPTION_HASH = hashlib.sha256(b"").hexdigest()
DISCUSSION_PREFIXES = ("GitHub reply snapshot [", "Azure comment snapshot [")


class BridgeError(Exception):
    pass


def display(value):
    """Do not emit terminal escapes or invisible format controls."""
    return "".join(c if unicodedata.category(c)[0] != "C" else "?" for c in str(value))


def run(program, *args, input_text=None):
    # Do not expose upstream diagnostics: they can contain private response data.
    operation = program if program != "aven" else f"aven {args[4]}"
    try:
        result = subprocess.run(
            [program, *args], capture_output=True, encoding="utf-8", timeout=30,
            stdin=subprocess.DEVNULL if input_text is None else None, input=input_text, check=False,
        )
    except subprocess.TimeoutExpired as exc:
        hint = " Check your network connection and retry." if program == "gh" else ""
        raise BridgeError(f"{operation} timed out.{hint}") from exc
    except FileNotFoundError as exc:
        raise BridgeError(f"Install '{program}' and make sure it is on PATH.") from exc
    except (OSError, UnicodeError) as exc:
        raise BridgeError(f"Could not run {operation}.") from exc
    if program == "gh":
        return github_body(result)
    if result.returncode:
        raise BridgeError(f"{operation} failed (exit {result.returncode}).")
    return result.stdout


def github_body(result):
    # Inspect the HTTP status only. Never echo headers, payload or stderr.
    headers, separator, body = result.stdout.partition("\n\n")
    match = re.match(r"HTTP/\d+(?:\.\d+)? ([1-5]\d\d)(?:\s|$)", headers)
    status = int(match[1]) if match else None
    if not result.returncode and separator and status == 200:
        return body
    hints = {
        401: "Authentication failed. Run 'gh auth status --hostname github.com' and sign in again if needed.",
        403: "Read denied or rate-limited. Check your account's Issues read access and any organization SSO requirements, or retry later.",
        404: "Repository not found or not accessible. Check OWNER/REPO and whether your GitHub account can read its issues.",
        429: "GitHub rate limit reached. Wait and retry.",
    }
    if status in hints:
        raise BridgeError(f"GitHub issue read failed (HTTP {status}): {hints[status]}")
    if status and status >= 500:
        raise BridgeError(f"GitHub is temporarily unavailable (HTTP {status}). Retry later.")
    raise BridgeError("Could not read GitHub issues. Check your network and run "
                      "'gh auth status --hostname github.com' to verify the active account.")


def parse_json(value, kind, source):
    try:
        data = json.loads(value)
    except ValueError as exc:
        raise BridgeError(f"Invalid JSON from {source}.") from exc
    if not isinstance(data, kind):
        raise BridgeError(f"Unexpected JSON from {source}.")
    return data


@dataclass(frozen=True)
class LocalTask:
    id: str
    ref: str
    project: str | None
    deleted: bool
    metadata: dict[str, str]
    description_empty: bool
    discussion_markers: frozenset[str]


@dataclass(frozen=True)
class Destination:
    project: str
    workspace_id: str
    project_id: str
    database_identity: tuple[int, int]


def file_identity(stat):
    return stat.st_dev, stat.st_ino


class Aven:
    def __init__(self, db, workspace):
        try:
            self.db = Path(db).expanduser().resolve(strict=True)
            if not self.db.is_file():
                raise ValueError("not a regular file")
            with self.db.open("rb") as handle:
                if handle.read(16) != b"SQLite format 3\x00":
                    raise ValueError("not SQLite")
        except (OSError, ValueError, RuntimeError) as exc:
            raise BridgeError("Specify an existing, initialized Aven database.") from exc
        if not workspace.strip():
            raise BridgeError("Specify an Aven workspace.")
        self.workspace = workspace
        self.require_current_schema()

    def require_current_schema(self):
        # Unlike regular task commands, doctor opens the database without migrating it.
        report = self.json("doctor", kind=dict)
        sections = report.get("sections")
        current = (
            isinstance(sections, list)
            and any(isinstance(row, dict) and row.get("code") == "database.schema_supported"
                    and row.get("status") == "ok"
                    for section in sections if isinstance(section, dict)
                    and isinstance(section.get("rows"), list)
                    for row in section["rows"])
        )
        if not current:
            raise BridgeError("The database does not have a current Aven schema. "
                              "Check the path and inspect it with 'aven doctor'.")

    def call(self, *args, input_text=None):
        return run("aven", "--db", str(self.db), "--workspace", self.workspace, *args, input_text=input_text)

    def json(self, *args, kind=list):
        return parse_json(self.call(*args, "--json"), kind, "Aven")

    def projects(self):
        projects = {}
        for row in self.json("project", "list"):
            if (not isinstance(row, dict) or not isinstance(row.get("key"), str)
                    or not isinstance(row.get("name"), str) or row["key"] in projects):
                raise BridgeError("Unsupported Aven project list.")
            projects[row["key"]] = row["name"]
        return projects

    def require_project(self, key):
        # The CLI's project list omits IDs. Read just destination IDs, never
        # task data or writes, from the database already checked by doctor.
        identity = file_identity(self.db.stat())
        try:
            with closing(sqlite3.connect(self.db.as_uri() + "?mode=ro", uri=True)) as db:
                workspaces = db.execute(
                    "SELECT id FROM workspaces WHERE archived = 0 "
                    "AND (key = ? COLLATE NOCASE OR name = ? COLLATE NOCASE)",
                    (self.workspace, self.workspace),
                ).fetchall()
                if len(workspaces) != 1:
                    raise BridgeError("Unknown or ambiguous workspace. Use an exact workspace key.")
                workspace_id = workspaces[0][0]
                row = db.execute(
                    "SELECT id FROM projects WHERE workspace_id = ? AND key = ? AND deleted = 0",
                    (workspace_id, key),
                ).fetchone()
        except sqlite3.Error as exc:
            raise BridgeError("Could not verify the Aven destination on a supported schema.") from exc
        if not row:
            raise BridgeError("Unknown destination project key. Use 'project list' to select one.")
        if file_identity(self.db.stat()) != identity:
            raise BridgeError("The Aven database changed during preview; retry the pull.")
        return Destination(key, workspace_id, row[0], identity)

    def create_project(self, name):
        before = self.projects()
        self.call("project", "create", "--", name)
        created = self.projects().keys() - before.keys()
        if len(created) != 1:
            raise BridgeError("Could not identify the new project; list projects before retrying.")
        return created.pop()

    def identity_count(self):
        fields = self.json("metadata", "list")
        if any(not isinstance(field, dict) or not isinstance(field.get("key"), str)
               for field in fields):
            raise BridgeError("Unsupported Aven metadata list.")
        counts = [field.get("task_count") for field in fields if field["key"] == IDENTITY]
        if not counts:
            return 0
        if len(counts) != 1 or type(counts[0]) is not int or counts[0] < 0:
            raise BridgeError("Unsupported Aven identity count.")
        return counts[0]

    def inventory(self):
        expected = self.identity_count()
        if not expected:
            return []
        ids = set()
        # --all alone omits deferred tasks, including deferred terminal tasks.
        for view in [("--all",), ("--deleted",), ("--upcoming",),
                     ("--all", "--status", "done"), ("--all", "--status", "canceled")]:
            for row in self.json("list", "--all-projects", "--has-metadata", IDENTITY, *view):
                if not isinstance(row, dict) or not isinstance(row.get("id"), str) or not row["id"].isalnum():
                    raise BridgeError("Unsupported Aven task list.")
                ids.add(row["id"])
        if len(ids) != expected:
            raise BridgeError("Incomplete Aven identity inventory; refusing to plan changes.")
        tasks = [self.local_task(id_) for id_ in sorted(ids)]
        if self.identity_count() != expected:
            raise BridgeError("Aven identity inventory changed; retry the preview.")
        return tasks

    def local_task(self, id_):
        detail = self.json("show", "--full", id_, kind=dict)
        task, meta = detail.get("task"), detail.get("metadata")
        if (not isinstance(task, dict) or task.get("id") != id_
                or not isinstance(task.get("ref"), str) or type(task.get("deleted")) is not bool
                or (task.get("project") is not None and not isinstance(task["project"], str))
                or not isinstance(meta, dict) or not isinstance(meta.get(IDENTITY), str)
                or not all(isinstance(v, str) for v in meta.values())):
            raise BridgeError("Unsupported or changed Aven task details.")
        description, notes = detail.get("description"), detail.get("notes")
        if (not isinstance(description, str) or not isinstance(notes, list)
                or any(not isinstance(note, dict) or not isinstance(note.get("body"), str)
                       for note in notes)):
            raise BridgeError("Unsupported Aven description or notes.")
        discussion_markers = frozenset(line for note in notes
                                       if (line := note["body"].partition("\n")[0]).startswith(DISCUSSION_PREFIXES))
        return LocalTask(id_, task["ref"], task.get("project"), task["deleted"], meta,
                         description == "", discussion_markers)

    def created_task_id(self, output, issue_identity):
        match = re.match(r"created ([A-Z0-9]+-[A-Z0-9]+)(?:\s|$)", output)
        if not match:
            raise BridgeError("Could not identify the created task.")
        detail = self.json("show", "--full", match[1], kind=dict)
        task, meta = detail.get("task"), detail.get("metadata")
        id_ = task.get("id") if isinstance(task, dict) else None
        if (not isinstance(id_, str) or not id_.isalnum() or task.get("deleted") is not False
                or not isinstance(meta, dict) or meta.get(IDENTITY) != issue_identity):
            raise BridgeError("Could not verify the created task's tracker identity.")
        return id_


REPO = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_.-]{1,100}")
ISSUE_URL = re.compile(rf"https://github\.com/{REPO.pattern}/issues/[1-9][0-9]*")
ISSUE_PATH = re.compile(rf"https://github\.com/({REPO.pattern})/issues/([1-9][0-9]*)/?")
GITHUB_IDENTITY = re.compile(r"github:github\.com:([1-9][0-9]*)")
LOGIN = re.compile(r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*")
PAGE_SIZE = 100
PAGE_BUDGET = 10
COMMENT_PAGE_BUDGET = 10


def valid_assignee(login):
    return (isinstance(login, str) and len(login) <= 39 and LOGIN.fullmatch(login) is not None
            and login.lower() != "none")


def github_get(endpoint, **params):
    fields = [arg for key, value in params.items() for arg in ("-f", f"{key}={value}")]
    return run("gh", "api", "--hostname", "github.com", "--method", "GET", "--include",
               endpoint, *fields)


def active_github_login():
    try:
        login = parse_json(github_get("user"), dict, "GitHub").get("login")
        if valid_assignee(login):
            return login
    except BridgeError:
        pass
    raise BridgeError("Could not resolve the active GitHub account for @me. "
                      "Check 'gh auth status --hostname github.com' and retry.")


def has_github_field(row, field, key, value):
    entries = row.get(field)
    if not isinstance(entries, list):
        raise BridgeError(f"GitHub did not return issue {field}; cannot verify the selection.")
    return any(isinstance(entry, dict) and isinstance(entry.get(key), str)
               and entry[key].casefold() == value.casefold() for entry in entries)


def external_text(value):
    text = value.replace("\r\n", "\n").replace("\r", "\n")
    return "".join(c if c in "\n\t" or unicodedata.category(c) not in ("Cc", "Cs") else "?" for c in text)


@dataclass(frozen=True)
class Reply:
    id: int
    url: str
    author: str
    created_at: str
    body: str

    @property
    def marker(self):
        return f"GitHub reply snapshot [github.com:{self.id}]"

    def note(self):
        quote = "\n".join(f"> {line}" for line in self.body.split("\n"))
        return (f"{self.marker}\n"
                f"External discussion by {self.author} on {self.created_at}\n"
                f"Source: {self.url}\n\n{quote}")

    @classmethod
    def from_github(cls, row, issue_url):
        if not isinstance(row, dict):
            raise BridgeError("Invalid GitHub reply.")
        id_, url, body, created_at, user = (row.get(k) for k in ("id", "html_url", "body", "created_at", "user"))
        if (type(id_) is not int or id_ <= 0 or url != f"{issue_url}#issuecomment-{id_}"
                or not isinstance(body, str) or not isinstance(created_at, str)
                or not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", created_at)):
            raise BridgeError("Invalid GitHub reply ID, link, body or timestamp.")
        try:
            datetime.fromisoformat(created_at)
        except ValueError as exc:
            raise BridgeError("Invalid GitHub reply timestamp.") from exc
        author = "unknown author" if user is None else user.get("login") if isinstance(user, dict) else None
        if not isinstance(author, str) or not author.strip():
            raise BridgeError("Invalid GitHub reply attribution.")
        return cls(id_, url, display(author), created_at, external_text(body))


def fetch_replies(issue_url):
    endpoint = f"repos/{issue_url.removeprefix('https://github.com/')}/comments"
    replies = {}
    for page in range(1, COMMENT_PAGE_BUDGET + 1):
        rows = parse_json(github_get(endpoint, per_page=PAGE_SIZE, page=page), list, "GitHub replies")
        if len(rows) > PAGE_SIZE:
            raise BridgeError("Invalid GitHub reply page size.")
        for row in rows:
            reply = Reply.from_github(row, issue_url)
            if replies.setdefault(reply.id, reply) != reply:
                raise BridgeError("A GitHub reply changed during pagination; retry the pull.")
        if len(rows) < PAGE_SIZE:
            return tuple(replies.values())
    raise BridgeError(f"GitHub reply page budget exhausted for {issue_url}. Narrow the pull or use metadata-only mode.")


@dataclass(frozen=True)
class Issue:
    identity: str
    url: str
    title: str
    state: str
    description: str | None = None
    comment_count: int = 0
    replies: tuple[Reply, ...] = ()

    @property
    def new_task_title(self):
        # Both source readers validate the browse URL. GitHub's visible issue
        # number is not the global ID used for reconciliation.
        number = unquote(self.url).rstrip("/").rsplit("/", 1)[-1]
        return f"#{number}: {self.title}"

    @property
    def metadata(self):
        return {"tracker.url": self.url, "tracker.title": self.title, "tracker.state": self.state}

    @classmethod
    def from_github(cls, row, *, metadata_only):
        id_, url, title, state = (row.get(key) for key in ("id", "html_url", "title", "state"))
        if (type(id_) is not int or id_ <= 0 or not isinstance(url, str)
                or not ISSUE_URL.fullmatch(url) or not isinstance(title, str)
                or not title.strip() or state not in ("open", "closed")):
            raise BridgeError("Invalid GitHub issue in the selected slice.")
        description = None
        comment_count = 0
        if not metadata_only:
            body, comment_count = row.get("body"), row.get("comments")
            if ("body" not in row or (body is not None and not isinstance(body, str))
                    or type(comment_count) is not int or comment_count < 0):
                raise BridgeError("Invalid GitHub issue body or reply count.")
            description = external_text(body) if body and body.strip() else None
        return cls(f"github:github.com:{id_}", url, display(title).strip(), state, description, comment_count)


def issue_endpoint(url):
    match = ISSUE_PATH.fullmatch(url) if isinstance(url, str) else None
    if not match or match[1].split("/")[1] in (".", ".."):
        raise BridgeError("Use a GitHub.com issue URL: https://github.com/OWNER/REPO/issues/NUMBER.")
    return f"repos/{match[1]}/issues/{match[2]}"


def read_github_issue(url, *, metadata_only):
    row = parse_json(github_get(issue_endpoint(url)), dict, "GitHub issue")
    if "pull_request" in row:
        raise BridgeError("The link identifies a pull request, not a GitHub issue.")
    return Issue.from_github(row, metadata_only=metadata_only)


def with_replies(issue):
    return replace(issue, replies=fetch_replies(issue.url)) if issue.comment_count else issue


@dataclass(frozen=True)
class SingleIssue:
    url: str
    metadata_only: bool = False

    def __post_init__(self):
        issue_endpoint(self.url)

    def resolve(self):
        return self

    def summary(self):
        return f"Source: {self.url} | single issue"

    def fetch(self):
        issue = read_github_issue(self.url, metadata_only=self.metadata_only)
        if issue.url.casefold() != self.url.rstrip("/").casefold():
            raise BridgeError("GitHub returned a different issue URL. Check the link and try again.")
        return (with_replies(issue),)


@dataclass(frozen=True)
class GitHub:
    repo: str
    label: str | None
    state: str
    limit: int
    assignee: str | None = None
    metadata_only: bool = False

    def __post_init__(self):
        if not REPO.fullmatch(self.repo) or self.repo.split("/")[1] in (".", ".."):
            raise BridgeError("Specify a GitHub.com repository as OWNER/REPO.")
        if self.label is not None and (not self.label.strip() or "," in self.label
                                       or self.label != display(self.label)):
            raise BridgeError("Specify a single GitHub label without commas or controls.")
        if self.assignee is not None and self.assignee != "@me" and not valid_assignee(self.assignee):
            raise BridgeError("Specify a GitHub assignee username or @me ('none' is reserved by GitHub).")
        if self.state not in ("open", "closed", "all") or not 1 <= self.limit <= 100:
            raise BridgeError("Use state open, closed, or all and an issue limit from 1 to 100.")

    def resolve(self):
        return replace(self, assignee=active_github_login()) if self.assignee == "@me" else self

    def summary(self):
        return (f"Source: {display(self.repo)} | label: {display(self.label or 'any')} | "
                f"assignee: {display(self.assignee or 'any')} | state: {self.state} | limit: {self.limit}")

    def fetch(self):
        return tuple(with_replies(issue) for issue in self.fetch_slice())

    def fetch_slice(self):
        if self.assignee == "@me":
            raise BridgeError("Resolve the active GitHub account before fetching issues.")
        filters = {"state": self.state}
        if self.label is not None:
            filters["labels"] = self.label
        if self.assignee is not None:
            filters["assignee"] = self.assignee
        selected = {}
        for page in range(1, PAGE_BUDGET + 1):
            raw = github_get(f"repos/{self.repo}/issues", **filters, per_page=PAGE_SIZE, page=page)
            rows = parse_json(raw, list, "GitHub")
            if len(rows) > PAGE_SIZE:
                raise BridgeError("Invalid GitHub issue page size.")
            for row in rows:
                if not isinstance(row, dict):
                    raise BridgeError("Invalid GitHub issue row.")
                if "pull_request" in row:
                    continue
                issue = Issue.from_github(row, metadata_only=self.metadata_only)
                if self.state != "all" and issue.state != self.state:
                    raise BridgeError("GitHub returned an issue outside the requested state.")
                if self.label and not has_github_field(row, "labels", "name", self.label):
                    raise BridgeError("GitHub returned an issue outside the requested label.")
                if self.assignee and not has_github_field(row, "assignees", "login", self.assignee):
                    raise BridgeError("GitHub returned an issue outside the requested assignee.")
                if selected.setdefault(issue.identity, issue) != issue:
                    raise BridgeError("An issue changed during GitHub pagination; retry the pull.")
                if len(selected) == self.limit:
                    return tuple(selected.values())
            if len(rows) < PAGE_SIZE:
                return tuple(selected.values())
        raise BridgeError("GitHub page budget exhausted before selection completed.")


AZURE_RESOURCE = "499b84ac-1321-427f-aa17-267ca6975798"
AZURE_SLUG = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]*")
AZURE_GUID = re.compile(r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}", re.IGNORECASE)
AZURE_IDENTITY = re.compile(rf"azure:dev\.azure\.com:{AZURE_GUID.pattern}:([1-9][0-9]{{0,9}})")
AZURE_WORK_ITEM_URL = re.compile(
    rf"https://dev\.azure\.com/({AZURE_SLUG.pattern})/([^/?#]+)/_workitems/edit/([1-9][0-9]{{0,9}})/?",
    re.IGNORECASE | re.ASCII,
)


def azure_guid(value):
    return (isinstance(value, str) and AZURE_GUID.fullmatch(value) is not None
            and value != "00000000-0000-0000-0000-000000000000")


class AzureHTMLText(HTMLParser):
    paragraphs = frozenset({"p", "div", "section", "blockquote", "pre", "ul", "ol",
                            "h1", "h2", "h3", "h4", "h5", "h6"})
    hidden = frozenset({"script", "style", "template", "iframe", "object", "head"})

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.hidden_tags = []

    def handle_starttag(self, tag, attrs):
        if tag in self.hidden:
            self.hidden_tags.append(tag)
        elif not self.hidden_tags:
            if tag in self.paragraphs:
                self.parts.append("\n\n")
            elif tag in ("br", "tr"):
                self.parts.append("\n")
            elif tag == "li":
                self.parts.append("- ")
            elif tag in ("td", "th"):
                self.parts.append(" ")

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if self.hidden_tags:
            if tag == self.hidden_tags[-1]:
                self.hidden_tags.pop()
        elif tag in self.paragraphs:
            self.parts.append("\n\n")
        elif tag in ("li", "tr"):
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.hidden_tags:
            self.parts.append(re.sub(r"\s+", " ", data))

    def text(self):
        lines = (line.strip() for line in external_text("".join(self.parts)).split("\n"))
        return re.sub(r"\n{3,}", "\n\n", "\n".join("" if line == "-" else line for line in lines)).strip()


def azure_html_text(value, field):
    if value is None:
        return None
    if not isinstance(value, str):
        raise BridgeError(f"Azure Boards returned an invalid {field}.")
    parser = AzureHTMLText()
    try:
        parser.feed(value)
        parser.close()
    except (ValueError, AssertionError) as exc:
        raise BridgeError(f"Could not read the Azure Boards {field} markup.") from exc
    return parser.text() or None


@dataclass(frozen=True)
class AzureComment(Reply):
    item_identity: str

    @property
    def marker(self):
        return f"Azure comment snapshot [{self.item_identity}:{self.id}]"

    @classmethod
    def from_azure(cls, row, issue, item_id):
        if (not isinstance(row, dict) or type(row.get("workItemId")) is not int
                or row["workItemId"] != item_id or type(row.get("isDeleted", False)) is not bool):
            raise BridgeError("Azure Boards returned an invalid comment or a comment for a different work item.")
        if row.get("isDeleted"):
            return None
        # Microsoft's list example uses commentId; the Comment schema calls it id.
        id_ = row.get("commentId", row.get("id"))
        if (type(id_) is not int or id_ <= 0 or any(type(row[key]) is not int or row[key] != id_
                                                  for key in ("commentId", "id") if key in row)):
            raise BridgeError("Azure Boards returned an invalid comment ID.")
        created_at = row.get("createdDate")
        try:
            if (not isinstance(created_at, str) or not re.fullmatch(
                    r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
                    r"(?:\.[0-9]+)?(?:Z|[+-][0-9]{2}:[0-9]{2})", created_at)):
                raise ValueError()
            datetime.fromisoformat(created_at)
        except ValueError as exc:
            raise BridgeError("Azure Boards returned an invalid comment timestamp.") from exc
        user = row.get("createdBy")
        author = user.get("displayName") if isinstance(user, dict) else None
        if not config_string(author):
            raise BridgeError("Azure Boards returned an invalid comment author.")
        rendered, raw = row.get("renderedText"), row.get("text")
        if isinstance(rendered, str) and rendered.strip():
            body = azure_html_text(rendered, "comment")
        elif isinstance(raw, str) and (rendered is None or isinstance(rendered, str)):
            body = external_text(raw).strip() if row.get("format") == "markdown" else azure_html_text(raw, "comment")
        else:
            raise BridgeError("Azure Boards returned invalid comment content.")
        # Don't carry over raw HTML or Markdown embeds into a rendered Aven note.
        body = re.sub(r"[\\\[<]", lambda match: "\\" + match[0], body or "(No readable text.)")
        # Azure documents a work-item browser link, not a per-comment browser URL.
        return cls(id_, issue.url, display(author).strip(), created_at, body, issue.identity)


@dataclass(frozen=True, kw_only=True)
class AzureSource:
    organization: str
    project: str
    metadata_only: bool = False

    def __post_init__(self):
        if not AZURE_SLUG.fullmatch(self.organization):
            raise BridgeError("Use the Azure organization name from dev.azure.com/ORG.")
        if (not config_string(self.project) or display(self.project) != self.project
                or self.project in (".", "..") or any(c in self.project for c in "/\\?#%")):
            raise BridgeError("Use an Azure project name or ID, not a path.")

    @property
    def base(self):
        return f"https://dev.azure.com/{self.organization.lower()}"

    def resolve(self):
        return self

    def read(self, path, *, operation, body=None):
        args = ["rest", "--only-show-errors", "--resource", AZURE_RESOURCE,
                "--method", "get" if body is None else "post",
                "--url", self.base + path, "--output", "json"]
        if body is not None:
            args.extend(("--body", json.dumps(body)))
        try:
            output = run("az", *args)
        except BridgeError as exc:
            raise BridgeError(f"Azure Boards could not {operation}. Check that Azure CLI is installed, "
                              "run az login, and verify read access to the Azure source.") from exc
        return parse_json(output, dict, "Azure Boards")

    def read_scope(self):
        connection = self.read("/_apis/connectionData?api-version=7.1-preview.1",
                               operation="verify the organization")
        org_id = connection.get("instanceId")
        if not azure_guid(org_id):
            raise BridgeError("Azure Boards did not return a valid organization collection ID.")

        project = self.read(f"/_apis/projects/{quote(self.project, safe='')}?api-version=7.1",
                            operation="read the Azure project")
        project_id, project_name = project.get("id"), project.get("name")
        if (not azure_guid(project_id) or not config_string(project_name)
                or self.project.casefold() not in (project_id.casefold(), project_name.casefold())):
            raise BridgeError("Azure Boards did not return the configured project.")
        return org_id.lower(), project_id.lower(), project_name

    def item_fields(self):
        fields = ["System.Id", "System.Title", "System.State", "System.TeamProject"]
        if not self.metadata_only:
            fields.append("System.Description")
        return fields

    def work_item(self, row, item_id, org_id, project_id, project_name):
        fields = row.get("fields")
        if (type(row.get("id")) is not int or row["id"] != item_id
                or not isinstance(fields, dict) or type(fields.get("System.Id")) is not int
                or fields["System.Id"] != item_id or fields.get("System.TeamProject") != project_name):
            raise BridgeError("Azure Boards returned a work item outside the configured project or with invalid fields.")
        title, state = fields.get("System.Title"), fields.get("System.State")
        if not config_string(title) or not config_string(state) or display(state) != state:
            raise BridgeError("Azure Boards returned an invalid title or state.")
        links = row.get("_links")
        html = links.get("html") if isinstance(links, dict) else None
        url = html.get("href") if isinstance(html, dict) else None
        expected = {f"{self.base}/{project}/_workitems/edit/{item_id}".casefold()
                    for project in (project_id, project_name)}
        if (not config_string(url) or display(url) != url or "?" in url or "#" in url
                or unquote(url).removesuffix("/").casefold() not in expected):
            raise BridgeError("Azure Boards returned an unexpected work item browser link.")
        description = None if self.metadata_only else azure_html_text(fields.get("System.Description"), "description")
        return Issue(f"azure:dev.azure.com:{org_id}:{item_id}", url, display(title).strip(), state,
                     description=description)

    def with_comments(self, issue, project_id, item_id):
        if self.metadata_only:
            return issue
        path = (f"/{project_id}/_apis/wit/workItems/{item_id}/comments?api-version=7.1-preview.4"
                f"&$top={PAGE_SIZE}&includeDeleted=false&$expand=renderedText")
        continuation, seen_tokens, comments = "", set(), {}
        for _ in range(COMMENT_PAGE_BUDGET):
            page = self.read(path + continuation, operation="read work item comments")
            rows, count = page.get("comments"), page.get("count")
            if not isinstance(rows, list) or type(count) is not int or count != len(rows) or count > PAGE_SIZE:
                raise BridgeError("Azure Boards returned an invalid comment page.")
            for row in rows:
                comment = AzureComment.from_azure(row, issue, item_id)
                if comment is not None and comments.setdefault(comment.id, comment) != comment:
                    raise BridgeError("An Azure comment changed during pagination; retry the pull.")
            token = page.get("continuationToken")
            if token is None or token == "":
                if page.get("nextPage"):
                    raise BridgeError("Azure Boards omitted a comment continuation token.")
                return replace(issue, replies=tuple(comments.values()))
            if (not config_string(token) or display(token) != token or len(token) > 4096
                    or token in seen_tokens):
                raise BridgeError("Azure Boards returned an invalid or repeated comment continuation token.")
            seen_tokens.add(token)
            continuation = "&continuationToken=" + quote(token, safe="")
        raise BridgeError(f"Azure comment page budget exhausted for {issue.url}. Use metadata-only mode to skip comments.")


@dataclass(frozen=True)
class AzureBoards(AzureSource):
    query_id: str
    limit: int

    def __post_init__(self):
        super().__post_init__()
        if not azure_guid(self.query_id):
            raise BridgeError("Use a saved Azure Boards query ID (UUID).")
        if type(self.limit) is not int or not 1 <= self.limit <= 100:
            raise BridgeError("Use an Azure Boards result limit from 1 to 100.")

    def summary(self):
        return (f"Azure Boards: {display(self.organization)} / {display(self.project)} | "
                f"query: {self.query_id} | limit: {self.limit}")

    def fetch(self):
        org_id, project_id, project_name = self.read_scope()
        project_path = f"/{project_id}/_apis/wit"
        query = self.read(f"{project_path}/wiql/{self.query_id.lower()}?api-version=7.1&$top={self.limit}",
                          operation="read the saved query")
        if query.get("queryType") != "flat" or query.get("queryResultType") != "workItem":
            raise BridgeError("Use a saved Azure Boards flat list of work items.")
        ids = self.query_ids(query.get("workItems"))
        if not ids:
            return ()

        data = self.read(f"{project_path}/workitemsbatch?api-version=7.1",
                         operation="read the selected work items", body={
                             "ids": ids, "$expand": "Links", "errorPolicy": "Fail",
                             "fields": self.item_fields(),
                         })
        rows = data.get("value")
        if not isinstance(rows, list) or type(data.get("count")) is not int or data["count"] != len(ids):
            raise BridgeError("Azure Boards returned an incomplete work item batch.")
        items = {}
        for row in rows:
            item_id = row.get("id") if isinstance(row, dict) else None
            if type(item_id) is not int or item_id not in ids or item_id in items:
                raise BridgeError("Azure Boards returned an unexpected or duplicate work item.")
            items[item_id] = self.work_item(row, item_id, org_id, project_id, project_name)
        if len(items) != len(ids):
            raise BridgeError("Azure Boards returned an incomplete work item batch.")
        return tuple(self.with_comments(items[item_id], project_id, item_id) for item_id in ids)

    def query_ids(self, rows):
        if not isinstance(rows, list) or len(rows) > self.limit:
            raise BridgeError("Azure Boards returned invalid or over-limit query results.")
        ids = []
        for row in rows:
            item_id = row.get("id") if isinstance(row, dict) else None
            if type(item_id) is not int or item_id <= 0 or item_id in ids:
                raise BridgeError("Azure Boards returned an invalid or duplicate query ID.")
            ids.append(item_id)
        return ids


@dataclass(frozen=True)
class AzureWorkItem(AzureSource):
    url: str
    item_id: int

    def summary(self):
        return f"Azure Boards: {display(self.url)} | single work item"

    def fetch(self):
        org_id, project_id, project_name = self.read_scope()
        fields = ",".join(self.item_fields())
        row = self.read(f"/{project_id}/_apis/wit/workitems/{self.item_id}?api-version=7.1&fields={fields}",
                        operation="read the selected work item")
        issue = self.work_item(row, self.item_id, org_id, project_id, project_name)
        return (self.with_comments(issue, project_id, self.item_id),)


def single_issue_source(url, *, metadata_only=False):
    if not url.lower().startswith("https://dev.azure.com/"):
        return SingleIssue(url, metadata_only=metadata_only)
    match = AZURE_WORK_ITEM_URL.fullmatch(url)
    if not match or display(url) != url or int(match[3]) > 2_147_483_647:
        raise BridgeError("Use an Azure Boards URL: https://dev.azure.com/ORG/PROJECT/_workitems/edit/ID.")
    try:
        project = unquote(match[2], errors="strict")
    except UnicodeError as exc:
        raise BridgeError("Invalid project encoding in the Azure work item link.") from exc
    return AzureWorkItem(url=url, item_id=int(match[3]), organization=match[1],
                         project=project, metadata_only=metadata_only)


@dataclass(frozen=True)
class Action:
    kind: str
    issue: Issue
    matches: tuple[LocalTask, ...]
    description: str | None = None
    replies: tuple[Reply, ...] = ()

    @property
    def writes(self):
        return self.kind in ("create", "refresh", "update content")


def plan_pull(aven, issues):
    by_identity = {}
    for task in aven.inventory():
        by_identity.setdefault(task.metadata[IDENTITY], []).append(task)
    actions = []
    for issue in issues:
        matches = tuple(by_identity.get(issue.identity, ()))
        if not matches:
            action = Action("create", issue, matches, issue.description, issue.replies)
        elif len(matches) > 1:
            action = Action("skip (ambiguous)", issue, matches)
        elif matches[0].deleted:
            action = Action("skip (deleted)", issue, matches)
        else:
            task = matches[0]
            description = issue.description if task.description_empty else None
            replies = tuple(reply for reply in issue.replies if reply.marker not in task.discussion_markers)
            if any(task.metadata.get(k) != v for k, v in issue.metadata.items()):
                kind = "refresh"
            else:
                kind = "update content" if description or replies else "unchanged"
            action = Action(kind, issue, matches, description, replies)
        actions.append(action)
    return tuple(actions)


def actionable_rows(actions):
    return {str(i): action for i, action in enumerate(actions, 1) if action.writes}


def format_action(action):
    targets = ", ".join(f"{t.ref} ({t.project or 'no project'})" for t in action.matches)
    suffix = f" -> {display(targets)}" if targets else ""
    content = []
    if action.description:
        content.append("fill description")
    if action.replies:
        count = len(action.replies)
        if isinstance(action.replies[0], AzureComment):
            label = "Azure comment" if count == 1 else "Azure comments"
        else:
            label = "GitHub reply" if count == 1 else "GitHub replies"
        content.append(f"append {count} {label}")
    changes = f" ({'; '.join(content)})" if content else ""
    title = action.issue.new_task_title if action.kind == "create" else action.issue.title
    return f"{action.kind}: {display(title)} [{action.issue.url}]{suffix}{changes}"


def preview(aven, project, source, actions, *, numbered=False):
    print(f"Database: {display(aven.db)}")
    print(f"Destination for new tasks: {display(aven.workspace)} / {display(project)}")
    print(source.summary())
    content_mode = "issue bodies and replies"
    if source.metadata_only:
        content_mode = "metadata only"
    elif isinstance(source, AzureSource):
        content_mode = "work item descriptions and comments"
    print(f"Content: {content_mode}")
    if not actions:
        print("No matching issues.")
    for i, action in enumerate(actions, 1):
        prefix = f"{i}. " if numbered and action.writes else ""
        print(prefix + format_action(action))


def select_rows(choices, ask):
    if ask is input and not sys.stdin.isatty():
        raise BridgeError("Selection requires a terminal.")
    answer = ask("Select row numbers (e.g. 1,3), 'all', or Enter to cancel: ").strip().lower()
    if answer in ("", "q", "quit"):
        return ()
    if answer == "all":
        return tuple(choices)
    rows = [part.strip() for part in answer.split(",")]
    selected = set(rows)
    if len(selected) != len(rows) or not selected <= choices.keys():
        raise BridgeError("Select distinct numbered rows from the preview, or enter 'all'.")
    return tuple(number for number in choices if number in selected)


def metadata_args(fields):
    return [arg for key, value in fields.items() for arg in ("--metadata", f"{key}={value}")]


def apply_action(aven, project, action):
    issue = action.issue
    if action.kind == "create":
        fields = {IDENTITY: issue.identity, **issue.metadata}
        args = ("add", "--project", project, "--status", "inbox", *metadata_args(fields))
        if action.description:
            output = aven.call(*args, "--description-stdin", "--", issue.new_task_title,
                               input_text=action.description)
        else:
            output = aven.call(*args, "--", issue.new_task_title)
        if not action.replies:
            return
        id_ = aven.created_task_id(output, issue.identity)
    else:
        task = action.matches[0]
        id_ = task.id
        if action.description:
            aven.call("text", "set", id_, "description", "--stdin", "--if-sha256",
                      EMPTY_DESCRIPTION_HASH, input_text=action.description)
        if action.kind == "refresh":
            changed = {k: v for k, v in issue.metadata.items() if task.metadata.get(k) != v}
            aven.call("edit", id_, *metadata_args(changed))
    for reply in action.replies:
        aven.call("note", id_, "--stdin", input_text=reply.note())


def apply_pull(aven, destination, issues, reviewed, *, selected=None):
    # Advisory lock on the database inode. Aven's SQLite locking is separate.
    with aven.db.open("rb") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise BridgeError("Another bridge apply is running for this database.") from exc
        if file_identity(os.fstat(lock.fileno())) != destination.database_identity:
            raise BridgeError("The Aven destination changed after preview; preview again before applying.")
        aven.require_current_schema()
        if aven.require_project(destination.project) != destination:
            raise BridgeError("The Aven destination changed after preview; preview again before applying.")
        if plan_pull(aven, issues) != reviewed:
            raise BridgeError("The Aven plan changed after preview; preview again before applying.")
        choices = actionable_rows(reviewed)
        if selected is not None and (not selected or not set(selected) <= choices.keys()):
            raise BridgeError("The selection does not match the reviewed plan; preview again.")
        writes = [action for number, action in choices.items() if selected is None or number in selected]
        for completed, action in enumerate(writes):
            try:
                apply_action(aven, destination.project, action)
            except BridgeError as exc:
                raise BridgeError(f"Stopped after {completed} of {len(writes)} task changes at {action.issue.url}. "
                                  f"Some changes to that task may have been saved. {exc} "
                                  "Preview again before retrying.") from exc
        print(f"Applied {len(writes)} task changes.")


def pull(aven, project, source, *, apply=False, confirm=None, picker=None, ask=input):
    destination = aven.require_project(project)
    source = source.resolve()
    issues = source.fetch()
    actions = plan_pull(aven, issues)
    choices = actionable_rows(actions)
    pick = apply and (picker == "always" or (picker == "multiple" and len(choices) > 1))
    preview(aven, project, source, actions, numbered=pick)
    if not apply:
        return
    if not choices:
        print("No task changes to apply.")
        return
    selected = None
    if pick:
        selected = select_rows(choices, ask)
        if not selected:
            print("Pull canceled.")
            return
        print(f"Selected {len(selected)} task changes:")
        for number in selected:
            print(f"{number}. {format_action(choices[number])}")
    if confirm("Apply these Aven task changes?"):
        apply_pull(aven, destination, issues, actions, selected=selected)
    else:
        print("Pull canceled.")


def first_status_source(tasks, azure_item_id):
    for task in tasks:
        url = task.metadata.get("tracker.url", "")
        try:
            if azure_item_id is None:
                return SingleIssue(url, metadata_only=True)
            source = single_issue_source(url, metadata_only=True)
            if isinstance(source, AzureWorkItem) and str(source.item_id) == azure_item_id:
                return source
        except BridgeError:
            continue
    return None


def review_status(aven, project, limit):
    if project is not None:
        aven.require_project(project)
    groups = {}
    for task in aven.inventory():
        identity = task.metadata[IDENTITY]
        match = GITHUB_IDENTITY.fullmatch(identity) or AZURE_IDENTITY.fullmatch(identity)
        if not task.deleted and match and (project is None or task.project == project):
            groups.setdefault((len(match[1]), match[1], identity), []).append(task)

    print(f"Database: {display(aven.db)}")
    scope = display(project) if project is not None else "all projects"
    print(f"Status scope: {display(aven.workspace)} / {scope} | limit: {limit} distinct upstream items")
    if not groups:
        print("No linked GitHub issues or Azure Boards work items in this scope.")
        return

    report = {state: [] for state in ("Closed", "Open", "Azure Boards", "Unavailable", "Unverified", "Unchecked")}
    for index, key in enumerate(sorted(groups)):
        _, number, identity = key
        tasks = groups[key]
        azure = identity.startswith("azure:")
        source = first_status_source(tasks, number if azure else None)
        link = source.url if source else ("no valid Azure work item link" if azure else "no valid GitHub issue link")
        refs = display(", ".join(task.ref for task in tasks))
        entry = f"{link} -> {refs}"
        if index >= limit:
            report["Unchecked"].append(entry)
        elif source is None:
            report["Unverified"].append(entry)
        else:
            try:
                if azure:
                    (issue,) = source.fetch()
                else:
                    issue = read_github_issue(source.url, metadata_only=True)
            except BridgeError as exc:
                report["Unavailable"].append(f"{entry} ({display(exc)})")
                continue
            if issue.identity != identity:
                report["Unverified"].append(f"{entry} (tracker identity does not match)")
            elif azure:
                report["Azure Boards"].append(f"{issue.state}: {issue.url} -> {refs}")
            else:
                report[issue.state.capitalize()].append(f"{issue.url} -> {refs}")

    for state, entries in report.items():
        for entry in entries:
            print(f"{state}: {entry}")
    print("Summary: " + ", ".join(f"{len(entries)} {'verified Azure' if state == 'Azure Boards' else state.lower()}"
                                 for state, entries in report.items()))


def terminal_confirm(prompt):
    if not sys.stdin.isatty():
        raise BridgeError("Confirmation requires a terminal.")
    return input(f"{prompt} [y/N] ").strip().lower() == "y"


def create_project(aven, name, confirm):
    name = name.strip()
    if not name or name != display(name):
        raise BridgeError("Specify a nonempty project name without terminal controls.")
    if not confirm(f'Create project "{display(name)}" in {display(aven.workspace)}?'):
        print("Project creation canceled.")
        return None
    key = aven.create_project(name)
    print(f"Created project: {display(key)}")
    return key


def interactive(aven, ask, confirm):
    print(f"Aven issue bridge | workspace: {display(aven.workspace)}")
    while True:
        projects = sorted(aven.projects().items())
        for index, (key, name) in enumerate(projects, 1):
            print(f"  {index}. {display(name)} ({display(key)})")
        selection = ask("Project number, [p]rofiles, [n]ew project, or [q]uit: ").strip().lower()
        if selection == "q":
            return
        if selection == "p":
            profile_menu(aven, ask, confirm)
            return
        if selection == "n":
            project = create_project(aven, ask("New project name: "), confirm)
            if project:
                break
        elif selection in {str(index) for index in range(1, len(projects) + 1)}:
            project = projects[int(selection) - 1][0]
            break
        else:
            print("Select a listed project number, p, n, or q.")
    repo = ask("GitHub repository (OWNER/REPO), issue URL, or Azure work item URL: ").strip()
    if "://" in repo:
        source = single_issue_source(repo)
        source = replace(source, metadata_only=ask_metadata_only(ask, azure=isinstance(source, AzureSource)))
        pull(aven, project, source, apply=True, confirm=confirm)
        return
    scope = ask("Issue selection: [m]ine (assigned to me), [c]ustom, or [a]ll: ").strip().lower()
    label = assignee = None
    if scope == "m":
        assignee = "@me"
    elif scope == "c":
        label = ask("Issue label (optional): ").strip() or None
        assignee = ask("GitHub assignee (optional; username or @me): ").strip() or None
        if label is None and assignee is None:
            raise BridgeError("Enter a label or assignee for a custom selection, or select all.")
    elif scope != "a":
        raise BridgeError("Select m, c, or a for the issue selection.")
    state = ask("Issue state [open / closed / all; default open]: ").strip().lower() or "open"
    try:
        limit = int(ask("Issue limit (1–100): "))
    except ValueError as exc:
        raise BridgeError("Specify a numeric issue limit from 1 to 100.") from exc
    source = GitHub(repo, label, state, limit, assignee, metadata_only=ask_metadata_only(ask))
    pull(aven, project, source, apply=True, confirm=confirm, picker="multiple", ask=ask)


def ask_metadata_only(ask, *, azure=False):
    prompt = ("Include Azure work item descriptions and comments? [Y/n] " if azure
              else "Include GitHub descriptions and replies? [Y/n] ")
    content = ask(prompt).strip().lower()
    if content not in ("", "y", "yes", "n", "no"):
        raise BridgeError("Enter y or n for the discussion import.")
    return content in ("n", "no")


def config_path():
    xdg = Path(os.environ.get("XDG_CONFIG_HOME", ""))
    root = xdg if xdg.is_absolute() else Path.home() / ".config"
    preferred = root / "aven-issue-bridge" / "config.toml"
    legacy = root / "aven-importer" / "config.toml"
    # Fall back only if the preferred entry is absent, not if it is unusable.
    for path in (preferred, legacy):
        try:
            path.lstat()
        except FileNotFoundError:
            continue
        return path
    return preferred


def load_config(path):
    try:
        with path.open("rb") as config:
            defaults = tomllib.load(config)
    except FileNotFoundError:
        defaults = {}
    except (tomllib.TOMLDecodeError, UnicodeError) as exc:
        raise BridgeError(f"Invalid TOML in {path}.") from exc
    except OSError as exc:
        raise BridgeError(f"Could not read {path}.") from exc

    if defaults.keys() - {"db", "workspace", "profiles"}:
        raise BridgeError(f"Unsupported settings in {path}; use db, workspace, and profiles.")
    for key in defaults.keys() & {"db", "workspace"}:
        if not config_string(defaults[key]):
            raise BridgeError(f"{key} must be a nonempty string in {path}.")
    return defaults


def config_string(value):
    return isinstance(value, str) and bool(value.strip()) and "\x00" not in value


def resolve_route(db, workspace, defaults=None, *, path=None):
    if db is not None and workspace is not None:
        return db, workspace
    if path is None:
        path = config_path()
    if defaults is None:
        defaults = load_config(path)
    if db is None and "db" in defaults:
        try:
            db = path.parent / Path(defaults["db"]).expanduser()
        except RuntimeError as exc:
            raise BridgeError(f"Could not expand the database path in {path}.") from exc
    if workspace is None:
        workspace = defaults.get("workspace")
    if db is None or workspace is None:
        missing = " and ".join(flag for flag, value in (("--db", db), ("--workspace", workspace))
                               if value is None)
        raise BridgeError(f"Specify {missing} or set the missing values in {path}.")
    return db, workspace


def profile_table(config):
    profiles = config.get("profiles", {})
    if not isinstance(profiles, dict):
        raise BridgeError("Pull profiles must be a TOML table in the user config.")
    return profiles


def load_profile(config, name):
    profiles = profile_table(config)
    if name not in profiles:
        raise BridgeError(f"Unknown pull profile: {display(name)}.")
    profile = profiles[name]
    if not isinstance(profile, dict):
        raise BridgeError("Each pull profile must be a TOML table.")
    provider = profile.get("provider", "github")
    if provider == "azure":
        required = {"organization", "azure_project", "query_id", "project", "limit"}
        if not required <= profile.keys() or profile.keys() - required - {"provider", "metadata_only"}:
            raise BridgeError("An Azure profile requires organization, azure_project, query_id, "
                              "project, and limit; it does not accept GitHub options.")
        for key in required - {"limit"}:
            value = profile[key]
            if not config_string(value) or value != display(value):
                raise BridgeError(f"Azure profile {key} must be a nonempty string without controls.")
        metadata_only = profile.get("metadata_only", False)
        if type(metadata_only) is not bool:
            raise BridgeError("Azure profile metadata_only must be a boolean.")
        return profile["project"], AzureBoards(query_id=profile["query_id"], limit=profile["limit"],
                                              organization=profile["organization"],
                                              project=profile["azure_project"], metadata_only=metadata_only)
    if provider != "github":
        raise BridgeError("Use github or azure as the pull profile provider.")
    required = {"repo", "project", "state", "limit", "metadata_only"}
    if not required <= profile.keys():
        raise BridgeError("A pull profile must define repo, project, state, limit, and metadata_only.")
    if profile.keys() - required - {"provider", "all_issues", "label", "assignee"}:
        raise BridgeError("Unsupported profile settings; profiles cannot authorize apply or override routing.")
    for key in profile.keys() & {"repo", "project", "state", "label", "assignee"}:
        if not config_string(profile[key]) or profile[key] != display(profile[key]):
            raise BridgeError(f"Profile {key} must be a nonempty string without controls.")
    if type(profile["limit"]) is not int or type(profile["metadata_only"]) is not bool:
        raise BridgeError("Profile limit must be an integer and metadata_only must be a boolean.")
    if "all_issues" in profile and profile["all_issues"] is not True:
        raise BridgeError("Profile all_issues must be true when specified.")
    label, assignee = profile.get("label"), profile.get("assignee")
    require_selection(profile.get("all_issues", False), label, assignee)
    source = GitHub(profile["repo"], label, profile["state"], profile["limit"], assignee,
                    metadata_only=profile["metadata_only"])
    return profile["project"], source


def profile_menu(aven, ask, confirm):
    config = load_config(config_path())
    names = sorted(profile_table(config))
    if not names:
        print("No pull profiles configured.")
        return
    choices = {str(i): name for i, name in enumerate(names, 1)}
    for number, name in choices.items():
        print(f"  {number}. {display(name)}")
    selected = ask("Profile number or [q]uit: ").strip().lower()
    if selected == "q":
        return
    if selected not in choices:
        raise BridgeError("Select a listed pull profile number.")
    project, source = load_profile(config, choices[selected])
    pull(aven, project, source, apply=True, confirm=confirm, picker="multiple", ask=ask)


def require_selection(all_issues, label, assignee):
    if all_issues == (label is not None or assignee is not None):
        raise BridgeError("Use --all-issues or at least one of --label and --assignee, not both modes.")


def parser():
    cli = argparse.ArgumentParser(description=__doc__)
    route = argparse.ArgumentParser(add_help=False)
    route.add_argument("--db", type=Path, help="Existing Aven database (overrides config)")
    route.add_argument("--workspace", help="Aven workspace key or name (overrides config)")
    command = cli.add_subparsers(dest="command", required=True)
    project = command.add_parser("project", help="List or create destination projects")
    project_action = project.add_subparsers(dest="action", required=True)
    project_action.add_parser("list", parents=[route])
    project_action.add_parser("create", parents=[route]).add_argument("name")
    pull_command = command.add_parser("pull", parents=[route], help="Preview a read-only tracker selection")
    source_mode = pull_command.add_mutually_exclusive_group()
    source_mode.add_argument("--profile", help="Named selection from the user config")
    source_mode.add_argument("--issue", help="Pull one GitHub issue or Azure work item by URL")
    pull_command.add_argument("--project", help="Exact Aven project key for new tasks")
    pull_command.add_argument("--repo", help="GitHub.com OWNER/REPO")
    pull_command.add_argument("--label", help="One GitHub label")
    pull_command.add_argument("--assignee", help="GitHub username or @me for the active account")
    pull_command.add_argument("--all-issues", action="store_true", help="No label or assignee filter")
    pull_command.add_argument("--state", choices=("open", "closed", "all"), help="Issue state (default: open)")
    pull_command.add_argument("--limit", type=int, help="Maximum issues (1–100)")
    pull_command.add_argument("--metadata-only", action="store_true", help="Skip descriptions and discussion")
    pull_command.add_argument("--apply", action="store_true", help="Apply after preview and terminal confirmation")
    pull_command.add_argument("--select", action="store_true", help="Choose which previewed items to apply (requires --apply)")
    status_command = command.add_parser("status", parents=[route], help="Check linked GitHub and Azure Boards states")
    status_command.add_argument("--project", help="Only report tasks in this Aven project")
    status_command.add_argument("--limit", type=int, default=20, help="Maximum distinct upstream items (1–100; default: 20)")
    command.add_parser("interactive", parents=[route], help="Run the interactive terminal menu")
    return cli


def main(argv=None, *, confirm=terminal_confirm, ask=input):
    cli = parser()
    args = cli.parse_args(argv)
    try:
        config = path = None
        if args.command == "pull":
            if args.select and not args.apply:
                cli.error("--select requires --apply.")
            if args.profile is not None:
                ad_hoc = (args.repo, args.project, args.label, args.assignee, args.state, args.limit)
                if any(value is not None for value in ad_hoc) or args.all_issues or args.metadata_only:
                    cli.error("--profile cannot be combined with ad hoc pull settings.")
                path = config_path()
                config = load_config(path)
                project, source = load_profile(config, args.profile)
            elif args.issue is not None:
                if not args.project:
                    cli.error("Single-issue pulls require --project.")
                if any(value is not None for value in (args.repo, args.label, args.assignee, args.state, args.limit)) or args.all_issues:
                    cli.error("--issue cannot be combined with repository slice settings.")
                project = args.project
                try:
                    source = single_issue_source(args.issue, metadata_only=args.metadata_only)
                except BridgeError as exc:
                    cli.error(str(exc))
            else:
                if not args.repo or not args.project or args.limit is None:
                    cli.error("Ad hoc pulls require --repo, --project, and --limit.")
                project = args.project
                try:
                    require_selection(args.all_issues, args.label, args.assignee)
                    source = GitHub(args.repo, args.label, args.state or "open", args.limit, args.assignee,
                                    metadata_only=args.metadata_only)
                except BridgeError as exc:
                    cli.error(str(exc))
        if args.command == "status" and not 1 <= args.limit <= 100:
            cli.error("Status limit must be from 1 to 100.")
        aven = Aven(*resolve_route(args.db, args.workspace, config, path=path))
        if args.command == "pull":
            pull(aven, project, source, apply=args.apply, confirm=confirm,
                 picker="always" if args.select else None, ask=ask)
        elif args.command == "status":
            review_status(aven, args.project, args.limit)
        elif args.command == "interactive":
            interactive(aven, ask, confirm)
        elif args.action == "list":
            for key, name in aven.projects().items():
                print(f"{display(key)}\t{display(name)}")
        else:
            create_project(aven, args.name, confirm)
    except (EOFError, KeyboardInterrupt):
        print("\nCanceled. Preview again before retrying.", file=sys.stderr)
        return 130
    except (BridgeError, OSError, ValueError) as exc:
        print(f"Error: {display(exc)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
