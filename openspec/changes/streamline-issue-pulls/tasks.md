# Tasks

## 1. Repeat saved pulls

- [x] 1.1 Add TOML profiles and explicit selection in CLI and Herdr. Verify valid previews, canceled apply, invalid and conflicting inputs, flag precedence, and compatible ad hoc pulls with `python3 -m unittest discover -s tests`. Document a sample profile.

## 2. Pull a known ticket

- [x] 2.1 Add a direct GitHub issue URL mode in CLI and Herdr. Test input and response validation, no broader queries, discussion settings, and re-pull preserving a linked Aven task. Document usage.

## 3. Review linked issue status

- [x] 3.1 Report verified open and closed issues, unavailable or unverified links, and unchecked issues. Verify scope, distinct-issue limits, identity mismatch handling, and no writes to Aven or GitHub. Document usage and verify both OpenSpec changes and the full test suite.
  - Live proof in a disposable database: profile preview selected two issues, single-issue apply created one task, and the status report left that task's full JSON snapshot unchanged.
