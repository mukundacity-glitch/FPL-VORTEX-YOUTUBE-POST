# Day 2: MY-FPL-DATA migration proposal

**Do not merge before verifying the locked branding and all seven scene types.**
Main/rollback at audit start: `bb37e38d3a3f09e0051638fce3e43a8f79a4bfb7`.
The last verified baseline is Actions run 47795719515 (legacy pipeline, private
YouTube verification and a Drive output copy). No production dispatch or upload
is authorized as part of this change.

## Inputs and execution

- Fetch the approved design/font set and WC/FH Ryan profile from immutable
  MY-FPL-DATA revisions. The notebook sources of the archived 21-cell GitHub copy
  match the original notebook's 21 cells exactly. Only the private checkout is
  used at runtime; the notebook and its data are not committed here.
- Lock one official FPL bootstrap and fixture schedule for all seven chapters.
  Use the approved master observations only if the complete roster, identities,
  season, GW, deadline, freshness and values reconcile; otherwise use the locked
  official inputs for the entire episode. Retain the local Day 2 model with
  official inputs rather than treating research V3 forecasts as released.
  Optional legacy Day 1 forecast caches, elite ownership and personalized data
  are not read from Drive. Their existing absence paths must be verified against
  the current seven scenes before release. Source decisions go into the summary.
- Require the original Premier League badge as a scoped Day 2 asset. Do not
  independently redraw it or use initials. No approved copy currently exists
  in the accessible GitHub inputs; this is a release blocker. The existing
  Vortex logo continues to use its approved pinned recovery chain.
- Today's selectors affect the renderer, and unverified final portraits/crests
  fail rather than being replaced by invented or unrelated images. Verify
  heading/label legibility, all logos and the unchanged frame at every actual
  scene before marking ready. Full-data, thumbnail and motion QA are not
  established by source compilation or synthetic format tests.
- Draft 854×480 at 5 fps; Final 3840×2160 at 30 fps. Both private only.
  The live upload path verifies actual dimensions and playback rate; it
  reconciles the owner channel's private history using a season/GW/quality tag
  and refuses blind same-run retries. Draft never gets the Final tag.
- No new Drive access or output copies. Existing files, journals, secrets and
  historical Drive data are untouched. Public Actions artifacts contain no
  private outputs, photos, tracking records or YouTube video identifiers.

## Verification before release

`python -m unittest discover -s day2 -p 'test_*.py'`,
`python -m unittest discover -s tests -p 'test_day2_editorial_release.py'`.
Then inspect all seven representative frame sets, including phone view;
verify the complete scene audio timestamps, renderer mode, private-upload
simulation and output parity. Do not start the user's production workflow.
