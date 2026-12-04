# Proposal: Pull Azure Boards work items

## Why

Some team backlogs live in Azure Boards rather than GitHub. Bring a selected slice into the same Aven workflow without making Aven a second source of team status or asking users to maintain a separate tool.

## What Changes

- Add Azure DevOps **Services** as a second tracker source. Start with a named bridge profile pointing to one explicit Azure organization, Azure project, and saved **flat** Boards query. Keep the Azure project distinct from the existing Aven destination project. Select the profile from the CLI or Herdr menu.
- Use [Azure CLI and its `azure-devops` extension](https://learn.microsoft.com/en-us/azure/devops/cli/) for sign-in and initial verification. Prefer the operator’s Microsoft Entra sign-in; do not ask for or store credentials in bridge config. For the adapter, verify that the CLI can call the [saved-query endpoint](https://learn.microsoft.com/en-us/rest/api/azure/devops/wit/wiql/query-by-id?view=azure-devops-rest-7.1) with `$top` and then [batch-read](https://learn.microsoft.com/en-us/rest/api/azure/devops/wit/work-items/get-work-items-batch?view=azure-devops-rest-7.1) only the selected IDs. A batch read uses HTTP POST but does not modify Azure Boards. Do not download an unbounded query and trim it locally.
- Reuse the existing Aven preview, confirmation, and workspace-wide reconciliation. Match by Azure provider, stable organization identity, and work item ID; store the browser link and exact observed Azure state separately. Verify the stable organization identifier in a real account before committing to the metadata format. Never infer completion from query absence or translate Azure state into Aven status.
- Start with metadata-only pulls to verify authentication, bounds, and identity. Follow with descriptions and comments once their HTML-to-text handling and comment IDs are verified. Any later content import must fill only empty descriptions and append attributed comment snapshots without overwriting local notes.

## Capabilities

### New Capabilities

- `azure-boards-pull`: Preview and confirm a bounded one-way pull from a saved Azure Boards query into an explicit Aven project.

### Modified Capabilities

None. Existing GitHub profiles and commands keep their behavior and do not require `az`.

## Impact

This extends the bridge’s existing profile, CLI, Herdr, and reconciliation flows. Azure DevOps Server, arbitrary query text, direct work item URL pulls, Azure status review, and write-back are not part of the first slice. Azure Boards supports custom workflow states; a later status report would need verified state categories rather than matching state names such as `Closed` or `Done`.

First proof: preview a small saved query in a designated Azure organization and project, confirm two pulls into a disposable Aven database, and verify stable IDs, preserved local triage and notes, and no changes when a previously imported work item falls out of the query. A live proof needs a read-accessible organization, Azure project, and saved query ID; no tokens or Azure write permissions are needed.
