# Standalone Day 1 forecast candidate

Day 1 calculates the forecast before rendering from current official FPL inputs and
the existing FPL-Core-Insights observation provider. All mathematical source is
bundled here. There is no forecast artifact download or cross-repository
credential for the model. The original live formulas were taken from source
revision ca0745bfa1ae2e2b84ce7d711afdc27785fc38a6 and the Day 3 notebook was
reduced to the original mathematical statements actually loaded by the kernels.
Receipt verification uses this workflow's own commit and run ID.

The private archived replay matched 3,395 player-fixture rows across 16 outputs;
12 offline tests passed. A fresh no-upload workflow run and full standalone video
must pass before production activation. This branch does not alter main, does not
upload a video, and keeps its non-main render-only guard. Preview resolution/FPS
changes are not part of the standalone math patch. No player-data exports or
credentials are in this branch. The separate previous PR #170 is superseded.
