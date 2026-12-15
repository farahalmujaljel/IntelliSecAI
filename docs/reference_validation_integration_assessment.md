# Reference-validation branch integration assessment

Verified 15 December 2026. `work/reference-validation` and
`origin/work/reference-validation` both point to `4fdc8c3`, with common ancestor
`b249c3c`. Its commits are `1af46ac` and `4fdc8c3`.

The branch is **not merged** into `main`. A direct merge is unsafe without
project-owner authorization: it deletes newer operational scripts and the
current readiness audit while adding `src/mheel/reference_validation.py` and
related branch tooling. The active archive writers use files modified on the
primary branch, so no branch checkout or merge was performed in the live
worktree.

The branch report is valuable scientific evidence but remains technical,
single-annotator evidence. It reports the frozen brightness-gap candidate
(brightness minimum 0.50512), 185 technical labels from six sites, and current
rule confusion counts 119/66/0/0 versus brightness-gap 110/9/57/9. These are
not human-approved or representative corridor-wide validation results.

The primary-device transfer inventory is
`outputs/review/reference_validation/primary_device_transfer_inventory.csv`.
It contains 126 existing files across the requested review packets and records
size and SHA-256. The branch's 181-file artifact manifest and registered
`outputs/review/reference_validation/sites/` package are not present in the
primary worktree; request those exact files and their manifest from Batool
before importing. Restricted imagery must remain outside public Git history.

Required owner decision: authorize a selective integration of the reference
validation module/tests and specify the artifact transfer mechanism. Do not
cherry-pick the branch wholesale.

Selective integration was performed in isolated worktree
`../IntelliSecAI-integration` on branch `integration/reference-validation`,
commit `680a7cf`. It adds only the reference-validation module, its tests,
non-destructive diagnostic scripts, and the review report; primary archive,
weather, annotation, and readiness files were retained unchanged. The isolated
worktree passes 49 tests with `PYTHONPATH=src` and `git diff --check`.

The primary-device transfer archive is
`outputs/review/reference_validation/primary_device_transfer.tar.gz` (83 safe
metadata/text artifacts). Forty-three image/raster files were excluded pending
license confirmation; they are listed in the package manifest and were not
placed in Git.
