# Proposal: Streamline issue pulls

## Why

The bridge works for a filtered slice, but recurring pulls still require repeating the same choices, and pulling one known ticket requires constructing a filter. Operators also need a way to distinguish a linked issue that is explicitly closed upstream from one that simply disappeared from a filtered result.

## What Changes

- **Named pull profiles.** Save a repository, Aven destination project, issue filters, limit, and discussion preference in the existing user-level TOML config. Select a profile explicitly with `aven-issue-bridge pull --profile website-mine` or choose one from the Herdr menu. A profile selects inputs, not permission to write: preview shows the effective settings and destination, and applying still requires confirmation. Existing configs and ad hoc pulls keep working.
- **Pull one issue by URL.** Accept a GitHub.com issue URL in the CLI or Herdr menu and preview exactly that issue, without applying repository-slice filters. Still require an explicit destination project and apply confirmation. Reuse identity matching, discussion settings, and local-content preservation. Reject unsupported URLs and pull requests rather than fetching a broader slice.
- **Review upstream status.** Add a read-only report for GitHub issues already linked in the selected Aven workspace, with project scoping to narrow the review. Check each selected issue directly, report explicitly observed closures separately from still-open issues and unavailable or unverified results, and show the source links. Do not change Aven statuses or metadata, even when GitHub confirms closure.

## Capabilities

### New Capabilities

| Capability | Responsibility | Depends on |
| --- | --- | --- |
| `issue-pull-profiles` | Reuse named selections in the CLI and Herdr without bypassing preview. | `tracker-issue-pull` |
| `single-issue-pull` | Preview and pull one explicit GitHub issue by URL. | `tracker-issue-pull` |
| `linked-issue-status-review` | Check and report upstream state for already-linked issues without writes. | `tracker-issue-pull` |

Suggested build order: profiles, single-issue pull, then status review. None of the three requires another follow-up capability to ship.

### Modified Capabilities

None. These are additive entry points that reuse the existing pull contract.

## Impact

The baseline is the implemented but unarchived [`pull-github-issues`](../pull-github-issues/proposal.md) change. Keep it separate and archive it before this follow-up is archived. This change affects the bridge CLI, Herdr menu, user-level TOML config, documentation, and tests. It does not add GitHub writes, scheduled pulls, automatic local status changes, or new Aven storage requirements.
