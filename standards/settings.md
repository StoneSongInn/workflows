# Organization and repository settings

[`org.toml`](../org.toml) is the source of truth. Change it in a pull request, then apply it:

```sh
python3 tools/settings.py plan          # what differs; changes nothing
python3 tools/settings.py apply tome    # one repository
python3 tools/settings.py apply --all   # the organization and every repository
```

It runs on an owner's computer with their `gh` login. CI can't apply settings, because that would mean storing a token with admin access to everything.

## What it sets

| Area | Setting |
|------|---------|
| Merging | Squash only, titled by the pull request; branches are deleted afterwards. `develop` repositories also allow merge commits. |
| `main`, `develop` | Pull requests only, `CI passed` required, conversations resolved, no force pushes or deletion |
| Release tags | Can't be moved or deleted |
| Actions | Read-only token by default, can't approve pull requests, actions must be pinned to a commit |
| Security | Dependabot alerts and fixes, private vulnerability reports, secret scanning with push protection |
| Labels | The shared ones exist, with the same color and meaning; others are left alone |
| Organization | Members can read; only owners create repositories |

## Why no approvals are required

There is one maintainer, and GitHub doesn't let you approve your own pull request. Requiring an approval would mean merging everything with the admin bypass, which skips the status checks as well. With 0 approvals, the checks always count. Nobody else has write access, so nobody else can merge. Set `approvals = 1` when a second maintainer joins; that also requires a code owner's review.

Admins can still bypass the branch rules on a pull request, for emergencies.

## What GitHub's Free plan and API don't allow

- **Private repositories have no rulesets**, secret scanning or CodeQL. `plan` says so and skips them.
- **There are no organization-wide rulesets**, so the same ones are applied to each repository.
- **Some organization settings have no API.** `plan` lists the ones to change by hand.

## Adding a repository

1. Add `[repos.name]` to `org.toml`, with only what differs from the defaults. This repository is public, so a private one goes in `org.private.toml` instead. Git ignores that file, so keep a backup; in CI, the repository is checked against the defaults.
2. Run `python3 tools/sync.py ../name --starter ci triage milestone`, adjust `ci.yml`, and merge it there.
3. Run `python3 tools/settings.py apply name`. The branch rules wait until `ci.yml` is on `main`, because requiring a check that never runs would block every pull request.
