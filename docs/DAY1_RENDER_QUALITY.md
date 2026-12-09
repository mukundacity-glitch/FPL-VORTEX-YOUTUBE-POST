# Day 1: Draft and Final
Open GitHub Actions → Day 1 → Run workflow, choose main, then select quality.

- **draft**: 854×480 at 10 fps. Same weekly evidence, layout, soundtrack and Ryan cues; lower spatial and motion detail. Uses low-resolution scene capture and compositing rather than encoding a 4K episode and shrinking it afterwards. YouTube title starts with [DRAFT]. Use this to review content and timing, not final sharpness.
- **final** (default): 3840×2160 at 30 fps for the assembled episode. Keeps the existing final pipeline and verification checks.
- Both standard routes upload only as **Private**, with notifications and automatic publishing off. Draft and Final have separate YouTube inventory and upload-journal identities. Re-running the same draft revision still reconciles before submitting. No existing videos are deleted.
- Draft does not persist Day 1 model state or episode files to Drive; the independent upload safety journal stays enabled. Final retains existing model-state behavior.
- Special no-upload boundary editions (season opener, closer and blank schedule) retain their separate verification path; the dropdown controls the regular four-chapter episode.
