# Topic 3 — intro only (00:00–00:40)

- Run the existing Day 3 workflow with render_intro=true to generate seven 3840×2160 keyframes, intro_script.md, intro_timestamps.json, and preview_receipt.json.
- The existing default remains data-only. No later scene, video, audio synthesis or publication is activated.
- The default manager ID is stored in intro_config.json, not renderer logic. CLI --manager-id overrides FPL_MANAGER_ID, which overrides configuration.
- Template resolution is case-sensitive and configurable. The root Vortex.png has priority, followed by 4.png and 67614.png aliases. Non-native source imagery is allowed only in preview mode; the base frame preserves its header and footer.
- All players, club data, forecast numbers and local PNG asset references come from the payload. Missing assets are not invented. Local preview data may be generic; a generic squad is never identified as the manager's squad.
- A personalized run requires upstream manager_state with verified=true, matching numeric manager_id, season and gameweek, exactly 15 distinct squad_player_ids, and matching candidate rows. Optional manager fields: overall_rank, total_points, free_transfers and bank_gbp_m. The upstream contract currently does not supply this state; do not infer it. No direct FPL calls or alternative forecast engine.
- Cues are generated dynamically, not frozen with this week's names. There are 2400 valid frames (0–2399) at 60 fps. The final marker is exclusive. Each speech event has an exact planned 48 kHz start sample (800 samples per frame). Roadmap events begin at 34, 35.5, 37 and 38.5 seconds. Reveal is 18 frames.
- The current cue sheet is a timing plan, not a measured audio alignment. Later speech synthesis must use the selected upstream voice settings and verify clip onsets/durations before claiming final synchronization.
