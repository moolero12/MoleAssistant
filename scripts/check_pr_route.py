"""Verify that pull requests follow the repository's promotion policy."""

import json
import os
from pathlib import Path
from typing import Any

WORK_BRANCH_PREFIXES = ("feature/", "fix/", "docs/", "chore/", "refactor/", "test/")


def allowed_route(event: dict[str, Any]) -> bool:
    pull_request = event["pull_request"]
    head, base = pull_request["head"], pull_request["base"]
    if base["ref"] == "staging":
        if head["ref"].startswith("dependabot/"):
            # Dependabot supplies its own branch names for maintenance PRs.
            return (
                head["repo"]["id"] == base["repo"]["id"]
                and pull_request["user"]["login"] == "dependabot[bot]"
            )
        return any(
            head["ref"].startswith(prefix) and len(head["ref"]) > len(prefix)
            for prefix in WORK_BRANCH_PREFIXES
        )
    if base["ref"] == "main":
        # A fork can have its own staging branch. Compare repository IDs too.
        return (
            head["ref"] == "staging"
            and head["repo"]["id"] == base["repo"]["id"]
            and pull_request["user"]["id"] == base["repo"]["owner"]["id"]
        )
    return False


def main() -> int:
    try:
        event = json.loads(
            Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8")
        )
        if allowed_route(event):
            return 0
    except (KeyError, TypeError, AttributeError, OSError, ValueError):
        print("Could not verify the pull request route from the GitHub event.")
        return 1
    print(
        "Use a work branch for staging. Only the owner can promote local staging to main."
    )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
