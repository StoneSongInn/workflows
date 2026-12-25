#!/usr/bin/env python3
"""Let a Dependabot pull request merge itself once CI passes, if the update is small.

    python3 tools/automerge.py StoneSongInn/tome 18            # turn on auto-merge
    python3 tools/automerge.py StoneSongInn/tome 18 --dry-run  # only say what it would do

Small means every dependency it updates is a patch or minor version, by the
metadata Dependabot writes into its commit. Anything else, such as a major
version, an update without that metadata, or a commit from someone else, is
left for a person. Merging still waits for the check the branch rules require.

The Dependabot workflow runs this with a token that can write, so it never runs
or checks out a pull request's code, and only reads its commits.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys

from settings import ApiError, api

DEPENDABOT = "dependabot[bot]"
SMALL = ("semver-patch", "semver-minor")

METADATA = re.compile(r"^updated-dependencies:\n(.*?)^\.\.\.$", re.MULTILINE | re.DOTALL)
DEPENDENCY = re.compile(r"^- dependency-name: (\S+)\n((?:  .*\n?)*)", re.MULTILINE)
UPDATE_TYPE = re.compile(r"^  update-type: version-update:(\S+)", re.MULTILINE)


def updates(message: str) -> list[tuple[str, str]]:
    """(dependency, update type) for each dependency a Dependabot commit updates.

    The type is "" when the commit doesn't say.
    """
    metadata = METADATA.search(message.replace("\r\n", "\n"))
    if not metadata:
        return []
    found = []
    for name, fields in DEPENDENCY.findall(metadata.group(1)):
        kind = UPDATE_TYPE.search(fields)
        found.append((name, kind.group(1) if kind else ""))
    return found


def decide(commits: list[dict], allowed: tuple[str, ...] = SMALL) -> tuple[bool, str]:
    """Whether to merge a pull request with these commits, and why."""
    if len(commits) != 1:
        return False, f"it has {len(commits)} commits; Dependabot makes one"
    author = (commits[0].get("author") or {}).get("login", "")
    if author != DEPENDABOT:
        return False, f"its commit is by {author or 'someone without a GitHub account'}, not Dependabot"
    found = updates(commits[0]["commit"]["message"])
    if not found:
        return False, "its commit doesn't say what it updates"
    big = [f"{name} ({kind or 'unknown'})" for name, kind in found if kind not in allowed]
    if big:
        return False, "too big to merge without a person: " + ", ".join(big)
    return True, f"{len(found)} update(s), all {' or '.join(sorted({kind for _, kind in found}))}"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("repo", help="owner/name")
    parser.add_argument("number", type=int)
    parser.add_argument("--allow", nargs="+", default=list(SMALL), help="update types that may merge themselves; words in one argument count separately")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    try:
        pull = api("GET", f"repos/{args.repo}/pulls/{args.number}")
        if pull["user"]["login"] != DEPENDABOT or pull["state"] != "open":
            print(f"#{args.number}: not an open Dependabot pull request; leaving it alone")
            return 0
        merge, reason = decide(api("GET", f"repos/{args.repo}/pulls/{args.number}/commits"), tuple(word for arg in args.allow for word in arg.split()))
    except ApiError as error:
        sys.exit(f"error: {error}")
    print(f"#{args.number}: {'merging once CI passes' if merge else 'leaving it for a person'}: {reason}")
    if not merge or args.dry_run:
        return 0
    # The REST API can't turn on auto-merge, so this goes through gh's GraphQL call.
    result = subprocess.run(["gh", "pr", "merge", str(args.number), "--repo", args.repo, "--auto", "--squash"],
                            text=True, capture_output=True, check=False)
    print((result.stdout + result.stderr).strip())
    return result.returncode


if __name__ == "__main__":
    sys.exit(main())
