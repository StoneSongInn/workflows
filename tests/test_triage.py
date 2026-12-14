import pathlib
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "tools"))

import config
import triage
from settings import ApiError

TEMPLATE = (config.ROOT / "community/.github/pull_request_template.md").read_text()
COMMITS = ["feat: add dice\n\nThey roll, says @someone.\n\nCo-Authored-By: X <x@example.com>"]


def issue(number, body="", state="open", milestone=None, labels=(), assignees=(), author="andy", **more):
    return {
        "number": number, "title": f"Task {number}", "body": body, "state": state,
        "milestone": milestone, "labels": [{"name": name} for name in labels], "assignees": [{"login": name} for name in assignees],
        "user": {"login": author, "type": "User"}, **more,
    }


def pull(number, title, body="", **more):
    return issue(number, body, pull_request={}, **more) | {"title": title}


class GitHub:
    """Enough of the API to run against, applying what's written to it."""

    def __init__(self, items, milestones=(), branch="feat/x", repo="o/r", commits=COMMITS):
        self.items, self.milestones = {item["number"]: item for item in items}, {m["number"]: m for m in milestones}
        self.branch, self.repo, self.commits, self.writes = branch, repo, commits, []

    def __call__(self, method, path, body=None):
        path, _, query = path.removeprefix("repos/o/r/").partition("?")
        parts = path.split("/")
        if method != "GET":
            self.writes.append((method, path, body))
            if method == "POST":
                self.made = getattr(self, "made", 8) + 1
                self.milestones.setdefault(self.made, {})
                return {"number": self.made}
            if path.endswith("/labels"):
                self.items[int(parts[1])]["labels"] = [{"name": name} for name in body["labels"]]
            elif parts[0] == "milestones":
                self.milestones[int(parts[1])].update(body)
            else:
                item = self.items[int(parts[1])]
                item.update({key: value for key, value in body.items() if key == "body"})
                if "assignees" in body:
                    item["assignees"] = [{"login": name} for name in body["assignees"]]
                if "milestone" in body:
                    item["milestone"] = self.milestones[body["milestone"]]
            return None
        if parts[0] == "collaborators":
            return {"permission": "admin" if parts[1] == "andy" else "read"}
        if path == "issues":
            found = list(self.items.values())
            if "milestone=" in query:
                number = int(query.split("milestone=")[1].split("&")[0])
                return [item for item in found if (item["milestone"] or {}).get("number") == number]
            return [item for item in found if item["state"] == "open"]
        if path == "milestones":
            return list(self.milestones.values())
        if path.endswith("/commits"):
            return [{"commit": {"message": message}} for message in self.commits]
        if parts[0] == "pulls":
            return {"head": {"ref": self.branch, "repo": {"full_name": self.repo}}}
        if int(parts[1]) not in self.items:
            raise ApiError(404, "no")
        return self.items[int(parts[1])]


def run(github):
    with mock.patch("builtins.print"):
        triage.Triage("o/r", github).run()
    return github


def labels(item):
    return {label["name"] for label in item["labels"]}


class Text(unittest.TestCase):
    def test_needs(self):
        for body, want in {
            "Needs #2 and #11 (PR #42). **Needs a person.** See #9.": [2, 11],
            "Needs #15 and the production application from #2.": [15, 2],
            "### Needs\n\n#8 and #9\n\n### What to add\n\nMore than #7.": [8, 9],
            "### Needs\n\n_No response_\n\n### What to add\n\n#7": [],
            "Needs everything above.": [],
            "Closes #11. It needs #3.": [],
            "Needs o/r#5 and #6.": [6],
            "<!-- Needs #8 and #9. -->": [],
            "Needs #1.\r\n\r\nMore": [1],
            None: [],
        }.items():
            self.assertEqual(triage.needs(body), want, body)

    def test_closes_ignores_the_templates_example(self):
        self.assertEqual(triage.closes(TEMPLATE), [])
        self.assertEqual(triage.closes("Closes #3, fixes: #4 and discloses #5"), [3, 4])

    def test_labels(self):
        self.assertEqual(triage.labels_for("feat(x)!: add dice"), {"enhancement", "breaking"})
        self.assertEqual(triage.labels_for("ci: pin it"), {"maintenance"})
        self.assertEqual(triage.labels_for("Add dice"), set())
        self.assertEqual(set(triage.TYPE_LABELS), set(triage.check.TYPES))
        self.assertLessEqual({*triage.TYPE_LABELS.values(), "breaking", "blocked", "needs triage"}, set(config.load()["labels"]))

    def test_fills_the_template(self):
        body = triage.fill_body(TEMPLATE, "feat: add dice", COMMITS, 12)
        self.assertIn("## What and why\n\nThey roll, says @<!-- -->someone.\n\nCloses #12\n\n## How it was checked", body)
        self.assertNotIn("Co-Authored-By", body)
        self.assertIn("- [x] The title is", body)
        self.assertEqual(body.count("- [x]"), 1)  # nothing else is ticked for the author
        self.assertEqual(triage.fill_body(body, "feat: add dice", COMMITS, 12), body)

    def test_never_replaces_what_someone_wrote(self):
        body = "## Summary\n\nMine.\n\n## Checklist\n"
        self.assertEqual(triage.fill_body(body, "Add", COMMITS, None), body)
        self.assertEqual(triage.fill_body("Just text", "feat: add", COMMITS, None), "Just text")

    def test_several_commits_become_a_list(self):
        self.assertIn("- one\n- two\n", triage.fill_body("", "x", ["one\n\nmore", "Merge branch", "two"], None))


class Run(unittest.TestCase):
    def test_blocked_until_what_it_needs_is_closed(self):
        github = run(GitHub([issue(1), issue(2, "Needs #1, #77.", labels=["mine"])]))
        self.assertEqual(labels(github.items[2]), {"mine", "blocked"})
        github.items[1]["state"] = "closed"
        self.assertEqual(labels(run(github).items[2]), {"mine"})

    def test_outsiders_issues_need_triage_until_planned(self):
        github = run(GitHub([issue(1, author="stranger")]))
        self.assertEqual(labels(github.items[1]), {"needs triage"})
        github.items[1]["assignees"] = [{"login": "andy"}]
        self.assertEqual(labels(run(github).items[1]), set())

    def test_pull_request_gets_its_issues_milestone(self):
        m = {"number": 5, "title": "M1 — X", "description": "It works.", "state": "open"}
        github = run(GitHub([issue(12, milestone=m), issue(1, state="closed", milestone=m), pull(20, "feat: add dice", TEMPLATE)], [m], branch="feat/12-dice"))
        change = github.items[20]
        self.assertEqual((labels(change), change["milestone"]["number"], change["assignees"]), ({"enhancement"}, 5, [{"login": "andy"}]))
        self.assertIn("Closes #12", change["body"])
        self.assertEqual(github.items[12]["assignees"], [{"login": "andy"}])
        self.assertEqual(github.milestones[5]["description"], "It works.\n\n**Progress:** 1 of 2 done.\n\n**Ready:** #12.")
        github.writes.clear()
        self.assertEqual(run(github).writes, [])  # a second run has nothing to do

    def test_a_fork_cannot_link_issues_by_branch_name_or_be_assigned(self):
        github = run(GitHub([issue(12), pull(20, "feat: add dice", "", author="stranger")], branch="feat/12-dice", repo="stranger/r"))
        self.assertNotIn("Closes", github.items[20]["body"])
        self.assertEqual(github.items[20]["assignees"] + github.items[12]["assignees"], [])

    def test_bots_descriptions_are_left_alone(self):
        change = pull(20, "ci: bump x", "") | {"user": {"login": "dependabot[bot]", "type": "Bot"}}
        github = run(GitHub([change]))
        self.assertEqual((github.items[20]["body"], labels(github.items[20])), ("", {"maintenance"}))

    def test_dry_run_writes_nothing(self):
        github = GitHub([issue(1), issue(2, "Needs #1.")])
        with mock.patch("builtins.print"):
            triage.Triage("o/r", github, dry_run=True).run()
        self.assertEqual(github.writes, [])

    def test_new_milestone_is_numbered_after_the_last(self):
        github = GitHub([], [{"number": 1, "title": "M4 — Old", "state": "closed"}])
        with mock.patch("builtins.print"):
            triage.Triage("o/r", github).milestone("Phone", "It fits.", "2027-01-31", ["One", "Two"])
        self.assertEqual(github.writes[0][2], {"title": "M5 — Phone", "description": "It fits.", "due_on": "2027-01-31T12:00:00Z"})
        self.assertEqual([(body["title"], body["milestone"]) for _, _, body in github.writes[1:3]], [("One", 9), ("Two", 9)])
        self.assertEqual(github.writes[3], ("PATCH", "milestones/9", {"description": "It fits.\n\n**Progress:** 0 of 2 done.\n\n**Ready:** #10, #11."}))
        self.assertEqual(triage.needs(triage.TASK_BODY), [])


if __name__ == "__main__":
    unittest.main()
