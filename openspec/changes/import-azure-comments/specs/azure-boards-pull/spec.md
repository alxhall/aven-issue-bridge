# Azure Boards Pull Delta

## MODIFIED Requirements

### Requirement: Keep Azure metadata-only pulls available
An Azure profile with `metadata_only = true` or a direct URL pull with metadata-only selected SHALL skip requesting, previewing, and applying descriptions and comments. Azure attachments MUST NOT be fetched or imported in either mode.

#### Scenario: Preview a metadata-only profile
- **WHEN** the operator selects an Azure profile configured for metadata only
- **THEN** the preview shows that mode and proposes no description or note changes
- **AND** the bridge does not request comments

## ADDED Requirements

### Requirement: Preview Azure discussion imports
Azure saved-query and direct-URL pulls SHALL read nondeleted comments for selected work items by default, using bounded, read-only pagination. The preview SHALL show the number of new notes planned for each item without printing comment bodies. If required responses cannot be validated or the page limit is exceeded, the bridge SHALL stop before writing tasks.

#### Scenario: Preview and apply selected comments
- **WHEN** a pull finds one or more eligible work items with new Azure comments
- **THEN** the preview lists the new comment counts for those items
- **AND** only items included in a confirmed apply can receive notes

#### Scenario: A comment read is incomplete
- **WHEN** a required comment request fails or returns invalid data, or pagination reaches its limit before the last page
- **THEN** the bridge reports the failure and makes no task changes
- **AND** the operator can retry in metadata-only mode if they only need task metadata

### Requirement: Append each Azure comment once as an attributed note
The bridge SHALL append each new comment as an Aven note marked as external content, with its author, original timestamp, and a source link. It SHALL use stable comment identity scoped to the owning Azure work item. The bridge MUST NOT run imported content, render HTML, or fetch embedded resources. Existing notes MUST NOT be edited or deleted by the bridge.

#### Scenario: Import readable discussion
- **WHEN** an operator confirms a pull with new Azure comments
- **THEN** the bridge appends readable snapshots with attribution and a link to the comment when available, otherwise to the work item
- **AND** it preserves existing local descriptions and notes under the normal pull rules

#### Scenario: Repeat a pull or retry a partial apply
- **WHEN** a selected Azure work item is pulled again after one or more comments have already been imported
- **THEN** the bridge appends only comments not previously imported to that task
- **AND** it does not rewrite or remove a snapshot if the original comment was edited or deleted
