---
worth: yes
where: .github/workflows/contributor-governance.yml:5
added: 2026-12-25
---
# Governance does not rerun when the description is edited

The trigger list has no `edited`, so a contributor who adds the missing evidence stays red until the next push.
Add `edited` and a concurrency group per pull request.
