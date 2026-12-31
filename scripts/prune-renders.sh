#!/usr/bin/env bash
# Keeps the GitHub Pages site under its 1 GB limit: removes published renders whose
# filename date (YYYYMMDD) is older than KEEP_DAYS. Undated files are never touched.
set -euo pipefail
KEEP_DAYS="${KEEP_DAYS:-7}"
CUTOFF=$(date -u -d "-${KEEP_DAYS} days" +%Y%m%d)
for f in $(git ls-files 'docs/renders/*.mp4' 'docs/renders/**/*.mp4' 'docs/renders/story/*.jpg' 'docs/story-films/*.mp4' | sort -u); do
  d=$(basename "$f" | grep -oE '20[0-9]{6}' | head -1 || true)
  [ -n "$d" ] && [ "$d" -lt "$CUTOFF" ] && git rm -q "$f" && echo "pruned: $f"
done
true
