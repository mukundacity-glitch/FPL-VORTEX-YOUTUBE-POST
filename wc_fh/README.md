# WC-FH

The active workflow now uses the [standalone WC-FH production contract](STANDALONE.md), with the original notebook-based implementation retained in Git history and in the legacy compatibility modules. It no longer requires a Drive login, notebook, model cache or original outro file. See the standalone contract for the changed forecasting methodology, £100m benchmark, current limitations, and verification requirements.

Open [Actions → WC-FH](https://github.com/mukundacity-glitch/FPL-VORTEX-YOUTUBE-POST/actions/workflows/wc-fh.yml) and select **Run workflow** on the branch being tested. Choose Wildcard, Free Hit, or Both; Auto or Manual. Start with **render_only = true**. Use **Refresh player picker** to download a live self-contained picker, then paste the 15 player IDs into the correct chip-specific field (or a common manual squad). Static dropdown prices and rankings are historical, not live.

The video artifacts contain native 4K/24fps MP4s, the selection JSON, four source graphics, measured narration timelines, matching thumbnails and YouTube metadata, plus separate caption files. With render_only disabled, the workflow can create private YouTube drafts only after a fresh-data and final-video verification. No public publication is enabled.

For the historical notebook behavior before this migration, see [the previous README](https://github.com/mukundacity-glitch/FPL-VORTEX-YOUTUBE-POST/blob/04b148c3047f80fc7693dd8875b43f8e229c8178/wc_fh/README.md).
