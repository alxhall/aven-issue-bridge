## Design

Group nondeleted Aven tasks by their stable tracker identity. The existing limit applies to distinct identities across both providers, with a deterministic order. For Azure, reuse the validated direct work-item link and metadata-only GET reads. Verify the work item and organization collection against the stored identity before showing a state.

Keep GitHub Open/Closed output. Show the Azure state as returned by the tracker, in a separate section, rather than assuming a custom state is terminal. Malformed or mismatched links, failed reads, and entries beyond the limit never get an inferred state.

## Scope

Read-only reporting. No automatic task reconciliation, work-item state categorization, writes, saved queries, descriptions, or discussion retrieval.
