#!/usr/bin/env python3
"""Fill in what can be worked out about a repository's issues and pull requests.

    python3 tools/triage.py run StoneSongInn/tome            # fill things in
    python3 tools/triage.py run StoneSongInn/tome --dry-run  # only say what it would do
    python3 tools/triage.py milestone StoneSongInn/tome --name "Phone layout" \\
        --outcome "Every page works on a phone." --tasks "Fix the menu; Test on iOS"

Each run goes over everything open and changes only what's wrong, so it can run
at any time and as often as needed. What it does: standards/planning.md.

The Triage and Milestone workflows run this with a token that can write, so it
never runs or checks out a pull request's code, and only reads its text.
"""

from __future__ import annotations

import argparse
import re
import sys
from typing import Any

import check
from settings import ApiError, api

TYPE_LABELS = {
    "feat": "enhancement",
    "fix": "bug",
    "docs": "documentation",
    **dict.fromkeys(("test", "refactor", "perf", "build", "ci", "chore", "revert"), "maintenance"),
}
CAN_WRITE = {"admin", "maintain", "write"}

COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
CLOSES = re.compile(r"\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?):?\s+#(\d+)", re.IGNORECASE)
BRANCH_ISSUE = re.compile(r"^[\w-]+/(\d+)(?:-|$)")
WHAT = re.compile(r"(^## (?:What and why|Summary)[ \t]*\n)(.*?)(?=^## |\Z)", re.MULTILINE | re.DOTALL)
TITLE_ITEM = re.compile(r"^- \[ \] (?=(?:The title is a Conventional Commit|Title follows Conventional Commits))", re.MULTILINE)
TRAILER = re.compile(r"^[a-z][\w-]*-by: .*$", re.MULTILINE | re.IGNORECASE)
NEEDS = re.compile(r"^(?:#+ Needs[ \t]*\n+|\**Needs:?\**[ \t]+)(?=\S*#\d)([^\n]*)", re.MULTILINE)
REFERENCE = re.compile(r"(?<![\w/])#(\d+)")
PROGRESS = re.compile(r"\n*^\*\*Progress:\*\*.*\Z", re.MULTILINE | re.DOTALL)
MILESTONE = re.compile(r"^M(\d+)\b")


def visible(text: str | None) -> str:
    """Text without HTML comments, which templates use for instructions."""
    return COMMENT.sub("", (text or "").replace("\r\n", "\n"))


def needs(body: str | None) -> list[int]:
    """The issues a body says it needs: "Needs #2 and #11 (PR #42). ..."."""
    found: list[int] = []
    for line in NEEDS.findall(visible(body)):
        sentence = re.sub(r"\([^)]*\)", "", line).split(". ")[0]
        found += [int(number) for number in REFERENCE.findall(sentence)]
    return list(dict.fromkeys(found))


def closes(body: str | None) -> list[int]:
    return list(dict.fromkeys(int(number) for number in CLOSES.findall(visible(body))))


def labels_for(title: str) -> set[str]:
    if not check.TITLE.match(title):
        return set()
    prefix = title.partition(":")[0]
    labels = {TYPE_LABELS[re.match(r"[a-z]+", prefix).group()]}
    return labels | {"breaking"} if prefix.endswith("!") else labels


def describe(commits: list[str]) -> str:
    """A description from commit messages: the message itself if there's one."""
    # A comment after @ stops a copied name from notifying anyone.
    messages = [TRAILER.sub("", message).strip().replace("@", "@<!-- -->") for message in commits]
    messages = [message for message in messages if message and not message.startswith("Merge ")]
    if len(messages) == 1:
        subject, _, rest = messages[0].partition("\n")
        return rest.strip() or subject
    return "\n".join(f"- {message.splitlines()[0]}" for message in messages)


def fill_body(body: str | None, title: str, commits: list[str], issue: int | None) -> str:
    """The pull request's body with its empty parts filled in."""
    body = (body or "").replace("\r\n", "\n")
    summary = describe(commits)
    if not visible(body).strip():
        body = f"## What and why\n\n{summary}\n" if summary else body
    else:
        section = WHAT.search(body)
        if section and summary and not visible(section.group(2)).strip():
            body = body[: section.end(1)] + f"\n{summary}\n\n" + body[section.end():]
    if issue and issue not in closes(body):
        section = WHAT.search(body)
        end = section.end() if section else len(body)
        body = body[:end].rstrip() + f"\n\nCloses #{issue}\n\n" + body[end:]
    if check.TITLE.match(title):
        body = TITLE_ITEM.sub("- [x] ", body)
    return body


def progress(issues: list[dict], blocked: dict[int, list[int]]) -> str:
    """The part of a milestone's description that is kept up to date."""
    done = sum(issue["state"] == "closed" for issue in issues)
    still_open = sorted(issue["number"] for issue in issues if issue["state"] == "open")
    lines = [f"**Progress:** {done} of {len(issues)} done."]
    ready = [f"#{number}" for number in still_open if not blocked.get(number)]
    waiting = [f"#{number} (needs {', '.join(f'#{n}' for n in blocked[number])})" for number in still_open if blocked.get(number)]
    if ready:
        lines.append(f"**Ready:** {', '.join(ready)}.")
    if waiting:
        lines.append(f"**Waiting:** {', '.join(waiting)}.")
    if issues and not still_open:
        lines.append("Everything is done, so this can be closed.")
    return "\n\n".join(lines)


class Triage:
    def __init__(self, repo: str, call=api, dry_run: bool = False):
        self.base, self.call, self.dry_run = f"repos/{repo}", call, dry_run
        self.repo, self.failed = repo, False
        self.states: dict[int, str | None] = {}
        self.insiders: dict[str, bool] = {}

    def pages(self, path: str) -> list[dict]:
        found: list[dict] = []
        for page in range(1, 11):
            batch = self.call("GET", f"{self.base}/{path}{'&' if '?' in path else '?'}per_page=100&page={page}")
            found += batch
            if len(batch) < 100:
                break
        return found

    def change(self, what: str, method: str, path: str, body: Any) -> None:
        print(f"  {'would ' if self.dry_run else ''}{what}")
        if self.dry_run:
            return
        try:
            self.call(method, f"{self.base}/{path}", body)
        except ApiError as error:  # one failure shouldn't stop the rest
            self.failed = True
            print(f"  FAILED: {error}")

    def state(self, number: int) -> str | None:
        """open, closed, or None if there's no such issue here."""
        if number not in self.states:
            try:
                self.states[number] = self.call("GET", f"{self.base}/issues/{number}")["state"]
            except ApiError as error:
                if error.status not in (404, 410):
                    raise
                self.states[number] = None
        return self.states[number]

    def insider(self, item: dict) -> bool:
        """Whether a person who can write to the repository opened it.

        Not author_association: it hides private organization membership from
        the token workflows have, so a maintainer can look like a stranger.
        """
        user = item["user"]
        if user["type"] == "Bot":
            return False
        login = user["login"]
        if login not in self.insiders:
            try:
                permission = self.call("GET", f"{self.base}/collaborators/{login}/permission")["permission"]
            except ApiError as error:
                if error.status != 404:
                    raise
                permission = "none"
            self.insiders[login] = permission in CAN_WRITE
        return self.insiders[login]

    def set_labels(self, item: dict, want: set[str], managed: set[str]) -> None:
        """Make the managed labels exactly ``want``, and leave the others."""
        have = {label["name"] for label in item["labels"]}
        new = (have - managed) | want
        if new != have:
            self.change(f"#{item['number']}: labels {sorted(new)}", "PUT", f"issues/{item['number']}/labels", {"labels": sorted(new)})

    def pull_request(self, item: dict, issues: dict[int, dict]) -> None:
        number, title = item["number"], item["title"]
        pull = self.call("GET", f"{self.base}/pulls/{number}")
        bot = item["user"]["type"] == "Bot"
        wanted = labels_for(title)
        if wanted:  # an unclear title leaves labels set by hand alone
            self.set_labels(item, wanted, set(TYPE_LABELS.values()) | {"breaking"})

        body = item["body"] or ""
        if not bot:
            same_repo = ((pull["head"].get("repo") or {}).get("full_name") or "").lower() == self.repo.lower()
            branch = BRANCH_ISSUE.match(pull["head"]["ref"]) if same_repo else None
            issue = int(branch.group(1)) if branch else None
            if issue not in issues:
                issue = None
            commits = [entry["commit"]["message"] for entry in self.pages(f"pulls/{number}/commits")]
            filled = fill_body(body, title, commits, issue)
            if filled.strip() != body.replace("\r\n", "\n").strip():
                self.change(f"#{number}: fill in the description", "PATCH", f"pulls/{number}", {"body": filled})
                body = filled

        linked = [issues[n] for n in closes(body) if n in issues]
        update: dict[str, Any] = {}
        if not item["assignees"] and self.insider(item):
            update["assignees"] = [item["user"]["login"]]
        milestone = next((issue["milestone"] for issue in linked if issue["milestone"]), None)
        if not item["milestone"] and milestone:
            update["milestone"] = milestone["number"]
        if update:
            self.change(f"#{number}: set {update}", "PATCH", f"issues/{number}", update)
        if self.insider(item):
            for issue in linked:
                if not issue["assignees"]:
                    self.change(f"#{issue['number']}: assign the author of #{number}", "PATCH", f"issues/{issue['number']}", {"assignees": [item["user"]["login"]]})

    def run(self) -> None:
        items = self.pages("issues?state=open")
        self.states.update({item["number"]: "open" for item in items})
        issues = {item["number"]: item for item in items if "pull_request" not in item}

        blocked = {}
        for number, issue in issues.items():
            blocked[number] = [n for n in needs(issue["body"]) if n != number and self.state(n) == "open"]
            want = {"blocked"} if blocked[number] else set()
            unplanned = not issue["milestone"] and not issue["assignees"]
            if unplanned and issue["user"]["type"] != "Bot" and not self.insider(issue):
                want.add("needs triage")
            self.set_labels(issue, want, {"blocked", "needs triage"})

        for item in items:
            if "pull_request" in item:
                self.pull_request(item, issues)

        for milestone in self.pages("milestones?state=open"):
            members = [item for item in self.pages(f"issues?state=all&milestone={milestone['number']}") if "pull_request" not in item]
            if not members:
                continue
            before = (milestone["description"] or "").replace("\r\n", "\n")
            after = f"{PROGRESS.sub('', before).rstrip()}\n\n{progress(members, blocked)}".strip()
            if after != before.strip():
                self.change(f"milestone {milestone['title']!r}: update progress", "PATCH", f"milestones/{milestone['number']}", {"description": after})

    def milestone(self, name: str, outcome: str, due: str, tasks: list[str]) -> None:
        """Start a milestone, numbered after the last, with an issue for each task."""
        numbers = [int(m.group(1)) for entry in self.pages("milestones?state=all") if (m := MILESTONE.match(entry["title"]))]
        title = f"M{max(numbers, default=-1) + 1} — {name}"
        body = {"title": title, "description": outcome}
        if due:
            body["due_on"] = f"{due}T12:00:00Z"
        print(f"  {'would ' if self.dry_run else ''}create milestone {title!r} with {len(tasks)} tasks")
        if self.dry_run:
            return
        number = self.call("POST", f"{self.base}/milestones", body)["number"]
        created = []
        for task in tasks:
            made = self.call("POST", f"{self.base}/issues", {"title": task, "milestone": number, "body": TASK_BODY})
            created.append({"number": made["number"], "state": "open"})
            print(f"  created #{made['number']} {task!r}")
        if created:
            # Not worked out by run(): GitHub's lists can miss an issue just made.
            description = f"{outcome}\n\n{progress(created, {})}"
            self.call("PATCH", f"{self.base}/milestones/{number}", {"description": description})


TASK_BODY = """\
<!-- If other issues have to be done first, start with a line such as: Needs #8 and #9. -->

## What to add

<!-- The result, and any decisions already made. Say what's left out, too. -->

## Tests

<!-- How we'll know it works, including what should fail. -->
"""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    one = commands.add_parser("run")
    two = commands.add_parser("milestone")
    for command in (one, two):
        command.add_argument("repo", help="owner/name")
        command.add_argument("--dry-run", action="store_true")
    two.add_argument("--name", required=True)
    two.add_argument("--outcome", required=True, help="what works when it's done")
    two.add_argument("--due", default="", help="YYYY-MM-DD")
    two.add_argument("--tasks", default="", help="issue titles, separated by semicolons")
    args = parser.parse_args()

    triage = Triage(args.repo, dry_run=args.dry_run)
    print(args.repo)
    try:
        if args.command == "run":
            triage.run()
        else:
            if args.due and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", args.due):
                sys.exit("error: --due must be YYYY-MM-DD")
            triage.milestone(args.name.strip(), args.outcome.strip(), args.due, [task.strip() for task in args.tasks.split(";") if task.strip()])
    except ApiError as error:
        sys.exit(f"error: {error}")
    return 1 if triage.failed else 0


if __name__ == "__main__":
    sys.exit(main())
