# Tracker Issue Pull

## Purpose

Bring a selected slice of a shared backlog into Aven so Pi agents can resume work using local task memory without moving team coordination off the tracker.

## ADDED Requirements

### Requirement: Preview and pull a bounded issue slice
The bridge SHALL support a manual pull from one explicitly selected GitHub.com repository with an issue selection and a result limit of 1–100. It SHALL show which tasks it would create, refresh, skip, or leave unchanged without writing by default. Applying a pull SHALL require explicit opt-in and use only Aven task commands for task writes.

#### Scenario: Preview a selected backlog slice
- **WHEN** an operator previews a repository query for open issues with a selected label and a result limit
- **THEN** the bridge shows the destination and proposed actions for at most that many matching issues, excluding pull requests
- **AND** it makes no local or remote writes

#### Scenario: Fetch or validation fails
- **WHEN** the tracker request fails or the selected issue data cannot be validated
- **THEN** the bridge reports an error before making any Aven task changes

#### Scenario: Repository is missing or inaccessible
- **WHEN** GitHub rejects the issue read because the repository cannot be found or accessed
- **THEN** the bridge tells the operator to check the repository name and read access, without echoing raw GitHub diagnostics
- **AND** it makes no Aven task changes and does not report an empty selection

### Requirement: Choose which issues to pull
The CLI and Herdr menu SHALL offer three choices: issues assigned to the active GitHub CLI account, issues matching a custom label and/or assignee, or all issues without a label or assignee restriction. Each choice SHALL honor the selected state (open, closed, or both) and result limit. The preview SHALL show the effective selection.

#### Scenario: Pull issues assigned to me
- **WHEN** the operator selects assigned to me
- **THEN** only issues assigned to the authenticated GitHub CLI account are eligible
- **AND** the preview shows the resolved login

#### Scenario: Active account cannot be resolved
- **WHEN** the operator selects assigned to me and the GitHub CLI account cannot be determined
- **THEN** the bridge shows an authentication hint and stops without broadening the selection or changing tasks

#### Scenario: Combine custom filters
- **WHEN** the operator selects a label, an assignee login, and open state
- **THEN** only issues matching all three criteria are eligible
- **AND** existing label-only CLI commands keep working

#### Scenario: Pull all up to the limit
- **WHEN** the operator selects all issues, both states, and a limit of 10
- **THEN** up to 10 open or closed issues from the repository are eligible regardless of labels or assignees
- **AND** pull requests are excluded and changing the selection leaves unobserved Aven tasks untouched

### Requirement: Select a destination project before pulling
The operator SHALL supply an Aven workspace through command-line options or user configuration and explicitly select a project for new tasks. The bridge SHALL offer a separate, explicit project creation action via the Aven CLI before preview or apply. It SHALL NOT infer the project from the working directory, create one implicitly, or move matched tasks into the destination project.

#### Scenario: Create and select a project
- **WHEN** the operator confirms creation of a new project in the selected workspace
- **THEN** the bridge makes that project available as an explicit destination and shows it in the pull preview
- **AND** an approved pull creates new tasks in that project only

#### Scenario: Destination is missing or invalid
- **WHEN** the workspace or project is not specified, or the specified project does not exist in that workspace
- **THEN** the pull does not change any tasks or fall back to another project

### Requirement: Save Aven destination defaults
The CLI and Herdr menu SHALL accept a database path and workspace from a user-level configuration file. Explicit flags SHALL override the matching configured values. The bridge MUST NOT discover defaults in the current repository or fall back to another Aven destination.

#### Scenario: Use the saved route from a different directory
- **WHEN** the user has configured a database and workspace and launches the bridge without either flag
- **THEN** the bridge uses the saved values regardless of the working directory
- **AND** the user still explicitly selects a destination project before pulling

#### Scenario: Read current or legacy config
- **WHEN** a command needs user configuration
- **THEN** the bridge uses `aven-issue-bridge/config.toml` under the user config root if present, or falls back to `aven-importer/config.toml` if the preferred file is absent
- **AND** it does not merge the files or fall back from invalid preferred settings

#### Scenario: Override the configured route
- **WHEN** the user supplies either route flag
- **THEN** it overrides that setting without changing the file
- **AND** supplying both flags allows the command to run without reading the file

#### Scenario: Route is missing or configuration is invalid
- **WHEN** the effective route is incomplete or the configuration file used to resolve it is invalid
- **THEN** the bridge reports how to correct the route before accessing Aven or GitHub

### Requirement: Run standalone or inside Herdr
The bridge SHALL offer a standalone CLI and a simple interactive terminal interface launchable from Herdr. The terminal interface SHALL let the operator enter the source and filter, select or create a project in the target workspace, preview the plan, and confirm or cancel the pull. Both entry points SHALL use the same pull rules without changing Herdr/Pi delegation.

#### Scenario: Preview and confirm in Herdr
- **WHEN** an operator launches the bridge in Herdr and supplies a source, issue selection, state, result limit, and destination
- **THEN** the terminal interface shows the destination and proposed actions before allowing task changes
- **AND** canceling makes no task changes

#### Scenario: Run without Herdr or Pi
- **WHEN** an operator uses the standalone CLI with the same issue selection and destination outside Herdr and Pi
- **THEN** it can preview and apply the same pull without a Herdr plugin, session, or agent

#### Scenario: Database cannot be used without migration
- **WHEN** the selected database is unrelated or does not have the current Aven schema
- **THEN** the bridge rejects it without initializing or migrating it

#### Scenario: Destination changes after preview
- **WHEN** the selected database, workspace, or project changes identity between preview and confirmation, even if the key is reused
- **THEN** the bridge aborts before any task write and requires a new preview

### Requirement: Match issues by stable tracker identity
The bridge SHALL store a provider- and host-scoped issue ID and a separate browse URL in Aven metadata. It SHALL match the ID across the destination workspace regardless of project, local status, or availability. A first matchless observation SHALL create one inbox task with the visible issue number followed by the issue title.

#### Scenario: Seed the title with the visible issue number
- **WHEN** an issue with no matching task is previewed and then imported
- **THEN** the preview and new task title use `#<issue number>: <title>` (for example, `#57: Investigate migration`), not the global tracker ID

#### Scenario: Re-pull after local triage or a URL change
- **WHEN** the same issue identity appears again with a different URL and its Aven task is now deferred, done, or in a different project in the same workspace
- **THEN** the bridge matches the original task by ID and refreshes its browse URL without creating another task or moving it between projects

#### Scenario: A matching task was soft-deleted
- **WHEN** an observed issue matches a soft-deleted task
- **THEN** the bridge reports it as skipped and neither restores nor replaces it

#### Scenario: Multiple tasks claim one issue
- **WHEN** more than one task in the workspace claims an observed identity
- **THEN** the bridge reports the ambiguity and does not create, edit, merge, or delete any task for that identity

### Requirement: Preserve Aven-owned task data
A pull SHALL refresh the matched task's tracker URL, source title, and last observed tracker state without changing local triage or overwriting local content. A pull MAY fill an empty description or append a new attributed GitHub reply only as defined below.

#### Scenario: Repeat the same pull after a local handoff
- **WHEN** two successful pulls include the same issue and a user retitles, reprioritizes, and appends a handoff note to its task between pulls
- **THEN** the second pull leaves the same task ID, local title, priority, and note unchanged
- **AND** if neither tracker metadata nor eligible issue content changed, no task edit is made

#### Scenario: Observe an explicitly closed issue
- **WHEN** a query includes a closed issue linked to an active Aven task
- **THEN** the bridge records the observed closed state in metadata without changing the local task status

### Requirement: Include issue content by default
The CLI and Herdr menu SHALL include GitHub issue bodies and replies by default and offer a metadata-only option. The preview SHALL show description fills and new reply counts without dumping discussion text. If requested content cannot be fetched or safely validated, the pull SHALL stop before making any task writes.

#### Scenario: Metadata-only pull
- **WHEN** the operator disables content import for a pull
- **THEN** the bridge does not fetch replies or write descriptions or notes
- **AND** existing imported content remains untouched

### Requirement: Fill only empty Aven descriptions
The bridge SHALL use the GitHub issue body, not the first reply, to seed a new task description or fill an empty description on an existing linked task. It SHALL preserve nonempty descriptions and guard a fill against concurrent edits.

#### Scenario: Backfill an issue that was already pulled
- **WHEN** content import is enabled and a selected linked task with an empty description has a nonempty issue body upstream
- **THEN** the preview proposes filling the description with that body
- **AND** if someone adds local text before the write, the bridge leaves it untouched

#### Scenario: Issue body is absent or local text exists
- **WHEN** the issue body is empty or the matching Aven task already has a nonempty description
- **THEN** the bridge does not write the description, even if the existing text was originally imported

### Requirement: Append GitHub reply snapshots once
The bridge SHALL append each imported GitHub reply as a distinct note labeled as external content, with author attribution, time, and a source link. It SHALL deduplicate by stable GitHub reply ID per task. The bridge MUST NOT overwrite or remove existing notes when upstream replies are edited or deleted.

#### Scenario: Pull the same discussion after a partial write
- **WHEN** an operator repeats a pull after some, but not all, of the selected task's replies were written
- **THEN** the bridge keeps those snapshots and appends only the not-yet-imported replies
- **AND** it preserves local handoff notes

#### Scenario: A reply changes or disappears upstream
- **WHEN** a reply already imported as a note is edited or deleted on GitHub
- **THEN** its original snapshot stays unchanged and no new note is written for that reply ID

### Requirement: Leave unobserved tasks untouched
A pull SHALL NOT treat absence from a result as evidence of closure or deletion and SHALL NOT change unobserved tasks.

#### Scenario: Issue falls outside a filtered slice
- **WHEN** an earlier issue is absent from a later result due to a different filter, lost access, or the result limit
- **THEN** its Aven task keeps its prior metadata and local state, including notes and status

### Requirement: Resume from durable local context
The handoff workflow SHALL use Aven notes for progress, changes, checks or attempts, blockers or decisions, and the next step. A fresh Pi session SHALL be able to start from `aven context` for the imported task without the previous chat.

#### Scenario: Resume after the two-pull proof
- **WHEN** a fresh Pi session is given the imported task reference after the second pull
- **THEN** it retrieves the handoff through `aven context` and identifies the shared issue, what was verified, and what to do next without reading a previous session transcript

### Requirement: Keep team updates human-reviewed
GitHub Issues SHALL remain the source of team status. The bridge MUST NOT write to GitHub. A milestone draft for human review SHALL be separate from raw Aven notes and exclude local refs; it includes shareable PR or spec links, blockers, and decisions needed when applicable.

#### Scenario: Draft an update without posting
- **WHEN** Pi resumes work from a local handoff and is asked for a team update
- **THEN** Pi produces a short, unposted draft without raw logs or local task refs
- **AND** neither drafting nor marking the Aven task done posts to or closes the GitHub issue
