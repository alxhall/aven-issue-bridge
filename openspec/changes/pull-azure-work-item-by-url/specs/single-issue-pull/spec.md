# Single Issue Pull Delta

## MODIFIED Requirements

### Requirement: Select exactly one issue by URL
The CLI and Herdr menu SHALL accept a GitHub.com issue URL or a `dev.azure.com` Azure Boards work-item URL as a separate pull mode. The bridge SHALL fetch exactly that item without applying repository-slice filters or running an Azure saved query. It SHALL reject unsupported URLs, pull requests, conflicting selection inputs, and responses outside the selected source.

#### Scenario: Preview a known issue
- **WHEN** an operator enters a supported issue or work-item URL and selects an existing destination project
- **THEN** the bridge previews only the linked item against that project
- **AND** it shows whether it would create, refresh, update, skip, or leave the local task unchanged

#### Scenario: Issue cannot be pulled
- **WHEN** the URL is unsupported, identifies a pull request, or the item cannot be read or verified
- **THEN** the bridge reports the problem and does not query a broader slice or write tasks

### Requirement: Preserve the existing pull safeguards
A single-item pull SHALL use the corresponding tracker's identity, content import policy, and workspace-wide reconciliation rules. A CLI pull SHALL preview by default, and neither interface SHALL write tasks without explicit confirmation after preview.

#### Scenario: Apply after an earlier filtered pull
- **WHEN** an operator confirms a direct pull of an item previously imported through a filtered pull
- **THEN** the bridge matches the original Aven task and preserves its project, triage, description, and notes under the existing pull rules
- **AND** it does not create a second task for that item

#### Scenario: Use Azure content rules for the URL pull
- **WHEN** an operator previews an Azure work item by URL
- **THEN** the same empty-description fill rules used for saved-query pulls apply
- **AND** the operator can opt for metadata only without importing or fetching comments or attachments
