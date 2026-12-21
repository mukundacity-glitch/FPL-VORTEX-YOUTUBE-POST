# PLAN 1E — Locked WC-FH narration

User instruction: exact WC-FH narration settings, before further video construction. Preserve Plan 1A–1D and all existing production workflows. This is a settings lock, not proof of audio parity.

## Inspected sources
Pinned production repository main commit 91fbeab3b3a615c00d818625298930ee03984743:
- .github/workflows/wc-fh.yml restores the private current Drive notebook and runs wc_fh.run_notebook.
- wc_fh/run_notebook.py patch_setup overrides body music gain to 0.03.
- wc_fh/v3/WC_FH_source.ipynb (verified repository fallback, blob c9eee5d807ce9e8bca407e6db650d61aa50236ac), setup and media/speech cells.
- wc_fh/requirements.txt and wc_fh/tts_compat.py.
- Standalone support uses different voice parameters and is NOT the production reference.

Current private Drive notebook metadata could not be accessed by the connected account (404); actual current private revision parity is therefore unverified. Before final production, compare its effective speech settings and runtime with the pinned configuration, or obtain approval to use the repository backup as the definitive source. Do not quietly substitute other settings.

## Locked settings
Microsoft Edge speech; en-GB-RyanNeural only. Normal profile +7% rate, +0Hz pitch, +0% volume. Enhanced profile +16% rate, +4Hz pitch, +0% volume. The repository WC-FH selects enhanced for wc_blueprint, fh_blueprint, wc_analysis, fixture_heatmap and wc_squad_plan. It preserves natural pauses in wc_blueprint, wc_analysis, fixture_heatmap and wc_squad_plan; otherwise applies the original max-one-second-pauses-v2 silence-only filter (-50dB, 0.5s detection, 0.25s retained silence). No speed/pitch alteration after synthesis. Original pronunciation runtime spoken-fpl-v7-audio-exact-web-name, official web names, dynamic club aliases, XI spoken as eleven, original compatibility guard and validated text; preserve exact script intent. The voice generation implementation must reuse/extract that actual runtime and not merely approximate it using Day 1 helpers.

Use edge-tts>=7.3.1,<8 as WC-FH requires; 3s minimum between requests, 6 attempts, 90s request timeout, original backoff/Retry-After, validated audio cache, no eSpeak or alternate speaker. 48kHz stereo, final AAC 192kbps; approved existing music bed at effective GitHub runner gain 0.03, maximum 1s fades, body only. Preserve approved original opening/outro audio where appropriate; no new paid voice service.

## Studio mapping and verification
Studio opening -> wc_blueprint, individual animated player -> wc_squad_plan, dedicated fixture scene -> fixture_heatmap; standard comparison and other normal narration -> standard. These mappings are explicit Studio design decisions, not WC-FH scene types already implemented in Studio. Use WordBoundary offsets for all animated narration (extension of WC-FH intro word timing); if silence processing changes timing, realign to final audio. Respect locked 30 FPS and final six-second hold; do not import WC-FH's 24 FPS runner override or force its scene padding/crossfades over Plan 1D. No generated narration until source, text, settings, asset and audio QA gates are verified.

NARRATION_LOCK.json records the settings. The Early Thoughts storyboard consumes the lock, including scene mapping and pending parity gates. Full pronunciation adapter, speech generation, media processing, private-source parity, actual listening and cue synchronization tests remain unimplemented/unverified. No existing workflow modified.
