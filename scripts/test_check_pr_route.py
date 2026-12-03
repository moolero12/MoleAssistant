import pytest
from check_pr_route import allowed_route, main


@pytest.mark.parametrize(
    ("head", "base", "head_repo", "author", "allowed"),
    [
        ("feature/audio", "staging", 10, 30, True),
        ("chore/ci", "staging", 20, 40, True),
        ("feature/", "staging", 10, 30, False),
        ("main", "staging", 10, 30, False),
        ("staging", "main", 10, 30, True),
        ("staging", "main", 20, 30, False),
        ("staging", "main", 10, 40, False),
        ("feature/audio", "main", 10, 30, False),
        ("staging", "release", 10, 30, False),
    ],
)
def test_routes(
    head: str, base: str, head_repo: int, author: int, allowed: bool
) -> None:
    event = {
        "pull_request": {
            "head": {"ref": head, "repo": {"id": head_repo}},
            "base": {"ref": base, "repo": {"id": 10, "owner": {"id": 30}}},
            "user": {"id": author},
        },
    }
    assert allowed_route(event) is allowed


def test_missing_event_fails_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GITHUB_EVENT_PATH", raising=False)
    assert main() == 1


@pytest.mark.parametrize(
    ("author", "allowed"), [("dependabot[bot]", True), ("owner", False)]
)
def test_dependabot_route(author: str, allowed: bool) -> None:
    event = {
        "pull_request": {
            "head": {"ref": "dependabot/uv/ruff", "repo": {"id": 10}},
            "base": {"ref": "staging", "repo": {"id": 10}},
            "user": {"login": author},
        },
    }
    assert allowed_route(event) is allowed
