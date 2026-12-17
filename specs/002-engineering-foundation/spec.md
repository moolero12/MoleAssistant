# Engineering foundation

Every pull request to `staging` or `main` runs the same reproducible validation without provider credentials. Windows is the reference platform, with Linux checking portable tooling.

- The locked environment runs Ruff, Mypy, and Pytest with a coverage baseline.
- A separate check audits all locked Python dependencies. Another scans Git history for secrets with redacted output.
- A branch check accepts the documented work branches and Dependabot updates into `staging`. It reserves `main` for promotion from this repository's `staging` by the owner.
- GitHub branch protection makes the checks mandatory when the repository plan allows it. Document any API restriction observed during setup.
- Verify CodeRabbit and Socket from GitHub PR activity and retain evidence of any integration that cannot be confirmed.
