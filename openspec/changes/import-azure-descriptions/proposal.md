# Proposal: Import Azure Boards descriptions

## Why

Azure pulls create useful links but leave the Aven description empty. Bringing over the work item description lets operators see the context in Aven without opening Azure Boards.

## What Changes

- Read `System.Description` for selected Azure work items and convert rich-text HTML to readable text without rendering it or fetching embedded resources.
- Include descriptions by default when pulling an Azure profile. Allow `metadata_only = true` to keep the current behavior without requesting descriptions.
- Preview description fills before writing. A confirmed pull sets the description on a new task or backfills an empty one, without replacing existing local text or overwriting a concurrent edit. Existing task titles, notes, triage, and tracker identities stay intact.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `azure-boards-pull`: Add safe description import to existing saved-query pulls.

## Impact

Build this before [single-item Azure URL pulls](../pull-azure-work-item-by-url/proposal.md), which can reuse the same content rules. The baseline [Azure Boards pull](../pull-azure-boards/proposal.md) is implemented but not yet archived; archive it before this delta. Azure comments, attachments, work-item status review, and write-back are out of scope. GitHub behavior is unchanged.
