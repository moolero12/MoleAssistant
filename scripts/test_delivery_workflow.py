import json
from pathlib import Path
from unittest.mock import Mock

import delivery_workflow as delivery
import pytest

REPO = "moolero12/MoleAssistant"
BRANCH = "feature/16-recordatorios"
TITLE = "Añade recordatorios"
ISSUE = {
    "number": 16,
    "url": f"https://github.com/{REPO}/issues/16",
    "title": TITLE,
    "state": "OPEN",
}
PR_URL = f"https://github.com/{REPO}/pull/17"


@pytest.fixture
def native_commands(monkeypatch: pytest.MonkeyPatch) -> Mock:
    native = Mock()
    monkeypatch.setattr(delivery, "run", native)
    return native


def test_start_creates_issue_and_branch_from_origin_staging(
    tmp_path: Path, native_commands: Mock
) -> None:
    description = tmp_path / "issue.md"
    description.write_text(
        "## Qué hay que hacer\nAñadir recordatorios.", encoding="utf-8"
    )
    native_commands.side_effect = [
        f"https://github.com/{REPO}.git",
        "",
        "base-sha",
        ISSUE["url"],
        "",
        "",
    ]
    assert (
        delivery.main(
            [
                "start",
                "--title",
                TITLE,
                "--body-file",
                str(description),
                "--slug",
                "recordatorios",
            ]
        )
        == 0
    )
    native_commands.assert_any_call(
        "gh",
        "issue",
        "create",
        "-R",
        REPO,
        "--title",
        TITLE,
        "--body-file",
        "-",
        stdin=description.read_text(encoding="utf-8"),
    )
    native_commands.assert_called_with(
        "git", "switch", "--no-track", "-c", BRANCH, "origin/staging"
    )


def test_start_reuses_the_issue_and_its_existing_branch(native_commands: Mock) -> None:
    native_commands.side_effect = [
        f"git@github.com:{REPO}.git",
        "",
        "base-sha",
        json.dumps(ISSUE),
        f"refs/heads/{BRANCH}",
        "",
    ]
    assert delivery.main(["start", "--issue", "16", "--slug", "recordatorios"]) == 0
    native_commands.assert_called_with("git", "switch", BRANCH)
    assert all(
        call.args[:3] != ("gh", "issue", "create")
        for call in native_commands.call_args_list
    )


def test_publish_uses_draft_and_links_the_issue(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, native_commands: Mock
) -> None:
    body = tmp_path / "pr.md"
    body.write_text(
        "## Qué ha cambiado\nSe añaden recordatorios.\n\nCloses #", encoding="utf-8"
    )
    native_commands.side_effect = [
        f"https://github.com/{REPO}.git",
        BRANCH,
        json.dumps(ISSUE),
        "[]",
        "",
        "1",
        "",
        PR_URL,
    ]
    link = Mock()
    monkeypatch.setattr(delivery, "ensure_development_link", link)
    assert delivery.main(["publish", "--body-file", str(body)]) == 0
    native_commands.assert_any_call(
        "git", "push", "-u", "origin", f"HEAD:refs/heads/{BRANCH}"
    )
    command = native_commands.call_args
    assert command.args == (
        "gh",
        "pr",
        "create",
        "-R",
        REPO,
        "--head",
        BRANCH,
        "--base",
        "staging",
        "--draft",
        "--title",
        TITLE,
        "--body-file",
        "-",
    )
    assert command.kwargs["stdin"].endswith("Refs #16")
    link.assert_called_once_with(REPO, 16, 17)


def test_publish_reuses_a_pr_and_preserves_its_description(
    monkeypatch: pytest.MonkeyPatch, native_commands: Mock
) -> None:
    existing = {
        "number": 17,
        "url": PR_URL,
        "baseRefName": "staging",
        "isCrossRepository": False,
        "body": "Cambios\n\nRefs #16",
    }
    native_commands.side_effect = [
        f"https://github.com/{REPO}",
        BRANCH,
        json.dumps(ISSUE),
        json.dumps([existing]),
        "",
        "1",
        "",
    ]
    link = Mock()
    monkeypatch.setattr(delivery, "ensure_development_link", link)
    assert delivery.main(["publish"]) == 0
    assert all(
        call.args[:3] not in {("gh", "pr", "create"), ("gh", "pr", "edit")}
        for call in native_commands.call_args_list
    )
    link.assert_called_once_with(REPO, 16, 17)


def test_publish_rejects_staging_before_any_github_write(native_commands: Mock) -> None:
    native_commands.side_effect = [f"https://github.com/{REPO}", "staging"]
    with pytest.raises(SystemExit) as error:
        delivery.main(["publish"])
    assert error.value.code == 1
    assert native_commands.call_count == 2


def test_development_link_is_verified_and_idempotent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    initial = {
        "repository": {
            "issue": {
                "id": "issue-id",
                "closedByPullRequestsReferences": {"nodes": []},
            },
            "pullRequest": {"id": "pr-id"},
        }
    }
    linked = {
        "repository": {
            "issue": {
                "id": "issue-id",
                "closedByPullRequestsReferences": {"nodes": [{"number": 17}]},
            },
            "pullRequest": {"id": "pr-id"},
        }
    }
    graph = Mock(side_effect=[initial, {}, linked, linked])
    monkeypatch.setattr(delivery, "graph", graph)
    delivery.ensure_development_link(REPO, 16, 17)
    delivery.ensure_development_link(REPO, 16, 17)
    assert graph.call_count == 4
    assert [call.args[0] for call in graph.call_args_list].count(
        delivery.LINK_ISSUE
    ) == 1
