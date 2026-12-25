---
worth: yes
where: .github/scripts/contributor-governance.js:71
added: 2026-12-25
---
# Governance treats another repository's issue link as a local issue

`closingPattern` takes the number from any `/issues/<n>` link after a closing word, without checking the
repository. "Fixes https://github.com/other/repo/issues/12" is then checked against issue 12 here.
