# workflows

How every [StoneSongInn](https://github.com/StoneSongInn) repository is built, checked, released, documented and configured.

**Status:** early, and used by every repository with code in it.

## What's here

| Path | What it is | How repositories get it |
|------|------------|-------------------------|
| [`.github/workflows/`](.github/workflows) | Reusable CI, security, compatibility, release, wiki, triage, milestone and auto-merge workflows | `uses:` in their own short workflow files |
| [`org.toml`](org.toml) | Organization and repository settings, branch rules included | `tools/settings.py apply` |
| [`files/`](files) | `.editorconfig`, `.gitattributes`, `CODEOWNERS`, release note groups | `tools/sync.py` copies them |
| [`community/`](community) | Contributing guide, security policy, issue and pull request templates | `tools/sync.py` copies them to `.github`, and GitHub shows them everywhere |
| [`starters/`](starters) | Workflow files for a new repository | `tools/sync.py --starter` |
| [`standards/`](standards) | The standards themselves: [git](standards/git.md), [planning](standards/planning.md), [CI](standards/ci.md), [documentation](standards/documentation.md), [packaging](standards/packaging.md), [settings](standards/settings.md) | People read them; `standards.yml` checks what it can |
| [`docs/adr/`](docs/adr) | Decisions for the whole organization | Their own ADRs adopt them |

Copies are needed where GitHub can't import: it reads `.editorconfig`, `CODEOWNERS` and Dependabot's settings only from the repository itself. CI fails if a copy drifts.

## Using it

```yaml
jobs:
  test:
    uses: StoneSongInn/workflows/.github/workflows/make.yml@<commit> # v0.1.0
    with:
      targets: lint test
      go-version-file: go.mod
```

To set up a repository, see [Adding a repository](standards/settings.md#adding-a-repository).

## Changing it

1. Open a pull request here. `make lint test` runs the checks (needs [uv](https://docs.astral.sh/uv/)).
2. After merging, date the changelog and tag a release, such as `v0.2.0`.
3. Dependabot opens a pull request in each repository with the new version. If shared files changed, run `tools/sync.py` on that branch.

Repositories pin a commit, so a mistake here can't break them all at once.

This repository must stay public: public repositories can't use workflows from a private one.

## License

[MIT](LICENSE)
