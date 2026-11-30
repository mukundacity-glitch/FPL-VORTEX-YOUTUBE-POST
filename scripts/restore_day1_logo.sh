#!/usr/bin/env bash
# Recover the exact FPL VORTEX logo from the approved FPL-SHORTS-1 master artwork.
set -euo pipefail

: "${DAY1_ASSET_DIR:?DAY1_ASSET_DIR must be set}"
logo="${DAY1_LOGO_FILE:-/content/drive/MyDrive/elements/logo.png}"
template="${DAY1_ASSET_DIR}/1.png"

is_valid_png() {
  [[ -s "$1" ]] &&
    [[ "$(ffprobe -v error -select_streams v:0 -show_entries stream=codec_name -of csv=p=0 "$1" | head -n 1)" == "png" ]]
}

# Always replace the runner's restored copy with the exact mark from the
# approved FPL-SHORTS-1 master; no Drive logo copy is used as the source.

if [[ ! -s "$template" ]]; then
  echo "Approved FPL-SHORTS-1 master artwork is missing: $template" >&2
  exit 1
fi

dimensions="$(ffprobe -v error -select_streams v:0 -show_entries stream=width,height -of csv=s=x:p=0 "$template")"
if [[ "$dimensions" != "3840x2160" ]]; then
  echo "FPL-SHORTS-1 master artwork must be 3840x2160; received $dimensions" >&2
  exit 1
fi

mkdir -p "$(dirname "$logo")"
tmp="${logo%.png}.tmp.png"
trap 'rm -f "$tmp"' EXIT
rm -f "$tmp"

# The approved master places the original FPL VORTEX mark at the upper-left.
# These normalized coordinates preserve the logo artwork without redrawing it.
ffmpeg -hide_banner -loglevel error -y -i "$template" \
  -vf 'crop=iw*0.232:ih*0.12:iw*0.0078:ih*0.0093' \
  -frames:v 1 -update 1 "$tmp"

if ! is_valid_png "$tmp"; then
  echo "Failed to extract a valid FPL VORTEX logo from FPL-SHORTS-1 artwork" >&2
  exit 1
fi
mv "$tmp" "$logo"
echo "Original FPL VORTEX logo recovered from FPL-SHORTS-1 master artwork: $logo"
