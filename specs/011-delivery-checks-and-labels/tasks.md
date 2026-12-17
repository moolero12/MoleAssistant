# Tasks

- [x] T001 Install and audit the pinned delivery tools and review profiles.
- [x] T002 Implement the staging PR label workflow and document usage.
- [x] T003 Validate the label decisions and smoke-check the installed skills.

The frozen APM install and all 15 audit checks passed. On Windows,
`docs-review detect` read the root documents and the Bash status and update
scripts ran successfully. Codex review profiles were detected. An actual
upstream review still needs the project's forge token and reviewer models.

Ruff, Mypy, the Python lock check and 132 tests passed, including 14 label
cases. The workflow parsed with a trusted base checkout and issue-scoped
write permission. Running the same classifier against the live PR #19 twice
left a single `chore` label. The hosted trigger awaits merge into `staging`,
the repository's default branch.

## Hosted token follow-up

The first hosted run on PR #21 returned HTTP 403 while listing labels with
an issue-write token. The repair uses pull-request write access, the runner's
API URL, and safe permission and rate-limit diagnostics on HTTP 403. A
manual run on `staging` can recover an open PR using its current metadata.

The repaired script added `feat` to PR #21 with GitHub CLI credentials and
left a single label after two runs. Ruff, Mypy, the Python lock check and
135 tests passed. Verification with the hosted token awaits the repair on
`staging`.
