"""Maintain the task-type label on M.O.L.E. pull requests into staging."""

import json
import os
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen

LABELS = {
    "feat": ("a2eeef", "Nueva funcionalidad"),
    "fix": ("d73a4a", "Corrige un fallo"),
    "docs": ("0075ca", "Documentación"),
    "refactor": ("fbca04", "Cambia el código sin cambiar el comportamiento"),
    "test": ("0e8a16", "Pruebas"),
    "chore": ("cfd3d7", "Mantenimiento"),
}
BRANCH_LABELS = {label: label for label in LABELS if label != "feat"} | {
    "feature": "feat"
}
RequestApi = Callable[[str, str, dict[str, Any] | None], Any]


def task_label(branch: str, author: str) -> str | None:
    prefix, _, name = branch.partition("/")
    if not name:
        return None
    if prefix == "dependabot" and author == "dependabot[bot]":
        return "chore"
    return BRANCH_LABELS.get(prefix)


def github_request(method: str, path: str, payload: dict[str, Any] | None) -> Any:
    # Keep the request on the API host configured for this Actions runner.
    base_url = os.environ.get("GITHUB_API_URL", "https://api.github.com").rstrip("/")
    request = Request(
        f"{base_url}{path}",
        data=json.dumps(payload).encode("utf-8") if payload is not None else None,
        headers={
            "Authorization": f"Bearer {os.environ['GH_TOKEN']}",
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/json",
            "User-Agent": "moleassistant-pr-labels",
        },
        method=method,
    )
    try:
        with urlopen(request, timeout=15) as response:
            return None if response.status == 204 else json.load(response)
    except HTTPError as error:
        if error.code == 403:
            permissions = error.headers.get("X-Accepted-GitHub-Permissions", "unknown")
            remaining = error.headers.get("X-RateLimit-Remaining", "unknown")
            error.add_note(
                f"GitHub rejected {method} {path}. "
                f"Accepted permissions: {permissions}. Rate limit remaining: {remaining}."
            )
        raise


def ensure_label(api: RequestApi, repo_path: str, wanted: str) -> None:
    label_path = f"{repo_path}/labels/{wanted}"
    try:
        api("GET", label_path, None)
    except HTTPError as error:
        if error.code != 404:
            raise
        color, description = LABELS[wanted]
        try:
            api(
                "POST",
                f"{repo_path}/labels",
                {
                    "name": wanted,
                    "color": color,
                    "description": description,
                },
            )
        except HTTPError as create_error:
            if create_error.code != 422:
                raise
            # Another PR may have created the repository label in the meantime.
            api("GET", label_path, None)


def sync_type_label(api: RequestApi, repo: str, number: int, wanted: str) -> None:
    repo_path = f"/repos/{repo}"
    issue_path = f"{repo_path}/issues/{number}/labels"
    current: dict[str, str] = {}
    page = 1
    while True:
        labels = api("GET", f"{issue_path}?per_page=100&page={page}", None)
        for label in labels:
            name = label["name"]
            current[name.casefold()] = name
        if len(labels) < 100:
            break
        page += 1

    if wanted not in current:
        ensure_label(api, repo_path, wanted)
        api("POST", issue_path, {"labels": [wanted]})

    # Remove stale type labels individually so other labels survive concurrent edits.
    for label in sorted((current.keys() & LABELS.keys()) - {wanted}):
        try:
            api("DELETE", f"{issue_path}/{quote(current[label], safe='')}", None)
        except HTTPError as error:
            if error.code != 404:
                raise


def main() -> None:
    event = json.loads(
        Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8")
    )
    repo = os.environ["GITHUB_REPOSITORY"]
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo):
        raise ValueError("Invalid GitHub repository name")
    if os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch":
        requested_number = str(event["inputs"]["pull_request"])
        if not re.fullmatch(r"[1-9][0-9]*", requested_number):
            raise ValueError("Enter a positive pull request number.")
        # A manual repair must use the current PR metadata, not supplied branch names.
        pull = github_request("GET", f"/repos/{repo}/pulls/{requested_number}", None)
    else:
        pull = event["pull_request"]

    wanted = task_label(pull["head"]["ref"], pull["user"]["login"])
    if pull["state"] != "open" or pull["base"]["ref"] != "staging" or wanted is None:
        print("No task-type label applies.")
        return

    number = int(pull["number"])
    sync_type_label(github_request, repo, number, wanted)
    print(f"PR #{number} classified as {wanted}.")


if __name__ == "__main__":
    main()
