# Day 2 local forecast and delivery

The player and FDR sources in `day2/model` and Ryan settings in `day2/voice.py`
were copied from Day 1 at 6868583989a46a2013ad5b7869ce5a69d41bbfe0.
Only tests read the Day 1 reference. The workflow computes fresh editions
from official FPL, historical FPL Core observations and optional odds.
It validates the schedule and player identities against the locked episode
snapshot. Unknown fixture coverage excludes the player from comparisons.
Double gameweeks use weekly minutes and points.

The private 21-cell source, fonts and design tokens are in `profile.enc`.
The existing GitHub Actions secret DAY2_PROFILE_KEY authenticates and decrypts
the AES-GCM bundle. Keep that key private. Each file is checked against
its original digest before use. Run `python -m day2.verify_notebook` with
the key in the environment to compile Draft and Final without publishing.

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
- Draft 854×480 at 10 fps; Final 3840×2160 at 30 fps. Both private only.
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

## Live ranking and narration

The runner imports `day2/model_risk.py` for differential ranking and exposure
risk scores. This is a byte-for-byte copy of MY-FPL-DATA
`fpl_vortex_core/src/fpl_vortex_core/adapters/day2_risk.py` at
`99bbd5471c3224e43cb50a55d90f6d82e8aa65b6`. Its SHA-256 is
`26c0f6b108e76d8c1a3227e7e415a37f8e5d2bef88e3c4a6ac35bd5622d417ac`.
It expects complete qualified and enriched cohorts. The pinned notebook
still supplies minutes, fixture strengths and expected points. The fixture
adjustment now counts scheduled matches in the requested Gameweeks, including
doubles and blanks. No research forecasts enter the episode.

Scene 5 measures each spoken card separately. Scene 6 binds the highlight
rail to the existing four WordBoundary windows. Model support is scored
out of 100 and observed exposure remains a percentage. When no player meets
the approval criteria, the sixth card retains its own recommendation.

## Day 1 mathematics alignment

The local edition supplies weekly xPts, minutes, start probability, expected goals
and assists. One-, three- and five-week totals use the Day 1 horizons and full
precision. Field exposure and editorial risk scores remain specific to Day 2.
