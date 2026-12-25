# CI

## Make is the interface

Every repository has a `Makefile`, and CI only calls its targets, so a check that fails in CI can be run the same way locally.

| Target | What it does | Required |
|--------|--------------|----------|
| `make lint` | Formatting, static checks, project policy | yes |
| `make test` | All tests | yes |
| `make build` | Builds for local use | if there's something to build |
| `make dist` | Puts the files to release in `dist/`, and nothing else | if releases have files |

## The reusable workflows

| Workflow | What it does | The calling job must grant |
|----------|--------------|----------------------------|
| `standards.yml` | Checks these standards and the pull request title | nothing |
| `make.yml` | Sets up Go, Node, Python or uv, then runs make targets | nothing |
| `security.yml` | zizmor, CodeQL, dependency review, govulncheck, pip-audit | `contents: read`, `security-events: write` |
| `release.yml` | Publishes a GitHub release for a tag | `contents: write` |
| `wiki.yml` | Publishes pages to the GitHub wiki | `contents: write` |
| `compat.yml` | Compares the repository with another project, and keeps an issue about it | `contents: read`, `issues: write` |
| `triage.yml` | Labels, links and fills in issues, pull requests and milestones ([planning](planning.md)) | `contents: read`, `issues: write`, `pull-requests: write` |
| `milestone.yml` | Starts a milestone and its issues | `contents: read`, `issues: write` |
| `automerge.yml` | Lets Dependabot's patch and minor updates merge themselves once CI passes | `contents: write`, `pull-requests: write` |

Each file's `inputs` say what it accepts. To test several versions, put a matrix on the calling job:

```yaml
  go:
    strategy:
      matrix:
        version: ["1.22", "stable"]
    uses: StoneSongInn/workflows/.github/workflows/make.yml@<commit> # v0.1.0
    with:
      targets: lint-go test-go
      go: ${{ matrix.version }}
```

## One required check

Every `ci.yml` ends with a job named **`CI passed`** that needs all the others. It's the only check the branch rules require, so adding or renaming a job never means changing settings. List every job in its `needs`: one that's missing can fail without blocking a merge.

## Keeping up without anyone watching

- **Every week,** `ci.yml` also runs on a schedule, so a repository nobody has changed is still built, tested and scanned with the newest CodeQL queries. GitHub emails whoever last changed the schedule when it fails. Scheduled runs use the default branch only.
- **Dependabot's pull requests** merge themselves when every dependency they update is a patch or minor version, and CI passes. A major version, or a pull request anyone else has pushed to, waits for a person. `tools/sync.py --starter automerge` adds it. It needs branch rules that require a check, so private repositories on GitHub Free leave it out.
- A merge made this way doesn't start the push workflows, because GitHub doesn't let its own token start runs. CI already passed on the pull request, and the weekly run covers the default branch.

## Staying compatible with another project

A repository that repeats another's rules or reads its files can drift from it without any of its own checks failing. The repository that would have to change does the comparing:

- **`make compat`** compares them and fails if they don't agree. If it writes Markdown to the file that `$COMPAT_REPORT` names, that becomes the issue's text. It says which version it compared with.
- **On pull requests,** run it against a fixed version of the other project, through `make.yml`, so that a change over there can't fail a pull request here.
- **Every night,** `compat.yml` runs it against the other project's newest code. It opens one issue if they don't agree, updates it each night, and closes it when they do. `tools/sync.py --starter compat` adds it.

Issues and logs in a public repository are public, so compare with made-up data only.

If both projects follow the same rules, test cases that both run on their own pull requests find the problem sooner. Use `compat` for what can't be shared that way, such as a file format.

## Rules for workflow files

`standards.yml` enforces these:

- Pin every action and reusable workflow to a full commit SHA, with the version in a comment. Dependabot updates both.
- Set `permissions` at the top of the file, read-only, and grant more only on the job that needs it.
- Give every job a `timeout-minutes`.
- Never use `pull_request_target`.

Also pass `persist-credentials: false` to `actions/checkout`, and pass `${{ }}` values to scripts through `env`, never inside `run`. zizmor checks both.
