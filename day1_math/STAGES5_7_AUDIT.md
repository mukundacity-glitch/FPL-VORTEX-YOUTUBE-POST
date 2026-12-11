# Combined research checkpoint (Stages 5–7, partial)

User's explicit restriction: leave Value Board math and behavior alone. No Value Board files, optimizer, rendering, preferences, production notebook, workflow or other repositories changed.

Stage 5: paired team-only retrospective GW6 onward, earlier completed gameweek rows before each deadline, three-hour settlement proxy. Actual scores used only to evaluate forecasts. Later source revisions may exist; this is not a certified point-in-time replay. Player xPts accuracy and decision accuracy remain unverified. No promotion allowed.

Stage 6: separate main-content research handoff adapts existing analytical forecast into player GW, next-GW xPts/xMins, 3/5/6/8/10 GW sums and position-specific FDR inputs. Not connected to production notebook, editorial or renderer; original Phase 10/11 also needs distributions and confidence fields that this handoff does not fabricate. Stage 7 full video remains pending. Existing Value Board stays unchanged. Five tests supplied, expected total 72; not executed here.

Run on user's Mac:
```bash
python -B -m unittest discover -s day1_math/tests -v
python -B -m day1_math.main_content_review --history-cache /tmp/day1-history --output /tmp/day1-review-$(date +%Y%m%d-%H%M%S)
```
Both original and challenger calculate from one fresh capture. Local scratch output only. No production activation, video, cost or upload.
