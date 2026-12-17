import json
from email.message import Message
from pathlib import Path
from unittest.mock import Mock, call
from urllib.error import HTTPError

import pr_labels
import pytest

REPO = "moolero12/MoleAssistant"
REPO_PATH = f"/repos/{REPO}"
ISSUE_PATH = f"{REPO_PATH}/issues/18/labels"


@pytest.mark.parametrize(
    ("branch", "author", "expected"),
    [
        ("feature/21-notas", "diego", "feat"),
        ("fix/microfono", "diego", "fix"),
        ("docs/voz", "diego", "docs"),
        ("refactor/sesion", "diego", "refactor"),
        ("test/voz", "diego", "test"),
        ("chore/apm", "diego", "chore"),
        ("dependabot/uv/av", "dependabot[bot]", "chore"),
        ("dependabot/pretend", "diego", None),
        ("feature/", "diego", None),
        ("staging", "diego", None),
    ],
)
def test_task_label(branch: str, author: str, expected: str | None) -> None:
    assert pr_labels.task_label(branch, author) == expected


def test_reconciles_type_and_preserves_unrelated_labels() -> None:
    api = Mock(
        side_effect=[
            [{"name": "Fix"}, {"name": "needs-review"}, {"name": "dependencies"}],
            {"name": "feat"},
            None,
            None,
        ]
    )
    pr_labels.sync_type_label(api, REPO, 18, "feat")
    assert api.call_args_list == [
        call("GET", f"{ISSUE_PATH}?per_page=100&page=1", None),
        call("GET", f"{REPO_PATH}/labels/feat", None),
        call("POST", ISSUE_PATH, {"labels": ["feat"]}),
        call("DELETE", f"{ISSUE_PATH}/Fix", None),
    ]


def test_existing_type_is_idempotent() -> None:
    api = Mock(return_value=[{"name": "FEAT"}, {"name": "needs-review"}])
    pr_labels.sync_type_label(api, REPO, 18, "feat")
    api.assert_called_once_with("GET", f"{ISSUE_PATH}?per_page=100&page=1", None)


def test_creates_missing_label_and_handles_a_concurrent_creation() -> None:
    api = Mock(
        side_effect=[
            [],
            HTTPError("https://api.github.com", 404, "Missing", Message(), None),
            HTTPError("https://api.github.com", 422, "Already exists", Message(), None),
            {"name": "docs"},
            None,
        ]
    )
    pr_labels.sync_type_label(api, REPO, 18, "docs")
    api.assert_any_call(
        "POST",
        f"{REPO_PATH}/labels",
        {
            "name": "docs",
            "color": "0075ca",
            "description": "Documentación",
        },
    )
    api.assert_called_with("POST", ISSUE_PATH, {"labels": ["docs"]})


def test_main_does_not_label_promotion_prs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    event = tmp_path / "event.json"
    event.write_text(
        json.dumps(
            {
                "pull_request": {
                    "number": 18,
                    "state": "open",
                    "head": {"ref": "feature/anything"},
                    "base": {"ref": "main"},
                    "user": {"login": "diego"},
                }
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
    monkeypatch.setenv("GITHUB_REPOSITORY", REPO)
    sync = Mock()
    monkeypatch.setattr(pr_labels, "sync_type_label", sync)
    pr_labels.main()
    sync.assert_not_called()


@pytest.mark.parametrize("state", ["open", "closed"])
def test_manual_run_uses_current_pr_metadata(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, state: str
) -> None:
    event = tmp_path / "event.json"
    event.write_text(json.dumps({"inputs": {"pull_request": "21"}}), encoding="utf-8")
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
    monkeypatch.setenv("GITHUB_EVENT_NAME", "workflow_dispatch")
    monkeypatch.setenv("GITHUB_REPOSITORY", REPO)
    api = Mock(
        return_value={
            "number": 21,
            "state": state,
            "head": {"ref": "feature/20-arranque"},
            "base": {"ref": "staging"},
            "user": {"login": "diego"},
        }
    )
    sync = Mock()
    monkeypatch.setattr(pr_labels, "github_request", api)
    monkeypatch.setattr(pr_labels, "sync_type_label", sync)

    pr_labels.main()

    api.assert_called_once_with("GET", f"{REPO_PATH}/pulls/21", None)
    if state == "open":
        sync.assert_called_once_with(api, REPO, 21, "feat")
    else:
        sync.assert_not_called()


def test_runner_api_host_and_permission_diagnostic(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GITHUB_API_URL", "https://github.example/api/v3/")
    monkeypatch.setenv("GH_TOKEN", "test-token")
    headers = Message()
    headers["X-Accepted-GitHub-Permissions"] = "pull_requests=write"
    headers["X-RateLimit-Remaining"] = "42"
    error = HTTPError("https://github.example", 403, "Forbidden", headers, None)
    send = Mock(side_effect=error)
    monkeypatch.setattr(pr_labels, "urlopen", send)

    with pytest.raises(HTTPError, match="403") as raised:
        pr_labels.github_request("GET", ISSUE_PATH, None)

    request = send.call_args.args[0]
    assert request.full_url == f"https://github.example/api/v3{ISSUE_PATH}"
    note = (
        f"GitHub rejected GET {ISSUE_PATH}. "
        "Accepted permissions: pull_requests=write. Rate limit remaining: 42."
    )
    assert raised.value.__notes__ == [note]
