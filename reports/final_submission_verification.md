# Phase 6 — Final Submission Verification

- Artifact: `submissions/submission.csv`
- Backup (identical, md5 `be6f339090cf294b9e952566774d2f41`):
  `submissions/submission_backup_124460.csv`
- Official validator (`src/santa_solver/validator.py`):
  **score 124460, invalid 0, rows 1000** — re-run at sprint end.
- Format: header `id,program`; IDs `scored_0001..scored_1000`, each once;
  no practice IDs; every program ≤ 4096 instructions; all register
  indices < 48; portfolio extracted by exact ID match only
  (`data/portfolio/scored_portfolio.json.gz`, provenance in README).
- Discipline: `submission.csv` was **never overwritten** this sprint.
  No candidate (rewrite/LNS/remat-emit experiments) validated as
  strictly better on any identical-ID subset (E1–E7,
  `reports/targeted_improvement.md`), so the incumbent stands.
  Restore path if ever corrupted: copy the backup over it.
- Target check: 124,460 > 110,000 — **target not met** (documented
  honestly rather than by unverified manipulation; all attempts that
  could have changed the score were measured and found saturated or
  regressing).
