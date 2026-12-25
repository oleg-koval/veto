---
paths:
  - "pkg/router/**"
  - "pkg/executor/**"
---

# Routing and execution

- The hard filter stays a pure function: no I/O and no clock.
- Admission and execution have separate output budgets. Never reuse one for the other.
- An unparseable admission reply is a soft reject with `PARSE_FAILURE`; an executor error is returned as an error. Keep the two apart, because the UI shows them differently.
- Confidence below 0.7 is a rejection.
- Changing scorer weights or filter rules means running `make benchmark` and updating `docs/architecture.md`.
- Tests use fake providers. No test may call a real model or start a real agent CLI.
