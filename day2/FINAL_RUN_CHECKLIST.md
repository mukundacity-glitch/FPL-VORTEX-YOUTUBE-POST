# Day 2 final-run gate

This is a private release rehearsal only. It cannot approve or publish a production upload.

| Check | Status |
|---|---|
| Hub checksum, pinned revision, settlement, deadline and eight-hour freshness | Verified for GW17 at rehearsal |
| Full eligible history retained; card chart limited to five actual appearances | Verified |
| Current fixture side and standard FPL difficulty; exact five-color brand palette | Verified, including home/away and missing-rating tests |
| Dynamic Buy, Hold, Sell and Avoid shortlist, original script cues and actual settled inputs | Verified on six reviewed GW17 candidates |
| Unified player card, official images, 3840×2160 at 30 fps | Verified in private visual rehearsal |
| Existing Ryan profile and generic speech preflight | Verified: en-GB-RyanNeural, rate +7%, pitch +0Hz, volume +0% |
| Full-script Ryan audio and synchronized narrated rehearsal | Pending permission to send the actual cue text to Microsoft Edge speech |
| Approved V6 xPts and final model verdicts | Blocked: hub policy still lists candidate, not approved for production |
| 100 verified experts | Not met: 12 verified configured, 3 represented in the rehearsal |
| Transfer in/out totals | Not present in the verified edition; display as unavailable |
| Merge, publish and scheduling | Not authorized or executed |

Rehearsal input: MY-FPL-DATA `59d2e0d26860bfe9ade66f2e24ea253a23a4710c`; archival source snapshot 2026-12-21T17:52:53Z. Gameweek 17 target; observations through settled GW15 because GW16 was provisional. Barnes example: verified fixture colors follow ratings **4, 2, 4, 3, 2**. This is archived **FPL fixture difficulty**, not a V6 projection.

The six-card review is a visual and script rehearsal, not a verified narrated episode. Never substitute another voice or claim a synchronized release without checking the exact generated audio. Do not merge the development branch as is: its older branch delta removes the live Day 2 workflow. Final cutover needs a fresh edition, approved V6, narrated-render evidence, desired expert coverage and explicit production authorization.

## Dec 21 private-render and upload investigation

- The GW17 review was rendered at 3840×2160 / 30 fps for 4:51 with all six approved Ryan takes. Measured audio alignment passed on every card after encoding narration as one continuous stream. Scene-level AAC encoding was removed from the private renderer to prevent cumulative encoder-delay offsets. This does not change the production publishing workflow.
- The last successful Day 2 manual run, [49689827401](https://github.com/mukundacity-glitch/FPL-VORTEX-YOUTUBE-POST/actions/runs/49689827401), verified a Private YouTube upload on source `637a7aeca3163e077bd6f97988368da667f1b2ba`. Preserve that private-only behavior, the OAuth channel check and the no-publication policy. Keep current same-run duplicate protection rather than reverting it blindly.
- [Day 2 run 50819227464](https://github.com/mukundacity-glitch/FPL-VORTEX-YOUTUBE-POST/actions/runs/50819227464) passed render and metadata checks, then failed in its private upload command. The runner suppresses the detailed exception. The same repository's [Day 1 run 50870409687](https://github.com/mukundacity-glitch/FPL-VORTEX-YOUTUBE-POST/actions/runs/50870409687) successfully verified the OAuth channel and a Private upload using the same secret names; this does not establish which Day 2 substep failed.
- Do not retry an unverified upload as a new dispatch. Check YouTube Studio for a previously created private draft first. A production recovery run should expose only a sanitized failure stage/code, never raw credentials or request data, and preserve channel and privacy verification. The existing workflow builds its own local MP4; it has no input for the already rendered GW17 review.
