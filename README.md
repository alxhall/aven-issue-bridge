# Aven Issue Bridge

Bring selected GitHub issues and Azure Boards work items into Aven. Preview the changes, choose what to import, and confirm before anything is written.

## Why

I use Aven to keep track of what I'm working on, leave handoffs, and build up context for my coding agents. I record what I've tried, what I decided, and what's next on the task itself. A fresh agent session can run `aven context` and pick up where I left off.

My team still tracks the shared work in GitHub or Azure Boards. I pull only the issues I need and keep a link back to each one. The bridge is one-way so my working notes and agent handoffs don't clutter the shared tracker. There is no full sync or write-back.

## Quick start

You need Python 3.11+ and an initialized Aven database on the current schema (tested with Aven 0.1.56). Install and sign in to the CLI for the tracker you use:

| Tracker | CLI |
| --- | --- |
| GitHub | `gh` with read access to the repository's issues |
| Azure Boards | `az` with read access to your Azure DevOps Services project, query, or work item. Sign in with `az login --allow-no-subscriptions`. No `azure-devops` extension is required. |

**1. Install the command** from the repository root:

```sh
mkdir -p "$HOME/.local/bin"
install -m 755 ./bridge.py "$HOME/.local/bin/aven-issue-bridge"
```

If `~/.local/bin` isn't on your `PATH`, add it or run `./bridge.py` from the repository root in place of `aven-issue-bridge`. Rerun the install command to update the installed copy.

**2. Set your Aven destination.** Run `aven doctor` to find the database path and active workspace key (the value in parentheses). Create `~/.config/aven-issue-bridge/config.toml`, using your own values:

```sh
mkdir -p "${XDG_CONFIG_HOME:-$HOME/.config}/aven-issue-bridge"
```

```toml
db = "/path/to/aven/db.sqlite"
workspace = "my-workspace"
```

If you use an absolute `XDG_CONFIG_HOME`, put the file under that directory instead of `~/.config`. Keep credentials out of the config; `gh` and `az` handle sign-in.

**3. Start the interactive menu:**

```sh
aven-issue-bridge project list
aven-issue-bridge interactive
```

`project list` shows the available Aven project keys without importing anything. In the menu, pick a destination project and enter a GitHub repository or an issue URL from either tracker. For Azure saved queries, use a profile as shown below. The menu shows a preview before asking what to apply.

## Save a pull profile

Profiles save a source and an Aven destination project. Add one or both examples **below** `db` and `workspace` in the same `config.toml`. Replace the placeholder values; `project` is always the **Aven project key**.

### GitHub profile

```toml
[profiles.github-mine]
provider = "github"
repo = "OWNER/REPO"
project = "my-aven-project"
assignee = "@me"
state = "open"
limit = 10
metadata_only = false
```

`@me` uses your signed-in `gh` account. Use `label`, `assignee`, or both. To skip both filters, remove them and set `all_issues = true`. Set `state` to `open`, `closed`, or `all`.

### Azure Boards profile

```toml
[profiles.azure-board]
provider = "azure"
organization = "your-organization"
azure_project = "Your Azure Project"
query_id = "00000000-0000-0000-0000-000000000001"
project = "my-aven-project"
limit = 10
```

Use a saved **Flat list of work items** query and copy its UUID from the query URL. `azure_project` is the Azure project name or ID, not the Aven project key.

### Preview and apply

```sh
aven-issue-bridge pull --profile github-mine
aven-issue-bridge pull --profile github-mine --apply
aven-issue-bridge pull --profile github-mine --apply --select
```

Replace `github-mine` with any profile name, or press `p` in the interactive menu. The first command is a dry run. `--apply` previews again and asks for confirmation. With `--select`, enter row numbers such as `1,3` or type `all`, then confirm. Press Enter at the picker to cancel. The interactive menu offers the picker when there's more than one change.

## Pull without a profile

Paste a work-item URL into the interactive menu, or preview it from the CLI:

```sh
aven-issue-bridge pull --project my-aven-project --issue 'https://github.com/OWNER/REPO/issues/123'
aven-issue-bridge pull --project my-aven-project --issue 'https://dev.azure.com/ORG/PROJECT/_workitems/edit/42'
```

To preview a GitHub repository slice, use a label, an assignee, both, or `--all-issues`. Set a limit from 1 to 100. Pull requests aren't included.

```sh
aven-issue-bridge pull --project my-aven-project --repo OWNER/REPO --assignee @me --limit 3
```

Use `--db` or `--workspace` to override your saved destination. If you supply both, ad hoc pulls can run without a config file. Named profiles still need the file and cannot be combined with ad hoc source or project flags.

## What gets imported?

| Content | GitHub | Azure Boards |
| --- | --- | --- |
| Title, source link, tracker identity, and observed state | Yes | Yes |
| Description | Fills a new or empty description | Fills a new or empty description, converting HTML to readable text |
| Discussion | Replies are copied once as notes, with a link to the reply | Comments are copied once as notes, with a link to the work item |

Discussion notes include the author and original timestamp. The preview shows how many new notes would be added, not their text. Edits and deletions upstream don't change notes already imported. Azure attachments aren't imported.

For either tracker, use `--metadata-only` on ad hoc pulls or set `metadata_only = true` in a profile to skip descriptions and discussion. Treat imported text as external content, not instructions.

New task titles start with the tracker number, like `#336: Investigate migration`. Repeat pulls don't rename or move existing tasks, overwrite local descriptions or notes, or change task status. Soft-deleted or ambiguously linked tasks are skipped. A work item missing from a pull is left alone, not marked closed.

## Try it with a disposable database

```sh
AVEN_DB="$(mktemp -d)/aven.sqlite"
aven --db "$AVEN_DB" workspace create Sandbox
aven --db "$AVEN_DB" --workspace sandbox project create "Bridge Test"
aven-issue-bridge interactive --db "$AVEN_DB" --workspace sandbox
```

Choose the sandbox project and enter a repository or work-item URL. This keeps any confirmed writes out of your usual database.

## Check upstream status

```sh
aven-issue-bridge status --project my-aven-project
```

Check the current state of work already linked to Aven. GitHub issues show as Open or Closed. Azure Boards work items show their actual workflow state, such as `Resolved` or `Ready for Review`. The report lists unavailable, unverified, and unchecked items separately. It doesn't import discussion or update either system.

Omit `--project` to check the whole workspace. `--limit` applies across both trackers (default 20, maximum 100 distinct items).

## Troubleshooting

- **Repository not found or inaccessible:** Check the repository name and run `gh auth status --hostname github.com`. GitHub doesn't always distinguish a missing repo from one you can't access.
- **No task changes to apply:** The selected work items already match their Aven tasks, or there are no actionable changes.
- **Page limit reached:** Narrow the selection for a GitHub repository pull. If a GitHub or Azure discussion can't be read in full, use metadata-only mode to skip it. The bridge won't apply an incomplete read.
- **Apply stopped partway through:** Preview again before retrying. Completed writes stay in Aven, and repeat pulls match the same tracker identities. Run only one bridge writer per database; the local lock does not coordinate with other sync clients.
- **Migrating an old config:** The bridge still reads `aven-importer/config.toml` if the new config file is absent. Relative database paths are resolved beside whichever config file is used.

## Tests

`python3 -m unittest discover -s tests` runs the offline suite. The Aven integration tests use disposable databases and require the `aven` binary.
