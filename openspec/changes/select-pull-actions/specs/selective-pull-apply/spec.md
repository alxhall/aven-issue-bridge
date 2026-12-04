# Selective Pull Apply

## Purpose

Let operators apply only the work items they choose from a preview without changing saved profiles, filters, or the upstream tracker.

## ADDED Requirements

### Requirement: Select actionable items from the current preview
For GitHub and Azure pulls, the CLI SHALL offer an opt-in picker with `--apply --select`, and the Herdr menu SHALL offer a picker after preview. Operators SHALL be able to choose individual numbered items or all actionable items. Skipped and unchanged items MUST NOT be selectable. Selecting an item includes all proposed changes for that item.

#### Scenario: Choose two items from a profile pull
- **WHEN** a pull previews three actionable items and the operator selects items 1 and 3
- **THEN** the bridge shows the exact two selected actions for confirmation
- **AND** after confirmation only those items can change in Aven

#### Scenario: Invalid, empty, or canceled selection
- **WHEN** the selection is invalid or empty, the operator cancels or declines confirmation, or the selection prompt cannot read interactive input
- **THEN** the bridge makes no task changes unless the operator subsequently makes and confirms a valid selection
- **AND** it never treats the absence of a valid selection as apply-all

### Requirement: Keep the existing apply safeguards and defaults
The bridge SHALL bind selected actions to the displayed preview, verify the destination and recheck the plan before any write, and require explicit terminal confirmation. Existing CLI commands SHALL still preview without `--apply` and confirm all actionable items with `--apply` alone. The bridge MUST NOT write upstream.

#### Scenario: A selected action changes after preview
- **WHEN** the destination or a selected action changes between preview and apply
- **THEN** the bridge stops without writing and requires a fresh preview

#### Scenario: Preview without apply
- **WHEN** the operator runs a pull without `--apply` in the CLI
- **THEN** the bridge cannot make task changes
- **AND** `--select` by itself does not authorize an apply
