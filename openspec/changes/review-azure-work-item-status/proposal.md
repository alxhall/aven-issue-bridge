## Why

Aven users can check which linked GitHub issues are open or closed without touching local tasks, but must open Azure Boards to check linked work items. The same read-only report should work for both trackers.

## What Changes

- Extend `status` to check linked Azure Boards work items directly and show their actual workflow states.
- Keep one project scope and one limit on distinct links across the two providers. Report failed, invalid, and unchecked entries separately.
- Do not use saved queries, fetch discussion, or modify Aven or either tracker.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `linked-issue-status-review`: Report verified work item states from Azure Boards alongside GitHub results.

## Impact

No new options or configuration. Uses Azure CLI only when checking Azure links. Archive the existing [status baseline](../streamline-issue-pulls/proposal.md) before this delta.
