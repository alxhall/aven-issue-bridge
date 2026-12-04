# Proposal: Pull a single Azure work item by URL

## Why

One-off work should not require creating or editing a saved Azure Boards query. An operator who already has a link should be able to pull just that item.

## What Changes

- Extend the existing single-issue mode to accept an Azure DevOps Services work-item URL on `dev.azure.com` in the CLI and Herdr menu. Require an explicit Aven destination project and fetch only that work item, without running a saved query.
- Preview and confirm using the same workflow as saved-query pulls. Reuse Azure's stable identity to match previously imported work items even when the Aven destination project differs, and never move the matched task.
- Reuse the Azure description and metadata-only rules. Invalid or inaccessible links and mismatched responses fail without writing tasks or widening the selection.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `single-issue-pull`: Extend the existing single-issue workflow to Azure Boards.

## Impact

Build after [Azure description import](../import-azure-descriptions/proposal.md). The baseline [single-issue pull](../streamline-issue-pulls/proposal.md) is implemented but not yet archived; archive it before this delta. GitHub URLs and saved profiles remain compatible. Azure DevOps Server, comments, attachments, and write-back are out of scope.
