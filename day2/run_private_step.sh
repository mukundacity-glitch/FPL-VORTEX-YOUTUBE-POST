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

# Only allowlisted, sanitized text is ever written to this file.
export DAY2_PUBLIC_ERROR_FILE="${RUNNER_TEMP:-/tmp}/day2-public-error-${stage}.txt"
rm -f "$DAY2_PUBLIC_ERROR_FILE"

if "$@" >/dev/null 2>&1; then
  printf '[DAY 2] %s: PASS\n' "$stage"
else
  status=$?
  printf '::error title=Day 2 %s::Failed (exit code %s). Private output withheld.\n' "$stage" "$status"
  if [[ -s "$DAY2_PUBLIC_ERROR_FILE" ]]; then
    printf '::error title=Day 2 %s reason::%s\n' "$stage" "$(head -n1 "$DAY2_PUBLIC_ERROR_FILE")"
  fi
  exit "$status"
fi
