# Engineering foundation tasks

- [x] T001 Lock developer tools and establish the local coverage baseline.
- [x] T002 Implement and test PR routing and add the GitHub Actions checks.
- [x] T003 Configure Dependabot and document local and GitHub verification.
- [x] T004 Open the PR, verify integrations and checks, and activate branch protection.

## Verification

- The first [CI run](https://github.com/moolero12/MoleAssistant/actions/runs/47198961637) passed all five jobs. Local Windows validation passed 34 tests and five subtests with 84.29% coverage of the audio tools.
- GitHub reports active rulesets for [staging](https://github.com/moolero12/MoleAssistant/rules/28694083) and [main](https://github.com/moolero12/MoleAssistant/rules/28694084). Both require a PR and all five GitHub Actions checks. Staging uses squash merges and main uses merge commits.
- On [PR #2](https://github.com/moolero12/MoleAssistant/pull/2), Socket reported a successful project scan and PR alert check. CodeRabbit posted to the PR and started its review.
