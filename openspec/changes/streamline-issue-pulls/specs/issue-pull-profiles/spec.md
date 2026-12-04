# Issue Pull Profiles

## Purpose

Let operators repeat a bounded GitHub pull without re-entering its repository, filters, and Aven destination each time.

## ADDED Requirements

### Requirement: Select a saved pull explicitly
The bridge SHALL let operators define named pull profiles in the existing user-level configuration and select one explicitly in the CLI or Herdr menu. A profile SHALL specify the repository, destination project, issue selection, state, result limit, and discussion preference. Database and workspace routing SHALL follow the existing configuration and flag precedence.

#### Scenario: Select a saved profile
- **WHEN** an operator selects a named profile in the CLI or Herdr menu
- **THEN** the bridge previews the saved selection against the effective database, workspace, and project
- **AND** it displays the repository, filters, state, limit, and discussion preference before any task writes

#### Scenario: Profile is unknown, invalid, or mixed with ad hoc selection
- **WHEN** the requested profile is missing, invalid, points to a missing destination project, or is combined with ad hoc source, project, or filter inputs
- **THEN** the bridge reports the problem and does not fall back to another selection, create a project, or write tasks

#### Scenario: Continue using existing config
- **WHEN** an operator does not select a profile
- **THEN** existing configs and ad hoc commands continue to work without profile defaults being applied

### Requirement: Keep profile execution manual
Selecting a profile SHALL NOT authorize task writes. CLI profile pulls SHALL preview by default and require explicit apply plus terminal confirmation to write. Herdr profile pulls SHALL show the preview before asking for confirmation.

#### Scenario: Preview or cancel a recurring pull
- **WHEN** the operator runs a profile as a CLI preview or declines confirmation after preview
- **THEN** the bridge makes no task changes and does not modify the saved profile
