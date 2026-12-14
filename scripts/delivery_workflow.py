"""Run M.O.L.E.'s GitHub issue, work branch, and linked draft PR workflow."""

import argparse
import json
import re
import subprocess
from pathlib import Path
from typing import Any

BRANCH_TYPES = ("feature", "fix", "docs", "chore", "refactor", "test")
SLUG_PATTERN = r"[a-z0-9]+(?:-[a-z0-9]+)*"
BRANCH_PATTERN = rf"(?:{'|'.join(BRANCH_TYPES)})/([1-9][0-9]*)-{SLUG_PATTERN}"
ORIGIN_PATTERN = r"(?:https://github\.com/|git@github\.com:|ssh://git@github\.com/)([\w.-]+)/([\w.-]+)/?"

# Use the explicit Development link from delivery-workflow for PRs into staging.
LINK_STATE = """
query($owner:String!, $repo:String!, $issue:Int!, $pr:Int!) {
  repository(owner:$owner, name:$repo) {
    issue(number:$issue) {
      id
      closedByPullRequestsReferences(first:10) { nodes { number } }
    }
    pullRequest(number:$pr) { id }
  }
}
"""
LINK_ISSUE = """
mutation($issue:ID!, $pr:ID!) {
  addCloseIssueReferences(input:{issueId:$issue, pullRequestIds:[$pr]}) {
    issue { number }
  }
}
"""


def run(*command: str, stdin: str | None = None) -> str:
    result = subprocess.run(
        command, input=stdin, stdout=subprocess.PIPE, encoding="utf-8", check=True
    )
    return result.stdout.strip()


def origin_repo() -> str:
    remote = re.fullmatch(ORIGIN_PATTERN, run("git", "remote", "get-url", "origin"))
    if remote is None:
        raise ValueError("El remoto origin debe ser un repositorio de GitHub.")
    owner, name = remote.groups()
    return f"{owner}/{name.removesuffix('.git')}"


def graph(query: str, *fields: str) -> Any:
    return json.loads(run("gh", "api", "graphql", "-f", f"query={query}", *fields))[
        "data"
    ]


def ensure_development_link(repo: str, issue: int, pr: int) -> None:
    owner, name = repo.split("/", 1)
    fields = (
        "-f",
        f"owner={owner}",
        "-f",
        f"repo={name}",
        "-F",
        f"issue={issue}",
        "-F",
        f"pr={pr}",
    )
    state = graph(LINK_STATE, *fields)["repository"]
    if {"number": pr} not in state["issue"]["closedByPullRequestsReferences"]["nodes"]:
        graph(
            LINK_ISSUE,
            "-f",
            f"issue={state['issue']['id']}",
            "-f",
            f"pr={state['pullRequest']['id']}",
        )
        state = graph(LINK_STATE, *fields)["repository"]
    if {"number": pr} not in state["issue"]["closedByPullRequestsReferences"]["nodes"]:
        raise ValueError(
            "GitHub aún no confirma el enlace en Desarrollo. Ejecuta publish de nuevo."
        )


def issue_details(repo: str, number: int) -> Any:
    issue = json.loads(
        run(
            "gh",
            "issue",
            "view",
            str(number),
            "-R",
            repo,
            "--json",
            "number,title,state,url",
        )
    )
    if issue["state"] != "OPEN":
        raise ValueError(f"La issue #{number} debe estar abierta.")
    return issue


def start(args: argparse.Namespace, repo: str) -> None:
    if not re.fullmatch(SLUG_PATTERN, args.slug) or len(args.slug) > 60:
        raise ValueError(
            "Usa un slug de hasta 60 caracteres con letras minúsculas, dígitos y guiones."
        )
    if args.issue is None and (not args.title.strip() or args.body_file is None):
        raise ValueError("Para abrir una issue, indica --title y --body-file.")
    if args.issue is not None and args.body_file is not None:
        raise ValueError("Elige una issue existente o un cuerpo para una nueva issue.")
    if args.issue is not None and args.issue < 1:
        raise ValueError("Indica un número de issue positivo.")

    run("git", "fetch", "origin")
    run("git", "rev-parse", "--verify", "refs/remotes/origin/staging")
    if args.issue is None:
        url = run(
            "gh",
            "issue",
            "create",
            "-R",
            repo,
            "--title",
            args.title,
            "--body-file",
            "-",
            stdin=read_body(args.body_file),
        )
        number = int(url.rsplit("/", 1)[-1])
    else:
        number = args.issue
        url = issue_details(repo, number)["url"]
    print(f"Issue #{number}  {url}", flush=True)

    branch = f"{args.type}/{number}-{args.slug}"
    refs = run(
        "git",
        "for-each-ref",
        "--format=%(refname)",
        f"refs/heads/{branch}",
        f"refs/remotes/origin/{branch}",
    ).splitlines()
    if f"refs/heads/{branch}" in refs:
        run("git", "switch", branch)
    elif f"refs/remotes/origin/{branch}" in refs:
        run("git", "switch", "--track", "-c", branch, f"origin/{branch}")
    else:
        run("git", "switch", "--no-track", "-c", branch, "origin/staging")
    print(f"Rama  {branch}")


def read_body(path: Path) -> str:
    body = path.read_text(encoding="utf-8-sig").strip()
    if not body:
        raise ValueError("El archivo de descripción está vacío.")
    return body


def with_issue_reference(body: str, issue: int) -> str:
    if re.search(rf"(?mi)^(?:Refs|Closes) #{issue}[ \t]*$", body):
        return body
    body, replacements = re.subn(
        r"(?mi)^Closes #[ \t]*$", f"Refs #{issue}", body, count=1
    )
    if replacements:
        return body
    return f"{body.rstrip()}\n\nRefs #{issue}\n"


def publish(args: argparse.Namespace, repo: str) -> None:
    branch = run("git", "branch", "--show-current")
    match = re.fullmatch(BRANCH_PATTERN, branch)
    if match is None:
        raise ValueError("Ejecuta publish desde una rama de trabajo creada con start.")
    number = int(match[1])
    issue = issue_details(repo, number)
    candidates = json.loads(
        run(
            "gh",
            "pr",
            "list",
            "-R",
            repo,
            "--head",
            branch,
            "--state",
            "open",
            "--json",
            "number,url,baseRefName,isCrossRepository,body",
        )
    )
    own = [entry for entry in candidates if not entry["isCrossRepository"]]
    if len(own) > 1 or (own and own[0]["baseRefName"] != "staging"):
        raise ValueError(
            "La rama ya tiene una PR incompatible. Comprueba su destino en GitHub."
        )
    if not own and args.body_file is None:
        raise ValueError("Indica --body-file para abrir una PR nueva.")
    body = read_body(args.body_file) if not own else own[0]["body"] or ""
    referenced = with_issue_reference(body, number)

    # Publish only committed work, with an explicit destination on the work branch.
    run("git", "fetch", "origin", "staging")
    if run("git", "rev-list", "--count", "origin/staging..HEAD") == "0":
        raise ValueError("Crea al menos un commit de trabajo antes de abrir la PR.")
    run("git", "push", "-u", "origin", f"HEAD:refs/heads/{branch}")
    if own:
        pr, url = own[0]["number"], own[0]["url"]
        if referenced != body:
            run(
                "gh",
                "pr",
                "edit",
                str(pr),
                "-R",
                repo,
                "--body-file",
                "-",
                stdin=referenced,
            )
    else:
        url = run(
            "gh",
            "pr",
            "create",
            "-R",
            repo,
            "--head",
            branch,
            "--base",
            "staging",
            "--draft",
            "--title",
            args.title or issue["title"],
            "--body-file",
            "-",
            stdin=referenced,
        )
        pr = int(url.rsplit("/", 1)[-1])
    print(f"PR #{pr}  {url}", flush=True)
    ensure_development_link(repo, number, pr)
    print(f"Enlace verificado en Desarrollo  #{number} → #{pr}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Abre una issue, prepara su rama y publica la PR enlazada."
    )
    commands = parser.add_subparsers(dest="action", required=True)
    new = commands.add_parser(
        "start", help="Crea o retoma una issue y prepara su rama."
    )
    source = new.add_mutually_exclusive_group(required=True)
    source.add_argument("--issue", type=int)
    source.add_argument("--title")
    new.add_argument("--body-file", type=Path)
    new.add_argument("--type", choices=BRANCH_TYPES, default="feature")
    new.add_argument("--slug", required=True)
    submit = commands.add_parser(
        "publish", help="Publica los commits y enlaza la PR en Desarrollo."
    )
    submit.add_argument("--title")
    submit.add_argument("--body-file", type=Path)
    args = parser.parse_args(argv)
    try:
        action = start if args.action == "start" else publish
        action(args, origin_repo())
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Error: {error}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
