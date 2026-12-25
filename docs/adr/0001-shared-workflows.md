# ADR-0001: Repositories use the organization's shared workflows

- **Status:** Accepted
- **Date:** 2026-12-13 (`triage.yml` and `milestone.yml` added with v0.2.0)
- **Applies to:** every StoneSongInn repository

## Context

Each repository had its own CI, settings and conventions, and they had drifted
apart. Some repositories also limit which third-party code they run
(stonesong-sdk's ADR-0002), so it has to be clear how these workflows count.

## Decision

- Every repository takes its CI, releases and wiki publishing from
  `StoneSongInn/workflows`. It writes its own jobs only for what the shared
  workflows can't do.
- These workflows are first-party code. A rule against third-party actions
  doesn't exclude them.
- What they run still counts. A repository that limits third-party tools uses
  only the workflows that keep to its limits.
- `make.yml`, `standards.yml`, `release.yml`, `wiki.yml`, `triage.yml`,
  `milestone.yml` and `automerge.yml` use only `actions/*` actions, so every repository can use them. `make.yml` and `release.yml`
  install uv only when asked to. Other third-party tools belong in `security.yml`.
- Callers pin a full commit SHA, as for any other action.
- Every repository that keeps ADRs has one adopting this decision, which names
  the workflows it uses and any it leaves out.

## Consequences

- A fix made here reaches every repository through a Dependabot pull request.
- Adding a third-party action to one of those workflows is a breaking
  change, and needs a new ADR here.
- A mistake here can affect every repository, but only once it merges the update.
