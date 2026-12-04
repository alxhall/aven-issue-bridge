# Proposal

## Why

Pi agents working in Herdr need a local working set from the team backlog without turning GitHub Issues into a log of agent activity. Adopt [Bugwarrior’s pull model](https://bugwarrior.readthedocs.io/en/latest/), but do not interpret absence from a selected slice as completion.

## What Changes

- Add a manual, bounded GitHub Issues pull. Require an explicit Aven workspace and project for new tasks; let the operator choose an existing project or explicitly create one before previewing the pull. Show the destination and proposed actions before applying. Use Aven CLI operations, not the database-replacing import command.
- Provide a standalone CLI and a simple terminal interface launchable from Herdr. Both offer the same issue selection: assigned to me, custom filters, or all. All modes keep the issue state and result limit. A thin Herdr launcher or plugin is an option, not a dependency of the CLI.
- Use a tracker-issued issue ID scoped by provider and host as the match key. Store the browse URL separately so it can change without creating a new task. Reconcile across the workspace, not just the destination project or the open task list.
- Seed new tasks in the inbox from the issue title. On later pulls, refresh bridge-owned metadata (browse URL, source title, and last observed GitHub state) without changing local titles or triage.
- By default, copy the issue body into a new or empty Aven description and append GitHub replies as attributed notes, once per reply ID. Preserve nonempty Aven descriptions and existing notes. Both entry points offer a metadata-only option.
- Keep progress and handoffs in Aven. A fresh Pi session starts from `aven context`; any team-facing update is a short, separate draft for human review. The bridge has no GitHub write path.

## Capabilities

### New Capabilities

- `tracker-issue-pull`: Pull a selected tracker slice into Aven as a durable local working set and use it to resume work without posting local logs upstream.

### Modified Capabilities

None.

## Impact

The first proof of concept uses one explicit GitHub.com repository and a small filtered query, a disposable Aven database with an explicitly selected project, and a fresh Pi session. Verify that the same pull can be previewed and confirmed from a Herdr terminal pane and run independently from the CLI. No changes to Aven storage, Herdr/Pi delegation, or the OpenSpec workflow. Scheduling, cross-workspace deduplication, and tracker write-back are outside this change.

Azure Boards remains a candidate, not a dependency. A future reader could run a [flat WIQL query](https://learn.microsoft.com/en-us/rest/api/azure/devops/wit/wiql/query-by-wiql) and [batch-read work items](https://learn.microsoft.com/en-us/rest/api/azure/devops/wit/work-items/get-work-items-batch), then supply the same identity, browse URL, title, and observed state fields. Validate organization-scoped identity and user-facing links before adding that adapter; Azure custom states should remain source data, not Aven status mappings.

## Review Questions

- Is metadata-only refresh the right default, including leaving the Aven title editable after creation?
- This worktree has no GitHub remote. Is a small public, non-security GitHub Issues slice acceptable for the live proof in a disposable Aven database, or should it use a team-designated repository and filter?
