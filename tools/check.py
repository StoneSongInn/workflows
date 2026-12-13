#!/usr/bin/env python3
"""Check a repository, pull request or release against the standards.

    python3 tools/check.py repo ../tome
    python3 tools/check.py pr --title "feat: add dice" --base main --head feat/dice
    python3 tools/check.py release ../tome --tag v1.2.0 --notes notes.md

The Standards and Release workflows run this. Standard library only.
"""

from __future__ import annotations

import argparse
import os
import pathlib
import re
import subprocess
import sys
import urllib.parse

import config

TYPES = ("feat", "fix", "docs", "test", "refactor", "perf", "build", "ci", "chore", "revert")
TITLE = re.compile(rf"^(?:{'|'.join(TYPES)})(?:\([a-z0-9._/-]+\))?!?: \S.*[^.\s]$")
TAG = re.compile(r"^v(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-[0-9A-Za-z.-]+)?$")

REQUIRED = ("README.md", "LICENSE", "Makefile", ".gitignore", ".github/workflows/ci.yml")
REQUIRED_TARGETS = ("lint", "test")

USES = re.compile(r"^\s*(?:-\s*)?uses:\s*['\"]?([^\s'\"#]+)", re.MULTILINE)
PINNED = re.compile(r"^[\w.-]+/[\w./-]+@[0-9a-f]{40}$")

Problems = list[str]


def tracked(root: pathlib.Path) -> list[str]:
    """Paths git tracks, so build output and ignored files aren't checked."""
    out = subprocess.run(["git", "ls-files", "-z"], cwd=root, check=True, capture_output=True).stdout
    return [path for path in out.decode().split("\0") if path and (root / path).is_file()]


def check_required(root: pathlib.Path, repo: dict) -> Problems:
    if repo["community"]:  # .github holds only text, so it has nothing to make
        wanted: tuple[str, ...] = ("README.md", ".github/workflows/ci.yml")
    else:
        wanted = REQUIRED
    problems = [f"{path}: missing" for path in wanted if not (root / path).is_file()]
    makefile = root / "Makefile"
    if "Makefile" in wanted and makefile.is_file():
        text = makefile.read_text(encoding="utf-8")
        problems += [f"Makefile: no {name!r} target" for name in REQUIRED_TARGETS if not re.search(rf"^{name}\s*:(?!=)", text, re.MULTILINE)]
    return problems


def check_shared(root: pathlib.Path, repo: dict) -> Problems:
    problems = []
    for path, text in config.managed_files(repo).items():
        file = root / path
        if not file.is_file():
            problems.append(f"{path}: missing; run tools/sync.py")
        elif file.read_text(encoding="utf-8") != text:
            problems.append(f"{path}: differs from the shared copy; run tools/sync.py, or list it in own_files")
    return problems


def check_workflows(root: pathlib.Path, repo: dict) -> Problems:
    problems = []
    folder = root / ".github/workflows"
    for path in sorted([*folder.glob("*.yml"), *folder.glob("*.yaml")]):
        name = path.relative_to(root).as_posix()
        text = path.read_text(encoding="utf-8")
        code = re.sub(r"(^|\s)#.*", r"\1", text)
        if not re.search(r"^permissions:", code, re.MULTILINE):
            problems.append(f"{name}: no top-level permissions")
        if "pull_request_target" in code:
            problems.append(f"{name}: pull_request_target runs with write access on strangers' code; don't use it")
        for action in USES.findall(code):
            if not action.startswith(("./", "$/")) and not PINNED.match(action):
                problems.append(f"{name}: {action} is not pinned to a full commit SHA")
        jobs = code.partition("\njobs:")[2]
        for block in re.split(r"^  (?=[\w-]+:)", jobs, flags=re.MULTILINE)[1:]:
            if re.search(r"^    runs-on:", block, re.MULTILINE) and not re.search(r"^    timeout-minutes:", block, re.MULTILINE):
                problems.append(f"{name}: job {block.partition(':')[0]!r} has no timeout-minutes")
    ci = folder / "ci.yml"
    check = repo["protection"]["required_check"]
    if ci.is_file() and not reports_check(ci.read_text(encoding="utf-8"), check):
        problems.append(f".github/workflows/ci.yml: no job named {check!r}, which the branch rules require")
    return problems


def reports_check(workflow: str, check: str) -> bool:
    return bool(re.search(rf"^    name:\s*['\"]?{re.escape(check)}['\"]?\s*$", workflow, re.MULTILINE))


FENCE = re.compile(r"^(```|~~~).*?^\1", re.MULTILINE | re.DOTALL)
COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
CODE = re.compile(r"`[^`\n]+`")
LINK = re.compile(r"\]\(\s*<?([^)\s>]+)")


def check_docs(root: pathlib.Path, repo: dict) -> Problems:
    """A title in the README, and no broken relative links.

    Wiki pages are skipped: they link to each other by page name.
    """
    problems = []
    readme = root / "README.md"
    if readme.is_file():
        text = FENCE.sub("", readme.read_text(encoding="utf-8"))
        if len(re.findall(r"^# \S", text, re.MULTILINE)) != 1:
            problems.append("README.md: should have exactly one top-level heading")
    for name in tracked(root):
        path = root / name
        if path.suffix != ".md" or "wiki" in pathlib.PurePath(name).parts[:-1]:
            continue
        text = CODE.sub("", COMMENT.sub("", FENCE.sub("", path.read_text(encoding="utf-8"))))
        for link in LINK.findall(text):
            if re.match(r"[a-z][a-z0-9+.-]*:|//|#", link, re.IGNORECASE):
                continue
            relative = urllib.parse.unquote(re.split(r"[?#]", link)[0])
            destination = root / relative.lstrip("/") if relative.startswith("/") else path.parent / relative
            # A link above the root is GitHub's own page, such as ../../issues.
            if not pathlib.Path(os.path.normpath(destination)).is_relative_to(root):
                continue
            if not destination.exists():
                problems.append(f"{name}: broken link to {link}")
    return problems


def check_changelog(root: pathlib.Path, repo: dict) -> Problems:
    changelog = root / "CHANGELOG.md"
    if changelog.is_file() and not re.search(r"^## \[Unreleased\]", changelog.read_text(encoding="utf-8"), re.MULTILINE):
        return ["CHANGELOG.md: no '## [Unreleased]' section"]
    return []


CHECKS = {
    "required files": check_required,
    "shared files": check_shared,
    "workflows": check_workflows,
    "documentation": check_docs,
    "changelog": check_changelog,
}


def check_pr(repo: dict, name: str, title: str, base: str, head: str, head_repo: str) -> Problems:
    problems = []
    if not TITLE.match(title):
        problems.append(
            f"title {title!r} is not a Conventional Commit such as 'feat(dice): add exploding dice' "
            f"(types: {', '.join(TYPES)}; no period at the end)"
        )
    if repo["branching"] == "develop" and base == "main" and (head != "develop" or head_repo.lower() != name.lower()):
        problems.append(f"pull requests into main come only from {name}'s develop; open this one against develop")
    return problems


def check_release(root: pathlib.Path, tag: str) -> tuple[Problems, str]:
    """Problems with releasing ``tag``, and its changelog section if there is one."""
    if not TAG.match(tag):
        return [f"tag {tag!r} is not vX.Y.Z"], ""
    version, problems, notes = tag[1:], [], ""
    file = root / "VERSION"
    if file.is_file() and file.read_text(encoding="utf-8").strip() != version:
        problems.append(f"VERSION does not say {version}")
    changelog = root / "CHANGELOG.md"
    if changelog.is_file():
        section = re.search(
            rf"^## \[{re.escape(version)}\][^\n]*\n(.*?)(?=^## |^\[[^\]]+\]: |\Z)",
            changelog.read_text(encoding="utf-8"),
            re.MULTILINE | re.DOTALL,
        )
        notes = section.group(1).strip() if section else ""
        if not notes:
            problems.append(f"CHANGELOG.md has no notes for {version}")
    return problems, notes


def report(title: str, problems: Problems) -> bool:
    print(f"{'FAIL' if problems else 'ok  '} {title}")
    for problem in problems:
        print(f"     {problem}")
        if os.environ.get("GITHUB_ACTIONS"):
            escaped = problem.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
            print(f"::error title={title}::{escaped}")
    return not problems


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    one = commands.add_parser("repo")
    one.add_argument("path", type=pathlib.Path)
    one.add_argument("--repo", help="name in org.toml; defaults to the folder's")
    two = commands.add_parser("pr")
    two.add_argument("--repo", default="")
    two.add_argument("--title", required=True)
    two.add_argument("--base", required=True)
    two.add_argument("--head", required=True)
    two.add_argument("--head-repo", default="")
    three = commands.add_parser("release")
    three.add_argument("path", type=pathlib.Path)
    three.add_argument("--tag", required=True)
    three.add_argument("--notes", type=pathlib.Path, help="write the changelog section here")
    args = parser.parse_args()

    if args.command == "release":
        problems, notes = check_release(args.path.resolve(), args.tag)
        if args.notes:
            args.notes.write_text(notes + "\n" if notes else "", encoding="utf-8")
        return 0 if report("release", problems) else 1

    org = config.load()
    name = args.repo or (args.path.resolve().name if args.command == "repo" else "")
    repo = config.repository(org, name)
    if repo is None:
        # A fork, or a repository nobody has added to org.toml yet.
        print(f"note: {name or 'this repository'} is not in org.toml, so the defaults apply")
        repo = config.merge(org["defaults"], {"own_files": [config.DEPENDABOT]})
    if args.command == "pr":
        return 0 if report("pull request", check_pr(repo, name, args.title, args.base, args.head, args.head_repo)) else 1
    root = args.path.resolve()
    results = [report(title, check(root, repo)) for title, check in CHECKS.items()]
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
