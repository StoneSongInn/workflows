#!/usr/bin/env python3
"""Compare GitHub's settings with org.toml, and apply the differences.

    python3 tools/settings.py plan              # everything; changes nothing
    python3 tools/settings.py plan tome         # one repository
    python3 tools/settings.py apply tome        # apply the plan for one
    python3 tools/settings.py apply --org       # the organization's own settings
    python3 tools/settings.py apply --all       # the organization and every repository

It uses the GitHub CLI's login, so no token is stored anywhere. Organization
settings need one more scope: gh auth refresh -h github.com -s admin:org
Rulesets that org.toml doesn't define are reported and left alone.
"""

from __future__ import annotations

import argparse
import base64
import dataclasses
import json
import subprocess
import sys
import time
import urllib.parse
from typing import Any

import check
import config

ADMIN_ROLE = 5  # GitHub's id for the built-in "Repository admin" role


class ApiError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


def api(method: str, path: str, body: Any = None) -> Any:
    """Call the GitHub API through gh, and return the decoded response."""
    command = ["gh", "api", "--method", method, path]
    if body is not None:
        command += ["--input", "-"]
    result = subprocess.run(command, input=None if body is None else json.dumps(body),
                            text=True, capture_output=True, check=False)
    if result.returncode:
        try:
            error = json.loads(result.stdout)
            status, message = int(error.get("status", 0)), error.get("message", "")
        except ValueError:
            status, message = 0, result.stderr.strip()
        raise ApiError(status, f"{method} {path}: {message or result.stderr.strip()}")
    return json.loads(result.stdout) if result.stdout.strip() else None


@dataclasses.dataclass
class Change:
    summary: str
    method: str
    path: str
    body: Any = None


@dataclasses.dataclass
class Plan:
    changes: list[Change] = dataclasses.field(default_factory=list)
    notes: list[str] = dataclasses.field(default_factory=list)


def differences(want: dict, have: dict) -> list[str]:
    return [f"{key}: {json.dumps(have.get(key))} -> {json.dumps(value)}" for key, value in want.items() if have.get(key) != value]


def plan_organization(org: dict, call=api) -> Plan:
    plan = Plan()
    live = call("GET", f"orgs/{org['owner']}")
    changed = differences(org["org"]["settings"], live)
    if changed:
        plan.changes.append(Change("; ".join(changed), "PATCH", f"orgs/{org['owner']}", org["org"]["settings"]))
    for key, value in org["org"]["manual"].items():
        if key not in live:
            plan.notes.append(f"{key} isn't visible to this login")
        elif live[key] != value:
            plan.notes.append(f"set by hand, GitHub has no API for it: {key} should be {json.dumps(value)}")
    return plan


def rulesets(repo: dict) -> list[dict]:
    """The rulesets a repository should have."""
    protection = repo["protection"]
    develop = repo["branching"] == "develop"
    # main takes a merge commit from develop; everything else is squashed.
    branches = {"develop": "squash", "main": "merge"} if develop else {"main": "squash"}
    wanted = []
    for branch, method in branches.items():
        wanted.append({
            "name": branch,
            "target": "branch",
            "enforcement": "active",
            "conditions": {"ref_name": {"include": [f"refs/heads/{branch}"], "exclude": []}},
            "bypass_actors": [{"actor_id": ADMIN_ROLE, "actor_type": "RepositoryRole", "bypass_mode": "pull_request"}],
            "rules": [
                {"type": "deletion"},
                {"type": "non_fast_forward"},
                {"type": "pull_request", "parameters": {
                    "allowed_merge_methods": [method],
                    "dismiss_stale_reviews_on_push": True,
                    "require_code_owner_review": protection["approvals"] > 0,
                    "require_last_push_approval": False,
                    "required_approving_review_count": protection["approvals"],
                    "required_review_thread_resolution": protection["resolve_threads"],
                }},
                {"type": "required_status_checks", "parameters": {
                    "do_not_enforce_on_create": False,
                    "strict_required_status_checks_policy": False,
                    "required_status_checks": [{"context": protection["required_check"]}],
                }},
            ],
        })
    wanted.append({
        "name": "release tags",
        "target": "tag",
        "enforcement": "active",
        "conditions": {"ref_name": {"include": protection["tags"], "exclude": []}},
        "bypass_actors": [],
        "rules": [{"type": "deletion"}, {"type": "update"}],
    })
    return wanted


def ruleset_differences(want: dict, live: dict) -> list[str]:
    """What differs, ignoring parameters GitHub reports that we don't set."""
    changed = [key for key in ("target", "enforcement", "conditions", "bypass_actors") if want[key] != live.get(key)]
    rules = {rule["type"]: rule.get("parameters") or {} for rule in live.get("rules", [])}
    for rule in want["rules"]:
        have = rules.pop(rule["type"], None)
        if have is None:
            changed.append(f"add rule {rule['type']}")
            continue
        for key, value in rule.get("parameters", {}).items():
            if have.get(key) != value:
                changed.append(f"{key}: {json.dumps(have.get(key))} -> {json.dumps(value)}")
    return changed + [f"remove rule {name}" for name in rules]


def branch_has_check(call, base: str, branch: str, required: str) -> bool:
    """Whether the branch's ci.yml already reports the required check."""
    try:
        file = call("GET", f"{base}/contents/.github/workflows/ci.yml?ref={branch}")
    except ApiError as error:
        if error.status == 404:
            return False
        raise
    return check.reports_check(base64.b64decode(file["content"]).decode(), required)


def plan_rulesets(plan: Plan, repo: dict, base: str, call) -> None:
    try:
        live = {item["name"]: item["id"] for item in call("GET", f"{base}/rulesets?includes_parents=false")}
    except ApiError as error:
        if error.status != 403:
            raise
        plan.notes.append("rulesets skipped: GitHub's Free plan has them for public repositories only")
        return
    required = repo["protection"]["required_check"]
    for want in rulesets(repo):
        name = want["name"]
        number = live.pop(name, None)
        if want["target"] == "branch" and not branch_has_check(call, base, name, required):
            # Requiring a check nothing reports would block every pull request.
            plan.notes.append(f"ruleset {name!r} waits: ci.yml on {name} doesn't report {required!r} yet")
            continue
        if number is None:
            plan.changes.append(Change(f"create ruleset {name!r}", "POST", f"{base}/rulesets", want))
            continue
        changed = ruleset_differences(want, call("GET", f"{base}/rulesets/{number}"))
        if changed:
            plan.changes.append(Change(f"ruleset {name!r}: {'; '.join(changed)}", "PUT", f"{base}/rulesets/{number}", want))
    plan.notes += [f"ruleset {name!r} is not in org.toml; left alone" for name in live]


def plan_labels(plan: Plan, labels: dict, base: str, call) -> None:
    """Create or correct the shared labels. Any others are left alone."""
    live = {label["name"].lower(): label for label in call("GET", f"{base}/labels?per_page=100")}
    for name, want in labels.items():
        have = live.get(name.lower())
        if have is None:
            plan.changes.append(Change(f"create label {name!r}", "POST", f"{base}/labels", {"name": name, **want}))
        elif any(have.get(key) != value for key, value in want.items()):
            plan.changes.append(Change(f"correct label {name!r}", "PATCH", f"{base}/labels/{urllib.parse.quote(have['name'])}", want))


def switch(call, path: str) -> bool:
    """The state of a setting GitHub reports by status code or {"enabled": ...}."""
    try:
        answer = call("GET", path)
    except ApiError as error:
        if error.status == 404:
            return False
        raise
    return answer.get("enabled", True) if answer else True


def plan_repository(org: dict, name: str, call=api) -> Plan:
    plan = Plan()
    repo = config.repository(org, name)
    if repo is None:
        raise KeyError(f"org.toml has no [repos.{name}]")
    base = f"repos/{org['owner']}/{name}"
    try:
        live = call("GET", base)
    except ApiError as error:
        if error.status != 404:
            raise
        plan.notes.append("not on GitHub; skipped")
        return plan
    if live["visibility"] != repo["visibility"]:
        plan.notes.append(f"is {live['visibility']}, but org.toml says {repo['visibility']}; change whichever is wrong by hand")
    public = live["visibility"] == "public"

    changed = differences(repo["settings"], live)
    if changed:
        plan.changes.append(Change("; ".join(changed), "PATCH", base, repo["settings"]))

    for path, want in (("actions/permissions", repo["actions"]), ("actions/permissions/workflow", repo["workflow_token"])):
        changed = differences(want, call("GET", f"{base}/{path}"))
        if changed:
            plan.changes.append(Change("; ".join(changed), "PUT", f"{base}/{path}", want))

    security = repo["security"]
    switches = [("vulnerability_alerts", "vulnerability-alerts"), ("automated_security_fixes", "automated-security-fixes")]
    if public:
        switches.append(("private_vulnerability_reporting", "private-vulnerability-reporting"))
        analysis = live.get("security_and_analysis") or {}
        keys = ("secret_scanning", "secret_scanning_push_protection")
        want = {key: {"status": "enabled" if security[key] else "disabled"} for key in keys}
        have = {key: {"status": (analysis.get(key) or {}).get("status")} for key in keys}
        if want != have:
            summary = "; ".join(f"{key}: {have[key]['status']} -> {want[key]['status']}" for key in keys if want[key] != have[key])
            plan.changes.append(Change(summary, "PATCH", base, {"security_and_analysis": want}))
    # GitHub can report alerts as on while the dependency graph they need is off.
    # Turning alerts on again turns the graph on.
    if security["vulnerability_alerts"] and not switch(call, f"{base}/dependency-graph/sbom"):
        plan.changes.append(Change("turn on vulnerability_alerts and the dependency graph", "PUT", f"{base}/vulnerability-alerts"))
        switches = switches[1:]
    for key, path in switches:
        if switch(call, f"{base}/{path}") != security[key]:
            plan.changes.append(Change(f"turn {'on' if security[key] else 'off'} {key}", "PUT" if security[key] else "DELETE", f"{base}/{path}"))

    plan_labels(plan, org["labels"], base, call)
    plan_rulesets(plan, repo, base, call)
    return plan


def show(title: str, plan: Plan) -> None:
    print(f"\n{title}")
    for change in plan.changes:
        print(f"  ~ {change.summary}")
    for note in plan.notes:
        print(f"  ! {note}")
    if not plan.changes and not plan.notes:
        print("  up to date")


def apply(plan: Plan, call=api) -> bool:
    """Apply every change, carrying on past failures. True if all worked."""
    worked = True
    for change in plan.changes:
        try:
            call(change.method, change.path, change.body)
            print(f"  done    {change.summary}")
        except ApiError as error:
            worked = False
            print(f"  FAILED  {change.summary}\n          {error}")
    return worked


def settled(replan, waits=(0, 5, 15, 30), sleep=time.sleep) -> Plan:
    """Plan again until nothing is left to change: GitHub can take a moment to
    report what was just applied. Returns the last plan."""
    for wait in waits:
        sleep(wait)
        plan = replan()
        if not plan.changes:
            break
    return plan


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=["plan", "apply"])
    parser.add_argument("repos", nargs="*", help="names from org.toml")
    parser.add_argument("--org", action="store_true", help="the organization's own settings")
    parser.add_argument("--all", action="store_true", help="the organization and every repository")
    args = parser.parse_args()

    org = config.load()
    unknown = [name for name in args.repos if name not in org["repos"]]
    if unknown:
        parser.error(f"not in org.toml: {', '.join(unknown)}")
    everything = args.all or not (args.repos or args.org)
    if args.command == "apply" and everything and not args.all:
        parser.error("name what to apply: repositories, --org or --all")

    plans = []
    try:
        if args.org or everything:
            plans.append((f"{org['owner']} (organization)", lambda: plan_organization(org)))
        for name in org["repos"] if everything else args.repos:
            plans.append((name, lambda name=name: plan_repository(org, name)))
        plans = [(title, replan, replan()) for title, replan in plans]
    except ApiError as error:
        sys.exit(f"error: {error}")

    worked = True
    for title, replan, plan in plans:
        show(title, plan)
        if args.command != "apply" or not plan.changes:
            continue
        if not apply(plan):
            worked = False
            continue
        try:
            left = settled(replan).changes
        except ApiError as error:
            sys.exit(f"error: applied, but checking again failed: {error}")
        for change in left:
            print(f"  NOT YET  {change.summary}")
        print("  some changes don't show on GitHub yet; plan again later" if left else "  checked: GitHub shows every change")
        worked = worked and not left
    return 0 if worked else 1


if __name__ == "__main__":
    sys.exit(main())
