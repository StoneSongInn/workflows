import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "tools"))

import automerge

# Shaped like the commits Dependabot writes, cut down.
MESSAGE = """ci: bump the actions group with 2 updates

Bumps the actions group with 2 updates: ...

---
updated-dependencies:
- dependency-name: actions/checkout
  dependency-version: 7.0.2
  dependency-type: direct:production
  update-type: version-update:semver-patch
  dependency-group: actions
- dependency-name: StoneSongInn/workflows/.github/workflows/make.yml
  dependency-version: 0.4.0
  dependency-type: direct:production
  update-type: version-update:semver-minor
  dependency-group: actions
...

Signed-off-by: dependabot[bot] <support@github.com>
"""


def commit(message=MESSAGE, author="dependabot[bot]"):
    return {"author": {"login": author} if author else None, "commit": {"message": message}}


class TestAutomerge(unittest.TestCase):
    def test_reads_the_metadata(self):
        self.assertEqual(automerge.updates(MESSAGE), [
            ("actions/checkout", "semver-patch"),
            ("StoneSongInn/workflows/.github/workflows/make.yml", "semver-minor"),
        ])
        self.assertEqual(automerge.updates(MESSAGE.replace("\n", "\r\n")), automerge.updates(MESSAGE))
        self.assertEqual(automerge.updates("ci: bump things"), [])

    def test_merges_patch_and_minor(self):
        merge, reason = automerge.decide([commit()])
        self.assertTrue(merge, reason)

    def test_leaves_major_for_a_person(self):
        merge, reason = automerge.decide([commit(MESSAGE.replace("semver-patch", "semver-major"))])
        self.assertFalse(merge)
        self.assertIn("actions/checkout (semver-major)", reason)

    def test_leaves_unknown_types_for_a_person(self):
        merge, reason = automerge.decide([commit(MESSAGE.replace("  update-type: version-update:semver-patch\n", ""))])
        self.assertFalse(merge)
        self.assertIn("actions/checkout (unknown)", reason)

    def test_narrower_allow_list(self):
        self.assertFalse(automerge.decide([commit()], ("semver-patch",))[0])

    def test_only_a_single_dependabot_commit(self):
        self.assertFalse(automerge.decide([])[0])
        self.assertFalse(automerge.decide([commit(), commit()])[0])
        self.assertFalse(automerge.decide([commit(author="andy")])[0])
        self.assertFalse(automerge.decide([commit(author=None)])[0])
        self.assertFalse(automerge.decide([commit("ci: bump things")])[0])


if __name__ == "__main__":
    unittest.main()
