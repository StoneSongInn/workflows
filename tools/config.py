"""Read org.toml and work out what each repository should look like."""

from __future__ import annotations

import copy
import pathlib
import tomllib

ROOT = pathlib.Path(__file__).resolve().parents[1]

# Files every repository has an identical copy of, and where each comes from.
MANAGED = {
    ".editorconfig": "files/editorconfig",
    ".gitattributes": "files/gitattributes",
    ".github/CODEOWNERS": "files/CODEOWNERS",
    ".github/release.yml": "files/release.yml",
}

DEPENDABOT = ".github/dependabot.yml"


def merge(base: dict, over: dict) -> dict:
    """``base`` with ``over`` on top, table by table."""
    result = copy.deepcopy(base)
    for key, value in over.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = merge(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


def load(path: pathlib.Path = ROOT / "org.toml") -> dict:
    """org.toml, plus org.private.toml beside it if there is one.

    This repository is public, so private repositories go in that second file,
    which git ignores. In CI, where it's missing, they get the defaults.
    """
    org = tomllib.loads(path.read_text(encoding="utf-8"))
    private = path.with_name("org.private.toml")
    if private.is_file():
        org = merge(org, tomllib.loads(private.read_text(encoding="utf-8")))
    return org


def short_name(org: dict, name: str) -> str:
    """``tome`` for both ``tome`` and ``StoneSongInn/tome``.

    A fork keeps its owner, so it isn't mistaken for the original.
    """
    owner, slash, rest = name.partition("/")
    return rest if slash and owner.lower() == org["owner"].lower() else name


def repository(org: dict, name: str) -> dict | None:
    """The settings for one repository, or None if org.toml doesn't list it."""
    name = short_name(org, name)
    if name not in org["repos"]:
        return None
    repo = merge(org["defaults"], org["repos"][name])
    if repo["branching"] not in ("trunk", "develop"):
        raise ValueError(f"{name}: branching must be trunk or develop")
    if repo["branching"] == "develop":
        # develop reaches main as a merge commit, so the two stay related.
        repo["settings"]["allow_merge_commit"] = True
        # Merging a release pull request must not delete develop.
        repo["settings"]["delete_branch_on_merge"] = False
    return repo


def dependabot(repo: dict) -> str:
    """The dependabot.yml a repository should have."""
    lines = [
        "# Written by StoneSongInn/workflows (tools/sync.py); change org.toml there.",
        "# New releases wait a week, in case one is bad. Our own workflows don't.",
        "version: 2",
        "updates:",
    ]
    for ecosystem, directory in [("github-actions", "/"), *repo["ecosystems"]]:
        actions = ecosystem == "github-actions"
        lines += [f"  - package-ecosystem: {ecosystem}", f"    directory: {directory}"]
        if repo["branching"] == "develop":
            lines.append("    target-branch: develop")
        lines += [
            "    schedule:",
            "      interval: weekly",
            "    cooldown:",
            "      default-days: 7",
        ]
        if actions:
            lines.append('      exclude: ["StoneSongInn/*"]')
        lines += [
            "    commit-message:",
            f"      prefix: {'ci' if actions else 'build'}",
            "    groups:",
            f"      {'actions' if actions else ecosystem}:",
            '        patterns: ["*"]',
        ]
    return "\n".join(lines) + "\n"


def managed_files(repo: dict) -> dict[str, str]:
    """Path and exact contents of every file this repository shares."""
    files = {path: (ROOT / source).read_text(encoding="utf-8") for path, source in MANAGED.items()}
    files[DEPENDABOT] = dependabot(repo)
    if repo["community"]:
        for source in sorted((ROOT / "community").rglob("*")):
            if source.is_file():
                files[source.relative_to(ROOT / "community").as_posix()] = source.read_text(encoding="utf-8")
    return {path: text for path, text in files.items() if path not in repo["own_files"]}
