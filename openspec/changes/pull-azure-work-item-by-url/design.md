# Design

Keep the existing `pull --issue URL --project KEY` syntax and Herdr source prompt. Accept the standard `https://dev.azure.com/ORG/PROJECT/_workitems/edit/ID` link, with a URL-encoded project name or project UUID and an optional trailing slash. Reject other hosts, unsupported URL forms, and ambiguous inputs before accessing Aven or Azure. Build requests from validated path components rather than sending the pasted URL to Azure CLI.

Reuse Azure organization and project resolution, metadata validation, and description conversion. Call [Work Items - Get Work Item](https://learn.microsoft.com/en-us/rest/api/azure/devops/wit/work-items/get-work-item?view=azure-devops-rest-7.1) with the selected ID and fields. Verify both returned IDs, the project field, and the browser link as for a saved-query pull. Use the same Azure tracker identity so the shared reconciliation planner matches an item regardless of which pull mode imported it.

The preview shows the selected URL and content mode; only explicit confirmation applies the plan. There are no saved-query calls, Azure writes, or comment and attachment requests. GitHub URL behavior stays unchanged.
