# Run the new Day 2 privately

The new player cards and editorial script do not use the old notebook or renderer. The
private runner accepts a pinned MY-FPL-DATA revision, reviewed calls, the pinned brand
assets and Ryan takes already generated and verified for that exact script.

```sh
python -m day2.private_run prepare --hub-revision "$HUB_SHA" \
  --roster "$ROSTER" --calls "$REVIEWED_CALLS" --out "$PREPARED"
python -m day2.private_run render --prepared "$PREPARED" \
  --audio "$RYAN_TAKES" --assets "$APPROVED_ASSETS" --out "$PRIVATE_OUTPUT"
```

Use fresh output directories. The preparation step does not contact a voice provider.
For narration, run the separately authorized Ryan speech step using the production
profile and retain its receipt. A changed script, audio file, appearance order or
stale archive is rejected. The render step verifies native 4K, the audio track and
full decoding, and writes a receipt only after success. Never place private review
outputs in a public repository or public Actions artifact.

This is not a production dispatch. It does not upload and does not approve forecast
claims. To replace the live Day 2 workflow, preserve its manual trigger and its
private-only upload, use approved V6 outputs and a validated recurring editorial
source, and prove a private upload of the exact new artifact before retiring the old
path. Do not merge the rebuild branch as it stands.
