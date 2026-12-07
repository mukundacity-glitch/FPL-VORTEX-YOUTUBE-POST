# Review an XG-DEFCON video in YouTube Studio

Open **Actions → XG-DEFCON → Run workflow** on `main`. There are no test-mode,
privacy or scheduling inputs. The run validates the xG, DEFCON and GAME_STATE
reports, renders the narrated landscape master, and uploads it to the configured
channel as **Private**, without notifying subscribers or setting a publication time.
The final step reads the video back from YouTube and verifies its identity, channel,
accepted upload status, private visibility and lack of a scheduled release. Processing
in Studio may still be underway. Only the channel owner decides whether to publish.
A check or upload failure is not a confirmed delivery.

Look under **YouTube Studio → Content** for the title beginning **FPL GW…: xG, DEFCON
& Game State**. The workflow does not put the private video, narration, review link
or reports in public Actions artifacts. Older videos and past artifacts aren't changed.

A new manual dispatch creates a new review draft. **Re-run jobs** on the same run
checks for the existing run-specific draft and never inserts a second video. If an
earlier attempt cannot be reconciled, check Studio before starting a new dispatch.
A pull request only runs offline tests, not production or uploads.
