---
worth: later
where: .golangci.yml
added: 2026-12-25
---
# Older code does not pass the strict lint set

`golangci-lint` checks only changed lines. A full run with 2.14.0 on 88143bb, using the current set plus
`wrapcheck`, reported about 1,500 findings: `wrapcheck` 296, `errcheck` 279, `gocritic` 247, `gosec` 205.
What would settle it: whether any group hides real bugs.

Already checked, and not bugs: both `nilerr` reports are deliberate fallbacks, and the `bodyclose` report in
`pkg/executor/openai.go` is a false alarm. A cheap first step is `unused`, which names 16 dead functions and
constants, several of them in `cmd/veto/` and `internal/tui/model.go`.
