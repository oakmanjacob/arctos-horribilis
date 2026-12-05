---
trigger: always_on
description: Local CI verification and branch workflow rules for arctos_horribilis
---

# Local CI & Branch Workflow

- **Branch workflow:** Make changes on a dedicated feature or bugfix branch off `main` rather than committing directly to `main`.
- **Fast local verification:** After editing Python code or tests, run `.\scripts\check.ps1` to verify linting and unit tests pass locally.
- **Clean-environment verification:** Before committing or merging changes intended for `main`, run `.\scripts\check.ps1 -Docker` to verify the full suite passes inside the clean Linux container (`Dockerfile.ci`).
- **Git hooks:** Local hooks live in `.githooks/` (`core.hooksPath = .githooks`). Do not bypass hooks with `--no-verify` unless the user explicitly asks to.
