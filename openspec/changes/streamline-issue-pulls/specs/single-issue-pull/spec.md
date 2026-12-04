# Single Issue Pull

## Purpose

Let operators bring one known GitHub issue and its discussion into Aven without constructing a filter that matches the ticket.

## ADDED Requirements

### Requirement: Select exactly one issue by URL
The CLI and Herdr menu SHALL accept a GitHub.com issue URL as a separate pull mode. The bridge SHALL fetch exactly that issue without applying repository-slice filters. It SHALL reject unsupported URLs, pull requests, and conflicting selection inputs rather than widening the query.

#### Scenario: Preview a known issue
- **WHEN** an operator enters a GitHub.com issue URL and selects an existing destination project
- **THEN** the bridge previews only the linked issue against that project
- **AND** it shows whether it would create, refresh, update, skip, or leave the local task unchanged

#### Scenario: Issue cannot be pulled
- **WHEN** the URL is unsupported, identifies a pull request, or the issue cannot be read
- **THEN** the bridge reports the problem and does not query a repository slice or write tasks

### Requirement: Preserve the existing pull safeguards
A single-issue pull SHALL use the existing tracker identity, content import policy, and workspace-wide reconciliation rules. A CLI pull SHALL preview by default, and neither interface SHALL write tasks without explicit confirmation after preview.

#### Scenario: Apply after an earlier filtered pull
- **WHEN** an operator confirms a direct pull of an issue previously imported through a filtered pull
- **THEN** the bridge matches the original Aven task and preserves its project, triage, description, and notes under the existing pull rules
- **AND** it does not create a second task for that issue
