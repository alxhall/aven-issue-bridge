# Design

Keep the existing preview/apply path. In picker mode, label only actionable rows with their preview row numbers. CLI `--apply --select` opts in; Herdr shows the picker when multiple changes are available and keeps the normal confirmation for a single change. Accept comma-separated row numbers or explicit `all`. Blank or `q` cancels; invalid input fails closed. Display the selected actions again before the usual terminal confirmation.

Bind the selection to the numbered snapshot already fetched; do not make a new upstream request. Under the existing advisory lock, keep the same schema, destination and full-plan rechecks. Apply only the selected actionable rows in preview order. Keep the existing per-item write rules, partial failure reporting, and idempotent retry behavior.

Test with stubbed upstream responses and a real disposable Aven database. No authentication, config, storage, or provider-specific changes.
