# Tasks

- [x] T001 Enable default export and preserve local metrics on setup failure.
- [x] T002 Document launch, opt-out, and validation paths.
- [x] T003 Verify launcher behavior and run automated checks.

PowerShell checks with simulated processes verified default voice and
diagnostic flags, wake and legacy flags, opt-out, forward failure, and missing
credentials. The real launcher exported a local greeting to Langfuse without
`-Observe`. The observation matched the local trace ID and excluded input
and output. The live check used no notes provider and did not use a microphone.

The locked environment passed Ruff, Mypy, and 112 tests with 86.25% coverage.
