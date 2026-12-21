# Day 2: private 4K design proof

**Development only.** This is a native 3840×2160/30 fps rendering proof, not the weekly replacement or a publication path. Nothing in this entry point can post to YouTube or Buffer. `day2-rebuild` already differs from production outside these new edits, including removal of `.github/workflows/day-2.yml`; do not merge it into `main`.

## What runs

1. Stage observed inputs with `python -m day2.data --hub-revision FULL_HUB_COMMIT --out /tmp/verified-day2`. Fetch status and gzip from the same immutable MY-FPL-DATA commit. The status/digest, source revision, archived snapshot, season, next deadline, identity coverage, settled history and fixture timelines must agree. Eight hours is the maximum age. Neither an official statistics endpoint nor the archive's embedded forecast is used. Incomplete round data is excluded from settled charts; historical nulls are not converted to zero. The renderer selects at most five completed appearances per player only after intake; the full settled history remains available for the approved forecast integration. It shows a dash when the hub cannot attribute an observed metric in a Double Gameweek.
2. Supply approved hub brand assets as `tokens.json`, `Bebas.ttf`, `Barlow.ttf`, and `logo.png`. Use `design_system/premium_4k/tokens.json`, its two OFL fonts, and `assets/logo.png`, respectively. The preview's layout uses the locked 38/62 proportions and full-width broadcast palette rather than copying the reference video's graphics.
3. Record the three matching voice cues to local audio files. The renderer measures the actual audio duration to time each scene. The approved Ryan voice is still unchanged in production. The sample was narrated locally with Piper Cori (UK English, public-domain training data) after the approved speech endpoint returned HTTP 403 in the preview environment. This is **not** a production voice substitution.
4. Run the isolated renderer:

```sh
python -m day2.private_preview --input /tmp/verified-day2 --assets /tmp/day2-assets \
  --fetch-identities --voices /tmp/cue-1.wav /tmp/cue-2.wav /tmp/cue-3.wav \
  --output /tmp/day2-private-4k.mp4
```

The prototype uses Declan Rice and Harvey Barnes to demonstrate the native renderer on the locked example; eventual weekly selection remains separate. The official image adapter's 500px portrait endpoint is keyed to the verified player code. Crests are addressed by the verified team code, image payloads are checked and a receipt records their source/hash. If a required identity image cannot be fetched, the private render stops rather than mixing up identities. Staged statistics are checked again against the manifest before render.

## Evidence and scope

- Original Day 2 notebook: MY-FPL-DATA `legacy_benchmarks/v1/notebooks/DAY2_source.ipynb`, reviewed read-only. Its player visuals, scene headers and featured-card/FDR code are identifiable; the old math was neither executed nor copied.
- First-party xG/DEFCON presentation reference identified in the video repo's `main` at `789e49789b9f3a56eff570eb522bf55cadd0c52b`: `xg_reports/source/FINAL_XG-8 POST.ipynb` and `day2/defcon_slide.py`. The notebook's report layouts were inspected; the vertical report is not substituted for the landscape hero renderer. Broader exact chart reuse and historical xPts provenance remain to be implemented.
- Example hub snapshot `59d2e0d26860bfe9ade66f2e24ea253a23a4710c`: GW17 is the target, GW16 has an unresolved fixture, and GW1–15 are settled. The preview visibly separates those observations from the next-five fixture view. Fixtures are not advertised as verified V6 difficulty ratings.
- Successful forecast actions were observed at 05:46 and 15:31 UTC on Dec 21; archive actions have independent triggers (including 17:52 UTC). Do not assume a fixed six-hour successful refresh. The eight-hour archive gate is unchanged.
- The hub's `consumer/engine-policy.json` marks V6 `candidate_not_production` and has no approved release ref or engine commit. The research interface `from vortex_math import metrics` exists, but neither the research branch nor the precomputed draft is approved for Day 2. Consequently no forecast values, transfer verdict, or FDR values are displayed. Obtain an approved immutable V6 release and validated input edition before implementing that production binding and parity gate.
- Still required: full historical chart suite and automation, approved V6 binding and private parity render, complete editorial/audio/media validation, and explicit integration and release authorization. No production workflow, schedule, credentials, upload routing, or source repository was changed.
