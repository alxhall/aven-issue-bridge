## Context

Azure pulls use the same preview and apply flow as GitHub but produce no discussion notes. The existing note pipeline provides per-note identity, preview counts, and protection for previously imported snapshots.

## Decisions

- Fetch comments with the Azure DevOps Services Comments API using GET, only for non-metadata-only pulls. Follow opaque continuation tokens against the original endpoint rather than following arbitrary response URLs. Keep requests bounded and fail closed on invalid or incomplete reads.
- Match snapshots with a provider-specific marker and stable Azure work item and comment IDs; don't treat Azure and GitHub comment numbers as interchangeable. Prefer the documented rendered content for readable conversion and never retrieve linked resources. Use the work-item URL if there's no verified comment link.
- Reuse the shared preview, item selection, and append-only apply path. Do not write to Azure, sync edits/deletions, or add Azure support to status review here.

## Trade-offs

Default content pulls make extra Azure API calls. Metadata-only mode remains the escape hatch for faster pulls, restricted access, or exceptionally long discussions.
