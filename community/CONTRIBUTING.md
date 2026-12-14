# Contributing

Thanks for helping. This guide covers every StoneSongInn project that doesn't have its own; where a project does, follow that one.

1. **Open an issue first** for anything bigger than a small fix, so we can agree on the approach before you spend time on it.
2. **Branch** from `main`, or from `develop` if the repository has one. Name the branch for the change: `feat/dice-keep-drop`, or `feat/12-dice-keep-drop` if it's for issue 12.
3. **Run `make lint test`** before you push. CI runs the same commands.
4. **Open a pull request** titled as a [Conventional Commit](https://www.conventionalcommits.org/): `feat(dice): add exploding dice`. Pull requests are squashed, so the title becomes the commit.

Update the documentation, and `CHANGELOG.md` if there is one, in the same pull request.

**Game content must be openly licensed.** Name the source of any rules text or data you add. Don't add anything from other published books, even paraphrased.

The full standards are in [StoneSongInn/workflows](https://github.com/StoneSongInn/workflows/tree/main/standards).
