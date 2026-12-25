import base64
import pathlib
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "tools"))

import check
import config
import settings
import sync

ORG = config.load()
ORG["repos"]["hidden"] = {"visibility": "private"}
PASSED = "jobs:\n  passed:\n    name: CI passed\n"


class Config(unittest.TestCase):
    def test_every_repository_loads(self):
        for name in ORG["repos"]:
            self.assertIsNotNone(config.repository(ORG, name))

    def test_names(self):
        self.assertEqual(config.short_name(ORG, "stonesonginn/tome"), "tome")
        self.assertIsNone(config.repository(ORG, "someone/tome"))

    def test_develop_is_never_deleted_by_a_merge(self):
        tome = config.repository(ORG, "tome")["settings"]
        self.assertTrue(tome["allow_merge_commit"])
        self.assertFalse(tome["delete_branch_on_merge"])
        self.assertTrue(config.repository(ORG, "stonesong-sdk")["settings"]["delete_branch_on_merge"])

    def test_dependabot(self):
        tome = config.dependabot(config.repository(ORG, "tome"))
        self.assertEqual(tome.count("target-branch: develop"), 2)
        self.assertIn("directory: /tests/browser", tome)
        self.assertNotIn("target-branch", config.dependabot(config.repository(ORG, "stonesong-sdk")))

    def test_codeowners_matches(self):
        self.assertIn(f"@{ORG['code_owner']}", (config.ROOT / "files/CODEOWNERS").read_text())


class Checks(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = pathlib.Path(folder.name).resolve()
        subprocess.run(["git", "init", "-q", self.root], check=True)
        self.repo = config.repository(ORG, "stonesong-sdk")

    def write(self, path, text):
        file = self.root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text)
        subprocess.run(["git", "add", "-A"], cwd=self.root, check=True)

    def test_titles(self):
        def ok(title):
            return not check.check_pr(self.repo, "o/r", title, "main", "x", "o/r")

        for title in ("feat: add dice", "fix(js/dice)!: stop rerolling", "ci: bump the actions group with 2 updates", "chore(release): 1.2.0"):
            self.assertTrue(ok(title), title)
        for title in ("Add dice", "feat:add dice", "feat: add dice.", "feature: add dice", "feat: "):
            self.assertFalse(ok(title), title)

    def test_only_develop_goes_into_main(self):
        tome = config.repository(ORG, "tome")

        def problems(base, head, source):
            return check.check_pr(tome, "StoneSongInn/tome", "fix: x1", base, head, source)

        self.assertFalse(problems("main", "develop", "StoneSongInn/tome"))
        self.assertFalse(problems("develop", "fix/x", "someone/tome"))
        self.assertTrue(problems("main", "fix/x", "StoneSongInn/tome"))
        self.assertTrue(problems("main", "develop", "someone/tome"))

    def test_links(self):
        self.write("docs/real.md", "x")
        self.write("wiki/Home.md", "[page](Some-page)")
        self.write("README.md", "# T\n[a](docs/real.md#x) [b](https://x.y) [c](#t) [d](../../issues) `[e](no.md)`\n```\n[f](no.md)\n```\n")
        self.assertEqual(check.check_docs(self.root, self.repo), [])
        self.write("docs/bad.md", "[gone](gone.md)")
        self.assertEqual(check.check_docs(self.root, self.repo), ["docs/bad.md: broken link to gone.md"])

    def test_workflows(self):
        sha = "a" * 40
        good = f"permissions:\n  contents: read\njobs:\n  a:\n    uses: o/r/.github/workflows/x.yml@{sha} # v1\n  passed:\n    name: CI passed\n    runs-on: x\n    timeout-minutes: 5\n"
        self.write(".github/workflows/ci.yml", good)
        self.assertEqual(check.check_workflows(self.root, self.repo), [])
        self.write(".github/workflows/ci.yml", "on: pull_request_target\njobs:\n  a:\n    runs-on: x\n    steps:\n      - uses: actions/checkout@v7\n")
        self.assertEqual(len(check.check_workflows(self.root, self.repo)), 5)

    def test_sync_satisfies_the_shared_file_check(self):
        files = config.managed_files(self.repo)
        self.assertEqual(len(check.check_shared(self.root, self.repo)), len(files))
        sync.sync(self.root, files)
        self.assertEqual(check.check_shared(self.root, self.repo), [])
        self.assertEqual(sync.sync(self.root, files), [])

    def test_release(self):
        self.write("VERSION", "1.2.0\n")
        self.write("CHANGELOG.md", "## [Unreleased]\n\n## [1.2.0] - 2027-01-01\n\n### Added\n\n- Dice.\n\n## [1.1.0] - 2026-12-31\n\n- Old.\n\n[1.2.0]: https://x\n")
        self.assertEqual(check.check_release(self.root, "v1.2.0"), ([], "### Added\n\n- Dice."))
        self.assertEqual(len(check.check_release(self.root, "v1.3.0")[0]), 2)
        self.assertEqual(len(check.check_release(self.root, "1.2.0")[0]), 1)

    def test_starters_pass_once_pinned(self):
        for name in ("automerge", "ci", "compat", "milestone", "release", "triage", "wiki"):
            text = sync.starter(name, "v1.0.0", "b" * 40)
            self.assertNotIn("PINNED", text)
            self.write(f".github/workflows/{name}.yml", text)
        self.assertEqual(check.check_workflows(self.root, self.repo), [])


class FakeGitHub:
    """Answers like the API for one repository, and remembers what's written."""

    labels = ()

    def __init__(self, ci=PASSED, visibility="public", rulesets=(), rulesets_status=0, on=()):
        self.on = on  # switches that are on, by the last part of their path
        self.ci, self.visibility, self.rulesets, self.status = ci, visibility, list(rulesets), rulesets_status

    def __call__(self, method, path, body=None):
        if "/contents/" in path:
            if self.ci is None:
                raise settings.ApiError(404, "no file")
            return {"content": base64.b64encode(self.ci.encode()).decode()}
        if "/rulesets?" in path:
            if self.status:
                raise settings.ApiError(self.status, "no")
            return [{"id": n, "name": r["name"]} for n, r in enumerate(self.rulesets)]
        if "/rulesets/" in path:
            return self.rulesets[int(path.rsplit("/", 1)[1])]
        if "/labels?" in path:
            return self.labels
        if path.count("/") == 2:
            return {"visibility": self.visibility}
        if "actions/permissions" in path:
            return {}
        if path.rsplit("/", 1)[1] in self.on:
            return None
        raise settings.ApiError(404, "off")


class Settings(unittest.TestCase):
    def plan(self, name="stonesong-sdk", **kwargs):
        return settings.plan_repository(ORG, name, FakeGitHub(**kwargs))

    def rules(self, plan):
        return [c for c in plan.changes if "rulesets" in c.path]

    def test_branch_rules_wait_for_ci(self):
        for ci in (None, "jobs:\n  lint:\n    name: lint\n"):
            self.assertEqual([c.body["name"] for c in self.rules(self.plan(ci=ci))], ["release tags"])
        self.assertEqual([c.body["name"] for c in self.rules(self.plan())], ["main", "release tags"])

    def test_matching_rulesets_change_nothing(self):
        want = settings.rulesets(config.repository(ORG, "stonesong-sdk"))
        want[0]["rules"][2]["parameters"]["something_new"] = True
        self.assertEqual(self.rules(self.plan(rulesets=want)), [])

    def test_changed_ruleset_is_updated_and_others_left_alone(self):
        live = settings.rulesets(config.repository(ORG, "stonesong-sdk"))
        live[0]["rules"][2]["parameters"]["required_approving_review_count"] = 1
        plan = self.plan(rulesets=[*live, {"name": "mine"}])
        self.assertEqual([(c.method, c.path[-11:]) for c in self.rules(plan)], [("PUT", "/rulesets/0")])
        self.assertTrue(any("'mine'" in note for note in plan.notes))

    def test_private_repository_skips_what_free_lacks(self):
        plan = self.plan("hidden", visibility="private", rulesets_status=403)
        text = " ".join(c.summary for c in plan.changes)
        self.assertNotIn("secret_scanning", text)
        self.assertNotIn("private_vulnerability", text)
        self.assertEqual(self.rules(plan), [])

    def test_dependency_graph_off_is_noticed_even_when_alerts_look_on(self):
        def alerts(on):
            return [c.summary for c in self.plan(on=on).changes if c.path.endswith("/vulnerability-alerts")]

        self.assertEqual(alerts(["vulnerability-alerts"]), ["turn on vulnerability_alerts and the dependency graph"])
        self.assertEqual(alerts([]), ["turn on vulnerability_alerts and the dependency graph"])
        self.assertEqual(alerts(["vulnerability-alerts", "sbom"]), [])

    def test_labels_are_created_or_corrected(self):
        github = FakeGitHub()
        github.labels = [{"name": "Bug", "color": "000000"}, {"name": "theirs", "color": "ffffff"}, {"name": "blocked", **ORG["labels"]["blocked"]}]
        changes = {c.path.split("/labels")[1]: c.method for c in settings.plan_repository(ORG, "stonesong-sdk", github).changes if "/labels" in c.path}
        self.assertEqual(changes, {"": "POST", "/Bug": "PATCH"})

    def test_settled_waits_for_github_to_catch_up(self):
        stale, waited = settings.Plan([settings.Change("x", "PUT", "x")]), []
        plans = iter([stale, settings.Plan()])
        self.assertEqual(settings.settled(lambda: next(plans), sleep=waited.append).changes, [])
        self.assertEqual(waited, [0, 5])
        self.assertEqual(settings.settled(lambda: stale, sleep=waited.append), stale)

    def test_develop_squashes_and_main_merges(self):
        methods = {r["name"]: r["rules"][2]["parameters"]["allowed_merge_methods"] for r in settings.rulesets(config.repository(ORG, "tome"))[:2]}
        self.assertEqual(methods, {"develop": ["squash"], "main": ["merge"]})


if __name__ == "__main__":
    unittest.main()
