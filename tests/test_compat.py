import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "tools"))

import compat


class FakeIssues:
    def __init__(self, *issues):
        self.issues, self.writes = list(issues), []

    def __call__(self, method, path, body=None):
        if method == "GET":
            return self.issues
        self.writes.append((method, path.removeprefix("repos/o/scribe/"), body))
        return {"number": 9}


def issue(number, body, login=compat.BOT, **more):
    return {"number": number, "body": body, "user": {"login": login}, **more}


def run(github, agrees, report="Numbers differ.", upstream="Tome", **options):
    return compat.update("o/scribe", upstream, agrees, report, "https://run", call=github, **options)


MINE = compat.marker("Tome") + "\n\nold"


class Compat(unittest.TestCase):
    def test_opens_one_issue(self):
        github = FakeIssues()
        self.assertEqual(run(github, False), "opened #9")
        (method, path, body), = github.writes
        self.assertEqual((method, path, body["title"]), ("POST", "issues", "fix: scribe and Tome no longer agree"))
        self.assertTrue(body["body"].startswith(compat.marker("Tome")))
        self.assertIn("Numbers differ.", body["body"])
        self.assertIn("https://run", body["body"])

    def test_updates_the_same_issue(self):
        github = FakeIssues(issue(3, "something else"), issue(4, MINE))
        run(github, False)
        self.assertEqual([write[:2] for write in github.writes], [("PATCH", "issues/4")])
        self.assertNotIn("state", github.writes[0][2])

    def test_closes_it_when_they_agree(self):
        github = FakeIssues(issue(4, MINE))
        run(github, True)
        self.assertEqual([write[:2] for write in github.writes], [("POST", "issues/4/comments"), ("PATCH", "issues/4")])
        self.assertEqual(github.writes[1][2]["state"], "closed")

    def test_agreeing_without_an_issue_writes_nothing(self):
        github = FakeIssues()
        run(github, True)
        self.assertEqual(github.writes, [])

    def test_leaves_other_issues_alone(self):
        others = [issue(1, MINE, login="stranger"), issue(2, MINE, pull_request={}), issue(3, compat.marker("SRD data")),
                  issue(5, None), issue(6, "About " + MINE)]
        github = FakeIssues(*others)
        run(github, True)
        self.assertEqual(github.writes, [])

    def test_dry_run_writes_nothing(self):
        for github, agrees in ((FakeIssues(), False), (FakeIssues(issue(4, MINE)), False), (FakeIssues(issue(4, MINE)), True)):
            self.assertIn("would", run(github, agrees, dry_run=True))
            self.assertEqual(github.writes, [])

    def test_report_is_only_text(self):
        report = compat.clean("thanks @someone\0 \udcff\n")
        self.assertNotIn("@someone", report)
        self.assertNotIn("\0", report)
        report.encode("utf-8")
        self.assertIn("no details", compat.clean(" \n"))


if __name__ == "__main__":
    unittest.main()
