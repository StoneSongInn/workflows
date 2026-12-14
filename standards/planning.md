# Issues, pull requests and milestones

Templates ask the questions, and the **Triage** workflow fills in what it can work out. It only fills in what's empty, so anything you write or set stays, apart from the labels and milestone progress described below.

## Issues

| Template | For |
|----------|-----|
| Bug report | Something that doesn't work as it should |
| Idea | A suggestion, before anyone has decided how |
| Task | A decided piece of work, small enough for one pull request |

If an issue has to wait for others, start it with a line such as `Needs #8 and #9.` The Task form has a field for it. Only that first sentence counts, and only issues in the same repository.

## Pull requests

Name the branch after the issue, `feat/12-dice`, and leave empty what you'd only be repeating.

| Triage fills in | From |
|-----------------|------|
| Type label, and `breaking` | The title: `feat`, `fix!` and so on. Corrected if the title changes. |
| What and why | The commit messages, if the section is empty |
| `Closes #12` | The branch name |
| Milestone | The issue it closes |
| Assignee, also on the issue | The author |
| The checklist's title item | The title. The other items are yours to tick, because they're promises. |

Labels also sort GitHub's generated release notes (`.github/release.yml`).

## Milestones

A milestone is a goal, not a date: `M2 — GCP runtime`. Its description says what works when it's done.

GitHub has no milestone templates, so start one from **Actions → New milestone → Run workflow**. It asks for a name, the outcome and the tasks, adds the next number, and creates an issue for each task.

Triage ends each open milestone's description with its progress: what's done, what's ready to start, and what's waiting for what. Write above that part; everything from **Progress** down is replaced. Closing the milestone is left to you.

## Labels

| Label | Set by Triage when |
|-------|--------------------|
| `enhancement`, `bug`, `documentation`, `maintenance`, `breaking` | a pull request's title says so |
| `blocked` | an issue needs another that's still open |
| `needs triage` | someone who can't write to the repository opened the issue, and it has no milestone or assignee yet |

They're defined in [`org.toml`](../org.toml). Repositories can have others.

## When it runs

On every change to an issue or pull request, and once a day. Pull requests from forks and Dependabot wait for the daily run, because GitHub gives their own runs a read-only token.

To see what it would do: `python3 tools/triage.py run StoneSongInn/tome --dry-run`
