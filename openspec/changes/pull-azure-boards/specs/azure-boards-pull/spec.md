# Azure Boards Pull

## Purpose

Bring a bounded slice of Azure Boards work items into Aven while keeping Azure Boards authoritative for team status and preserving local task memory.

## ADDED Requirements

### Requirement: Select a bounded Azure Boards query
The bridge SHALL support a named profile for an explicit Azure DevOps Services organization, Azure project, saved flat query ID, Aven destination project, and result limit from 1 to 100. The CLI and Herdr menu SHALL allow explicit selection of that profile. The bridge MUST bound the query at the source and read details only for the selected IDs.

#### Scenario: Preview a saved query
- **WHEN** the operator selects an Azure Boards profile for a saved flat query with a limit of 10
- **THEN** the preview identifies the Azure organization, project, query, limit, and effective Aven destination
- **AND** it shows proposed actions for at most 10 distinct work items without changing Azure Boards or Aven tasks

#### Scenario: Invalid or inaccessible source
- **WHEN** Azure CLI sign-in is unavailable, the organization or query cannot be accessed, the query is not flat, or required results cannot be validated
- **THEN** the bridge reports the problem without leaking credentials or raw upstream diagnostics
- **AND** it does not write tasks or fall back to a different source

### Requirement: Reconcile Azure work items by stable identity
The bridge SHALL match work items by Azure provider, stable organization identity, and work item ID across the selected Aven workspace. It SHALL store the Azure browser URL and exact observed state separately. It MUST NOT infer completion or deletion from a missing query result or change Aven status from the Azure state.

#### Scenario: Seed the title with the work item ID
- **WHEN** a work item with no matching task is previewed and then imported
- **THEN** the preview and new task title use `#<work item ID>: <title>` (for example, `#336: Investigate migration`)

#### Scenario: Repeat a confirmed pull
- **WHEN** the same work item is selected again, even if its browser URL changes
- **THEN** the bridge matches the original task and refreshes only changed tracker metadata
- **AND** it preserves local title, description, project, notes, and triage

#### Scenario: Organization identities differ
- **WHEN** two organizations return the same numeric work item ID
- **THEN** the bridge treats them as different work items

#### Scenario: A work item falls out of the query
- **WHEN** a previously imported work item is absent from a later result
- **THEN** its Aven task stays unchanged

### Requirement: Keep Azure pulls manual and read-only upstream
The first Azure Boards pull SHALL import metadata only. It SHALL use the existing Aven preview and confirmation flow and mutate Aven tasks only after explicit confirmation. The bridge MUST NOT create, update, or delete Azure Boards items, queries, or comments. GitHub commands MUST continue to work without Azure CLI installed.

#### Scenario: Apply or cancel a preview
- **WHEN** the operator previews an Azure pull and either confirms or cancels it
- **THEN** only a confirmed pull can create or refresh Aven tasks
- **AND** neither outcome writes to Azure Boards
