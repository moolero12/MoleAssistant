# Issue to linked pull request

M.O.L.E. uses the `manage-issue`, `manage-pr`, and `link-pr-to-issue` skills
from [delivery-workflow v4.6.0](https://github.com/venturars/delivery-workflow/releases/tag/v4.6.0).
The upstream templates are available locally after the locked install. The
manifest pins the selected Codex skills and review agents, and the lockfile
records their exact upstream revision.

## Clean installation

Run these commands from a fresh checkout with APM, Git, and Node.js 24 or
later available. Git Bash is required for the upstream shell scripts on
Windows.

```powershell
apm install --frozen --only apm
apm audit --ci
node .agents/skills/docs-review/scripts/docs-review.mjs detect
```

In an existing checkout, run the same locked install to refresh the
generated skills. Review the [upstream README](https://github.com/venturars/delivery-workflow/blob/v4.6.0/README.md)
for the full package and its optional tooling. M.O.L.E. installs the entries
listed in `apm.yml`. Its GitHub Actions remain the source of CI results.

Use the native entry point from the repository root in PowerShell. It
requires the project Python, Git, and an authenticated GitHub CLI. Check the
current account with `gh auth status` and use `gh auth login --hostname
github.com` if you need to sign in. The entry point uses that session and the
repository addressed by `origin`. It preserves Castilian titles and the
branch names expected by M.O.L.E. CI.

## Open or resume an issue

Describe the problem, scope, and how to verify the change in a UTF-8 Markdown
file. For a feature, use `.agents/skills/manage-issue/assets/feat_issue.md` as
a starting point. Use `.mole/` for temporary submission files.

```powershell
New-Item -ItemType Directory -Force .mole | Out-Null
Copy-Item .agents/skills/manage-issue/assets/feat_issue.md .mole/issue.md
# Fill in .mole/issue.md before starting work.
uv run --locked python scripts/delivery_workflow.py start --title 'Añade recordatorios' --body-file .mole/issue.md --slug recordatorios
```

The command prints the issue URL and prepares `feature/<issue>-recordatorios`
from the fetched `origin/staging` ref. Use `--type` for another work branch
prefix. Use `--issue` with the same type and slug to resume an existing issue,
including after an interrupted checkout.

```powershell
uv run --locked python scripts/delivery_workflow.py start --issue 42 --slug recordatorios
```

## Publish the draft

Keep the specification, plan, and tasks in the numbered Spec Kit folder. Write
the PR description and evidence in UTF-8. For features, start from
`.agents/skills/manage-pr/assets/feat-pull-request.md`.

```powershell
Copy-Item .agents/skills/manage-pr/assets/feat-pull-request.md .mole/pr.md
# Fill in .mole/pr.md and commit the scoped changes before publishing.
uv run --locked python scripts/delivery_workflow.py publish --body-file .mole/pr.md
```

The first publication pushes the committed work branch and opens a draft toward
`staging`. It adds the issue reference and verifies the explicit link in
GitHub's Development section. Use `publish` again to push another commit or
resume a failed link on the existing PR. Keep the issue number printed by
`start` and the PR number printed by `publish` for recovery.

Read CI results and request review through the usual process. Merge work
branches with squash after review.

## Maintenance and on-demand review

In Codex, run `$docs-review` to inspect root documentation. Start with
`detect` for a read-only report. Use `$check-status` to inspect the current
branch, base and prerequisites before changing branches. The `--gates` option
also reports the upstream constitution and dependency documentation gates.
Those gates require the optional upstream setup skills. M.O.L.E.'s Spec Kit
constitution lives at `.specify/memory/constitution.md`. Use
`$pull-changes` to fast-forward the local base to the remote while keeping the
active work branch selected.

```powershell
node .agents/skills/docs-review/scripts/docs-review.mjs detect
bash .agents/skills/check-status/scripts/check-status.sh
bash .agents/skills/check-status/scripts/check-status.sh --gates
bash .agents/skills/pull-changes/scripts/pull-changes.sh
```

The upstream Bash commands require Git Bash on Windows. The direct scripts
from `delivery-workflow` that call GitHub read `FORGE_TOKEN` from the ignored
project `.env`. Use a project token with the access needed for the action.
The native `delivery_workflow.py` entry point continues to use GitHub CLI
authentication.

Keep CodeRabbit for regular review. For a second review, use `$review-pr 42`
in Codex. The upstream review flow checks CI, uses independently configured
reviewer models and a judge, and waits for your decision before publishing
feedback. Use `$configure-models` to set the reviewer models and run this
check before the first review:

```powershell
node .agents/skills/configure-models/scripts/configure-models.mjs review-models --target codex
```

The bundled review profiles are installed as Codex agents. APM does not
translate their skill lists, so use `$review-pr` to give the roles their
review instructions. Keep the numbered feature spec in `specs/`.

## Automatic PR type labels

The label job uses the task-type vocabulary seen in
[aTempo](https://github.com/venturars/aTempo/pull/459). On PRs into `staging`,
`feature/` becomes `feat`; `fix/`, `docs/`, `refactor/`, `test/` and `chore/`
keep their type. Dependabot branches use `chore`. Branches without a known type
are skipped. The job updates the type and preserves other labels, including
review status or dependency labels.

GitHub reads the workflow from the default branch, which is `staging` in
M.O.L.E. After the workflow is merged there, new PR events can trigger it.
On open, reopen, edits, new commits or when a draft becomes ready, the job
uses the trusted `staging` commit and the repository token with pull request
write permission.

To repair a missed label on an open PR, run **PR type label** from Actions
on `staging` and enter the PR number. The job looks up that PR and applies
the same rules as automatic labeling.
