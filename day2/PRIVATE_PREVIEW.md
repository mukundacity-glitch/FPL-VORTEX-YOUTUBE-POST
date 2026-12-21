# Day 2 — one native 4K player dashboard

The private Day 2 renderer uses one dashboard for Buy, Hold, Sell, Avoid and direct player review. The former prototype's chart cards and separate forecast mock card are removed. The left portrait hero and last settled-round panel, center season tiles, right form and transfers, and bottom-right fixture strip follow the December 21 reference. The player crest is official; the original FPL Vortex logo and hub fonts are retained. The pitch/stadium treatment is drawn at native UHD; the supplied JPEG is a composition reference, not a render layer or data source.

## Run without publishing

1. Prepare current verified input using `python -m day2.data --hub-revision FULL_HUB_COMMIT --out /tmp/verified-day2`. Run the Day 2 expert notebook or CLI to produce `editorial-brief.json` from the same edition.
2. In your local render environment install the Day 2 dependencies plus Pillow (13.0.0 verified here), and have FFmpeg/FFprobe available. Stage approved hub assets as `tokens.json`, `Bebas.ttf`, `Barlow.ttf`, and `logo.png`: the canonical premium 4K design-system tokens and fonts and hub brand logo. A checked-in Barlow Condensed SemiBold is also available under `day2/assets/`. The only additional fetch in the render is optional official portraits and crests, identified by verified hub codes.
3. Render a private sequence. The brief selects up to ten per section in Buy, Hold, Sell, Avoid order and is checked against the live edition. Or choose one or more verified player IDs explicitly with repeated `--player-id` for visual QA.

```bash
python -m day2.private_preview --input /tmp/verified-day2 --assets /tmp/day2-assets \
  --brief /tmp/day2-editorial/editorial-brief.json --fetch-identities \
  --output /tmp/day2-private-4k.mp4 --still /tmp/day2-card-4k.png
```

The preview is silent by default. Supply one existing Ryan narration file per selected card in that order with `--voices` to mux it and hold the card until the voice line finishes. The renderer does not synthesize a new voice or change production rate, pitch, pacing or mix settings. The silent QA render does not imply a complete narrated-video release.

## Data and motion checks

- The player header is bound to the canonical ID, club, actual price and observed ownership. Season tiles and the latest-round panel use settled data only; the latter displays the corresponding round even if the player did not appear. Upcoming fixtures and latest observations have separate gameweek labels.
- Chart bars are the last five completed **appearances**, chronological by kickoff. This preserves the user's latest five-match rule. A missed match doesn't become a zero, and both played fixtures in a Double Gameweek can appear. Unknown per-match double values are shown as dashes so they are not fabricated.
- Market totals display only if the vetted archive provides both incoming and outgoing counts; the current edition does not. The standard FPL difficulty numbers present in the verified archive are selected by fixture ID and the player’s home/away side, then painted with the exact five-tier hub palette. Labels distinguish published FPL FDR from Vortex forecasts: xPts stays withheld until approved V6 activation. Absent or invalid ratings stay neutral.
- The composer draws 3840×2160 at 30 fps natively and animates portrait entrance, stat tiles, point bars and individual fixture reveals. The approved portraits/crest assets are not claimed to be native UHD; their layout and all text/chart layers are drawn at UHD.
- Verified GW17 visual sample: Barnes and Barry, archive at `59d2e0d26860bfe9ade66f2e24ea253a23a4710c`, observations through settled GW15 with a GW16 fixture still pending. Verified 14 seconds, 420 frames, H.264, full decode and start/reveal/final-frame checks on both players. No production workflow or asset source has been changed.

The working `main` workflow and shared legacy notebook/publishing wrappers are outside this change. The rebuild branch already deletes the live Day 2 workflow relative to `main`; do not merge it as-is. No public or private YouTube upload happens from this renderer.

## Combined script and Ryan rehearsal

The shortlist exports private scripts for Buy, Hold, Sell and Avoid. Prepare one combined script and a scene-ordered cue plan:

```bash
python -m day2.private_narration --input /tmp/verified-day2 \
  --brief /tmp/day2-editorial/editorial-brief.json --out /tmp/day2-narration
```

To synthesize the actual script, first approve sending the six cue texts to Microsoft Edge speech. With explicit permission, use the same command with `--synthesize` and production-pinned `edge-tts==7.3.1` in the speech environment (the original Ryan profile is restored unchanged from production). No audio receipt is produced unless all cues return speech/word timings and pass the speech-only loudness and peak checks. Feed the WAV files to `--voices` in the order listed in `ryan-cue-plan.json`. Do not combine them with the source's production music/voice mix until that release step is authorized.
