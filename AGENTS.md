# MoleAssistant contributor instructions

## Project and scope

M.O.L.E. is a local-first personal voice assistant for Windows 11. The initial
experience is local wake activation and push-to-talk, local Spanish
recognition, deterministic intent routing, authorized Windows actions, and
prerecorded replies. Keep each change
within its specification. Introduce integrations, persistent memory, background
listening, and deployment in their own approved specifications.

The [constitution](.specify/memory/constitution.md) is the source of project
requirements. Historical specifications live under `specs/`. Keep architecture
decisions and operational detail with the spec or in a focused ADR as the need
arises.

## Architecture and stack

Use a modular monolith with clear dependency direction. Core types and contracts
are provider neutral. Application cases coordinate the session and capabilities.
Voice capture, playback and recognition, Windows actions, and external services
are adapters. Create a protocol when it represents a real infrastructure or
substitution boundary.

Python 3.12 is the reference runtime and uv manages the environment and
`uv.lock`. Keep dependency additions scoped to their milestone. SoundDevice
and CPU INT8 Faster Whisper are the voice candidates. LangGraph coordinates
typed command execution. Build LangChain tools from the capability registry and
apply the same validation and authorization to each invocation. Known commands
work deterministically and offline. Langfuse is an optional sanitized exporter
with a local fallback.

Keep the audio session state separate from graph state. Keep capture
half-duplex and close the microphone while audio plays. Arm wake detection on
normal startup and provide an immediate pause control. Validate any wake-word
model separately before enabling it.

Every capability that asks for information or confirmation must use the shared
spoken follow-up flow. Keep the pending request and its answers in the session.
Open the reply window after playback so the user can answer without the wake
phrase, while respecting microphone pause. A clarification must never approve
a sensitive action.

## Language, style, and validation

- Write source, comments, public documentation, and configuration in UTF-8.
  Keep filenames, Python identifiers, code comments, and primary docs in English.
  Use Spanish in conversation and assistant voice responses.
- Write GitHub issue and pull request titles, descriptions, and comments in
  Castilian Spanish.
- Type public Python interfaces. Use readable names and small modules. Add a
  short English comment explaining the purpose or constraint of each new
  feature where that context helps future contributors.
- Keep runtime dependencies, optional extras, and the development group
  separate once they exist. Commit the lockfile and verify it with `uv lock --check`.
- Follow the setup commands in [README.md](README.md). Run `uv sync --locked`
  and the checks for the changed component. Use the documented Ruff, Mypy,
  test, and audit commands when the engineering foundation adds them.
- Use fixtures and fakes for provider, device, and audio tests. CI must work
  without paid credentials or physical audio devices. Record Windows hardware
  checks separately from automated results.
- Use Context7 to look up current library, SDK, CLI, framework, or cloud APIs
  that a task depends on. Resolve the project first and query each relevant
  concept for the target version. Confirm important findings in official
  references. Pure internal refactors and language concepts do not need lookup.

## Security, privacy, and audio assets

- Deny unregistered capabilities by default. Validate typed arguments and
  check permission before taking effects. Use explicit Windows app allowlists.
  Transcribed text must never become arbitrary shell commands or process args.
- Confirm sensitive actions. A recognized voice does not authenticate a user.
  Treat input, tool results, account data, and prompts as untrusted data.
- Pass secrets through the process environment or the approved account
  mechanism. Keep API keys, raw recordings, sensitive transcripts and personal
  data out of source, logs, traces, and test fixtures.
- Keep audio assets, models and their private manifests local. Use
  `assets/audio/voice/` for the speech bank and `assets/audio/sfx/` for cues.
  Record the provider, generation time, and applicable plan or license. Review
  redistribution rights separately from the Apache-2.0 code license.
- Run paid or credit-consuming provider operations only with explicit
  authorization for the intended batch. Keep dry runs offline and reconcile
  uncertain provider responses before retrying.

## Spec Kit and GitHub workflow

Use the pinned Spec Kit v1.4.5 Codex integration. The workflow is
Constitution → Specify → Clarify (as needed) → Plan → Checklist → Tasks →
Analyze → Implement → Converge → Review → Pull Request.

1. Open a GitHub issue for each new feature before implementation. Describe the
   problem it addresses, the scope of the change, and how to verify it. Use the
   existing issue if it already covers the same feature.
2. Use the [issue-to-PR workflow](docs/DELIVERY-WORKFLOW.md) to prepare a
   `feature/*`, `fix/*`, `docs/*`, `chore/*`, `refactor/*`, or `test/*` branch
   from the refreshed `origin/staging` ref.
3. Select the numbered spec under `specs/` independently of the Git branch.
   The Spec Kit Git extension remains disabled. Keep historical requirements,
   decisions, tasks, and evidence in the repo.
4. Validate locally and use Conventional Commits. Review the diff against the
   acceptance criteria, including generated files, secrets, and asset handling.
5. After committing, publish a draft PR toward `staging` and verify the link in
   GitHub's Development section. The workflow adds the issue reference to the
   description. Record CI results and leave the merge for human review. Use
   squash merges for work branches.

After the one-time bootstrap, use PRs for all changes to `main` and `staging`.
The owner alone opens and promotes `staging → main`, using a merge commit.
Do not force-push, bypass branch protections, auto-merge into `main`, change
repository visibility, or add reviewers without authorization.

Use the official Spec Kit skills and previously approved skills. Review
scripts, permissions, source and license before adopting another skill.

## Resuming work and definition of done

Check the current branch, dirty files, active spec, tasks, and existing PR before
making changes. Preserve unrelated work. If the task is a small documentation
or maintenance change, use the simplified path in the constitution.

A feature is done when acceptance criteria and applicable local checks pass,
the spec traces to tested behavior, documentation is current, security and
compatibility are checked, and the PR toward `staging` has the required review
and CI evidence. Describe unfinished or unverified work explicitly.
