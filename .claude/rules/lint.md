---
paths:
  - "**/*.go"
  - ".golangci.yml"
---

# Lint

- `make lint` runs `go vet` on everything and `golangci-lint` only on lines changed since `origin/main`. CI does the same on pull requests.
- Keep the version in `Makefile` and `.github/workflows/ci.yml` identical.
- `//nolint` must name the linter and give a reason: `//nolint:gosec // path comes from os.UserConfigDir`.
- Do not clean up old findings inside an unrelated change. They are tracked in `docs/backlog/lint-debt.md`.
