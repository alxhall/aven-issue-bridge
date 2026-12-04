# Linked Issue Status Review Delta

## MODIFIED Requirements

### Requirement: Review linked issues within an explicit scope
The bridge SHALL offer a read-only status report for nondeleted Aven tasks linked to GitHub issues or Azure Boards work items in the selected workspace. The operator SHALL be able to restrict the report to a project and bound the combined number of distinct tracker identities checked.

#### Scenario: Check a mixed project
- **WHEN** the selected scope contains both GitHub and Azure links
- **THEN** the report checks identities directly with the corresponding tracker and gives each checked identity one result with its linked task references
- **AND** entries beyond the combined limit are reported as unchecked

### Requirement: Verify closure without updating Aven
The bridge SHALL check the linked tracker directly and verify the returned identity before showing a state. For Azure, it SHALL display the actual Azure workflow state rather than a guessed Open or Closed classification. Reads SHALL NOT use saved queries or fetch descriptions, comments, or replies. Neither Aven nor the trackers are modified.

#### Scenario: Verify closure without updating Aven
- **WHEN** GitHub returns a closed issue matching the stored identity of an active Aven task
- **THEN** the report marks the upstream issue as closed and leaves the local task status, metadata, and notes unchanged

#### Scenario: Verify an Azure work item state
- **WHEN** Azure returns a work item matching the stored organization collection and work item ID
- **THEN** the report displays its exact workflow state and leaves the local task unchanged

#### Scenario: Cannot verify the link
- **WHEN** a link is missing or invalid, a tracker denies or fails the request, or the result does not match the stored identity
- **THEN** the report identifies that entry as unavailable or unverified, not closed
- **AND** any verified results remain distinguishable from unchecked entries
