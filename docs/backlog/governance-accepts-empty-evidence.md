---
worth: yes
where: .github/scripts/contributor-governance.js:102
added: 2026-12-25
---
# Governance accepts an empty Evidence line

Each criterion's block runs to the next `Criterion:` heading or the end of the description, and the pattern
allows line breaks after `evidence:`. So an empty `Evidence:` on the last criterion passes by reading the
section that follows it. The copy of this gate in `oleg-koval/factory` fixes it by ending the block at the next
heading of any kind.
