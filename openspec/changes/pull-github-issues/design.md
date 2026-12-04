# Design

## Context

This repository has no bridge or GitHub remote yet. Aven 0.1.56 exposes project and task operations with JSON output and explicit database/workspace routing. Herdr 0.9.5 can run a terminal command in an ordinary pane. See the [proposal](proposal.md) and [behavior spec](specs/tracker-issue-pull/spec.md) for the approved scope.

## Goals / Non-Goals

- Share one preview and apply implementation between the standalone CLI and the terminal interface.
- Use only existing GitHub and Aven command interfaces; require no runtime package installation beyond Python 3.11+, `gh`, and `aven` for this Linux proof of concept.
- Do not introduce a Herdr runtime dependency, change its configuration or delegation, create an Aven schema, or add a provider plugin framework.

## Decisions

### Read GitHub through the repository Issues REST endpoint

Call `gh api --hostname github.com --method GET` with an explicit owner/repository and state. Send optional label and assignee parameters together for custom selection. Resolve `@me` once per pull with `GET /user` through the same `gh` account; pass and display the returned login. Explicit `--all-issues` sends neither filter and is incompatible with either. No mode changes the result limit or the preview/apply safeguards. Follow pages only until the requested number of distinct issues is found, the query is exhausted, or a documented page safety budget is reached. If the budget is exhausted before finding enough issues, report an error and apply nothing. [GitHub's REST endpoint](https://docs.github.com/en/rest/issues/issues#list-repository-issues) can return PRs; discard records with `pull_request` before counting. Normalize selected records to ID, URL, title, and state. In content mode also read the issue body and fetch replies for selected issues with reported comments through the Issues comments endpoint. Metadata-only mode does not retain bodies or request replies. Bound reply pagination and fail before writes if a content read fails or the page budget is exceeded. Issue text is untrusted data; use argument vectors, validate input and response fields, and render terminal control characters safely.

Use the REST numeric issue ID as text in `tracker.identity=github:github.com:<id>`. Store `tracker.url`, `tracker.title`, and `tracker.state` separately. Repository slugs, issue numbers, and URLs are locators, not IDs. Prefer REST ID to the GraphQL node ID, whose [encoding has changed](https://docs.github.com/en/graphql/guides/migrating-graphql-global-node-ids). A ticket reissued under a different provider ID needs explicit reconciliation; never guess by title or URL.

### Route to a named destination, match across the workspace

Require an existing Aven database path and workspace. Read optional defaults with Python's `tomllib` from `$XDG_CONFIG_HOME/aven-issue-bridge/config.toml` or `~/.config/aven-issue-bridge/config.toml`. Fall back to `aven-importer/config.toml` under the same root only if the preferred file is absent; never merge files. Flags override individual values; skip the file entirely if both flags are present. Expand a leading `~` in the configured database path and resolve relative paths against the file's directory, never the working directory. Run `aven doctor --json` before regular Aven commands and require a current schema, so preview cannot initialize or migrate an unrelated database. Use `aven project list --json` to display projects; it omits IDs, so verify the exact destination and its stable workspace and project IDs with a narrow read-only SQLite query. Do not infer a project. Task data and writes still use the Aven CLI. The terminal interface lists those projects and can separately confirm `aven project create`. The CLI exposes the same separate project action. Confirming creation creates a project even if the operator later cancels the pull; preview never creates it implicitly.

In Aven 0.1.56, `list --all` omits deferred tasks. Combine workspace-wide metadata-filtered `list --all`, `--deleted`, `--upcoming`, and explicit `--all --status done` and `--all --status canceled` views. Deduplicate by Aven ID and check against the task count from `aven metadata list --json`; fail closed on a mismatch. Use `aven show --full --json` for matched metadata. Use `aven add` with destination project, inbox status, and tracker metadata for missing IDs. Use `aven edit` to patch only changed bridge metadata on existing tasks, never to move them. Show existing task projects in the local preview so operators can distinguish refreshes from creates.

### Preview one plan, apply that plan

Use Python standard-library argument parsing and subprocess calls. The executable script uses its shebang to locate `python3` on `PATH`; no wrapper or installer is needed.

```sh
./bridge.py project list --db "$AVEN_DB" --workspace sandbox
./bridge.py project create --db "$AVEN_DB" --workspace sandbox "Bridge Test"
./bridge.py pull --db "$AVEN_DB" --workspace sandbox --project bridge-test \
  --repo OWNER/REPO --label documentation --state open --limit 3
./bridge.py interactive --db "$AVEN_DB" --workspace sandbox
```

Plain `pull` previews. `pull --apply` previews the actual plan and requires a terminal confirmation before task writes. The text-menu interface calls the same planner and applier rather than parsing CLI output. Document launching the terminal interface in a Herdr pane using the normal shell or `herdr pane run`. This avoids depending on a plugin API; a plugin can later launch the same command without owning bridge logic.

Fetch and validate the complete selected slice before building a plan. After confirmation, serialize bridge applies with a local lock on the database file and recheck the database, workspace and project identities and the Aven-side plan under that lock. If the destination or plan changed, abort and require a new preview. Aven writes are per task, not a batch transaction: stop on the first failure, report completed actions and errors, and replan on rerun. Do not roll back by deleting tasks. The lock only coordinates cooperating local bridge instances, not other clients or synced copies.

### Copy issue content without taking ownership of local text

Treat imported Markdown as untrusted data. The preview shows only planned description fills and reply counts, not bodies. Pass multiline content to Aven on stdin. Seed descriptions with `aven add --description-stdin`; use `aven text set --if-sha256` for backfills, with the hash of the exact empty value. Source notes carry a bridge-generated comment ID marker plus author, timestamp, and source URL. Read existing notes to deduplicate, and store each reply snapshot and its marker in the same `aven note` operation so a partial run can resume without duplication. Do not edit or delete notes after import. For new tasks, verify the task reported by `aven add` before appending replies.

## Risks / Trade-offs

- **Aven CLI inventory or metadata semantics differ by version** → Prove the observed JSON contract, including metadata patches preserving unrelated keys, against a disposable real database; reject unsupported results.
- **GitHub selection can change between pulls** → Apply only the selected and previewed snapshot. Missing issues are left alone; explicitly observed state is still metadata, not Aven status.
- **GitHub credentials or private issue data can leak through diagnostics** → Reuse `gh` authentication, prefer read-only Issues access, and derive user-facing GitHub failure hints from the HTTP status without exposing headers, raw payloads, credentials, or provider command diagnostics. Use the operator-designated repository for the live proof with read access only.
- **Multiple local writers or partial failure** → Use a single bridge writer per database. Conflicting matches are skipped, and a rerun reconciles already completed writes by identity. Do not claim exactly-once creation across synced devices.

## Rollout and verification

No migration or installer is required. Start with an initialized disposable Aven database and an explicitly created project, then follow the live proof in [tasks.md](tasks.md). Use a stub for GitHub failure cases and real Aven for the task-memory contract. Stopping the bridge requires no rollback; already linked local tasks remain usable. Do not modify the user's normal database for the proof or post to GitHub.

For the live proof, use the operator-designated source and filter recorded in the local handoff. Run the same query twice, then narrow to open issues to check that tasks omitted by the filter are left alone. No GitHub write permission or separate test repository is required.
