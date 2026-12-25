---
worth: no
where: .golangci.yml
added: 2026-12-25
---
# Turn on wrapcheck

umputun's set requires every error from another package to be wrapped. This code returns such errors as they
are in 291 non-test places, so the linter would push new code away from the style around it.
