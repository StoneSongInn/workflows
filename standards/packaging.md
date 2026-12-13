# Versions, releases and packages

## Versions

Use [Semantic Versioning](https://semver.org/). Below 1.0.0, a minor release may break things. A project has one version, even with several languages, kept in a root `VERSION` file if any code needs to read it.

## Releasing

1. Open a pull request that dates the changelog's Unreleased section and updates `VERSION`, if the project has them.
2. Merge it, then tag that commit on `main`: `git tag -a v1.2.0 -m "Tome 1.2.0"` and push the tag.
3. `release.yml` does the rest. It stops unless the tag is `vX.Y.Z`, is on `main`, and matches `VERSION` and the changelog. Then it runs `make lint test dist` and publishes `dist/` with a `SHA256SUMS` file.

Release tags can't be moved or deleted. If a release is bad, publish a new one.

A Go module in a subfolder needs a second tag with the folder's name, such as `go/v1.2.0`.

## Packages

| Kind | Standard |
|------|----------|
| Go program | Static build: `CGO_ENABLED=0`, `-trimpath`, version and commit set with `-ldflags`; a `-version` flag prints them |
| Go module | `go.mod` names the oldest Go version it supports, and CI tests that and `stable` |
| Python | `pyproject.toml` with `requires-python`, an SPDX `license`, and a `src/` layout |
| JavaScript | `package.json` with `type: module`, `engines`, `files` and `exports`; `private: true` until it's published |
| Single file | One file in `dist/` that works offline |

Nothing is published to PyPI, npm or a container registry yet. When something is, use the registry's trusted publishing from GitHub Actions, not a stored token, and add it to `release.yml` so every project gets it.

## Dependencies

Prefer the standard library. Commit lockfiles, or pin exact versions. Dependabot waits a week before proposing a new release, in case it's a bad one.
