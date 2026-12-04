# Aven issue bridge

Preview and selectively pull GitHub issues and Azure Boards work items into an Aven project.

## Why

I use Aven to keep track of what I'm working on, leave handoffs, and build up context for my coding agents. I record what I've tried, what I decided, and what's next on the task itself. A fresh agent session can run `aven context` and pick up where I left off.

My team still tracks the shared work in GitHub or Azure Boards. I pull only the issues I need and keep a link back to each one for quick reference. I don't want to clutter shared issues with my working notes or agent handoffs, so the bridge is one-way: it reads from the tracker and writes only to Aven after I confirm. There's no full sync or write-back.

## Prerequisites

- **Always:** Python 3.11+ (`python3` on your `PATH`) and Aven with an initialized database on the current schema (tested with Aven 0.1.56).
- **GitHub:** GitHub CLI (`gh`), signed in with read access to the source repository's issues.
- **Azure Boards:** Azure CLI (`az`), signed in with read access to the Azure DevOps Services project and saved query or work item. The bridge uses `az rest`, so the `azure-devops` extension is not required.

Install only the tracker CLI you use. No extra Python packages are required.

## Install the command (optional)

From the repository root, copy `bridge.py` to a directory on your `PATH` under the name `aven-issue-bridge`:

```sh
mkdir -p "$HOME/.local/bin"
install -m 755 ./bridge.py "$HOME/.local/bin/aven-issue-bridge"
aven-issue-bridge --help
```

If the command is not found, add `$HOME/.local/bin` to your `PATH`. Rerun the install command after updating the repository. The examples below use `aven-issue-bridge`. If you skip installation, substitute `./bridge.py` and run the commands from the repository root.

## Configure your Aven destination (optional)

Save your database and workspace once so you don't have to pass `--db` and `--workspace` every time. The bridge looks for `~/.config/aven-issue-bridge/config.toml` automatically, regardless of where you run it. If you have set an absolute `XDG_CONFIG_HOME`, it uses that directory instead of `~/.config`.

1. Run `aven doctor` and note the **database path** and **active workspace**. Use the workspace key shown in parentheses, not the display name.
2. Create the config directory:

   ```sh
   mkdir -p "${XDG_CONFIG_HOME:-$HOME/.config}/aven-issue-bridge"
   ```

3. Open or create `config.toml` in that directory. Put these settings at the top of the file, before any `[profiles.*]` sections, and replace both example values:

   ```toml
   db = "/path/to/aven/db.sqlite"
   workspace = "my-workspace"
   ```

4. Run `aven-issue-bridge project list` to check the destination without writing anything. Then try `aven-issue-bridge interactive` and choose a project.

Use an absolute database path to avoid ambiguity. Relative database paths are resolved from the config file's directory. The route flags override saved values; ad hoc pulls can use both flags to run without a config file. Named profiles still need the file. Keep credentials out of it; the tracker CLIs handle sign-in.

If the new file is absent, the bridge falls back to `aven-importer/config.toml` under the same config root. If both files exist, only the new one is used. To migrate, move the old config directory to `aven-issue-bridge` if that directory does not already exist.

### Save a GitHub pull profile

To reuse a GitHub repository and issue filters, add a named profile below the top-level settings in `config.toml`:

```toml
[profiles.website-mine]
provider = "github"
repo = "OWNER/REPO"
project = "website"
assignee = "@me"
state = "open"
limit = 10
metadata_only = false
```

Replace `website` with your existing Aven project key. You can set a `label`, an `assignee`, or both; use `all_issues = true` instead to omit both filters. Run `aven-issue-bridge pull --profile website-mine` to preview, or add `--apply` to preview and confirm. In [interactive mode](#interactive-mode), press `p` to choose a profile. With `pull --profile`, you can override `--db` or `--workspace`; use the profile itself to set the source, project, and filters.

### Save an Azure Boards pull profile

Azure profiles use Azure CLI with your Microsoft Entra sign-in (`az login --allow-no-subscriptions`). No token goes in the bridge config. Use a saved **Flat list of work items** in Azure DevOps Services, then add a profile:

```toml
[profiles.azure-board]
provider = "azure"
organization = "your-organization"
azure_project = "Your Azure Project"
query_id = "00000000-0000-0000-0000-000000000001"
project = "your-aven-project"
limit = 10
```

Replace the example query ID with the UUID at the end of the saved query URL. `azure_project` is the Azure project name or ID; `project` is the existing Aven destination key. Run `aven-issue-bridge pull --profile azure-board` to preview, or add `--apply` to confirm. In [interactive mode](#interactive-mode), press `p` to choose the profile.

Azure pulls include work item descriptions by default. The bridge converts Azure HTML to text and fills only new or empty Aven descriptions. It leaves existing text, local status, and notes alone and does not import Azure comments or attachments. Set `metadata_only = true` in an Azure profile to skip descriptions. Azure work items do not appear in the GitHub-only `status` report. GitHub profiles do not require Azure CLI.

## Try a disposable database

Set `AVEN_DB` to the path of your Aven database. To try the bridge without touching your usual database, create a disposable one instead:

```sh
AVEN_DB="$(mktemp -d)/aven.sqlite"
aven --db "$AVEN_DB" workspace create Sandbox
aven --db "$AVEN_DB" --workspace sandbox project create "Bridge Test"
```

List projects, or explicitly create a new one with confirmation:

```sh
aven-issue-bridge project list --db "$AVEN_DB" --workspace sandbox
aven-issue-bridge project create --db "$AVEN_DB" --workspace sandbox "Another Project"
```

Preview a pull (replace the repository and label with your own):

```sh
aven-issue-bridge pull --db "$AVEN_DB" --workspace sandbox --project bridge-test \
  --repo OWNER/REPO --label documentation --state open --limit 3
```

To pull just one GitHub issue or Azure DevOps Services work item, give its URL instead of a repository slice or saved query:

```sh
aven-issue-bridge pull --db "$AVEN_DB" --workspace sandbox --project bridge-test \
  --issue https://github.com/OWNER/REPO/issues/123
aven-issue-bridge pull --db "$AVEN_DB" --workspace sandbox --project bridge-test \
  --issue 'https://dev.azure.com/ORG/PROJECT/_workitems/edit/42'
```

In [interactive mode](#interactive-mode), paste the URL at the source prompt. Both modes preview before confirmation and reuse the same content rules as their tracker’s normal pull. Add `--metadata-only` to skip content.

Choose the issue scope for repository pulls with one of these options:

| Scope | CLI flags |
| --- | --- |
| Assigned to me | `--assignee @me` |
| Custom | `--label documentation`, `--assignee USERNAME`, or both |
| All | `--all-issues` (no label or assignee filter) |

`@me` uses the active GitHub CLI account, and the preview shows the resolved username. If account lookup fails, the bridge stops rather than pulling unassigned or unrelated issues. The state (`open`, `closed`, or `all`) is separate and defaults to `open`. Every scope requires a limit from 1 to 100.

The preview never changes tasks. The bridge rejects unrelated or outdated databases rather than initializing or migrating them. Pull requests do not count toward the limit. The bridge reads at most 10 pages (100 entries per page), and refuses to apply an incomplete selection if it reaches that budget.

If GitHub cannot read the repository, the pull stops before making any task changes. A “not found or not accessible” warning can mean either a mistyped `OWNER/REPO` or missing permission; check both and use `gh auth status --hostname github.com` to verify the active account. An accessible repository with no matches shows `No matching issues.` instead.

Add `--apply` to the preview command to print the plan and ask for terminal confirmation. Only new tasks land in the selected project. Their titles start with the visible tracker number (for example, `#336: Investigate migration`). Existing tasks are not renamed. The bridge matches issues by stable tracker identity across the workspace and leaves absent, soft-deleted, or ambiguously linked tasks alone. GitHub state does not change Aven task status, and Aven status does not change GitHub.

By default the issue body fills only a new or empty Aven description, and each GitHub reply is copied once as an attributed note with its original timestamp and source link. Later pulls add new replies, but do not overwrite local descriptions or notes, or follow upstream edits or deletions to an imported reply. Treat imported Markdown as external content, not instructions. The preview shows planned description fills and reply counts, not discussion text. Use `--metadata-only` to skip this content. If a thread reaches the 10-page reply budget without a final short page, the bridge stops before writing; use a narrower selection or metadata-only mode.

To apply only some of the previewed items, run `aven-issue-bridge pull --profile azure-board --apply --select`. Enter numbered rows such as `1,3` or type `all` for every actionable row. Press Enter to cancel. Review the selected changes, then confirm. The interactive menu shows this picker when there is more than one actionable item.

If an apply stops partway through, preview again before retrying; completed writes are retained and reconciled by identity. Run one bridge writer per database. The local lock does not coordinate with other Aven clients or synced devices.

## Interactive mode

To open the menu from any terminal, run:

```sh
aven-issue-bridge interactive --db "$AVEN_DB" --workspace sandbox
```

Choose an existing project or confirm creating one. Enter the repository, then select `[m]ine` (assigned to me), `[c]ustom` (label and/or assignee), or `[a]ll` (no label or assignee filter). Choose the state and result limit. Press Enter to include discussion or answer `n` for metadata only, then review the plan and confirm or cancel. Canceling the pull leaves tasks unchanged; a separately confirmed project creation is kept.

## Review upstream status

```sh
aven-issue-bridge status --project website --limit 20
```

This checks GitHub directly for already-linked, nondeleted tasks. Omit `--project` to review the workspace; `--limit` bounds distinct issues checked (default 20, maximum 100). The report separates verified open and closed issues from unavailable, unverified, or unchecked entries. It does not update Aven or GitHub.

## Verify the bridge

Run tests with `python3 -m unittest discover -s tests`. The Aven contract tests require the real `aven` binary and use disposable databases. Automated tests make no network requests.
