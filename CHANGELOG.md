# Changelog

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow [Semantic Versioning](https://semver.org/). A change that makes a passing repository fail, or renames an input, is breaking.

## [Unreleased]

### Added

- Reusable `compat` workflow, which checks every night that a repository still agrees with another project, and keeps one issue about it. A starter for it.
- ADR-0001: every repository uses the shared workflows, which count as first-party code.
- `settings.py` notices when the dependency graph is off, and checks GitHub again after applying.
- srd-data is one of the repositories.

## [0.1.0] - 2026-12-13

### Added

- Reusable workflows: `standards`, `make`, `security`, `release` and `wiki`.
- `org.toml`, with the settings for the organization and each repository, and `tools/settings.py` to compare and apply them.
- Shared files, community files and starter workflows, and `tools/sync.py` to copy them.
- Optional `org.private.toml`, for repositories whose names shouldn't be public.
- Standards for git, CI, documentation, packaging and settings.
