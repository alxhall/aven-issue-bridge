# Tasks

## 1. Azure Profiles

- [x] 1.1 Add the Azure profile and source reader to CLI and Herdr. Verify scoped, bounded read requests; invalid settings and partial data fail before writes; repeat pulls preserve existing local fields; GitHub needs no Azure CLI. Document setup and verify with `python3 -m unittest discover -s tests`.

## 2. Live Proof

- [x] 2.1 Verify the live saved-query pull and repeat in a disposable Aven database. Preview made no writes, the confirmed pull created one task, and the repeat had nothing to confirm: task ID, notes, and triage were unchanged. A separate integration test used a stubbed second saved query and the real Aven CLI to verify that an omitted item stays untouched. Strict OpenSpec validation passed.
