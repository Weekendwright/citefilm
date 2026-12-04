# Contributing

Thanks for helping. Bug reports, docs fixes, new scene types and backends are all welcome. Please read the
[code of conduct](CODE_OF_CONDUCT.md) first; security problems go through [SECURITY.md](SECURITY.md), not issues.

## Set up (3 commands)

You need [uv](https://docs.astral.sh/uv/), `make` and git. Node.js 22+ and FFmpeg are needed only for renders.

```bash
git clone https://github.com/Weekendwright/citefilm && cd citefilm
make setup-dev        # Python env from uv.lock + pre-commit hooks (no speech models)
make check            # lint, types and tests: what CI runs
```

For real renders run `make setup` once (it adds the voice model, the render runtime and a headless Chrome).

## Commands

| | |
|---|---|
| `make test` | fast tests (`uv run pytest`); no browser, no speech model |
| `uv run pytest -m render` | real one-second renders of every scene type |
| `make lint` | `ruff check`, `ruff format --check` and the repository hygiene check |
| `make format` | format and auto-fix |
| `make type` | `mypy --strict` on `src/` and `scripts/` |
| `make schema` | regenerate `schema/spec.schema.json` after changing the spec models |
| `UPDATE_GOLDEN=1 uv run pytest tests/test_build.py` | refresh the golden caption/chapter files after an intended change |
| `make render-example` | render the example film |
| `make plugin-check` | validate the plugin in `plugin/` (with the plugin directory's checks) and the marketplace |
| `claude --plugin-dir ./plugin` | run Claude Code with the plugin from your clone |

Coverage must stay at 85 % or more (`uv run pytest --cov`).

## Making a change

1. Open an issue first for anything larger than a fix, so we can agree on the approach.
2. Keep pull requests small and focused. Add or update tests with the change.
3. Follow the conventions in [AGENTS.md](AGENTS.md#conventions): typed, small modules, pure timing and caption code,
   typed errors with a fix hint, `logging` instead of `print`, an SPDX header on every source file.
4. Update the docs, and add a line under `[Unreleased]` in [CHANGELOG.md](CHANGELOG.md).

## Commit messages

[Conventional Commits](https://www.conventionalcommits.org/): `type(scope): summary`, in the imperative, for example
`feat(map): add country labels` or `fix(captions): keep names on one line`. Types: `feat`, `fix`, `docs`, `test`,
`refactor`, `perf`, `build`, `ci`, `chore`. Breaking changes add `!` (`feat(spec)!: ...`) and explain the migration in
the body.

## Licence

By contributing you agree that your contribution is licensed under the [Apache License 2.0](LICENSE).
