## 1. Azure comment retrieval

- [x] 1.1 Test and implement bounded read-only comment retrieval for both saved-query and direct-URL pulls.
- [x] 1.2 Test readable HTML/Markdown discussion, author and timestamp attribution, safe source links, deleted comments, and metadata-only requests.
- [x] 1.3 Test pagination failures and prove they stop the pull before any Aven writes.

## 2. Aven preview and apply

- [x] 2.1 Test and wire the per-item note counts, provider-scoped deduplication, and confirmed selective apply.
- [x] 2.2 Verify retries preserve completed writes and that local notes, descriptions, status, and GitHub behavior are unchanged.

## 3. Documentation and verification

- [x] 3.1 Update README content and metadata-only guidance.
- [x] 3.2 Run the offline suite and validate this OpenSpec change.
