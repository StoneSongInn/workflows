# Documentation

## Where it goes

| File | For | Needed |
|------|-----|--------|
| `README.md` | Anyone who lands on the repository | always |
| `LICENSE` | Everyone. GitHub can't share one across repositories. | always |
| `CHANGELOG.md` | People upgrading | once there are releases with a version |
| `CONTRIBUTING.md` | Contributors | only if the project adds to the [shared guide](../community/CONTRIBUTING.md) |
| `LEGAL.md` | Anyone reusing game content | if the repository has any |
| `docs/` | Developers: architecture, formats, decisions | as needed |
| `docs/adr/` | Decisions that are hard to reverse, one file each | as needed |
| `wiki/` | Users: guides, published by `wiki.yml` | as needed |
| `CLAUDE.md` | Coding agents: commands and rules, kept short | as needed |

Edit the wiki in the repository, not on GitHub, where changes are overwritten. Documentation that spans projects and isn't public goes in the private documentation repository.

`CONTRIBUTING.md`, `SECURITY.md`, and the issue and pull request templates come from the `.github` repository when a project has none of its own.

## README

In this order: the name as the only top-level heading, one sentence on what it is, its status, how to start using it, how to develop it, and the license.

## Writing

- Plain and specific: say what happens, not what the code does.
- Update documentation in the same pull request as the behavior.
- CI checks relative links in Markdown files, except in wiki pages.

## Decision records

An ADR in `docs/adr/` records one decision that's hard to reverse: its status and date, then Context, Decision and Consequences. Number them in order. To change a decision, write a new ADR and link it from the old one.

Decisions for the whole organization are in this repository's [`docs/adr/`](../docs/adr). Every repository that keeps ADRs has one adopting [ADR-0001](../docs/adr/0001-shared-workflows.md), the shared workflows. It names the workflows the repository uses and any it leaves out.

## Changelog

Follow [Keep a Changelog](https://keepachangelog.com/en/1.1.0/): an `## [Unreleased]` section at the top, then `## [1.2.0] - 2027-01-31`. Write for the person upgrading. That section becomes the release notes.
