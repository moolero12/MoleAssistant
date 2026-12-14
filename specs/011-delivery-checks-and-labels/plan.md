# Implementation plan

Extend the pinned APM bundle with standalone skills and Codex review profiles.
Document upstream authentication and model setup for on-demand reviews and
keep Spec Kit authoritative for numbered specs.

Use a staging-scoped `pull_request_target` workflow with a checkout of the
event's base commit. Match the branch against the known task prefixes and add
the corresponding label using GitHub's Issues API. Replace only other managed
type labels. Test the classification and remote changes with offline doubles.
