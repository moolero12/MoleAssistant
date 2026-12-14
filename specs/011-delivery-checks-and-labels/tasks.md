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
