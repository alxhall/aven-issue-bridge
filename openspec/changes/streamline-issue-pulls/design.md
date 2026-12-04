# Design

## Context

The existing bridge uses one executable Python script, user-level TOML settings, a bounded GitHub REST reader, and a shared Aven preview/apply flow. Extend those surfaces without changing its installation, task storage, or one-way ownership rules.

## Decisions

- **Saved profiles:** Add a `[profiles.NAME]` table to the existing config. Require `repo`, `project`, `state`, `limit`, and `metadata_only`, plus an explicit selection via `all_issues = true` or one or both of `label` and `assignee`. Validate the selected profile without applying any other profile. Allow only routing flags and `--apply` alongside `pull --profile NAME`. In Herdr, add a profile picker before committing to the ad hoc flow. No config editing or auto-selected profile.
- **Single issue:** Add `pull --issue URL --project KEY` and accept an issue URL at the menu's source prompt. Validate the HTTPS GitHub.com issue locator before building an argument-vector GET to the repository issue endpoint, reject pull requests, and ensure GitHub resolves to the selected issue path. Use the returned stable ID and the same discussion reader and pull safety checks. Do not combine a URL with slice flags or a profile.
- **Status:** Add `status [--project KEY] [--limit N]`, defaulting to a maximum of 20 distinct linked identities and accepting 1–100. Read Aven's existing inventory, excluding deleted tasks, group by stored GitHub identity, and use a direct metadata-only issue lookup for each selected identity. Compare the returned ID; report closed, open, unavailable/unverified, and unchecked separately. Do not fetch discussion or enter the apply path. Show when limits leave issues unchecked.

For direct GitHub lookups use the [Get an issue endpoint](https://docs.github.com/en/rest/issues/issues#get-an-issue), not a repository search. Validate stored URLs just as CLI inputs; never use raw URLs as command targets. Failed reads are not evidence of closure.

## Rollout and verification

Existing configs and ad hoc commands remain valid. No migration, additional dependencies or change to Herdr is required. Test with stubbed GitHub responses and disposable real Aven databases; keep the installed copy and personal config unchanged. Archive the baseline first if archiving either change later.
