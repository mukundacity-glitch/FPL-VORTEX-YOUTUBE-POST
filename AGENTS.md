# FPL VORTEX — repository agent instructions

For requested YouTube editorial work, use the relevant project skill in `.agents/skills/yt-*/SKILL.md`. The original MIT-licensed source is preserved in `.codex/skills/`, and the official Codex discovery layout is mirrored in `.agents/skills/`.
Read `.codex/youtube/voice.md` as the project's FPL VORTEX voice profile; the upstream home-directory voice template is overridden here.

Ground football claims in current verified FPL information. Preserve FPL VORTEX branding, legible visuals, full spoken club names, Ryan narration and avoid duplicate narration.

Do not modify or trigger existing Actions workflows, schedules, credentials, channel destinations, squad optimizers, rendering or YouTube publishing merely because skills are installed. Maintain existing Private-only upload contracts. New production automation requires a separately reviewed implementation.

The skills are editorial instructions and offline helper scripts, not GitHub Actions jobs; their presence alone never publishes a video.

## Google Stitch design workflow

For any task that creates, changes, reviews, or refactors a user-facing UI (web, mobile, dashboard, landing page, component system, or visual design):

1. Check whether the Google Stitch Skills plugins are installed and whether the Stitch MCP server is authenticated and available.
2. When available, use the relevant official Google Stitch skill(s) from `google-labs-code/stitch-skills`: design generation/editing, code-to-design, design-system extraction/management, and the matching React or React Native build skill as appropriate.
3. Use Stitch as a design and UI workflow aid, then inspect the actual source code and run the repository's existing tests/build/lint checks. Do not treat a generated mockup as proof that the implementation works.
4. Check consistency with the repository's existing design system, responsive behaviour, accessibility, and component conventions.
5. If Stitch plugins or MCP credentials are unavailable, say so clearly and continue with a normal code/UI review. Never claim Stitch was run when it was not.

Do not invoke Stitch for backend-only changes, data pipelines, API-only changes, dependency maintenance, or security scans unless the task also affects the user-facing interface. Stitch Skills are design/build tools, not a general-purpose code or security scanner.

Official source: https://github.com/google-labs-code/stitch-skills
