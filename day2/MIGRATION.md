# Day 2: MY-FPL-DATA migration proposal

**Verify existing branding, all seven scene types, and timing before merging.**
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
- The approved original Vortex crest and footer stay in their existing
  locations. The Colab notebook defined a Premier League badge but none of
  the seven existing slide sources consume its HTML, styling or image. The
  seven saved renders independently confirmed that dead path. The GitHub
  runner no longer requires the unused file; it does not add a new mark.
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

### Non-publishing release evidence

- Both render modes prepared and compiled all 21 verified source cells.
- The actual Ryan profile generated an isolated eight-word calibration with
  ordered WordBoundary timestamps. The renderer retimes the existing cues
  from those timestamps, not old fixed narration timings.
- Seven archived slide types were replayed as 3840×2160 PNGs with 640×360
  phone previews. Compact labels use approved condensed fonts rather than
  shrinking their source font sizes. One legacy caption needed a narrower
  typeface without altering the header or crest placement.
- The xMins mini rows now use the verified official-resolution portrait/
  badge resolver as the featured cards do. All ten previously broken legacy
  portrait URLs were replaced with tested official 500×500 photos in the
  preview, and their ten official badges were decoded.
- No production video, actual upload or unattended full-episode timing is
  claimed. The live runner must still pass its measured media gates.
