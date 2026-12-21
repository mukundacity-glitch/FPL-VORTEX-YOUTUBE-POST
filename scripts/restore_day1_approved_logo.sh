#!/usr/bin/env bash
# Day 1: preserve the approved original repository lion mark.
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
source="${DAY1_LOGO_SOURCE:-${root}/1.png}"
logo="${DAY1_LOGO_FILE:-/content/drive/MyDrive/elements/logo.png}"
if [[ ! -s "$source" ]]; then
  echo "Approved Day 1 original 1.png is missing: $source" >&2
  exit 1
fi
codec="$(ffprobe -v error -select_streams v:0 -show_entries stream=codec_name -of csv=p=0 "$source")"
if [[ "$codec" != "png" ]] || ! ffmpeg -hide_banner -loglevel error -xerror -i "$source" -frames:v 1 -f null - >/dev/null 2>&1; then
  echo "Approved Day 1 logo is not a valid PNG" >&2
  exit 1
fi
mkdir -p "$(dirname "$logo")"
tmp="$(mktemp "${logo}.XXXXXXXX")"
trap 'rm -f "$tmp"' EXIT
cp -- "$source" "$tmp"
cmp -s "$source" "$tmp"
mv -f -- "$tmp" "$logo"
echo "Original FPL VORTEX logo restored byte-for-byte: $logo"
