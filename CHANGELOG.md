# Changelog

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow [Semantic Versioning](https://semver.org/). A change that makes a passing repository fail, or renames an input, is breaking.

## [Unreleased]

## [0.4.0] - 2026-12-25

### Added

- Reusable `automerge` workflow, which lets Dependabot's patch and minor updates merge themselves once CI passes, and a starter for it.
- The `ci` starter also runs every week, so code nobody changes is still tested and scanned. Existing repositories add the `schedule` themselves.

## [0.3.0] - 2026-12-13

### Added

- Reusable `compat` workflow, which checks every night that a repository still agrees with another project, and keeps one issue about it. A starter for it.

## [0.2.0] - 2026-12-13

### Added

- **Breaking:** a shared `.github/release.yml`, which groups generated release notes. Run `tools/sync.py` when updating.
- Templates for tasks and new milestones, and shared labels.
- Reusable `triage` and `milestone` workflows, which fill in issues, pull requests and milestones, and starters for both.
- ADR-0001: every repository uses the shared workflows, which count as first-party code.
- `settings.py` notices when the dependency graph is off, and checks GitHub again after applying.
- srd-data is one of the repositories.

### Fixed

- Re-running the standards check after correcting a pull request's title uses the new title.

## [0.1.0] - 2026-12-13

### Added

- Reusable workflows: `standards`, `make`, `security`, `release` and `wiki`.
- `org.toml`, with the settings for the organization and each repository, and `tools/settings.py` to compare and apply them.
- Shared files, community files and starter workflows, and `tools/sync.py` to copy them.
- Optional `org.private.toml`, for repositories whose names shouldn't be public.
- Standards for git, CI, documentation, packaging and settings.
