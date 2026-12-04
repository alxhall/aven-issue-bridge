# Azure Boards Pull Delta

## MODIFIED Requirements

### Requirement: Reconcile Azure work items by stable identity
The bridge SHALL match work items by Azure provider, stable organization identity, and work item ID across the selected Aven workspace. It SHALL store the Azure browser URL and exact observed state separately. It MUST NOT infer completion or deletion from a missing query result or change Aven status from the Azure state.

#### Scenario: Seed the title with the work item ID
- **WHEN** a work item with no matching task is previewed and then imported
- **THEN** the preview and new task title use `#<work item ID>: <title>` (for example, `#336: Investigate migration`)

#### Scenario: Repeat a confirmed pull
- **WHEN** the same work item is selected again, even if its browser URL changes
- **THEN** the bridge matches the original task and refreshes changed tracker metadata
- **AND** it preserves local title, nonempty description, project, notes, and triage
- **AND** it fills an empty description only as defined by the description import requirement

#### Scenario: Organization identities differ
- **WHEN** two organizations return the same numeric work item ID
- **THEN** the bridge treats them as different work items

#### Scenario: A work item falls out of the query
- **WHEN** a previously imported work item is absent from a later result
- **THEN** its Aven task stays unchanged

### Requirement: Keep Azure pulls manual and read-only upstream
The bridge SHALL use the existing Aven preview and confirmation flow and mutate Aven tasks only after explicit confirmation. The bridge MUST NOT create, update, or delete Azure Boards items, queries, or comments. GitHub commands MUST continue to work without Azure CLI installed.

#### Scenario: Apply or cancel a preview
- **WHEN** the operator previews an Azure pull and either confirms or cancels it
- **THEN** only a confirmed pull can create or refresh Aven tasks
- **AND** neither outcome writes to Azure Boards

## ADDED Requirements

### Requirement: Import Azure descriptions without overwriting local text
Azure pulls SHALL read descriptions by default and convert Azure HTML into readable text without rendering it or fetching resources. The preview SHALL identify planned fills without printing the body. The bridge SHALL set a description only for new tasks or tasks with an empty description, guarding backfills against concurrent text changes.

#### Scenario: Create or backfill a description
- **WHEN** an Azure item has a meaningful description and its Aven task is new or has an empty description
- **THEN** the preview proposes a description fill
- **AND** on confirmation, the resulting description preserves readable paragraphs, line breaks, and list items without raw HTML

#### Scenario: Preserve local or previously imported text
- **WHEN** the Aven description is nonempty or is edited locally after preview
- **THEN** the bridge does not replace that text, even if Azure's description changed

#### Scenario: Ignore empty or missing descriptions
- **WHEN** the Azure description is missing, null, or contains no meaningful text
- **THEN** the bridge does not propose or perform a description fill

### Requirement: Keep Azure metadata-only pulls available
An Azure profile with `metadata_only = true` SHALL skip requesting, previewing, and applying descriptions. Azure comments and attachments MUST NOT be fetched or imported in either mode.

#### Scenario: Preview a metadata-only profile
- **WHEN** the operator selects an Azure profile configured for metadata only
- **THEN** the preview shows that mode and proposes no description or note changes
