# Proposal: Import Azure Boards comments

## Why

Useful handoff context often lives in the work item's discussion, not its description. GitHub pulls already carry that context into Aven; Azure pulls should do the same so people and agents can pick up work without reopening the tracker.

## What Changes

- Read discussion for selected Azure work items by default, both from a saved query and a direct URL. Use Azure's [read-only work item comments endpoint](https://learn.microsoft.com/en-us/rest/api/azure/devops/wit/comments/get-comments?view=azure-devops-rest-7.1) with bounded pagination.
- Preview how many new comments each item would add. After confirmation, append each as an attributed, linked Aven note. Repeated pulls and retries do not duplicate notes; upstream edits and deletions do not rewrite previously imported snapshots.
- Keep existing `metadata_only` options as the way to skip descriptions and comments. Never fetch attachments or embedded resources or post back to Azure Boards.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `azure-boards-pull`: Add optional discussion snapshots to the existing pull and apply flow.

## Impact

Works with the current confirmation, selective apply, title, and description safeguards. GitHub behavior, Aven storage, and upstream status review are unchanged. The [Azure Boards baseline](../pull-azure-boards/proposal.md) and [description delta](../import-azure-descriptions/proposal.md) must be archived before this delta.
