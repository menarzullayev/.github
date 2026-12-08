# `.github` — shared defaults for `menarzullayev/*`

Central home for community-health files and **reusable CI workflows** used across
my repositories. GitHub serves the health files automatically to any public repo
that doesn't define its own.

## What's here

| Path | Purpose |
|---|---|
| `SECURITY.md`, `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md` | Default community-health files for all public repos. |
| `.github/ISSUE_TEMPLATE/` | Structured bug / feature issue forms. |
| `.github/PULL_REQUEST_TEMPLATE.md` | Default PR checklist. |
| `.github/workflows/ci-python.yml` | **Reusable** Python CI (uv). With `uv.lock`: locked sync, ruff strict, mypy strict, pytest + diff coverage, build, audit, secret scan, repo checks, optional docker smoke. Without it: ruff + tests. |
| `.github/workflows/ci-node.yml` | **Reusable** Node/TS CI. With `pnpm-lock.yaml`: Node 26, Prettier, ESLint, typecheck, Vitest + diff coverage, audit, secret scan, repo checks. Without it: npm lint/typecheck/build/test. |
| `scripts/`, `standards/` | Check scripts and the central version policy used by both workflows. |
| `workflow-templates/` | Starter workflows offered in the "Actions → New workflow" picker. |

## Use a reusable workflow from another repo

Python repo — `.github/workflows/ci.yml`:

```yaml
name: CI
on:
  push: { branches: [main, master] }
  pull_request:
jobs:
  ci:
    uses: menarzullayev/.github/.github/workflows/ci-python.yml@v1
    with:
      docker-build: true
    # secrets: inherit   # only if the called workflow needs repo secrets
```

Node/TypeScript repo:

```yaml
jobs:
  ci:
    uses: menarzullayev/.github/.github/workflows/ci-node.yml@v1
```

> Dummy env for configs that read `.env` at import time is passed via the `env-json`
> input (see `ci-python.yml`), so no more copy-pasting env blocks into every repo.

## Opt-in quality gates (`ci-python.yml@v1.2`)

All default to `false`, so a caller of `@v1` that moves to `@v1.2` behaves the same until it opts in.

| Input | Check | The repository provides |
|---|---|---|
| `import-linter` | `lint-imports` | `[tool.importlinter]` contracts |
| `deptry` | unused, missing, transitive dependencies | `[tool.deptry]` where findings are justified |
| `license-allowlist` | runtime dependency licences against `standards/licence-allowlist.txt` | nothing |
| `alembic-roundtrip` | upgrade head, downgrade base, upgrade head (`alembic-url`, `alembic-url-var`) | `alembic.ini` in the working directory |
| `docker-check` | image builds, non-root `USER`, `HEALTHCHECK` | `Dockerfile` in the working directory |
| `complexity-report` | McCabe complexity above 15, report only | nothing |

`ci-node.yml@v1.2` has the same kind of opt-in gates: `dependency-cruiser` and `knip` (run the
repository's `depcruise` and `knip` scripts), `license-allowlist` (production dependencies),
`docker-check` and `complexity-report`. There is no Node counterpart of `alembic-roundtrip`: the
standard prescribes no migration tool for TypeScript.

## Migration preset: existing repositories

A repository that is being moved to the standard in stages uses exactly these inputs, and removes each
one in the stage named. Do not invent other switches; record a missing one as a problem to fix here.

Python (`ci-python.yml@v1`):

```yaml
    with:
      coverage-source: "."     # remove when the code moves to src/ (layout stage)
      fluent-check: false      # remove with the Fluent stage
      required-files: false    # remove with the documentation stage
```

Node/TypeScript (`ci-node.yml@v1`):

```yaml
    with:
      fluent-check: false      # remove with the Fluent stage
      required-files: false    # remove with the documentation stage
```

Serverless bots (no container) leave `docker-build` at its default, `false`.

Before the first run of an existing flat Python repository:

- `uv build` cannot package a single top-level module such as `bot.py`: add `src/<package>/__init__.py`
  and `src/<package>/py.typed`.
- Tests that import helpers (`from conftest import ...`) need `pythonpath = ["tests"]` in
  `[tool.pytest.ini_options]`.
- Uzbek apostrophes need `allowed-confusables` with U+2018 and U+2019 in `[tool.ruff.lint]`.
- A script that reads files next to `__file__` reads from another place once it moves to `src/`:
  decide the data directory explicitly and update the service unit.

Legacy code that strict typescript-eslint would force to change behaviour (for example `||` to `??`)
may switch off single rules, scoped to the legacy paths, with a comment that says why.

