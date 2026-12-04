# Design

## Decisions

- Add an Azure variant of the existing profile: `provider = "azure"`, `organization` (the slug from `https://dev.azure.com/ORG`), `azure_project` (name or ID), `query_id` (saved query UUID), `project` (Aven destination), and `limit` (1–100). Existing profiles default to GitHub. Azure is always metadata-only; no GitHub filters or implicit source defaults apply.
- Reuse Azure CLI's signed-in account via `az rest` with the [Azure DevOps resource ID](https://learn.microsoft.com/en-us/azure/devops/cli/entra-tokens?view=azure-devops). Limit requests to HTTPS on `dev.azure.com` and the chosen organization, with fixed endpoint shapes. Azure CLI handles tokens; never copy them or raw diagnostics to bridge output or config.
- Resolve the Azure project using [Projects - Get](https://learn.microsoft.com/en-us/rest/api/azure/devops/core/projects/get?view=azure-devops-rest-7.1). Resolve the organization collection GUID from [ConnectionData's `instanceId`](https://github.com/microsoft/azure-devops-python-api/blob/dev/_autodocs/api-reference/location.md), pinned to `7.1-preview.1`. Live read-only preflight verified the ID matches the organization's single collection ID. Refuse missing or invalid identities rather than using the organization slug or tenant ID.
- Execute [saved WIQL by ID](https://learn.microsoft.com/en-us/rest/api/azure/devops/wit/wiql/query-by-id?view=azure-devops-rest-7.1) with `$top` and verify flat, positive, unique IDs. [Batch-get work items](https://learn.microsoft.com/en-us/rest/api/azure/devops/wit/work-items/get-work-items-batch?view=azure-devops-rest-7.1) only for those IDs, with the title, state, project, and browser link. This POST is a read. Require exact result coverage and reject out-of-project work items or unexpected link targets before planning writes.
- Map the result to the existing issue record without description or replies. Store `azure:dev.azure.com:<collection GUID>:<work item ID>` as `tracker.identity`; store the verified browser link and exact Azure state in the existing tracker metadata. The preview/apply rules remain unchanged. The GitHub status report stays GitHub-only.

## Verification

Use fixtures for empty, malformed, over-limit, or inaccessible results. Verify a live repeatable pull into a disposable Aven database without changing Azure Boards. Use a second saved-query fixture with the real Aven CLI to verify that an empty selection leaves existing tasks untouched.
