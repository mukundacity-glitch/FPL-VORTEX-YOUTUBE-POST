# Day 3 · Topic 1 intro

The Day 3 workflow defaults to a 40-second intro plan. With `render_intro=true`, it writes a single native 3840×2160 verification frame, the script, a cue sheet and a preview receipt. The workflow does not synthesize speech or publish a video.

Run the offline checks from the repository root with Pillow and a system copy of DejaVu Sans or Arial.

```sh
python -m unittest discover -s src/data
python -m unittest discover -s src/components/4k
python -m unittest discover -s src/scenes
```

Rendering needs the verified MY-FPL-DATA payload, its matching media, and the same commit's premium 4K design system. The exporter verifies manager, season and gameweek. The CLI manager ID takes precedence over the environment and then the configuration. A public locked squad is labelled as a snapshot. Keep manager data and preview artifacts private.

The ranking uses complete expected points and non-penalty expected goal involvement per 90. Ties in points follow the exporter's descending minutes share and then player ID. The first-to-third gap compares the two displayed forecasts. The gold marker identifies third place only.

The timeline covers frames 0 through 1199 at 30 fps. Each frame represents 1,600 audio samples at 48 kHz. Major cues begin at 0, 7, 18 and 28 seconds. Roadmap steps start at 28, 31, 34 and 37 seconds. The 40-second boundary is exclusive. Actual speech timing remains unverified until synthesis and measurement.
