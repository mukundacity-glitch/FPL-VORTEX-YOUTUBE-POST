# FPL-FDR protected production checklist

- Existing mathematical and rendering files: byte hashes frozen in evidence/PROTECTED_FILES.json.
- Three graphics, dimensions, colors, fonts, logos and animations: no source edits.
- Google Drive folder pattern, filenames, OAuth and publishing code: no edits.
- Every workflow and cron: no edits; do not manually dispatch duplicate publication.
- Incumbent/challenger, thresholds, parameters and forecast fingerprints: no edits.
- All source repositories: read-only; no raw private archive committed.
- Existing archives: no deletions or replacement; discovery is local and non-destructive.
- New source import: denied by default; permission evidence, row schema and expected checksum required.
- Software checks: see VALIDATION_REPORT.md and PR checks.
- Merge: only after actual PR checks pass and ordinary GitHub merge permits; never bypass protections.
- Existing main push workflow will run normally after merge; no additional manual refresh requested.

The source package automatically includes added FDR source modules under the existing exporter; delivery filenames and behavior stay unchanged. Documentation/evidence under docs/fpl-fdr is repository-scoped, not a new publishing destination.


## Stage 3

Stage 3: verify history_report.json integrity/counts, historical_validation.json metric reproduction, original archive upload, three 3840×2160 graphics and annual Drive receipt in the actual post-merge run. No extra workflow dispatch or duplicate publication. Existing workflows/schedule are unchanged. Full historical expansion and predictive acceptance remain pending.
