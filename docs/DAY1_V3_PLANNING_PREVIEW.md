# Day 1: master forecast cutover preview

These modules are not production wiring. The existing workflow halt remains
unchanged while the renderer is migrated.

- Resolve the official season, previous review and next target independently.
- Read same-season/gameweek planning refs from private MY-FPL-DATA. Pin each
  exact commit, verify the Git blob and every ZIP member, reconcile official
  kickoff and fixture identity, then select the newest verified edition.
- No official starting-XI confirmation is required. This is a dated forecast,
  not an observed lineup. Always display the forecast's actual as-of date;
  do not move its timestamp forward when the file is downloaded.
- The adapters provide the existing Gameweek Brief with canonical player
  projections and team fixture rows, and the Value Board with the canonical
  squad, lineup, captain and bench. No Day 1 formulas execute in these adapters.
  The planning squad is generic, not the user's actual team.
- The current planning bundle does not cause a master run, and does not
  authorize an automatic production render/upload. A missing or mismatched
  edition is an error, not permission to use a sample or local model.

Verification: `python -m unittest discover -s tests -p test_day1_master_planning.py -v`.
Private replay additionally accepts `DAY1_TEST_PLANNING_ZIP` and
`DAY1_TEST_OFFICIAL_GZIP` pointing to the validated planning and official schedule
fixtures. Do not commit either fixture to the consumer repository.

Before switching production: finish the non-mathematical notebook bootstrap,
map its team-table/market/review rendering dependencies, remove or disable all
legacy prediction entrypoints, confirm real portrait/crest and voice outputs,
and run one full isolated non-uploading render. Maintain the existing duplicate
and private-upload protections.
