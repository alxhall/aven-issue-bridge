# Linked Issue Status Review

## Purpose

Let operators see which linked GitHub issues are closed upstream without changing their local Aven workflow or guessing from a filtered pull.

## ADDED Requirements

### Requirement: Review linked issues within an explicit scope
The bridge SHALL offer a read-only status report for nondeleted Aven tasks linked to GitHub issues in the selected workspace. The operator SHALL be able to restrict the report to a project and bound the number of distinct issues checked. The report SHALL show the effective scope and identify when some issues were not checked.

#### Scenario: Review one project
- **WHEN** the operator requests status review for a named project in the selected workspace
- **THEN** the report only considers nondeleted tasks with GitHub issue links in that project
- **AND** it shows the source links and does not modify Aven or GitHub

### Requirement: Report only verified upstream state
The bridge SHALL check each selected issue directly and verify that the returned GitHub issue matches the stored tracker identity. It SHALL distinguish verified open and closed issues from unavailable or unverified results. It MUST NOT infer closure from a failed lookup, a stale link, or absence from a filtered pull.

#### Scenario: Verify closure without updating Aven
- **WHEN** GitHub returns a closed issue matching the stored identity of an active Aven task
- **THEN** the report marks the upstream issue as closed and leaves the local task status, metadata, and notes unchanged

#### Scenario: Cannot verify the issue
- **WHEN** a link is missing or invalid, GitHub denies or fails the request, or the result does not match the stored identity
- **THEN** the report identifies that entry as unavailable or unverified, not closed
- **AND** any verified results remain distinguishable from unchecked entries
