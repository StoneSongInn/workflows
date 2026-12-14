#!/usr/bin/env python3
"""Keep one issue about whether a repository still agrees with another project.

    REPORT="..." python3 tools/compat.py StoneSongInn/scribe --upstream Tome \\
        --agrees false --run-url https://github.com/... [--dry-run]

It opens the issue when they stop agreeing, updates it while they don't, and
closes it when they do again. The Compatibility workflow runs this with a token
that can write, so it only handles the report as text. The report comes from
the environment, because it can be long. Standard library only.
"""

from __future__ import annotations

import argparse
import os
import re
import sys

from settings import ApiError, api

BOT = "github-actions[bot]"  # who the workflow's token acts as


def marker(upstream: str) -> str:
    """The first line of the issue's body, which it's found by."""
    return f"<!-- compat: {re.sub(r'[^a-z0-9]+', '-', upstream.lower()).strip('-')} -->"


def clean(report: str) -> str:
    """The report without broken characters, and unable to notify anyone."""
    report = report.encode("utf-8", "ignore").decode().replace("\0", "")
    return report.replace("@", "@\u200b").strip() or "The check gave no details. The run's log has more."


def issue_body(repo: str, upstream: str, report: str, run_url: str) -> str:
    name = repo.partition("/")[2]
    return "\n\n".join((
        marker(upstream),
        f"The scheduled check found that {name} and {upstream} don't agree. One of them may have to change.",
        clean(report),
        f"---\nFrom [the latest run]({run_url}). Each run updates this issue, and closes it when they agree again.",
    ))


def find(base: str, upstream: str, call) -> dict | None:
    """The open issue, if there is one.

    Anyone can write the marker in an issue, so only the bot's own count.
    """
    for page in range(1, 11):
        batch = call("GET", f"{base}/issues?state=open&creator={BOT.replace('[', '%5B').replace(']', '%5D')}&per_page=100&page={page}")
        for item in batch:
            mine = item["user"]["login"] == BOT and "pull_request" not in item
            if mine and (item["body"] or "").startswith(marker(upstream)):
                return item
        if len(batch) < 100:
            break
    return None


def update(repo: str, upstream: str, agrees: bool, report: str, run_url: str, call=api, dry_run: bool = False) -> str:
    """Bring the issue up to date, and say what was done."""
    base = f"repos/{repo}"
    issue = find(base, upstream, call)
    would = "would " if dry_run else ""
    if agrees and not issue:
        return "They agree, and there's no issue to close."
    if agrees:
        if not dry_run:
            call("POST", f"{base}/issues/{issue['number']}/comments", {"body": f"They agree again, as of [this run]({run_url})."})
            call("PATCH", f"{base}/issues/{issue['number']}", {"state": "closed", "state_reason": "completed"})
        return f"{would}close #{issue['number']}: they agree again"
    body = issue_body(repo, upstream, report, run_url)
    if issue:
        if not dry_run:
            call("PATCH", f"{base}/issues/{issue['number']}", {"body": body})
        return f"{would}update #{issue['number']}"
    title = f"fix: {repo.partition('/')[2]} and {upstream} no longer agree"
    if dry_run:
        return f"would open {title!r}"
    return f"opened #{call('POST', f'{base}/issues', {'title': title, 'body': body})['number']}"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("repo", help="owner/name")
    parser.add_argument("--upstream", required=True, help="the project compared with, such as Tome")
    parser.add_argument("--agrees", required=True, choices=["true", "false"])
    parser.add_argument("--run-url", required=True)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    if not marker(args.upstream).removeprefix("<!-- compat: ").removesuffix(" -->"):
        parser.error("--upstream needs a letter or digit")
    try:
        print(update(args.repo, args.upstream, args.agrees == "true", os.environ.get("REPORT", ""), args.run_url, dry_run=args.dry_run))
    except ApiError as error:
        sys.exit(f"error: {error}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
