# Git and pull requests

## Branches

| Model | Branches | Used by |
|-------|----------|---------|
| `trunk` (default) | Pull requests go into `main`. | everything but tome |
| `develop` | Pull requests go into `develop`; a release is a pull request from `develop` into `main`. | tome, because every push to its `main` publishes the wiki |

Choose `develop` only when pushing to `main` publishes something. Nobody pushes to `main` or `develop` directly.

Name branches `type/short-description`, with the same types as commits: `feat/dice-keep-drop`. If there's an issue, start with its number, `feat/12-dice-keep-drop`, and the pull request is [linked to it](planning.md).

## Commits and pull request titles

Pull requests are squashed, so the **pull request title** becomes the commit. It must be a [Conventional Commit](https://www.conventionalcommits.org/), and CI checks it:

```text
type(scope): summary in the imperative, no period
```

- **Types:** `feat`, `fix`, `docs`, `test`, `refactor`, `perf`, `build`, `ci`, `chore`, `revert`. Add `!` before the colon for a breaking change.
- **Scope** is optional, lowercase, and up to each repository.

If that check fails, fix the title, then choose **Re-run jobs**. In a private repository, close and reopen the pull request instead.

Commits inside a pull request can say anything. The exception to squashing is `develop` into `main`, which is a merge commit so the branches stay related. Title it like a release: `chore(release): 1.2.0`.

Keep a pull request to one change. Commit with your GitHub no-reply address if you don't want your email in public history.
