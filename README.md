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
