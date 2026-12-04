# Proposal: Select which previewed items to apply

## Why

A saved query or repository filter often returns more items than the operator wants to work on. Today confirmation applies every actionable item in a preview, so applying just a few requires changing the profile or pulling each item by URL.

## What Changes

- Add an optional numbered picker after the preview for GitHub and Azure pulls. Use `--apply --select` in the CLI and offer the picker as an option in the Herdr confirmation flow.
- Let operators choose individual previewed items or all actionable items. An item selection covers all proposed changes for that item, including description or comment fills. Skipped and unchanged rows cannot be selected.
- Show the chosen actions before the final confirmation. No selection, invalid selection, cancel, or loss of the terminal must never turn into apply-all.
- Keep the existing default CLI preview and `--apply` behavior. Keep the existing apply lock, destination and plan checks, and read-only upstream behavior.

## Capabilities

### New Capabilities

- `selective-pull-apply`: Confirm and apply a subset of a previewed pull without changing the saved query or profile.

### Modified Capabilities

None. This adds an optional path over the existing preview/apply contract.

## Impact

The picker is local to the preview and reused by the CLI and Herdr menu. It does not change Aven storage, source filtering, tracker APIs, or the user's config. Per-field selection, saved selection lists, and scheduled applies are out of scope.

## Preview timing baseline

Three read-only previews of the same small Azure profile (one matching item, nine linked Aven tasks) took 3.25–4.14 s; median 3.58 s. Azure CLI/API calls accounted for 3.22 s at the median across four calls. The Aven inventory took 0.28 s, including 0.18 s for nine full task reads. These runs did not reproduce the earlier 22 s preview. This change does not optimize the inventory or add caching.
