# Verify the new Day 2 review in YouTube Studio

The private runner produces the MP4 and `private-render-receipt.json`. Run this
command only in an authorized environment already provisioned with the repository's
YouTube OAuth secrets and expected channel ID. Install Google's YouTube API client,
Google Auth and Google Auth httplib2 as in the last working workflow.

```sh
python -m day2.private_upload \
  --video "$PRIVATE_MP4" \
  --render-receipt "$PRIVATE_RENDER_RECEIPT" \
  --ledger "$PERSISTENT_PRIVATE_LEDGER" \
  --confirm-private
```

The upload adapter uses the repository's proven Google OAuth client. It checks the
target channel, matches and verifies the artifact, prevents notification, and
requires Private visibility on readback. It looks for the exact artifact marker
before inserting. Keep the ledger in durable private storage when retrying; in an
uncertain attempt, reconcile the existing upload before any new insertion. Never
store the OAuth values, ledger, receipts or private videos in Git.

This command does not change GitHub workflows or enable a release. Do not switch
the live workflow until a real run returns both the correct Private Studio link and
a verified receipt. Approved V6 remains a separate production release requirement.
