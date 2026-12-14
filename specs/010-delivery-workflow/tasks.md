# Tasks

- [x] T001 Pin and verify the selected upstream assets.
- [x] T002 Implement and document the contributor workflow.
- [x] T003 Validate retries, staging policy, and the real GitHub link.

The frozen APM install deployed three skills and passed all 15 audit checks.
Ruff, Mypy, the Python lock check, and 118 tests passed on Windows. The offline
tests cover issue creation, branch reuse, draft creation, and retrying an
existing link. The real start command reused issue #16 and its work branch.
The publish command opened draft PR #17 against staging and verified its
Development link to issue #16.
