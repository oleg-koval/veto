# Project profile: veto

## What it is

A Go CLI that filters and ranks AI models for a task, asks each candidate whether it can do the work, and
optionally runs the task with the first one that accepts. Installed through Homebrew, deb, Arch packages and
release archives for Linux, macOS and Windows.

## What a real failure looks like here

- an acceptance review reported as passed when it was unavailable, malformed or incomplete
- unknown usage or cost shown as zero, or an estimate shown as a bill
- a file written without an explicit `--output`, outside the allowed path, or over an existing file without `--force`
- a text-only transport advertised as having file or shell access, so a task goes to a model that cannot do it
- credentials or private task text reaching a log, an error message or a provider the user did not configure
- something that works on macOS and breaks in the Windows or Linux build

A crash with a clear error is a lesser problem than a confident wrong answer.

## Blast radius

Users' own machines, provider accounts and money. No server and no shared data.

## Who runs and maintains it

One maintainer, a few outside contributors, no on-call. CI runs race tests, three cross-builds, packaging
smoke tests and `golangci-lint` on changed lines.

## Reporting bar

Report anything that breaks an invariant in `AGENTS.md`, however narrow the trigger. Report missing tests when
routing, admission or persistence behavior changes. Do not report existing lint debt on untouched lines, or
anything already recorded in `docs/backlog/`.
