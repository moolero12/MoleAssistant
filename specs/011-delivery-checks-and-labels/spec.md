# Delivery utilities and pull request type labels

- **FR-001** Pin the documentation, status, base update and on-demand review
  utilities from delivery-workflow, including the review roles and helpers.
- **FR-002** Label PRs against staging with the same task-type vocabulary used
  in aTempo. Map work branch prefixes to a single type, including `feature/`
  to `feat` and `dependabot/` to `chore`.
- **FR-003** Apply the label on opening, reopening, editing, synchronization or
  transition out of draft. Preserve unrelated labels and tolerate retries.
- **FR-004** Only use trusted base code and the workflow's repository token.
  Skip unrecognized branch types and keep release promotion unchanged.
