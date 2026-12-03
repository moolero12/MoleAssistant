# M.O.L.E. Constitution

## Core Principles

### I. Local Operation and Explicit Effects

Known commands MUST work offline once their dependencies, models and assets
are installed. Recognized speech is untrusted input. Execute only registered
actions with validated arguments, explicit permission, and confirmation when
the effects require it. Arbitrary shell execution is outside the initial scope.

### II. Modular Boundaries

Build a modular monolith. Application behavior MUST remain independent of
Windows APIs, audio devices, recognition models and network providers. Use
adapters for those dependencies. A single capability registry MUST supply
both direct command routing and LangChain tools. LangGraph coordinates the
typed application flow.

### III. Privacy and Controlled Provider Use

Keep secrets, raw recordings and sensitive transcripts out of Git and default
telemetry. Export sanitized events only through opt-in integrations. Obtain
authorization for any credit-consuming batch, check its allowance before
sending requests, and reconcile uncertain results before retrying. Record
the provenance of audio assets and evaluate their distribution terms
separately from source code.

### IV. Traceable Behavior and Evidence

Every feature MUST have a numbered, versioned specification with acceptance
criteria and tests for the relevant success and failure paths. Use simulated
providers and devices for automated tests. Keep real microphone, speaker
and operating-system checks separately identified. Record observed results
and unresolved limitations accurately.

### V. Human-Owned Releases

Use work branches and pull requests into `staging` after the one-time Git
bootstrap. Production promotion from `staging` to `main` is an explicit action
by the owner. Direct pushes to the protected branches, bypasses, and automatic
production merges are prohibited after bootstrap.

## Technical and Security Constraints

- Use Python 3.12, uv, and the locked dependency resolution for development.
  Keep optional provider and audio dependencies outside the core until
  their feature needs them.
- Treat the microphone as off until explicitly activated. Capture and playback
  are half-duplex in the first release. Any wake word must preserve mute and
  pass a separate evaluation before activation.
- Keep Pydantic contracts at validation boundaries. Use a deterministic router
  for known commands and connect Langfuse only when configured.
- Write code, comments and documentation as UTF-8. Use English for primary
  documentation and comments, and Spanish for M.O.L.E.'s recorded replies.

## Spec-Driven Delivery and Quality Gates

Follow Constitution → Specify → Clarify (as needed) → Plan → Checklist →
Tasks → Analyze → Implement → Converge → Review → Pull Request.
Work from updated `staging`. Track each feature in `specs/` independently of
its branch name and keep old specs for reference.

A small documentation or maintenance change may use a concise PR acceptance
check instead of a new feature folder. Any change to user-facing behavior,
permissions, provider spending, or a public contract requires a specification.

Use Conventional Commits and scoped staging PRs. Before handoff, check the
diff against the feature requirements and verify the relevant local checks.
The eventual quality gates include Ruff, Mypy, Pytest, dependency review,
secret detection, and Windows CI. Missing checks or tests are reported
explicitly and tracked as follow-up work.

## Governance

This constitution takes precedence over project workflow notes.
Amendments require rationale, owner approval, an impact review, and a
versioned pull request. Increment the major version for incompatible
governance changes, the minor version for new material requirements, and
the patch version for clarifications. Check constitution compliance in
feature plans and PR reviews. See [AGENTS.md](../../AGENTS.md) for contributor
instructions.

**Version**: 1.0.0 | **Ratified**: 2026-12-03 | **Last Amended**: 2026-12-03
