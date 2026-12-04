# Tasks

## 1. Preview from the standalone CLI

- [x] 1.1 Build destination selection and project list/create commands in `bridge.py`. Verify with `python3 -m unittest discover -s tests`: a disposable real Aven database with two projects, deferred and terminal tasks, and a soft-deleted task yields a complete workspace inventory; invalid routing and an unconfirmed project create do not mutate tasks.
- [x] 1.2 Build the GitHub reader and preview against an existing project. Verify with the same test command using a stub `gh`: every request is GET, label and state are scoped to the explicit repository, paging excludes PRs and respects the issue limit, malformed or incomplete reads fail without writes, and zero matching issues produces an empty preview. Document prerequisites and preview usage in `README.md`.

## 2. Apply through the shared pull code

- [x] 2.1 Add explicit confirmation, the apply lock, and Aven task writes. In the disposable database, verify that two identical pulls keep one task per ID and preserve edits to local title, description, triage, unrelated metadata, and notes; verify that a URL or state change refreshes only metadata without moving the task. Test soft-deleted and ambiguous identities, missing results, preview drift, and retry after a partial failure. Document apply and rerun behavior in `README.md`.

Checkpoint: preview and apply work outside Herdr; the real Aven contract and isolated tests pass before adding the menu.

## 3. Run the terminal interface from Herdr

- [x] 3.1 Add the interactive menu over the shared code. Verify project selection and the separate project creation confirmation, source and filter entry, preview, cancel without task writes, and confirmed apply with the same behavior as standalone. Document and smoke-test launching the menu in a Herdr pane; do not install a plugin or change delegation settings.

## 4. Verify the live handoff

- [x] 4.1 In a disposable Aven database, apply the same small, approved GitHub query twice across the CLI and Herdr entry points. Between pulls edit local status/priority and add a handoff with what changed, checks run, blockers, and the next step. Verify the second pull retains the Aven IDs, does not increase cardinality or overwrite the handoff, and that a narrowed preview does not propose changing unobserved tasks.
  - Live proof: standalone CLI created 3 tasks; the Herdr repeat kept the same 3 IDs and byte-for-byte identical task context after local triage and a handoff. The open-only preview returned 1 issue and did not change any tasks.
- [x] 4.2 Start a fresh Pi session with only the local task reference and disposable database/workspace selectors. Verify it resumes from `aven context` without using an earlier transcript and drafts a brief, fact-checked team update with no local refs or raw logs. Keep the draft unposted. Record verification results and any remaining decisions in Aven.

  - Fresh-session proof: an ephemeral Pi session read the Aven task context, recovered the shared issue and local verification, and drafted a milestone update without posting. No prior session transcript was used.

## 5. Choose an issue slice

- [x] 5.1 Add explicit CLI issue selection by active account, assignee and/or label, or no assignment or label restriction. Verify read-only request parameters, filter matching, bounded selection, account resolution failures, and legacy label-only usage with `python3 -m unittest discover -s tests`; document the flags.
- [x] 5.2 Add matching Herdr menu choices and verify each shares the CLI preview behavior. Test cancel and empty custom filters, then smoke-test against the designated GitHub repository without writing tasks or posting upstream.

## 6. Import issue discussions

- [x] 6.1 Read issue bodies and paginated replies for the selected slice. Verify validation, bounded pagination, metadata-only reads, and read failures with offline tests.
- [x] 6.2 Preview and apply empty-description fills and new attributed notes. Verify exact empty-value guards, repeat imports, snapshots after edits/deletions, partial-failure retries, and preservation of local notes using disposable Aven databases.
- [x] 6.3 Expose metadata-only controls in CLI and Herdr. Document behavior, verify with the full suite, and smoke-test a disposable pull without posting to GitHub.

  - Verified a live body import, an unchanged repeat, and a metadata-only preview in a disposable database. Reply pagination, attribution, deduplication, and retry behavior were verified with synthetic replies and the real Aven CLI for local writes.

## 7. Save destination defaults

- [x] 7.1 Add user-level database and workspace defaults for all commands without changing preview or confirmation. Verify saved routing, flag precedence, malformed and missing settings, and launch from another directory with the full test suite.

## Workflow follow-up

- Keep OpenSpec artifacts aligned with the verified behavior; archive only after implementation and required review.
