# Day 1 master edition integration — staged only

The original Day 1 production version remains at #314. This branch introduces a read-only adapter for an authenticated MY-FPL-DATA live-draft forecast artifact, with direct preview-table aliases and canonical Value Board squad/lineup inputs. The existing renderer can accept the producer's lineups instead of selecting them locally. Legacy behavior is unchanged when no canonical plans are supplied.

Do not commit private forecast data or credentials to this public repository. The artifact must be acquired from a trusted producer run with verified commit/run identity. The receipt is an integrity check, not authentication. No renderer activation, workflow dispatch, private upload or local forecast retirement is performed by this change.

Remaining before production: authenticate cross-repository artifact transport, reconcile the current official fixture/roster snapshot, map the preview and Value Board renderer inputs in the actual workflow, resolve any missing current-squad decision fields in MY-FPL-DATA, run the full private no-upload MP4 check, and verify the selected mathematics against original incumbents. A live-draft receipt is not a production release.
