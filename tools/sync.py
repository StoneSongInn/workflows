#!/usr/bin/env python3
"""Write the shared files into a local checkout of another repository.

    python3 tools/sync.py ../tome                      # update the shared files
    python3 tools/sync.py ../tome --check              # only list what differs
    python3 tools/sync.py ../tome --starter ci triage  # add starter workflows too

The repository is named after the folder; pass --name if they differ. Starter
workflows (starters/) are pinned to this repository's latest release tag and
are never overwritten: once added, they belong to the repository. Nothing is
committed, so review the result with git diff.
"""

from __future__ import annotations

import argparse
import pathlib
import subprocess
import sys

import config


def latest_release() -> tuple[str, str]:
    """This repository's newest release tag and the commit it names."""

    def git(*args: str) -> str:
        return subprocess.run(["git", *args], cwd=config.ROOT, check=True, text=True, capture_output=True).stdout.strip()

    tags = git("tag", "--list", "v*", "--sort=-v:refname").splitlines()
    if not tags:
        sys.exit("error: this repository has no release tag to pin starter workflows to")
    return tags[0], git("rev-list", "-n1", tags[0])


def starter(name: str, tag: str, sha: str) -> str:
    text = (config.ROOT / "starters" / f"{name}.yml").read_text(encoding="utf-8")
    return text.replace("@PINNED", f"@{sha} # {tag}")


def sync(target: pathlib.Path, files: dict[str, str], check: bool = False) -> list[str]:
    """Write the files that differ, and return their paths."""
    changed = []
    for path, text in files.items():
        destination = target / path
        if destination.is_file() and destination.read_text(encoding="utf-8") == text:
            continue
        changed.append(path)
        if not check:
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_text(text, encoding="utf-8")
    return changed


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("target", type=pathlib.Path)
    parser.add_argument("--name", help="repository name in org.toml")
    parser.add_argument("--check", action="store_true", help="change nothing; exit 1 if a file differs")
    parser.add_argument("--starter", nargs="+", default=[], choices=["automerge", "ci", "compat", "milestone", "release", "triage", "wiki"])
    args = parser.parse_args()

    target = args.target.resolve()
    if not (target / ".git").exists():
        sys.exit(f"error: {target} is not a git checkout")
    name = args.name or target.name
    repo = config.repository(config.load(), name)
    if repo is None:
        sys.exit(f"error: org.toml has no [repos.{name}]")

    changed = sync(target, config.managed_files(repo), args.check)
    for path in changed:
        print(f"{'differs' if args.check else 'wrote'}  {path}")

    if args.starter and not args.check:
        tag, sha = latest_release()
        for item in args.starter:
            path = target / ".github/workflows" / f"{item}.yml"
            if path.exists():
                print(f"kept   {path.relative_to(target)} (already there)")
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(starter(item, tag, sha), encoding="utf-8")
            print(f"wrote  {path.relative_to(target)}")

    if not changed:
        print("The shared files are up to date.")
    return 1 if args.check and changed else 0


if __name__ == "__main__":
    sys.exit(main())
