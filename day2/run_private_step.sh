#!/usr/bin/env bash
# Keep raw private program output off public Actions logs and artifacts.
set -euo pipefail
stage="${1:?Day 2 stage is required}"
shift
case "$stage" in
  master-inputs|drive-configure|drive-restore|notebook|media|metadata|metadata-qa|youtube|youtube-verify|drive-publish) ;;
  *) echo 'Unknown private Day 2 stage' >&2; exit 2 ;;
esac
if (( $# == 0 )); then
  echo 'Missing private Day 2 command' >&2
  exit 2
fi

log_file="$(mktemp "${RUNNER_TEMP:-/tmp}/day2-${stage}.XXXXXX")"
trap 'rm -f -- "$log_file"' EXIT
if "$@" >"$log_file" 2>&1; then
  printf '[DAY 2] %s: PASS\n' "$stage"
else
  status=$?
  safe_hint="$(grep -m1 '^VORTEX_SAFE_ERROR:' "$log_file" 2>/dev/null | cut -c1-240 || true)"
  if [[ -n "$safe_hint" ]]; then
    printf '::error title=Day 2 %s::Failed (exit code %s). %s\n' "$stage" "$status" "$safe_hint"
  else
    printf '::error title=Day 2 %s::Failed (exit code %s). Private output withheld.\n' "$stage" "$status"
  fi
  exit "$status"
fi
